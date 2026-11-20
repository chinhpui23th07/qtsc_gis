import { Injectable, NgZone, inject, signal } from '@angular/core';
import type SceneView from '@arcgis/core/views/SceneView.js';

import { CAMERA_TOUR_CONFIG } from '@features/camera-tour/config/camera-tour.config';
import type { CameraTourRoutePaths } from '@features/camera-tour/models/camera-tour-route.model';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { CameraTourRouteService } from '@features/camera-tour/services/camera-tour-route.service';

type TourStatus = 'idle' | 'preparing' | 'running' | 'complete' | 'error';

interface Vec3 {
  x: number;
  y: number;
  z: number;
}

interface CameraPose {
  position: Vec3;
  focus?: Vec3;
  heading?: number;
  tilt: number;
}

interface FlightSegment {
  label: string;
  duration: number;
  sample: (t: number) => CameraPose;
}

interface CoordinateOrigin {
  longitude: number;
  latitude: number;
}

const METERS_PER_DEGREE_LATITUDE = 110_540;
const METERS_PER_DEGREE_LONGITUDE = 111_320;

// Smooth path and camera controls. Adjust these values to tune the tour.
const CORNER_RADIUS_METERS = 12;
const LOOK_AHEAD_METERS = 16;
const HEADING_RESPONSE_SECONDS = 0.32;
const TILT_RESPONSE_SECONDS = 0.28;
const MAX_FRAME_DELTA_SECONDS = 0.05;
// Stabilize camera translation without changing the existing corner geometry.
const POSITION_RESPONSE_SECONDS = 0.16;
// Smooth short terrain-height variations that otherwise create vertical shaking.
const ALTITUDE_SMOOTHING_RADIUS_METERS = 12;
const ROUTE_RESAMPLE_STEP_METERS = 3;
// Smooth phase-boundary heading changes, while allowing turns to remain responsive.
const MAX_HEADING_SPEED_DEG_PER_SEC = 130;

/**
 * Camera Tour uses the current SceneView.
 *
 * - With GeoJSON: fly along the route, ascend, orbit, and show the overview.
 * - Without GeoJSON: approach the map center, orbit, and show the overview.
 * - Does not depend on GLB models or building-models.config.ts.
 */
@Injectable({ providedIn: 'root' })
export class CameraTourService {
  private readonly mapService = inject(ArcgisMapService);
  private readonly routeService = inject(CameraTourRouteService);
  private readonly zone = inject(NgZone);

  readonly status = signal<TourStatus>('idle');
  readonly phase = signal('Ready for camera tour');
  readonly progress = signal(0);
  readonly errorMessage = signal('');

  private animationFrame = 0;
  private runId = 0;

  private origin: CoordinateOrigin = {
    longitude: 0,
    latitude: 0,
  };

  async start(): Promise<void> {
    if (this.status() === 'running' || this.status() === 'preparing') {
      return;
    }

    const view = this.mapService.getView();

    if (!view || view.destroyed) {
      this.fail('SceneView is not ready. Please wait for the map to finish loading.');
      return;
    }

    const token = ++this.runId;

    this.status.set('preparing');
    this.phase.set('Preparing camera trajectory');
    this.progress.set(0);
    this.errorMessage.set('');

    try {
      const segments = await this.buildFlight(view);

      if (token !== this.runId || view.destroyed) {
        return;
      }

      this.play(view, segments, token);
    } catch (error) {
      if (token !== this.runId) {
        return;
      }

      console.error('[Camera Tour] Build flight failed:', error);

      this.fail(error instanceof Error ? error.message : 'Unable to initialize Camera Tour.');
    }
  }

  stop(): void {
    this.runId++;

    if (this.animationFrame !== 0) {
      cancelAnimationFrame(this.animationFrame);
      this.animationFrame = 0;
    }

    if (this.status() === 'preparing' || this.status() === 'running') {
      this.status.set('idle');
      this.phase.set('Tour stopped');
      this.progress.set(0);
    }
  }

  destroy(): void {
    this.stop();
  }

  private async buildFlight(view: SceneView): Promise<FlightSegment[]> {
    const center = view.center;
    const position = view.camera?.position;

    if (!center || !position) {
      throw new Error('Unable to retrieve the map center or camera position from SceneView.');
    }

    // ArcGIS may return null or undefined for longitude and latitude.
    const centerLongitude = center.longitude;
    const centerLatitude = center.latitude;
    const cameraLongitude = position.longitude;
    const cameraLatitude = position.latitude;

    if (
      typeof centerLongitude !== 'number' ||
      !Number.isFinite(centerLongitude) ||
      typeof centerLatitude !== 'number' ||
      !Number.isFinite(centerLatitude) ||
      typeof cameraLongitude !== 'number' ||
      !Number.isFinite(cameraLongitude) ||
      typeof cameraLatitude !== 'number' ||
      !Number.isFinite(cameraLatitude)
    ) {
      throw new Error(
        'Unable to retrieve valid geographic coordinates from the current SceneView.',
      );
    }

    const origin: CoordinateOrigin = {
      longitude: centerLongitude,
      latitude: centerLatitude,
    };

    // Handle null or undefined elevation values.
    const centerZ = center.z;
    const cameraZ = position.z;

    const originElevation = typeof centerZ === 'number' && Number.isFinite(centerZ) ? centerZ : 0;

    const currentElevation =
      typeof cameraZ === 'number' && Number.isFinite(cameraZ) ? cameraZ : originElevation + 200;

    const current = this.toLocal(cameraLongitude, cameraLatitude, currentElevation, origin);

    const focus: Vec3 = {
      x: 0,
      y: 0,
      z: originElevation + CAMERA_TOUR_CONFIG.orbitFocusHeightMeters,
    };

    const radius = CAMERA_TOUR_CONFIG.orbitRadiusMeters;

    const altitude = Math.max(
      focus.z + 28,
      originElevation + 65,
      CAMERA_TOUR_CONFIG.ascentAltitude,
    );

    let route: CameraTourRoutePaths = [];

    try {
      route = await this.routeService.loadRoute();
    } catch (error) {
      console.warn('[Camera Tour] Route unavailable; use free-flight mode.', error);
    }

    const routePoints = await this.buildRoutePoints(view, route, origin, originElevation);

    const points = this.smoothRouteElevations(this.roundCorners(routePoints));

    const approachAngle =
      points.length > 0
        ? Math.atan2(points[points.length - 1].y, points[points.length - 1].x)
        : Math.atan2(current.y, current.x);

    const orbitStart: Vec3 = {
      x: radius * Math.cos(approachAngle),
      y: radius * Math.sin(approachAngle),
      z: altitude,
    };

    const orbitEnd: Vec3 = { ...orbitStart };

    const duration = CAMERA_TOUR_CONFIG.phaseDurations;
    const segments: FlightSegment[] = [];

    let approachEnd: Vec3;

    if (points.length >= 2) {
      const first = points[0];
      const pathLengths = this.pathDistances(points);
      const totalLength = pathLengths[pathLengths.length - 1];
      const routeDuration = duration.roadFlight * 0.78;
      const entryDuration = duration.roadFlight - routeDuration;

      segments.push({
        label: 'Flying to the road route',
        duration: entryDuration,
        sample: (t) => {
          const p = this.mix(current, first, this.ease(t));
          // Smoothly start looking in the direction of the first road segment.
          const lookAhead = this.pointAtDistance(
            points,
            pathLengths,
            Math.min(totalLength, LOOK_AHEAD_METERS),
          );
          return {
            position: p,
            heading: this.bearing(p, lookAhead),
            tilt: CAMERA_TOUR_CONFIG.camera.roadTilt,
          };
        },
      });

      segments.push({
        label: 'Flying along the road route',
        duration: routeDuration,
        sample: (t) => {
          // Constant distance-based speed even when waypoint spacing varies.
          const distance = t * totalLength;
          const point = this.pointAtDistance(points, pathLengths, distance);
          const ahead = this.pointAtDistance(
            points,
            pathLengths,
            Math.min(totalLength, distance + LOOK_AHEAD_METERS),
          );
          const behind = this.pointAtDistance(
            points,
            pathLengths,
            Math.max(0, distance - LOOK_AHEAD_METERS),
          );
          // At the end of the path, use the direction behind the camera.
          const directionFrom = totalLength - distance < 1 ? behind : point;
          const directionTo = totalLength - distance < 1 ? point : ahead;
          return {
            position: point,
            heading: this.bearing(directionFrom, directionTo),
            tilt: CAMERA_TOUR_CONFIG.camera.roadTilt,
          };
        },
      });

      approachEnd = points[points.length - 1];
    } else {
      // The tour can still run without a GeoJSON route.
      approachEnd = {
        x: orbitStart.x * 1.7,
        y: orbitStart.y * 1.7,
        z: Math.max(originElevation + 45, Math.min(current.z, originElevation + 190)),
      };

      segments.push({
        label: 'Approaching the current map center',
        duration: duration.roadFlight,

        sample: (t) => {
          const p = this.mix(current, approachEnd, this.ease(t));

          return {
            position: p,
            focus,
            tilt: this.lookTilt(p, focus),
          };
        },
      });
    }

    // Ascend to a higher altitude.
    segments.push({
      label: 'Ascending over the map',
      duration: duration.ascent,

      sample: (t) => {
        const p = this.mix(approachEnd, orbitStart, this.ease(t));

        return {
          position: p,
          focus,
          tilt: this.lookTilt(p, focus),
        };
      },
    });

    // Orbit 360 degrees around the map center.
    segments.push({
      label: 'Orbiting 360° around the current map center',
      duration: duration.orbit,

      sample: (t) => {
        const angle = approachAngle + (CAMERA_TOUR_CONFIG.orbitDegrees * Math.PI * t) / 180;

        const p: Vec3 = {
          x: radius * Math.cos(angle),
          y: radius * Math.sin(angle),
          z: altitude,
        };

        return {
          position: p,
          focus,
          tilt: CAMERA_TOUR_CONFIG.camera.orbitTilt,
        };
      },
    });

    // Ascend to reveal a panoramic overview.
    const overview: Vec3 = {
      x: radius * 3.2,
      y: -radius * 2.2,
      z: originElevation + CAMERA_TOUR_CONFIG.overviewHeightMeters,
    };

    segments.push({
      label: 'Revealing the QTSC campus overview',
      duration: duration.overview,

      sample: (t) => {
        const p = this.mix(orbitEnd, overview, this.ease(t));

        return {
          position: p,
          focus,
          tilt: CAMERA_TOUR_CONFIG.camera.finalTilt,
        };
      },
    });

    const actual = segments.reduce((total, part) => total + part.duration, 0);

    // The reference branch treats durationSeconds as a minimum.
    // Phase timings total 51 seconds: 30 + 3 + 9 + 9.
    if (actual < CAMERA_TOUR_CONFIG.durationSeconds) {
      throw new Error(
        `Camera tour must last at least ${CAMERA_TOUR_CONFIG.durationSeconds}s. Actual: ${actual}s.`,
      );
    }

    this.origin = origin;

    return segments;
  }

  private async buildRoutePoints(
    view: SceneView,
    paths: CameraTourRoutePaths,
    origin: CoordinateOrigin,
    groundZ: number,
  ): Promise<Vec3[]> {
    if (paths.length === 0) {
      return [];
    }

    let elevations: number[][][] | undefined;

    const needsZ = paths.some((path) => path.some((coordinate) => coordinate[2] == null));

    if (needsZ) {
      try {
        const { default: Polyline } = await import('@arcgis/core/geometry/Polyline.js');

        const line = new Polyline({
          paths: paths.map((path) => path.map(([x, y, z]) => [x, y, z ?? 0])),
          hasZ: true,
          spatialReference: {
            wkid: 4326,
          },
        });

        // Check that the map and ground are available before calling queryElevation.
        const ground = view.map?.ground;

        if (ground) {
          const sampled = await ground.queryElevation(line);

          if (sampled.geometry.type === 'polyline') {
            elevations = sampled.geometry.paths;
          }
        }
      } catch (error) {
        console.warn('[Camera Tour] Cannot sample terrain; using map center elevation.', error);
      }
    }

    const result: Vec3[] = [];

    paths.forEach((path, pathIndex) => {
      path.forEach(([longitude, latitude, z], index) => {
        const elevation = z ?? elevations?.[pathIndex]?.[index]?.[2] ?? groundZ;

        result.push(
          this.toLocal(
            longitude,
            latitude,
            elevation + CAMERA_TOUR_CONFIG.roadClearanceMeters,
            origin,
          ),
        );
      });
    });

    return result;
  }

  private play(view: SceneView, segments: FlightSegment[], token: number): void {
    // Use the actual phase sum rather than the minimum tour duration.
    const totalMs = segments.reduce((sum, segment) => sum + segment.duration, 0) * 1000;

    const startedAt = performance.now();

    let lastUiUpdate = 0;
    let previousPhase = '';
    let previousFrameTime = startedAt;
    let displayedHeading = view.camera.heading;
    let displayedTilt = view.camera.tilt;
    // Keep an independent smoothed camera position in local meters.
    // The ArcGIS camera getter can reflect collision/terrain adjustments;
    // do not feed that adjusted position back into our smoothing state.
    let displayedPosition: Vec3 | undefined;

    this.status.set('running');

    const frame = (now: number): void => {
      if (token !== this.runId || view.destroyed) {
        return;
      }

      try {
        const elapsed = Math.max(0, Math.min(totalMs, now - startedAt));

        let start = 0;
        let active = segments[segments.length - 1];
        let local = 1;

        for (const segment of segments) {
          const end = start + segment.duration * 1000;

          if (elapsed <= end) {
            active = segment;

            local = Math.max(0, Math.min(1, (elapsed - start) / (segment.duration * 1000)));

            break;
          }

          start = end;
        }

        const pose = active.sample(local);

        // Use actual elapsed frame time for time-independent smoothing.
        // If rendering briefly stalls, avoid a large animation catch-up step.
        const dt = Math.min(MAX_FRAME_DELTA_SECONDS, Math.max(0, (now - previousFrameTime) / 1000));
        previousFrameTime = now;

        if (!displayedPosition) {
          displayedPosition = { ...pose.position };
        } else {
          const positionAlpha = 1 - Math.exp(-dt / POSITION_RESPONSE_SECONDS);
          displayedPosition = this.mix(displayedPosition, pose.position, positionAlpha);
        }

        const desiredHeading = pose.focus
          ? this.bearing(displayedPosition, pose.focus)
          : (pose.heading ?? displayedHeading);
        const headingAlpha = 1 - Math.exp(-dt / HEADING_RESPONSE_SECONDS);
        const tiltAlpha = 1 - Math.exp(-dt / TILT_RESPONSE_SECONDS);
        const headingDelta = ((desiredHeading - displayedHeading + 540) % 360) - 180;
        const requestedTurn = headingDelta * headingAlpha;
        const limitedTurn = Math.max(
          -MAX_HEADING_SPEED_DEG_PER_SEC * dt,
          Math.min(MAX_HEADING_SPEED_DEG_PER_SEC * dt, requestedTurn),
        );
        displayedHeading = (displayedHeading + limitedTurn + 360) % 360;
        displayedTilt += (pose.tilt - displayedTilt) * tiltAlpha;

        const location = this.toGeographic(displayedPosition, this.origin);
        const camera = view.camera.clone();
        camera.position = {
          longitude: location.longitude,
          latitude: location.latitude,
          z: displayedPosition.z,
        };
        camera.heading = displayedHeading;
        camera.tilt = displayedTilt;
        view.camera = camera;

        if (active.label !== previousPhase || now - lastUiUpdate > 120 || elapsed === totalMs) {
          previousPhase = active.label;
          lastUiUpdate = now;

          this.zone.run(() => {
            this.phase.set(active.label);
            this.progress.set(elapsed / totalMs);
          });
        }

        if (elapsed < totalMs) {
          this.animationFrame = requestAnimationFrame(frame);
        } else {
          this.animationFrame = 0;

          this.zone.run(() => {
            this.status.set('complete');
            this.phase.set('Camera tour complete');
            this.progress.set(1);
          });
        }
      } catch (error) {
        console.error('[Camera Tour] Animation error:', error);

        this.animationFrame = 0;

        this.zone.run(() => {
          this.fail(error instanceof Error ? error.message : 'Camera animation error.');
        });
      }
    };

    this.zone.runOutsideAngular(() => {
      this.animationFrame = requestAnimationFrame(frame);
    });
  }

  private toLocal(longitude: number, latitude: number, z: number, origin: CoordinateOrigin): Vec3 {
    const metersLng = METERS_PER_DEGREE_LONGITUDE * Math.cos((origin.latitude * Math.PI) / 180);

    return {
      x: (longitude - origin.longitude) * metersLng,
      y: (latitude - origin.latitude) * METERS_PER_DEGREE_LATITUDE,
      z,
    };
  }

  private toGeographic(p: Vec3, origin: CoordinateOrigin): CoordinateOrigin {
    const metersLng = METERS_PER_DEGREE_LONGITUDE * Math.cos((origin.latitude * Math.PI) / 180);

    return {
      longitude: origin.longitude + p.x / metersLng,
      latitude: origin.latitude + p.y / METERS_PER_DEGREE_LATITUDE,
    };
  }

  /**
   * Round each corner using a quadratic Bezier arc, so the camera does not
   * change travel direction instantaneously at a manually clicked waypoint.
   */
  private roundCorners(points: Vec3[]): Vec3[] {
    if (points.length < 3) return points;
    const result: Vec3[] = [points[0]];
    for (let i = 1; i < points.length - 1; i++) {
      const prev = points[i - 1];
      const corner = points[i];
      const next = points[i + 1];
      const incoming = Math.hypot(corner.x - prev.x, corner.y - prev.y);
      const outgoing = Math.hypot(next.x - corner.x, next.y - corner.y);
      if (incoming < 0.01 || outgoing < 0.01) continue;
      const radius = Math.min(CORNER_RADIUS_METERS, incoming * 0.35, outgoing * 0.35);
      const before = this.mix(corner, prev, radius / incoming);
      const after = this.mix(corner, next, radius / outgoing);
      result.push(before);
      for (let step = 1; step <= 10; step++) {
        const t = step / 10;
        const a = this.mix(before, corner, t);
        const b = this.mix(corner, after, t);
        result.push(this.mix(a, b, t));
      }
    }
    result.push(points[points.length - 1]);
    return result;
  }

  /**
   * Keep the existing rounded XY route and remove small vertical jumps.
   * Densify the path first, so filtering works even for widely spaced clicks.
   * The geometry of the turns is unchanged: only altitude is filtered.
   */
  private smoothRouteElevations(points: Vec3[]): Vec3[] {
    if (points.length < 2) return points;

    const dense: Vec3[] = [{ ...points[0] }];
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1];
      const b = points[i];
      const distance = Math.hypot(b.x - a.x, b.y - a.y);
      const steps = Math.max(1, Math.ceil(distance / ROUTE_RESAMPLE_STEP_METERS));
      for (let j = 1; j <= steps; j++) {
        dense.push(this.mix(a, b, j / steps));
      }
    }

    const distances = this.pathDistances(dense);
    return dense.map((point, i) => {
      const centerDistance = distances[i];
      let weightedAltitude = 0;
      let totalWeight = 0;
      // About 4 vertices per meter group, limited by a 12-meter radius.
      for (let j = i; j >= 0; j--) {
        const distance = centerDistance - distances[j];
        if (distance > ALTITUDE_SMOOTHING_RADIUS_METERS) break;
        const weight = 1 - distance / (ALTITUDE_SMOOTHING_RADIUS_METERS + 0.001);
        weightedAltitude += dense[j].z * weight;
        totalWeight += weight;
      }
      for (let j = i + 1; j < dense.length; j++) {
        const distance = distances[j] - centerDistance;
        if (distance > ALTITUDE_SMOOTHING_RADIUS_METERS) break;
        const weight = 1 - distance / (ALTITUDE_SMOOTHING_RADIUS_METERS + 0.001);
        weightedAltitude += dense[j].z * weight;
        totalWeight += weight;
      }
      return { ...point, z: totalWeight > 0 ? weightedAltitude / totalWeight : point.z };
    });
  }

  /** Cumulative horizontal distance (meters) for uniform path sampling. */
  private pathDistances(points: Vec3[]): number[] {
    const distances = [0];
    for (let i = 1; i < points.length; i++) {
      distances.push(
        distances[i - 1] + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y),
      );
    }
    return distances;
  }

  private pointAtDistance(points: Vec3[], distances: number[], distance: number): Vec3 {
    if (points.length === 1) return points[0];
    const end = distances[distances.length - 1];
    const target = Math.min(end, Math.max(0, distance));
    let left = 0;
    let right = distances.length - 1;
    while (left < right) {
      const mid = Math.floor((left + right) / 2);
      if (distances[mid] < target) left = mid + 1;
      else right = mid;
    }
    const i = Math.max(1, left);
    const span = distances[i] - distances[i - 1];
    return this.mix(points[i - 1], points[i], span > 0 ? (target - distances[i - 1]) / span : 0);
  }

  private mix(a: Vec3, b: Vec3, t: number): Vec3 {
    return {
      x: a.x + (b.x - a.x) * t,
      y: a.y + (b.y - a.y) * t,
      z: a.z + (b.z - a.z) * t,
    };
  }

  private ease(t: number): number {
    return t * t * (3 - 2 * t);
  }

  private bearing(a: Vec3, b: Vec3): number {
    return ((Math.atan2(b.x - a.x, b.y - a.y) * 180) / Math.PI + 360) % 360;
  }

  private lookTilt(position: Vec3, focus: Vec3): number {
    const horizontal = Math.hypot(position.x - focus.x, position.y - focus.y);

    return Math.max(
      5,
      Math.min(87, (Math.atan2(horizontal, position.z - focus.z) * 180) / Math.PI),
    );
  }

  private fail(message: string): void {
    this.status.set('error');
    this.phase.set('Camera tour error');
    this.errorMessage.set(message);
  }
}
