import { ChangeDetectionStrategy, Component, EventEmitter, Output, inject } from '@angular/core';
import { WeatherService } from './services/weather.service';
import { WeatherVisualizationService } from './services/weather-visualization.service';
import type { WeatherMode } from './models/weather.model';

/** UI-only weather controls. Scene effects and API polling live in dedicated services. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-weather-controls',
  standalone: true,
  templateUrl: './weather-controls.component.html',
})
export class WeatherControlsComponent {
  @Output() readonly closed = new EventEmitter<void>();

  readonly weather = inject(WeatherService);
  readonly weatherVisualization = inject(WeatherVisualizationService);

  closeWeatherPanel(): void {
    this.closed.emit();
  }

  selectWeatherMode(mode: WeatherMode): void {
    // Apply the selected 3D weather mode, then close the control panel.
    // The independent Weather Insight Dashboard remains visible at the app shell.
    this.weatherVisualization.setMode(mode);
    this.closed.emit();
  }


  refreshWeather(): void {
    this.weather.refresh();
  }
}
