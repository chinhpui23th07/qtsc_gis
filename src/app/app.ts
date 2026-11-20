import { ChangeDetectionStrategy, Component, DestroyRef, afterNextRender, computed, inject, signal } from '@angular/core';

import { ArcgisLayerService } from '@core/arcgis/services/arcgis-layer.service';
import { WeatherService } from '@features/weather/services/weather.service';
import { FeatureDetailsComponent } from '@features/feature-details/feature-details.component';
import { DashboardComponent } from '@features/dashboard/dashboard.component';
import { LayerManagerComponent } from '@features/layers/layer-manager.component';
import { MapViewComponent } from '@features/map/map-view.component';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-root',
  standalone: true,
  imports: [MapViewComponent, DashboardComponent, FeatureDetailsComponent, LayerManagerComponent],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly layerService = inject(ArcgisLayerService);
  readonly panelsOpen = signal(true);
  private readonly weather = inject(WeatherService);
  private readonly destroyRef = inject(DestroyRef);

  constructor() {
    // Do not call Open-Meteo on the SSR server.
    afterNextRender(() => this.weather.start());
    this.destroyRef.onDestroy(() => this.weather.stop());
  }

  togglePanels(): void {
    this.panelsOpen.update((value) => !value);
  }

  readonly layerItems = this.layerService.layers;
  readonly visibleLayerCount = computed(() =>
    this.layerItems().filter((layer) => layer.visible).length,
  );
}
