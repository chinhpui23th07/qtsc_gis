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
import { PedestrianSimulationService } from '@features/pedestrians/services/pedestrian-simulation.service';
import { WeatherControlsComponent } from '@features/weather/weather-controls.component';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';
import { FloodScenarioControlsComponent } from '@features/scenarios/flood/flood-scenario-controls.component';
import { FloodScenarioService } from '@features/scenarios/flood/services/flood-scenario.service';
import { FireCameraEditorComponent } from '@features/scenarios/flood/fire-camera-editor/fire-camera-editor.component';
import { SpatialInsightsComponent } from '@features/spatial-insights/spatial-insights.component';

type MapToolPanel = 'camera-tour' | 'traffic' | 'weather' | 'flood-scenario' | 'fire-camera' | 'insights' | null;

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
    FireCameraEditorComponent,
    SpatialInsightsComponent,
  ],
  templateUrl: './map-view.component.html',
  styleUrl: './map-view.component.scss',
})
export class MapViewComponent {
  /** Forward Start/Stop UI events to the app shell (which owns the dashboard). */
  @Output() readonly scenarioStarted = new EventEmitter<void>();
  @Output() readonly scenarioRestored = new EventEmitter<void>();
  @Output() readonly insightsChanged = new EventEmitter<boolean>();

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
  readonly pedestrians = inject(PedestrianSimulationService);
  readonly floodScenario = inject(FloodScenarioService);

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
  readonly isFloodPanelOpen = computed(() => this.activePanel() === 'flood-scenario');
  readonly isFireCameraPanelOpen = computed(() => this.activePanel() === 'fire-camera');

  private initializing = false;
  private destroyed = false;
  private resizeObserver?: ResizeObserver;

  constructor() {
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      this.floodScenario.destroy();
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
        '.tour-controls, .weather-controls, .traffic-controls, .flood-scenario-controls, .fire-editor, .energy-panel',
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

  /** Toggle pedestrian rendering without pausing its route simulation. */
  togglePedestrianVisibility(): void {
    this.pedestrians.toggleVisibility();
  }

  toggleWeatherPanel(): void {
    this.togglePanel('weather');
  }

  /** Opening the panel does NOT start the scenario. Use its Start button. */
  activateFloodScenario(): void {
    this.togglePanel('flood-scenario');
  }

  toggleFireCameraPanel(): void {
    this.togglePanel('fire-camera');
  }

  closeFireCameraPanel(): void {
    if (this.isFireCameraPanelOpen()) this.closeActivePanel();
  }

  stopQuickPreview(): void {
    this.floodScenario.stopQuickPreview();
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
        () => this.activePanel() !== 'insights' && !this.routeEditor.isEditing() && !this.trafficRoute.isEditing(),
      );
      // Attach without blocking map startup on optional weather visualization.
      void this.weatherVisualization.attachView(view);

      this.layerService.initializeFromScene(this.mapService.getScene());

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
      void this.trafficRoute
        .initialize()
        .then(() => {
          if (!this.destroyed) return this.traffic.initializeAndStart();
          return undefined;
        })
        .catch((error: unknown) => {
          console.warn('[Traffic] Could not initialize/start vehicle simulation:', error);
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
