import { FrameMonitor, AdaptiveQuality } from '@core/performance/frame-monitor';
import {
  isRenderQuality,
  setRenderQuality,
  type RenderQuality,
} from '@core/performance/render-quality';
import {
  ChangeDetectionStrategy,
  NgZone,
  Component,
  DestroyRef,
  afterNextRender,
  computed,
  inject,
  signal,
} from '@angular/core';

import { ArcgisLayerService } from '@core/arcgis/services/arcgis-layer.service';
import { WeatherService } from '@features/weather/services/weather.service';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';
import { WeatherInsightDashboardComponent } from '@features/weather/weather-insight-dashboard.component';
import { FeatureDetailsComponent } from '@features/feature-details/feature-details.component';
import { DashboardComponent } from '@features/dashboard/dashboard.component';
import { LayerManagerComponent } from '@features/layers/layer-manager.component';
import { MapViewComponent } from '@features/map/map-view.component';
import { EnergyScenarioService } from '@features/scenarios/energy/services/energy-scenario.service';
import { EnergyCarbonDashboardComponent } from '@features/scenarios/energy/dashboard/energy-carbon-dashboard.component';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-root',
  standalone: true,
  imports: [MapViewComponent, DashboardComponent, FeatureDetailsComponent, LayerManagerComponent, EnergyCarbonDashboardComponent, WeatherInsightDashboardComponent],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly layerService = inject(ArcgisLayerService);
  readonly renderQuality = signal<RenderQuality>('balanced');
  readonly autoQuality = signal(false);
  readonly graphicsMenuOpen = signal(false);
  readonly graphicsOptions = [
    { value: 'auto', label: 'Auto', description: 'Adaptive quality' },
    { value: 'low', label: 'Low', description: 'Best performance' },
    { value: 'balanced', label: 'Balanced', description: 'Quality & performance' },
    { value: 'high', label: 'High', description: 'Best visual quality' },
  ] as const;
  readonly fps = signal<number | null>(null);
  private readonly monitor = new FrameMonitor();
  private readonly adaptive = new AdaptiveQuality();
  private readonly zone = inject(NgZone);
  changeRenderQuality(value: string): void {
    if (value !== 'auto' && !isRenderQuality(value)) return;
    this.autoQuality.set(value === 'auto');
    this.adaptive.reset();
    this.applyQuality(value === 'auto' ? 'balanced' : value);
  }
  private applyQuality(value: RenderQuality): void {
    setRenderQuality(value);
    this.renderQuality.set(value);
  }
  readonly panelsOpen = signal(true);
  readonly insightsOpen = signal(false);
  readonly scenarioActive = signal(false);
  readonly energyDashboardOpen = signal(false);
  private panelsOpenBeforeEnergyDashboard = true;
  private readonly energyScenario = inject(EnergyScenarioService);
  /** Remember the original preference so Stop & Restore Map can restore it. */
  private panelsOpenBeforeScenario = true;
  private scenarioChangedPanelVisibility = false;
  private readonly weather = inject(WeatherService);
  readonly weatherVisualization = inject(WeatherVisualizationService);
  private readonly destroyRef = inject(DestroyRef);

  constructor() {
    // Do not call Open-Meteo on the SSR server.
    afterNextRender(() => {
      this.weather.start();
      this.zone.runOutsideAngular(() =>
        this.monitor.start((fps) => {
          this.fps.set(fps);
          if (this.autoQuality()) {
            const next = this.adaptive.sample(fps, this.renderQuality());
            if (next !== this.renderQuality()) this.applyQuality(next);
          }
        }),
      );
    });
    this.destroyRef.onDestroy(() => this.monitor.stop());
    this.destroyRef.onDestroy(() => this.weather.stop());
  }

  openEnergyDashboard(): void {
    this.panelsOpenBeforeEnergyDashboard = this.panelsOpen();
    this.panelsOpen.set(false);
    this.energyScenario.reset();
    this.energyScenario.setPhase('overview');
    this.energyDashboardOpen.set(true);
  }

  closeEnergyDashboard(): void {
    this.energyDashboardOpen.set(false);
    this.energyScenario.reset();
    this.panelsOpen.set(this.panelsOpenBeforeEnergyDashboard);
  }

  togglePanels(): void {
    this.panelsOpen.update((value) => !value);
  }

  onScenarioStarted(): void {
    if (!this.scenarioChangedPanelVisibility) {
      this.panelsOpenBeforeScenario = this.panelsOpen();
      this.scenarioChangedPanelVisibility = true;
    }
    // Hide again on Replay, even if the user manually reopened panels earlier.
    this.scenarioActive.set(true);
    this.panelsOpen.set(false);
  }

  onScenarioRestored(): void {
    this.scenarioActive.set(false);
    if (!this.scenarioChangedPanelVisibility) return;
    this.panelsOpen.set(this.panelsOpenBeforeScenario);
    this.scenarioChangedPanelVisibility = false;
  }

  readonly layerItems = this.layerService.layers;
  readonly visibleLayerCount = computed(
    () => this.layerItems().filter((layer) => layer.visible).length,
  );
}
