export type FunctionGroup = 'office' | 'education' | 'residential' | 'restaurant' | 'exhibition';

/** One QTSC building. `id` matches `Building_ID` on the ArcGIS Campus layer. */
export interface Building {
  id: string;
  name: string;
  lat: number;
  lon: number;
  group: FunctionGroup;
  floors: number;
  areaM2: number;
  capacity: number;
  ratedPowerKw: number;
  /** True while group/floors/area/capacity/power are guessed rather than surveyed. */
  estimated: boolean;
}
