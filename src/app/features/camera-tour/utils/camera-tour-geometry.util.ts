/** Metre-based camera tour path geometry (independent of ArcGIS and Angular). */
export interface Vec3 { x: number; y: number; z: number; }
export interface CoordinateOrigin { longitude: number; latitude: number; }

const METERS_PER_DEGREE_LATITUDE = 110_540;
const METERS_PER_DEGREE_LONGITUDE = 111_320;
const CORNER_RADIUS_METERS = 12;
const ALTITUDE_SMOOTHING_RADIUS_METERS = 12;
const ROUTE_RESAMPLE_STEP_METERS = 3;

export function toLocal(longitude: number, latitude: number, z: number, origin: CoordinateOrigin): Vec3 {
    const metersLng = METERS_PER_DEGREE_LONGITUDE * Math.cos((origin.latitude * Math.PI) / 180);

    return {
      x: (longitude - origin.longitude) * metersLng,
      y: (latitude - origin.latitude) * METERS_PER_DEGREE_LATITUDE,
      z,
    };
  }

export function toGeographic(p: Vec3, origin: CoordinateOrigin): CoordinateOrigin {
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
export function roundCorners(points: Vec3[]): Vec3[] {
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
      const before = mix(corner, prev, radius / incoming);
      const after = mix(corner, next, radius / outgoing);
      result.push(before);
      for (let step = 1; step <= 10; step++) {
        const t = step / 10;
        const a = mix(before, corner, t);
        const b = mix(corner, after, t);
        result.push(mix(a, b, t));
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
export function smoothRouteElevations(points: Vec3[]): Vec3[] {
    if (points.length < 2) return points;

    const dense: Vec3[] = [{ ...points[0] }];
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1];
      const b = points[i];
      const distance = Math.hypot(b.x - a.x, b.y - a.y);
      const steps = Math.max(1, Math.ceil(distance / ROUTE_RESAMPLE_STEP_METERS));
      for (let j = 1; j <= steps; j++) {
        dense.push(mix(a, b, j / steps));
      }
    }

    const distances = pathDistances(dense);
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
export function pathDistances(points: Vec3[]): number[] {
    const distances = [0];
    for (let i = 1; i < points.length; i++) {
      distances.push(
        distances[i - 1] + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y),
      );
    }
    return distances;
  }

export function pointAtDistance(points: Vec3[], distances: number[], distance: number): Vec3 {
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
    return mix(points[i - 1], points[i], span > 0 ? (target - distances[i - 1]) / span : 0);
  }

export function mix(a: Vec3, b: Vec3, t: number): Vec3 {
    return {
      x: a.x + (b.x - a.x) * t,
      y: a.y + (b.y - a.y) * t,
      z: a.z + (b.z - a.z) * t,
    };
  }

export function ease(t: number): number {
    return t * t * (3 - 2 * t);
  }

  /** C2-continuous easing for smooth camera entry/exit without abrupt jerks. */
export function smootherstep(t: number): number {
    const x = Math.max(0, Math.min(1, t));
    return x * x * x * (x * (x * 6 - 15) + 10);
  }

  /**
   * Constant angular velocity through the middle of the orbit, with smooth
   * acceleration/deceleration at the endpoints. Output is always [0, 1].
   * Compared with easing the WHOLE circle, all four facades still receive
   * approximately equal viewing time.
   */
export function smoothOrbitProgress(t: number, ramp: number): number {
    const x = Math.max(0, Math.min(1, t));
    const r = Math.max(0.02, Math.min(0.4, ramp));
    const areaSmooth = (u: number): number => u * u * u - 0.5 * u * u * u * u;
    // Velocity during the first ramp is smoothstep(u); its integral is areaSmooth.
    if (x < r) {
      return (r * areaSmooth(x / r)) / (1 - r);
    }
    if (x <= 1 - r) {
      return (r / 2 + x - r) / (1 - r);
    }
    const u = (x - (1 - r)) / r;
    return (r / 2 + (1 - 2 * r) + r * (u - areaSmooth(u))) / (1 - r);
  }

export function bearing(a: Vec3, b: Vec3): number {
    return ((Math.atan2(b.x - a.x, b.y - a.y) * 180) / Math.PI + 360) % 360;
  }

export function lookTilt(position: Vec3, focus: Vec3): number {
    const horizontal = Math.hypot(position.x - focus.x, position.y - focus.y);

    return Math.max(
      5,
      Math.min(87, (Math.atan2(horizontal, position.z - focus.z) * 180) / Math.PI),
    );
  }
