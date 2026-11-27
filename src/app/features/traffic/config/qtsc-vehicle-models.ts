/**
 * QTSC vehicle set built in Blender (qtsc-gis/blender/qtsc_vehicles/build_vehicles.py).
 * Every GLB: metres, +Y up, nose at -Z, origin = ground centre, so ArcGIS heading offset is 0.
 * `length` is the real model length; passing only `depth` keeps the model's own proportions.
 */
export const QTSC_VEHICLE_MODELS = {
  'scooter-rider': { length: 1.9 },
  'underbone-rider': { length: 1.9 },
  'electric-scooter-rider': { length: 1.8 },
  hatchback: { length: 3.9 },
  sedan: { length: 4.5 },
  suv: { length: 4.7 },
  mpv: { length: 4.6 },
  pickup: { length: 5.2 },
  'delivery-van': { length: 4.8 },
  minibus: { length: 6.0 },
} as const;

export type QtscVehicleModel = keyof typeof QTSC_VEHICLE_MODELS;

export const QTSC_VEHICLE_ORDER = Object.keys(QTSC_VEHICLE_MODELS) as QtscVehicleModel[];

/** SUMO vType -> models of similar length (so gaps between vehicles still look right). */
const SUMO_POOLS: Record<string, QtscVehicleModel[]> = {
  compact: ['hatchback', 'scooter-rider', 'underbone-rider', 'electric-scooter-rider'],
  sedan: ['sedan', 'mpv'],
  suv: ['suv', 'pickup', 'delivery-van', 'minibus'],
};

/** Stable pick per vehicle id, so a vehicle keeps its model for its whole trip. */
export function qtscModelFor(sumoType: string, id: string): QtscVehicleModel {
  const pool = SUMO_POOLS[sumoType] ?? SUMO_POOLS['sedan'];
  let hash = 0;
  for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) | 0;
  return pool[Math.abs(hash) % pool.length];
}

export function qtscModelUrl(model: QtscVehicleModel): string {
  return new URL(`models/vehicles/qtsc/${model}.glb`, document.baseURI).href;
}
