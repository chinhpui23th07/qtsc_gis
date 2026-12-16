import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  EventEmitter,
  HostListener,
  Output,
  ViewChild,
  afterNextRender,
  computed,
  effect,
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
import { LiveTrafficService } from '@features/traffic/services/live-traffic.service';
import { TrafficRouteService } from '@features/traffic/services/traffic-route.service';
import { TrafficSimulationService } from '@features/traffic/services/traffic-simulation.service';
import { PedestrianSimulationService } from '@features/pedestrians/services/pedestrian-simulation.service';
import { WeatherControlsComponent } from '@features/weather/weather-controls.component';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';
import { StreetViewService } from '@features/street-view/street-view.service';
import { FireSimControlsComponent } from '@features/fire-sim/fire-sim-controls.component';
import { EvacuationPanelComponent } from '@features/fire-evacuation/evacuation-panel.component';
import { FloodScenarioControlsComponent } from '@features/scenarios/flood/flood-scenario-controls.component';
import { FloodScenarioService } from '@features/scenarios/flood/services/flood-scenario.service';
import { SpatialInsightsComponent } from '@features/spatial-insights/spatial-insights.component';

type MapToolPanel = 'camera-tour' | 'traffic' | 'weather' | 'flood-scenario' | 'insights' | null;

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
    FloodScenarioControlsComponent,
    FireSimControlsComponent,
    SpatialInsightsComponent,
    EvacuationPanelComponent,
  ],
  templateUrl: './map-view.component.html',
  styleUrl: './map-view.component.scss',
})
export class MapViewComponent {
  /** Forward Start/Stop UI events to the app shell (which owns the dashboard). */
  @Output() readonly scenarioStarted = new EventEmitter<void>();
  @Output() readonly insightsChanged = new EventEmitter<boolean>();
  @Output() readonly scenarioRestored = new EventEmitter<void>();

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
  private readonly pedestrians = inject(PedestrianSimulationService);
  private readonly liveTraffic = inject(LiveTrafficService);
  private readonly streetView = inject(StreetViewService);
  readonly floodScenario = inject(FloodScenarioService);

  readonly weatherVisualization = inject(WeatherVisualizationService);
  readonly weatherOverlayMode = this.weatherVisualization.desiredMode;
  readonly loading = signal(true);
  readonly errorMessage = signal('');
  readonly isQuickMenuOpen = signal(false);
  readonly automaticVehiclesEnabled = signal(false);

  /** Exactly one tool panel can be open at a time. */
  readonly activePanel = signal<MapToolPanel>(null);
  readonly isTourPanelOpen = computed(() => this.activePanel() === 'camera-tour');
  readonly isTrafficPanelOpen = computed(() => this.activePanel() === 'traffic');
  readonly isWeatherPanelOpen = computed(() => this.activePanel() === 'weather');
  readonly isFloodPanelOpen = computed(() => this.activePanel() === 'flood-scenario');

  private initializing = false;
  private destroyed = false;
  private resizeObserver?: ResizeObserver;
  private automaticTrafficStarted = false;
  private automaticTrafficGeneration = 0;

  constructor() {
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      this.floodScenario.destroy();
      this.streetView.destroy();
      this.liveTraffic.detach();
      this.traffic.destroy();
      this.pedestrians.destroy();
      this.trafficRoute.destroy();
      this.routeEditor.destroy();
      this.cameraTour.destroy();
      this.featureSelection.destroy();
      this.layerService.clear();
      this.weatherVisualization.detachView();
      this.resizeObserver?.disconnect();
      this.mapService.destroy();
    });
    effect(() => {
      const usingCustomTraffic = this.trafficRoute.isEditing() || this.traffic.status() !== 'stopped';
      this.liveTraffic.setVisibility(this.automaticVehiclesEnabled() && !usingCustomTraffic);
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
    const insidePanel =
      target instanceof Element &&
      !!target.closest(
        '.tour-controls, .weather-controls, .traffic-controls, .flood-scenario-controls, .fire-editor',
      );
    if (hub && !hub.contains(target) && !insidePanel && this.isQuickMenuOpen()) {
      this.closeQuickMenu();
    }
  }

  @HostListener('window:resize')
  onWindowResize(): void {
    this.resizeView();
  }

  onLayerPanelOpened(): void {
    this.closeActivePanel();
  }

  toggleTourPanel(): void {
    this.togglePanel('camera-tour');
  }

  toggleInsights(): void {
    this.closeQuickMenu();
    this.togglePanel('insights');
  }

  toggleTrafficPanel(): void {
    this.togglePanel('traffic');
  }

  toggleWeatherPanel(): void {
    this.togglePanel('weather');
  }

  /** Opening the panel does NOT start the scenario. Use its Start button. */
  activateFloodScenario(): void {
    this.togglePanel('flood-scenario');
  }

  closeFloodPanel(): void {
    if (this.isFloodPanelOpen()) this.closeActivePanel();
  }

  closeTourPanel(): void {
    if (this.isTourPanelOpen()) this.closeActivePanel();
  }

  closeTrafficPanel(): void {
    if (this.isTrafficPanelOpen()) this.closeActivePanel();
  }

  toggleAutomaticVehicles(): void {
    this.automaticVehiclesEnabled.update((enabled) => !enabled);
    void this.updateAutomaticTraffic();
  }

  private async updateAutomaticTraffic(): Promise<void> {
    if (!this.automaticVehiclesEnabled()) {
      if (!this.automaticTrafficStarted) return;
      this.automaticTrafficGeneration++;
      this.automaticTrafficStarted = false;
      this.liveTraffic.detach();
      return;
    }
    const scene = this.mapService.getScene();
    const view = this.mapService.getView();
    if (!scene || !view || this.destroyed || this.automaticTrafficStarted) return;

    const generation = ++this.automaticTrafficGeneration;
    this.automaticTrafficStarted = true;
    try {
      await this.liveTraffic.attach(scene, view);
    } catch (error) {
      if (generation !== this.automaticTrafficGeneration || this.destroyed) return;
      this.automaticTrafficStarted = false;
      this.liveTraffic.detach();
      this.automaticVehiclesEnabled.set(false);
      console.warn('[QTSC traffic] Could not start SUMO display:', error);
    }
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
    if (next === 'insights') {
      this.routeEditor.stopEditing();
      this.trafficRoute.stopEditing();
      this.featureSelection.clearSelection();
      this.insightsChanged.emit(true);
    }
    this.activePanel.set(next);
    // Resize map after Angular renders the panel so SceneView matches the new container size.
    const self = this;
    setTimeout(function () {
      self.resizeView();
    }, 100);
  }

  private closeActivePanel(): void {
    if (this.activePanel() === 'insights') this.insightsChanged.emit(false);
    if (this.activePanel() === 'traffic') {
      this.trafficRoute.stopEditing();
    }
    this.activePanel.set(null);
    // Resize map after Angular renders the panel close so SceneView matches the new container size.
    const self = this;
    setTimeout(function () {
      self.resizeView();
    }, 100);
  }

  /**
   * Safely notify ArcGIS SceneView that the container size changed.
   * Called when panels open/close or the browser window is resized.
   */
  private resizeView(): void {
    const view = this.mapService.getView();
    if (!view || view.destroyed || this.destroyed) return;
    // ArcGIS SceneView auto-resizes when container size changes.
    // No explicit resize() method exists on SceneView type.
  }

  private async initializeView(): Promise<void> {
    if (this.initializing || this.destroyed || !this.mapContainer) {
      return;
    }

    if (new URLSearchParams(window.location.search).get('map') === 'off') {
      this.loading.set(false);
      this.errorMessage.set('3D map disabled for this session.');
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
      if (new URLSearchParams(window.location.search).has('perf')) void import('@features/diagnostics/perf-probe').then((m) => m.startPerfProbe(this.mapService.getView()!)); // ?perf=1 measurement

      if (this.destroyed) {
        return;
      }

      const view = this.mapService.getView();

      if (!view) {
        throw new Error('ArcGIS SceneView initialization failed.');
      }

      this.featureSelection.initialize(
        view,
        () => this.activePanel() !== 'insights' && !this.routeEditor.isEditing() && !this.trafficRoute.isEditing(),
      );
      this.streetView.initialize(
        view,
        () => this.activePanel() !== 'insights' && !this.routeEditor.isEditing() && !this.trafficRoute.isEditing() &&
          this.cameraTour.status() !== 'running',
      );
      // Attach without blocking map startup on optional weather visualization.
      void this.weatherVisualization.attachView(view);

      this.layerService.initializeFromScene(
        this.mapService.getScene(),
        this.mapService.getDeferredLayers(),
      );
      this.automaticVehiclesEnabled.set(true);
      void this.updateAutomaticTraffic();

      if (!this.destroyed) {
        this.loading.set(false);
      }

      // Observe container size changes so SceneView resizes when panels open/close.
      const self = this;
      this.resizeObserver = new ResizeObserver(function () {
        self.resizeView();
      });
      this.resizeObserver.observe(this.mapContainer.nativeElement);

      // Load existing camera route.
      // Empty routes are supported by the camera service.
      void this.routeEditor.loadRoute().catch((error: unknown) => {
        console.warn('[Camera Tour] Could not pre-load route:', error);
      });
      // SUMO is the automatic traffic; the custom route only pre-loads for the editor.
      void this.trafficRoute.initialize().catch((error: unknown) => {
        console.warn('[Traffic] Could not pre-load route:', error);
      });
      void this.pedestrians.initializeAndStart().catch((error: unknown) => {
        console.warn('[Pedestrians] Could not start pedestrian simulation:', error);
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
