import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output, computed, inject } from '@angular/core';
import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { CameraTourService } from '@features/camera-tour/services/camera-tour.service';
import { CameraTourRouteService } from '@features/camera-tour/services/camera-tour-route.service';
import { TrafficRouteService } from './services/traffic-route.service';
import { TrafficSimulationService } from './services/traffic-simulation.service';
import { LiveTrafficService } from './services/live-traffic.service';
import { formatTravelDuration } from './utils/travel-time.util';
import { TrafficJamControlsComponent } from '@features/traffic-jam/traffic-jam-controls.component';

/** Traffic panel interaction only; simulation and route storage remain in services. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-traffic-controls',
  standalone: true,
  imports: [TrafficJamControlsComponent],
  templateUrl: './traffic-controls.component.html',
})
export class TrafficControlsComponent {
  @Input({ required: true }) loading = false;
  @Input() automaticVehiclesEnabled = false;
  @Output() readonly closed = new EventEmitter<void>();
  @Output() readonly automaticVehiclesToggled = new EventEmitter<void>();

  readonly trafficRoute = inject(TrafficRouteService);
  readonly traffic = inject(TrafficSimulationService);
  readonly liveTraffic = inject(LiveTrafficService);
  readonly usingCustomRoute = computed(() => this.trafficRoute.isEditing() || this.traffic.status() !== 'stopped');
  private readonly map = inject(ArcgisMapService);
  private readonly cameraTour = inject(CameraTourService);
  private readonly routeEditor = inject(CameraTourRouteService);
  private readonly featureSelection = inject(ArcgisFeatureSelectionService);

  readonly trafficDistanceKm = computed(() => this.trafficRoute.distanceMeters() / 1000);
  readonly trafficDistanceMetersLabel = computed(() => this.trafficRoute.distanceMeters().toFixed(1));
  readonly trafficDistanceKmLabel = computed(() => this.trafficDistanceKm().toFixed(3));
  readonly trafficEstimatedTime = computed(() =>
    formatTravelDuration((this.trafficRoute.distanceMeters() * 3.6) / this.traffic.speedKmH()),
  );
  readonly trafficRouteEstimates = computed(() =>
    this.trafficRoute.pathDistancesMeters().map((meters, index) => ({
      index: index + 1,
      distanceKm: (meters / 1000).toFixed(3),
      estimatedTime: formatTravelDuration((meters * 3.6) / this.traffic.speedKmH()),
    })),
  );

  closeTrafficPanel(): void {
    this.closed.emit();
  }

  locateAutomaticVehicle(): void {
    const view = this.map.getView();
    if (view) void this.liveTraffic.locateVehicle(view);
  }

  locateCrossing(): void {
    const view = this.map.getView();
    if (view) void this.liveTraffic.locateCrossing(view);
  }

  async toggleTrafficRouteEditor(): Promise<void> {
    if (this.loading) return;
    if (this.trafficRoute.isEditing()) {
      this.trafficRoute.stopEditing();
    } else {
      this.traffic.stop();
      this.cameraTour.stop();
      this.routeEditor.stopEditing();
      this.featureSelection.clearSelection();
      await this.trafficRoute.startEditing();
    }
  }

  startTraffic(): void {
    if (this.loading) return;
    this.trafficRoute.stopEditing();
    void this.traffic.start();
  }

  pauseTraffic(): void {
    this.traffic.pause();
  }

  stopTraffic(): void {
    this.traffic.stop();
  }

  updateTrafficSpeed(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLInputElement) this.traffic.setSpeed(Number(input.value));
  }

  updateTrafficCount(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLInputElement) this.traffic.setCount(Number(input.value));
  }

  toggleTrafficRouteVisibility(event: Event): void {
    const checkbox = event.target;
    if (checkbox instanceof HTMLInputElement) this.trafficRoute.setShowRoute(checkbox.checked);
  }

  importTrafficRoute(event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    const file = input.files?.[0];
    input.value = '';
    if (file) {
      this.traffic.stop();
      void this.trafficRoute.importFile(file);
    }
  }

}
