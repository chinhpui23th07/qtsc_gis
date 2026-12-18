/** Current modeled conditions at QTSC returned by Open-Meteo. */
export interface WeatherSnapshot {
  temperatureC: number;
  humidityPercent: number;
  precipitationMm: number | null;
  cloudCoverPercent: number;
  windSpeedKmh: number;
  apparentTemperatureC: number | null;
  dewPointC: number | null;
  surfacePressureHpa: number | null;
  windDirectionDeg: number | null;
  windGustKmh: number | null;
  rainMm: number | null;
  showersMm: number | null;
  visibilityMeters: number | null;
  uvIndex: number | null;
  shortwaveRadiationWm2: number | null;
  precipitationProbabilityPercent: number | null;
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
    apparent_temperature?: number;
    pressure_msl?: number;
    surface_pressure?: number;
    wind_direction_10m?: number;
    wind_gusts_10m?: number;
    rain?: number;
    showers?: number;
    weather_code?: number;
    is_day?: number;
  };
  hourly?: {
    time?: string[];
    dew_point_2m?: number[];
    visibility?: number[];
    uv_index?: number[];
    shortwave_radiation?: number[];
    precipitation_probability?: number[];
  };
}
