/** Current modeled conditions at QTSC returned by Open-Meteo. */
export interface WeatherSnapshot {
  temperatureC: number;
  humidityPercent: number;
  precipitationMm: number;
  cloudCoverPercent: number;
  windSpeedKmh: number;
  weatherCode: number;
  isDay: boolean;
  modelTime: string; // Open-Meteo local time: YYYY-MM-DDTHH:mm (Asia/Ho_Chi_Minh)
  fetchedAt: number; // milliseconds since epoch, when the browser received the response
  condition: string;
}

export type WeatherFetchStatus = 'idle' | 'loading' | 'ready' | 'error';
export type WeatherSceneMode = 'sunny' | 'cloudy' | 'rainy' | 'foggy';
export type WeatherMode = 'auto' | WeatherSceneMode;
export type WeatherSceneSupport = 'waiting' | 'available' | 'local' | 'high-altitude';

export interface OpenMeteoCurrentResponse {
  current?: {
    time?: string;
    temperature_2m?: number;
    relative_humidity_2m?: number;
    precipitation?: number;
    cloud_cover?: number;
    wind_speed_10m?: number;
    weather_code?: number;
    is_day?: number;
  };
}
