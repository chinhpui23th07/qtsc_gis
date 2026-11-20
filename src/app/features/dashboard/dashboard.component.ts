import { ChangeDetectionStrategy, Component, Input, inject } from '@angular/core';

import { DashboardMockService } from '@features/dashboard/services/dashboard-mock.service';
import { WeatherService } from '@features/weather/services/weather.service';
import type { DashboardMetric } from '@features/dashboard/models/dashboard.model';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DashboardComponent {
  readonly dashboard = inject(DashboardMockService);
  readonly weather = inject(WeatherService);

  @Input() panelsOpen = true;

  barHeight(value: number, metric: DashboardMetric): number {
    const max = Math.max(...metric.series.map((item) => item.value), 1);
    return Math.max(8, Math.round((value / max) * 100));
  }
}
