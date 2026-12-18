import { Injectable, NgZone, inject, signal } from '@angular/core';
import type SceneView from '@arcgis/core/views/SceneView.js';

import { CAMERA_TOUR_CONFIG } from '@features/camera-tour/config/camera-tour.config';
import type { CameraTourRoutePaths } from '@features/camera-tour/models/camera-tour-route.model';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { CameraTourRouteService } from '@features/camera-tour/services/camera-tour-route.service';
import {
  createCameraTourFlightPlan,
  type FlightSegment,
} from '@features/camera-tour/utils/camera-tour-flight-plan.util';
import {
  toLocal,
  toGeographic,
  roundCorners,
  smoothRouteElevations,
  pathDistances,
  bearing,
  type Vec3,
  type CoordinateOrigin,
} from '@features/camera-tour/utils/camera-tour-geometry.util';

type TourStatus = 'idle' | 'preparing' | 'running' | 'complete' | 'error';

// Smooth path and camera controls. Adjust these values to tune the tour.
const HEADING_RESPONSE_SECONDS = 0.55;
const TILT_RESPONSE_SECONDS = 0.45;
const MAX_FRAME_DELTA_SECONDS = 0.05;
// Stabilize camera translation without changing the existing corner geometry.

// Smooth phase-boundary heading changes, while allowing turns to remain responsive.
const MAX_HEADING_SPEED_DEG_PER_SEC = 45;

/**
 * Camera Tour uses the current SceneView.
 *
 * - Opening shot: show the entire QTSC campus.
 * - Route: descend from the overview, then follow the configured GeoJSON road.
 * - Road Tour: follow GeoJSON and stop at the final route point.
 * - Fountain Orbit: independently approach and orbit FOUNTAIN_CENTER when requested.
 * - Uses terrain elevations for central fountain and QTSC; no building registry.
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

  async startRoadTour(): Promise<void> {
    await this.startMode('road');
  }

  async startFountainOrbit(): Promise<void> {
    await this.startMode('fountain');
  }

  private async startMode(mode: 'road' | 'fountain'): Promise<void> {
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
      const segments = await this.buildFlight(view, mode);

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

  private async buildFlight(view: SceneView, mode: 'road' | 'fountain'): Promise<FlightSegment[]> {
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

    const current = toLocal(cameraLongitude, cameraLatitude, currentElevation, origin);
    const currentFocus = toLocal(centerLongitude, centerLatitude, originElevation, origin);

    // Sample the ground independently of the *current view center* so the
    // camera does not accidentally orbit an arbitrary place in the SceneView.
    const fountainCenter = CAMERA_TOUR_CONFIG.fountainCenter;
    const fountainGroundZ = await this.sampleGroundElevation(view, fountainCenter, originElevation);
    const qtscGroundZ = await this.sampleGroundElevation(
      view,
      CAMERA_TOUR_CONFIG.qtscOverviewCenter,
      originElevation,
    );

    const fountainFocus = toLocal(
      fountainCenter.longitude,
      fountainCenter.latitude,
      fountainGroundZ + CAMERA_TOUR_CONFIG.orbitFocusHeightMeters,
      origin,
    );
    const qtscFocus = toLocal(
      CAMERA_TOUR_CONFIG.qtscOverviewCenter.longitude,
      CAMERA_TOUR_CONFIG.qtscOverviewCenter.latitude,
      qtscGroundZ + CAMERA_TOUR_CONFIG.overviewFocusHeightMeters,
      origin,
    );

    // Compute one shared overview pose. Both the opening and closing shots
    // use the EXACT same target/position to avoid framing differences.
    const overviewZ = qtscGroundZ + CAMERA_TOUR_CONFIG.overviewHeightMeters;
    const overviewVerticalDistance = Math.max(30, overviewZ - qtscFocus.z);
    const overviewTilt = Math.max(10, Math.min(75, CAMERA_TOUR_CONFIG.camera.finalTilt));
    const overviewSetback = overviewVerticalDistance * Math.tan((overviewTilt * Math.PI) / 180);
    const overview: Vec3 = {
      x: qtscFocus.x + overviewSetback * 0.824,
      y: qtscFocus.y - overviewSetback * 0.567,
      z: overviewZ,
    };

    const radius = Math.max(
      CAMERA_TOUR_CONFIG.camera.minimumOrbitRadius,
      CAMERA_TOUR_CONFIG.orbitRadiusMeters,
    );

    // High aerial orbit: tilt is measured from vertical.
    const orbitTiltRadians =
      (Math.max(10, Math.min(75, CAMERA_TOUR_CONFIG.camera.orbitTilt)) * Math.PI) / 180;
    const intendedOrbitAltitude = fountainFocus.z + radius / Math.tan(orbitTiltRadians);
    const altitude = Math.max(
      intendedOrbitAltitude,
      fountainFocus.z + CAMERA_TOUR_CONFIG.camera.orbitClearance,
      fountainGroundZ + CAMERA_TOUR_CONFIG.ascentAltitude,
    );

    // Road Tour alone loads and validates GeoJSON. Fountain Orbit is fully independent.
    let points: Vec3[] = [];
    if (mode === 'road') {
      let route: CameraTourRoutePaths;
      try {
        route = await this.routeService.loadRoute();
      } catch (error) {
        throw new Error(
          `Cannot load camera flight GeoJSON at ${CAMERA_TOUR_CONFIG.routeGeoJsonUrl}. ` +
            'Place your route in public/camera-tour/qtsc-road-route.geojson.',
          { cause: error },
        );
      }

      const routePoints = await this.buildRoutePoints(view, route, origin, originElevation);
      if (
        routePoints.some(
          (p) => ![p.x, p.y, p.z].every(Number.isFinite) || Math.hypot(p.x, p.y) > 20000,
        )
      ) {
        throw new Error('Invalid route coordinates or route outside the QTSC camera tour area.');
      }
      points = smoothRouteElevations(roundCorners(routePoints));

      if (points.length < 2 || pathDistances(points).at(-1)! < 1) {
        throw new Error(
          'The Camera Tour GeoJSON route is empty or too short. ' +
            'Export your saved route to public/camera-tour/qtsc-road-route.geojson ' +
            '(with a LineString of at least 2 different points), then Start again.',
        );
      }
    }

    // Use a fixed start angle so each replay visits the same four sides
    // of central fountain, independently of where the GeoJSON road route ends.
    // x = east and y = north in our local-meter coordinate system.
    const approachAngle = (CAMERA_TOUR_CONFIG.orbitStartAngleDegrees * Math.PI) / 180;

    const orbitStart: Vec3 = {
      x: fountainFocus.x + radius * Math.cos(approachAngle),
      y: fountainFocus.y + radius * Math.sin(approachAngle),
      z: altitude,
    };

    const orbitEnd: Vec3 = { ...orbitStart };

    const segments = createCameraTourFlightPlan({
      current,
      currentFocus,
      currentHeading: view.camera.heading,
      currentTilt: view.camera.tilt,
      qtscFocus,
      tmaFocus: fountainFocus,
      overview,
      overviewTilt,
      points,
      orbitStart,
      orbitEnd,
      radius,
      altitude,
      approachAngle,
      mode,
    });
    this.origin = origin;

    return segments;
  }

  /** Query the terrain height at a geographic location (building roof is not terrain). */
  private async sampleGroundElevation(
    view: SceneView,
    target: CoordinateOrigin,
    fallbackZ: number,
  ): Promise<number> {
    const ground = view.map?.ground;
    if (!ground) return fallbackZ;

    try {
      const { default: Point } = await import('@arcgis/core/geometry/Point.js');
      const point = new Point({
        longitude: target.longitude,
        latitude: target.latitude,
        spatialReference: { wkid: 4326 },
      });
      const result = await ground.queryElevation(point);
      if (
        result.geometry.type === 'point' &&
        typeof result.geometry.z === 'number' &&
        Number.isFinite(result.geometry.z)
      ) {
        return result.geometry.z;
      }
    } catch (error) {
      console.warn('[Camera Tour] Ground elevation unavailable, using fallback:', error);
    }

    return fallbackZ;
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

    const needsZ = true; // Road flight follows terrain, not imported roof/relative Z.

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
        const sampledZ = elevations?.[pathIndex]?.[index]?.[2];
        const elevation =
          [sampledZ, z, groundZ].find(
            (value): value is number => typeof value === 'number' && Number.isFinite(value),
          ) ?? 0;

        result.push(
          toLocal(longitude, latitude, elevation + CAMERA_TOUR_CONFIG.roadClearanceMeters, origin),
        );
      });
    });

    return result;
  }

  private play(view: SceneView, segments: FlightSegment[], token: number): void {
    // Use the actual phase sum rather than the minimum tour duration.
    const totalMs = segments.reduce((sum, segment) => sum + segment.duration, 0) * 1000;

    const startedAt = performance.now();
    const safeCamera = view.camera.clone();

    let elapsed = 0;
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
        const dt = Math.min(MAX_FRAME_DELTA_SECONDS, Math.max(0, (now - previousFrameTime) / 1000));
        previousFrameTime = now;
        elapsed = Math.min(totalMs, elapsed + dt * 1000);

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
        if (
          ![pose.position.x, pose.position.y, pose.position.z, pose.tilt, pose.heading ?? 0].every(
            Number.isFinite,
          )
        ) {
          throw new Error('Invalid camera pose: ' + active.label);
        }

        // Use actual elapsed frame time for time-independent smoothing.
        // If rendering briefly stalls, avoid a large animation catch-up step.
        if (!displayedPosition) {
          displayedPosition = { ...pose.position };
        } else {
          displayedPosition = { ...pose.position };
        }

        const desiredHeading = pose.focus
          ? bearing(pose.position, pose.focus)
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

        if (elapsed >= totalMs) {
          // The low-pass filter normally trails the target slightly. Finish
          // the tour at the exact configured QTSC overview camera pose.
          displayedPosition = { ...pose.position };
          displayedHeading = pose.focus
            ? bearing(pose.position, pose.focus)
            : (pose.heading ?? displayedHeading);
          displayedTilt = pose.tilt;
        }

        const location = toGeographic(displayedPosition, this.origin);
        const camera = view.camera.clone();
        if (
          ![
            location.longitude,
            location.latitude,
            displayedPosition.z,
            displayedHeading,
            displayedTilt,
          ].every(Number.isFinite)
        ) {
          throw new Error('Invalid smoothed camera pose');
        }
        camera.position = {
          longitude: location.longitude,
          latitude: location.latitude,
          z: displayedPosition.z,
          spatialReference: { wkid: 4326 },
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
        if (!view.destroyed) view.camera = safeCamera;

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

  private fail(message: string): void {
    this.status.set('error');
    this.phase.set('Camera tour error');
    this.errorMessage.set(message);
  }
}
