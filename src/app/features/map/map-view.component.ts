import { ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  HostListener,
  ViewChild,
  afterNextRender,
  computed,
  inject,
  signal,
} from '@angular/core';
import { ArcgisAuthService } from '@core/arcgis/services/arcgis-auth.service';
import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { ArcgisLayerService } from '@core/arcgis/services/arcgis-layer.service';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { CameraTourControlsComponent } from '@features/camera-tour/camera-tour-controls.component';
import { CameraTourRouteService } from '@features/camera-tour/services/camera-tour-route.service';
import { CameraTourService } from '@features/camera-tour/services/camera-tour.service';
import { LayerManagerComponent } from '@features/layers/layer-manager.component';
import { TrafficControlsComponent } from '@features/traffic/traffic-controls.component';
import { TrafficRouteService } from '@features/traffic/services/traffic-route.service';
import { TrafficSimulationService } from '@features/traffic/services/traffic-simulation.service';
import { WeatherControlsComponent } from '@features/weather/weather-controls.component';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';
import { StreetViewService } from '@features/street-view/street-view.service';
import { FireSimControlsComponent } from '@features/fire-sim/fire-sim-controls.component';

type MapToolPanel = 'camera-tour' | 'traffic' | 'weather' | null;

/**
 * Orchestrates one ArcGIS SceneView and tool-panel visibility.
 * Feature panels own their controls; injected services own domain behavior.
 */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-map-view',
  standalone: true,
  imports: [
    LayerManagerComponent,
    CameraTourControlsComponent,
    TrafficControlsComponent,
    WeatherControlsComponent,
    FireSimControlsComponent,
  ],
  templateUrl: './map-view.component.html',
  styleUrl: './map-view.component.scss',
})
export class MapViewComponent {
  @ViewChild('mapContainer') private mapContainer?: ElementRef<HTMLDivElement>;
  @ViewChild('quickActionsHub') private quickActionsHub?: ElementRef<HTMLElement>;
  @ViewChild(LayerManagerComponent) private layerManager?: LayerManagerComponent;

  private readonly authService = inject(ArcgisAuthService);
  private readonly mapService = inject(ArcgisMapService);
  private readonly featureSelection = inject(ArcgisFeatureSelectionService);
  private readonly layerService = inject(ArcgisLayerService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly cameraTour = inject(CameraTourService);
  private readonly routeEditor = inject(CameraTourRouteService);
  private readonly trafficRoute = inject(TrafficRouteService);
  private readonly traffic = inject(TrafficSimulationService);
  private readonly streetView = inject(StreetViewService);

  readonly weatherVisualization = inject(WeatherVisualizationService);
  readonly weatherOverlayMode = this.weatherVisualization.desiredMode;
  readonly loading = signal(true);
  readonly errorMessage = signal('');
  readonly isQuickMenuOpen = signal(false);

  /** Exactly one tool panel can be open at a time. */
  readonly activePanel = signal<MapToolPanel>(null);
  readonly isTourPanelOpen = computed(() => this.activePanel() === 'camera-tour');
  readonly isTrafficPanelOpen = computed(() => this.activePanel() === 'traffic');
  readonly isWeatherPanelOpen = computed(() => this.activePanel() === 'weather');

  private initializing = false;
  private destroyed = false;

  constructor() {
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      this.streetView.destroy();
      this.traffic.destroy();
      this.trafficRoute.destroy();
      this.routeEditor.destroy();
      this.cameraTour.destroy();
      this.featureSelection.destroy();
      this.layerService.clear();
      this.weatherVisualization.detachView();
      this.mapService.destroy();
    });
    // SceneView requires a browser DOM and must not initialize during SSR.
    afterNextRender(() => void this.initializeView());
  }

  toggleQuickMenu(): void {
    this.isQuickMenuOpen.update((open) => !open);
  }

  closeQuickMenu(): void {
    this.isQuickMenuOpen.set(false);
  }

  @HostListener('document:keydown.escape')
  onEscape(): void {
    this.closeQuickMenu();
    this.closeActivePanel();
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    const target = event.target;
    if (!(target instanceof Node)) return;
    const hub = this.quickActionsHub?.nativeElement;
    const insidePanel = target instanceof Element &&
      !!target.closest('.tour-controls, .weather-controls, .traffic-controls');
    if (hub && !hub.contains(target) && !insidePanel && this.isQuickMenuOpen()) {
      this.closeQuickMenu();
    }
  }

  onLayerPanelOpened(): void {
    this.closeActivePanel();
  }

  toggleTourPanel(): void {
    this.togglePanel('camera-tour');
  }

  toggleTrafficPanel(): void {
    this.togglePanel('traffic');
  }

  toggleWeatherPanel(): void {
    this.togglePanel('weather');
  }

  closeTourPanel(): void {
    if (this.isTourPanelOpen()) this.closeActivePanel();
  }

  closeTrafficPanel(): void {
    if (this.isTrafficPanelOpen()) this.closeActivePanel();
  }

  closeWeatherPanel(): void {
    if (this.isWeatherPanelOpen()) this.closeActivePanel();
  }

  isSunnySceneActive(): boolean {
    return this.weatherOverlayMode() === 'sunny';
  }

  private togglePanel(panel: Exclude<MapToolPanel, null>): void {
    const next = this.activePanel() === panel ? null : panel;
    this.closeActivePanel();
    if (next === null) return;
    this.layerManager?.closeLayerMenu();
    if (next === 'traffic') this.routeEditor.stopEditing();
    this.activePanel.set(next);
  }

  private closeActivePanel(): void {
    if (this.activePanel() === 'traffic') this.trafficRoute.stopEditing();
    this.activePanel.set(null);
  }

  private async initializeView(): Promise<void> {
    if (this.initializing || this.destroyed || !this.mapContainer) {
      return;
    }

    this.initializing = true;
    this.loading.set(true);
    this.errorMessage.set('');

    try {
      await this.authService.authenticate();

      if (this.destroyed) {
        return;
      }

      await this.mapService.initialize(this.mapContainer.nativeElement);

      if (this.destroyed) {
        return;
      }

      const view = this.mapService.getView();

      if (!view) {
        throw new Error('ArcGIS SceneView initialization failed.');
      }

      this.featureSelection.initialize(
        view,
        () => !this.routeEditor.isEditing() && !this.trafficRoute.isEditing(),
      );
      this.streetView.initialize(
        view,
        () => !this.routeEditor.isEditing() && !this.trafficRoute.isEditing() && this.cameraTour.status() !== 'running',
      );
      // Attach without blocking map startup on optional weather visualization.
      void this.weatherVisualization.attachView(view);

      this.layerService.initializeFromScene(this.mapService.getScene());

      if (!this.destroyed) {
        this.loading.set(false);
      }

      // Load existing camera route.
      // Empty routes are supported by the camera service.
      void this.routeEditor.loadRoute().catch((error: unknown) => {
        console.warn('[Camera Tour] Could not pre-load route:', error);
      });
      void this.trafficRoute.initialize().catch((error: unknown) => {
        console.warn('[Traffic] Could not pre-load route:', error);
      });

      console.info('[QTSC] Digital Twin initialized successfully.');
    } catch (error) {
      console.error('[QTSC] Initialization error:', error);

      if (!this.destroyed) {
        this.loading.set(false);
        this.errorMessage.set('Unable to load QTSC map. Check the console.');
      }
    } finally {
      this.initializing = false;
    }
  }
}
