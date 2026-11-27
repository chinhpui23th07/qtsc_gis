export const ROOM_HEAT_C = 26;

const START_C = 30;
const GROWTH_C_PER_S2 = 0.0075; // t² fire growth: 30 + 0.0075·60² = 57 °C at 60 s
const MAX_C = 250;
const COOL_TAU_S = 60;

const growth = (t: number) => Math.min(MAX_C, START_C + GROWTH_C_PER_S2 * t * t);

/** Ceiling heat detector temperature `timeS` seconds after ignition; cools down once extinguished. */
export function fireHeatC(timeS: number, extinguishedAtS: number | null): number {
  if (extinguishedAtS === null || timeS <= extinguishedAtS) return growth(timeS);
  const peak = growth(extinguishedAtS);
  return ROOM_HEAT_C + (peak - ROOM_HEAT_C) * Math.exp(-(timeS - extinguishedAtS) / COOL_TAU_S);
}
