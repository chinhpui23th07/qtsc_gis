import type { Building, FunctionGroup } from './building.model.js';

// shortcut: every physical fact below is guessed from the name and id; replace with surveyed data from ArcGIS/PostGIS.

const GROUP_RULES: [FunctionGroup, RegExp][] = [
  ['education', /trường|cao đẳng|đại học|mầm non|saigontech|btec/i],
  ['residential', /chung cư|biệt thự/i],
  ['restaurant', /nhà hàng/i],
  ['exhibition', /bảo tàng|triển lãm/i],
];

const M2_PER_PERSON: Record<FunctionGroup, number> = {
  office: 10, education: 6, residential: 30, restaurant: 3, exhibition: 5,
};
const WATT_PER_M2: Record<FunctionGroup, number> = {
  office: 45, education: 30, residential: 15, restaurant: 90, exhibition: 35, // peak demand, sized so offices land near 200 kWh/m²/year
};

export function guessGroup(name: string): FunctionGroup {
  return GROUP_RULES.find(([, rule]) => rule.test(name))?.[0] ?? 'office';
}

/** Stable 0..1 number from a text, so a building keeps the same size on every restart. */
export function hash01(text: string): number {
  let h = 2166136261;
  for (const ch of text) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return (h >>> 0) / 2 ** 32;
}

export function estimateBuilding(base: { id: string; name: string; lat: number; lon: number }): Building {
  const group = guessGroup(base.name);
  const floors = 3 + Math.floor(hash01(base.id + 'floors') * 10); // 3..12
  const footprint = 800 + Math.round(hash01(base.id + 'area') * 2200); // 800..3000 m²
  const areaM2 = floors * footprint;
  return {
    ...base,
    group,
    floors,
    areaM2,
    capacity: Math.round(areaM2 / M2_PER_PERSON[group]),
    ratedPowerKw: Math.round((areaM2 * WATT_PER_M2[group]) / 1000),
    estimated: true,
  };
}
