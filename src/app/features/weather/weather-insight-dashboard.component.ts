import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { WeatherService } from './services/weather.service';
import { WeatherVisualizationService } from './services/weather-visualization.service';
import { fogStrengthFromVisibility } from './utils/weather.util';

/**
 * Independent weather information model.
 * It appears for manual Sunny/Cloudy/Rainy/Foggy modes and replaces Campus Operations.
 */
@Component({
  selector: 'app-weather-insight-dashboard',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './weather-insight-dashboard.component.html',
  styleUrl: './weather-insight-dashboard.component.scss',
})
export class WeatherInsightDashboardComponent {
  readonly weather = inject(WeatherService);
  readonly weatherVisualization = inject(WeatherVisualizationService);

  /**
   * Rainy is a demo scenario. For rainfall amount only, zero is treated as
   * "no observed rain" and replaced with demo rain so the 3D rain selection
   * has visible values. Positive API rainfall is always preferred.
   * Probability and wind remain API-first, including valid zero values.
   */
  readonly rainyMetrics = computed(() => {
    const snapshot = this.weather.snapshot();

    const apiFirst = (value: number | null | undefined, mock: number) => {
      const hasApiValue = typeof value === 'number' && Number.isFinite(value);
      return {
        value: hasApiValue ? value : mock,
        source: hasApiValue ? 'OPEN-METEO' : 'MOCK',
      } as const;
    };

    const rainfallFirst = (value: number | null | undefined, mock: number) => {
      const hasPositiveApiRain = typeof value === 'number' && Number.isFinite(value) && value > 0;
      return {
        value: hasPositiveApiRain ? value : mock,
        source: hasPositiveApiRain ? 'OPEN-METEO' : 'MOCK',
      } as const;
    };

    return {
      precipitation: rainfallFirst(snapshot?.precipitationMm, 2.4),
      rain: rainfallFirst(snapshot?.rainMm, 1.8),
      probability: apiFirst(snapshot?.precipitationProbabilityPercent, 75),
      gust: apiFirst(snapshot?.windGustKmh, 21.6),
    };
  });

  readonly rainySourceLabel = computed(() => {
    const metrics = this.rainyMetrics();
    const usesMock = Object.values(metrics).some((metric) => metric.source === 'MOCK');
    return usesMock ? 'OPEN-METEO + MOCK' : 'OPEN-METEO';
  });

  fogStrengthPercent(): number {
    return Math.round(
      fogStrengthFromVisibility(this.weather.snapshot()?.visibilityMeters ?? null) * 100,
    );
  }
}
