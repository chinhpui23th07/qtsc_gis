/**
 * WGS84 route helpers shared by pedestrian, traffic and emergency-vehicle simulations.
 * Distances use the same local spherical approximation as the original simulations.
 */
export type GeoCoordinate = readonly [longitude: number, latitude: number, ...extras: number[]];

export function distanceBetweenCoordinates(a: GeoCoordinate, b: GeoCoordinate): number {
  const radians = Math.PI / 180;
  const deltaLatitude = (b[1] - a[1]) * radians;
  const deltaLongitude = (b[0] - a[0]) * radians;
  const midLatitude = ((a[1] + b[1]) / 2) * radians;
  return Math.hypot(deltaLatitude, Math.cos(midLatitude) * deltaLongitude) * 6371008.8;
}

export function normalizeHeadingDegrees(degrees: number): number {
  return ((degrees % 360) + 360) % 360;
}

/** Samples a cumulative-distance route. Output deliberately contains longitude/latitude only. */
export function sampleRouteCoordinates(
  points: readonly GeoCoordinate[],
  cumulativeDistances: readonly number[],
  routeLengthMeters: number,
  meters: number,
): [number, number] {
  if (!points.length) throw new Error('Cannot sample an empty route.');
  const distance = Math.max(0, Math.min(routeLengthMeters, meters));
  let low = 0;
  let high = cumulativeDistances.length - 1;
  while (low < high - 1) {
    const middle = (low + high) >>> 1;
    if (cumulativeDistances[middle] <= distance) low = middle;
    else high = middle;
  }
  const start = points[low];
  const end = points[low + 1];
  if (!end) return [start[0], start[1]];
  const segmentMeters = cumulativeDistances[low + 1] - cumulativeDistances[low];
  const fraction = segmentMeters > 0 ? (distance - cumulativeDistances[low]) / segmentMeters : 0;
  return [start[0] + (end[0] - start[0]) * fraction, start[1] + (end[1] - start[1]) * fraction];
}

export function headingAtRouteDistance(
  points: readonly GeoCoordinate[],
  cumulativeDistances: readonly number[],
  routeLengthMeters: number,
  distanceMeters: number,
  direction: 1 | -1,
  sampleMeters: number,
): number {
  const delta = Math.min(sampleMeters, routeLengthMeters / 6);
  const before = sampleRouteCoordinates(
    points,
    cumulativeDistances,
    routeLengthMeters,
    Math.max(0, distanceMeters - delta * direction),
  );
  const after = sampleRouteCoordinates(
    points,
    cumulativeDistances,
    routeLengthMeters,
    Math.min(routeLengthMeters, distanceMeters + delta * direction),
  );
  const east = (after[0] - before[0]) * Math.cos(((after[1] + before[1]) * Math.PI) / 360);
  const north = after[1] - before[1];
  return normalizeHeadingDegrees((Math.atan2(east, north) * 180) / Math.PI);
}
