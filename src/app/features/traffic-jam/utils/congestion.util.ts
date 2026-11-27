/** 1 slow, 2 heavy, 3 standstill, from mean speed as a fraction of the limit (simulation sends ratios below .5). */
export function congestionLevel(speedRatio: number): 1 | 2 | 3 {
  if (speedRatio < .15) return 3;
  if (speedRatio < .35) return 2;
  return 1;
}

/** Traffic colors in the familiar navigation-app order: orange slow, red heavy, dark red standstill. */
export function congestionColor(level: number): string {
  return level >= 3 ? '#8b1a1a' : level === 2 ? '#e53935' : '#f9a825';
}

/** Extra time of the usual route compared with the suggested one, as a whole percentage (never negative). */
export function delayPercent(usualSeconds: number, fastestSeconds: number): number {
  if (!(usualSeconds > 0) || !(fastestSeconds > 0) || usualSeconds <= fastestSeconds) return 0;
  return Math.round((usualSeconds / fastestSeconds - 1) * 100);
}
