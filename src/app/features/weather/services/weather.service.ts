import { Injectable, inject, signal } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Subscription, interval } from 'rxjs';

import { weatherConfig } from '@features/weather/config/weather.config';
import { parseOpenMeteoResponse } from '@features/weather/utils/weather.util';
import type {
  OpenMeteoCurrentResponse,
  WeatherFetchStatus,
  WeatherSnapshot,
} from '@features/weather/models/weather.model';

/** Open-Meteo current conditions are modeled data, not a campus sensor feed. */
@Injectable({ providedIn: 'root' })
export class WeatherService {
  private readonly http = inject(HttpClient);
  private readonly endpoint = 'https://api.open-meteo.com/v1/forecast';
  private readonly params = new HttpParams()
    .set('latitude', weatherConfig.latitude)
    .set('longitude', weatherConfig.longitude)
    .set(
      'current',
      [
        'temperature_2m',
        'relative_humidity_2m',
        'precipitation',
        'cloud_cover',
        'wind_speed_10m',
        'apparent_temperature',
        'surface_pressure',
        'wind_direction_10m',
        'wind_gusts_10m',
        'rain',
        'showers',
        'weather_code',
        'is_day',
      ].join(','),
    )
    .set(
      'hourly',
      [
        'dew_point_2m',
        'visibility',
        'uv_index',
        'shortwave_radiation',
        'precipitation_probability',
      ].join(','),
    )
    .set('forecast_days', '1')
    .set('timezone', weatherConfig.timezone);

  readonly snapshot = signal<WeatherSnapshot | null>(null);
  readonly status = signal<WeatherFetchStatus>('idle');
  readonly errorMessage = signal('');

  private polling?: Subscription;
  private request?: Subscription;

  /** Call only in the browser (App.afterNextRender), not during SSR. */
  start(): void {
    if (this.polling) return;
    this.refresh();
    this.polling = interval(weatherConfig.refreshIntervalMs).subscribe(() => this.refresh());
  }

  refresh(): void {
    if (this.status() === 'loading') return;
    this.status.set('loading');
    this.errorMessage.set('');

    this.request?.unsubscribe();
    this.request = this.http
      .get<OpenMeteoCurrentResponse>(this.endpoint, {
        params: this.params,
      })
      .subscribe({
        next: (response) => {
          try {
            this.snapshot.set(parseOpenMeteoResponse(response));
            this.status.set('ready');
          } catch (error) {
            this.fail(error);
          }
        },
        error: (error: unknown) => this.fail(error),
      });
  }

  stop(): void {
    this.polling?.unsubscribe();
    this.polling = undefined;
    this.request?.unsubscribe();
    this.request = undefined;
  }

  private fail(error: unknown): void {
    console.warn('[QTSC Weather] Weather request failed:', error);
    this.status.set('error');
    this.errorMessage.set('Weather API unavailable. Check network access and retry.');
    // Keep the last successful snapshot, but mark it stale in the UI.
  }
}
