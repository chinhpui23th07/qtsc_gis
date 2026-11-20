/** Output of `qtsc-gis/fds_fire/export_web_frames.py`. Blob = [x, y, z, size, alpha] (dm, dm, dm, dm, %). */
export interface FireFrame {
  t: number;
  s: number[];
  f: number[];
}

export interface FireMeta {
  /** [[a, b, tx], [c, d, ty]]: building-local metres -> [longitude, latitude] (WGS84). */
  local_to_lonlat_affine: number[][];
  /** [x0, y0, z0, x1, y1, z1] of the fire source in building-local metres. */
  burner_local_m: number[];
  dt_s: number;
  wind: { from_true_deg: number };
}

export interface FireData {
  meta: FireMeta;
  frames: FireFrame[];
}

/** Applies a 2x3 affine [[a, b, tx], [c, d, ty]] to a building-local point. */
export function applyAffine(affine: number[][], x: number, y: number): [number, number] {
  const [[a, b, tx], [c, d, ty]] = affine;
  return [a * x + b * y + tx, c * x + d * y + ty];
}

/** Index of the frame shown at `time` seconds, clamped to the available frames. */
export function frameIndexAt(time: number, dt: number, count: number): number {
  return Math.max(0, Math.min(count - 1, Math.floor(time / dt + 1e-6)));
}

/** A data time to draw, with the weight (0-1) its blob opacities are scaled by. */
export interface WeightedTime {
  time: number;
  weight: number;
}

/**
 * Data times to draw at scenario time `t` so the fire keeps burning after the simulation ends.
 * Plays the data up to `loopEnd`, then repeats [loopStart, loopEnd]. In the last `fade` seconds of
 * each pass the frame `loopEnd - loopStart` earlier fades in, so the jump back to loopStart is seamless.
 * Needs loopStart >= fade (the faded-in frames come from before loopStart).
 */
export function loopedTimes(t: number, loopStart: number, loopEnd: number, fade: number): WeightedTime[] {
  const span = loopEnd - loopStart;
  const p = t < loopEnd ? Math.max(0, t) : loopStart + ((t - loopEnd) % span);
  if (p < loopEnd - fade) return [{ time: p, weight: 1 }];
  const w = (loopEnd - p) / fade; // 1 -> 0 across the fade
  return [
    { time: p, weight: w },
    { time: p - span, weight: 1 - w },
  ];
}

/** Linear fade from 1 at `start` to 0 after `duration` seconds; 1 when `start` is null. */
export function fadeOut(t: number, start: number | null, duration: number): number {
  if (start === null) return 1;
  return Math.max(0, Math.min(1, 1 - (t - start) / duration));
}

/** Approximate distance in metres between a camera (lon, lat, height m) and a ground-level point. */
export function cameraDistanceM(
  camera: { lon: number; lat: number; z: number },
  point: { lon: number; lat: number; z: number },
): number {
  const dx = (camera.lon - point.lon) * 111_320 * Math.cos((point.lat * Math.PI) / 180);
  const dy = (camera.lat - point.lat) * 110_574;
  return Math.hypot(dx, dy, camera.z - point.z);
}

/**
 * Whether the fire building should be hidden: hide when the camera comes within `near` metres,
 * show again only beyond `far`, so it does not flicker while the camera hovers near one threshold.
 */
export function shouldHideBuilding(distance: number, hidden: boolean, near: number, far: number): boolean {
  return hidden ? distance < far : distance < near;
}

/** Bucket an alpha percentage (0-100) into `levels` symbol levels, 0 = thinnest. */
export function alphaLevel(percent: number, levels: number): number {
  return Math.max(0, Math.min(levels - 1, Math.floor((percent / 100) * levels)));
}
