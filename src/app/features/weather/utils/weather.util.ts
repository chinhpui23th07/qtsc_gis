import type {
  OpenMeteoCurrentResponse,
  WeatherSceneMode,
  WeatherSnapshot,
} from '@features/weather/models/weather.model';

/** Official WMO interpretation used by Open-Meteo. */
export function weatherCondition(code: number): string {
  if (code === 0) return 'Clear sky';
  if (code === 1) return 'Mainly clear';
  if (code === 2) return 'Partly cloudy';
  if (code === 3) return 'Overcast';
  if (code === 45 || code === 48) return 'Fog';
  if (code >= 51 && code <= 57) return 'Drizzle';
  if (code >= 61 && code <= 67) return 'Rain';
  if (code >= 71 && code <= 77) return 'Snow';
  if (code >= 80 && code <= 82) return 'Rain showers';
  if (code >= 85 && code <= 86) return 'Snow showers';
  if (code >= 95 && code <= 99) return 'Thunderstorm';
  return 'Weather conditions';
}

function finiteNumber(value: unknown, field: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    throw new Error(`Invalid weather field: ${field}`);
  }
  return value;
}

function optionalNumber(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function matchingHourlyIndex(
  hourlyTime: string[] | undefined,
  currentTime: string,
): number {
  if (!hourlyTime?.length) return -1;
  const currentHour = currentTime.slice(0, 13);
  const exactIndex = hourlyTime.findIndex((time) => time.slice(0, 13) === currentHour);
  if (exactIndex >= 0) return exactIndex;

  // Fallback: choose the nearest returned hourly timestamp by ISO local-time distance.
  const target = Date.parse(`${currentTime}:00Z`);
  let bestIndex = -1;
  let bestDistance = Number.POSITIVE_INFINITY;
  hourlyTime.forEach((time, index) => {
    const candidate = Date.parse(`${time}:00Z`);
    const distance = Math.abs(candidate - target);
    if (Number.isFinite(distance) && distance < bestDistance) {
      bestDistance = distance;
      bestIndex = index;
    }
  });
  return bestIndex;
}

function hourlyValue(values: number[] | undefined, index: number): number | null {
  return index >= 0 ? optionalNumber(values?.[index]) : null;
}

/** Reject malformed API payloads instead of presenting invented live figures. */
export function parseOpenMeteoResponse(
  response: OpenMeteoCurrentResponse,
  fetchedAt = Date.now(),
): WeatherSnapshot {
  const current = response?.current;
  if (
    !current ||
    typeof current.time !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(current.time)
  ) {
    throw new Error('Open-Meteo did not return a valid current observation time.');
  }
  const weatherCode = finiteNumber(current.weather_code, 'weather_code');
  const hourIndex = matchingHourlyIndex(response.hourly?.time, current.time);
  return {
    temperatureC: finiteNumber(current.temperature_2m, 'temperature_2m'),
    humidityPercent: finiteNumber(current.relative_humidity_2m, 'relative_humidity_2m'),
    precipitationMm: optionalNumber(current.precipitation),
    cloudCoverPercent: finiteNumber(current.cloud_cover, 'cloud_cover'),
    windSpeedKmh: finiteNumber(current.wind_speed_10m, 'wind_speed_10m'),
    apparentTemperatureC: optionalNumber(current.apparent_temperature),
    dewPointC: hourlyValue(response.hourly?.dew_point_2m, hourIndex),
    surfacePressureHpa: optionalNumber(current.surface_pressure),
    windDirectionDeg: optionalNumber(current.wind_direction_10m),
    windGustKmh: optionalNumber(current.wind_gusts_10m),
    rainMm: optionalNumber(current.rain),
    showersMm: optionalNumber(current.showers),
    visibilityMeters: hourlyValue(response.hourly?.visibility, hourIndex),
    uvIndex: hourlyValue(response.hourly?.uv_index, hourIndex),
    shortwaveRadiationWm2: hourlyValue(response.hourly?.shortwave_radiation, hourIndex),
    precipitationProbabilityPercent: hourlyValue(
      response.hourly?.precipitation_probability,
      hourIndex,
    ),
    weatherCode,
    isDay: current.is_day === 1,
    modelTime: current.time,
    fetchedAt,
    condition: weatherCondition(weatherCode),
  };
}

/** Derive visual effect from observations; visualization is not measured rainfall. */
export function weatherSceneFromSnapshot(snapshot: WeatherSnapshot): WeatherSceneMode {
  const { weatherCode: code, precipitationMm, cloudCoverPercent } = snapshot;
  if (code === 45 || code === 48) return 'foggy';
  if ((precipitationMm ?? 0) > 0 || (code >= 51 && code <= 67) || (code >= 80 && code <= 82) || code >= 95)
    return 'rainy';
  if (
    cloudCoverPercent >= 35 ||
    code === 2 ||
    code === 3 ||
    (code >= 71 && code <= 77) ||
    (code >= 85 && code <= 86)
  )
    return 'cloudy';
  return 'sunny';
}

export function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

/**
 * Convert modeled visibility into ArcGIS' 0–1 fog rendering control.
 * This is a visualization mapping, not a measured atmospheric fog-density value.
 */
export function fogStrengthFromVisibility(visibilityMeters: number | null): number {
  if (visibilityMeters === null) return 0.65;
  return Math.max(0.2, Math.min(0.85, 1 - visibilityMeters / 10000));
}
