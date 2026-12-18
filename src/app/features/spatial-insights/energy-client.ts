import { LocalRequest, type Evidence, type Position } from './insight-client';
import { selectionFor } from './discovery-client';

export type EnergyMetric = 'energy' | 'co2';
export const levels = ['high', 'warning', 'normal'] as const;
export type Level = typeof levels[number];
export interface EnergyView {
  metric: EnergyMetric;
  level: Level | 'all' | 'alerts';
  building_id: string | null;
  top: number | null;
}
export interface Thresholds { warning_from: number; high_from: number }
export interface Reading { value: number; level: Level; threshold: number; rank: number; reason: string }
export interface EnergyBuilding {
  building_id: string;
  marker: Position;
  energy: Reading;
  co2: Reading;
  grid_kwh_day: number;
  renewable_percent: number;
  grid_kg_co2_per_kwh: number;
}
export interface EnergyResult {
  request_id: string;
  run_id: string;
  day_local: string;
  area_m2: number | null;
  clipped: boolean;
  energy_limits: Thresholds;
  co2_limits: Thresholds;
  buildings: EnergyBuilding[];
  geojson: {type: 'FeatureCollection'; features: Evidence[]};
}

function position(p: Position): boolean {
  return Array.isArray(p) && p.length === 2 && p.every(Number.isFinite) &&
    Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90;
}

function surface({geometry}: Evidence): boolean {
  const polygons = geometry.type === 'MultiPolygon' ? geometry.coordinates :
    geometry.type === 'Polygon' ? [geometry.coordinates] : [];
  return !!polygons.length && polygons.every(p => p.length && p.every(r => r.length >= 4 &&
    r.every(position) && r[0][0] === r.at(-1)![0] && r[0][1] === r.at(-1)![1]));
}

function consistent(result: EnergyResult): boolean {
  const {buildings, geojson, area_m2} = result;
  if (!result.run_id || !/^\d{4}-\d{2}-\d{2}$/.test(result.day_local) || !Array.isArray(buildings) ||
      geojson?.type !== 'FeatureCollection' || !Array.isArray(geojson.features)) return false;
  if (area_m2 === null) return !buildings.length && !geojson.features.length;
  if (!Number.isFinite(area_m2) || area_m2 <= 0) return false;
  const ids = new Set(buildings.map(b => b.building_id));
  if (ids.size !== buildings.length || geojson.features.length !== ids.size + 1 ||
      !buildings.every(b => /^B[0-9]{3}$/.test(b.building_id) && position(b.marker) &&
        Number.isFinite(b.grid_kwh_day) && b.grid_kwh_day >= 0 &&
        Number.isInteger(b.renewable_percent) && b.renewable_percent >= 0 && b.renewable_percent <= 100 &&
        Number.isFinite(b.grid_kg_co2_per_kwh) && b.grid_kg_co2_per_kwh > 0)) return false;
  const [scope, ...shapes] = geojson.features;
  if (scope.id !== 'scope' || scope.properties.kind !== 'boundary' || !surface(scope) ||
      !shapes.every(f => ids.delete(f.id) && f.properties.kind === 'building' && surface(f))) return false;
  for (const metric of ['energy', 'co2'] as const) {
    const {warning_from, high_from} = result[metric === 'energy' ? 'energy_limits' : 'co2_limits'];
    if (![warning_from, high_from].every(Number.isFinite) || !(high_from > warning_from && warning_from > 0)) return false;
    const rows = buildings.map(b => b[metric]).sort((a, b) => b.value - a.value);
    let rank = 0;
    for (const [index, row] of rows.entries()) {
      if (!index || rows[index - 1].value !== row.value) rank = index + 1;
      const level = row.value >= high_from ? 'high' : row.value >= warning_from ? 'warning' : 'normal';
      if (!Number.isFinite(row.value) || row.value < 0 || row.level !== level || row.rank !== rank ||
          row.threshold !== (level === 'high' ? high_from : warning_from) ||
          typeof row.reason !== 'string' || !row.reason.trim()) return false;
    }
  }
  return true;
}

export class EnergyClient extends LocalRequest {
  async scan(vertices: Position[] | null): Promise<EnergyResult | null> {
    const result = await this.post<EnergyResult>('discover/energy', {selection: selectionFor(vertices)});
    if (!result) return null;
    try {
      if (consistent(result)) return result;
    } catch { /* Reject partial responses before drawing any features. */ }
    throw new Error('Building data and map features do not match. Scan again.');
  }
}
