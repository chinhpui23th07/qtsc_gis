// US EPA PM2.5 breakpoints (2024 revision): [concentration low, high, AQI low, high, label].
const BREAKPOINTS: [number, number, number, number, string][] = [
  [0, 9.0, 0, 50, 'Good'],
  [9.1, 35.4, 51, 100, 'Moderate'],
  [35.5, 55.4, 101, 150, 'Unhealthy for sensitive groups'],
  [55.5, 125.4, 151, 200, 'Unhealthy'],
  [125.5, 225.4, 201, 300, 'Very unhealthy'],
  [225.5, Infinity, 301, 500, 'Hazardous'],
];

export function pm25ToAqi(pm25: number): { aqi: number; label: string } {
  const c = Math.max(0, Math.floor(pm25 * 10) / 10); // EPA truncates to 0.1
  const [cLow, cHigh, aLow, aHigh, label] = BREAKPOINTS.find(([, high]) => c <= high)!;
  const aqi = cHigh === Infinity ? aHigh : Math.round(((aHigh - aLow) / (cHigh - cLow)) * (c - cLow) + aLow);
  return { aqi: Math.min(aqi, 500), label };
}
