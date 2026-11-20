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

/** Reject malformed API payloads instead of presenting invented live figures. */
export function parseOpenMeteoResponse(
  response: OpenMeteoCurrentResponse,
  fetchedAt = Date.now(),
): WeatherSnapshot {
  const current = response?.current;
  if (!current || typeof current.time !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(current.time)) {
    throw new Error('Open-Meteo did not return a valid current observation time.');
  }
  const weatherCode = finiteNumber(current.weather_code, 'weather_code');
  return {
    temperatureC: finiteNumber(current.temperature_2m, 'temperature_2m'),
    humidityPercent: finiteNumber(current.relative_humidity_2m, 'relative_humidity_2m'),
    precipitationMm: finiteNumber(current.precipitation, 'precipitation'),
    cloudCoverPercent: finiteNumber(current.cloud_cover, 'cloud_cover'),
    windSpeedKmh: finiteNumber(current.wind_speed_10m, 'wind_speed_10m'),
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
  if (precipitationMm > 0 || (code >= 51 && code <= 67) ||
      (code >= 80 && code <= 82) || code >= 95) return 'rainy';
  if (cloudCoverPercent >= 35 || code === 2 || code === 3 ||
      (code >= 71 && code <= 77) || (code >= 85 && code <= 86)) return 'cloudy';
  return 'sunny';
}

export function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}
