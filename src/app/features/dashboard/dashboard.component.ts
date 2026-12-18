import { AnimatedFireSmokeOverlayService } from '@features/scenarios/flood/services/animated-fire-smoke-overlay.service';
import { BuildingDetailsComponent } from './building-details/building-details.component';
import { ChangeDetectionStrategy, Component, Input, inject, signal, computed } from '@angular/core';

import { DashboardMockService } from '@features/dashboard/services/dashboard-mock.service';
import {
  ScenarioAlertService,
  type ScenarioIncident,
} from '@features/dashboard/services/scenario-alert.service';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { FireTruckScenarioService } from '@features/scenarios/fire-truck/services/fire-truck-scenario.service';
import { FloodScenarioService } from '@features/scenarios/flood/services/flood-scenario.service';
import { WeatherService } from '@features/weather/services/weather.service';
import type { DashboardMetric } from '@features/dashboard/models/dashboard.model';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [BuildingDetailsComponent],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DashboardComponent {
  readonly overlay = inject(AnimatedFireSmokeOverlayService);
  readonly markerIncident = computed<ScenarioIncident | null>(() => {
    const coordinates = this.overlay.markerLocation();
    if (!coordinates || !this.overlay.markerDetailsOpen()) return null;
    return (
      this.incidents.incidents().find((i) => i.category === 'fire' && i.status !== 'resolved') ?? {
        id: 'FIRE-PREVIEW',
        category: 'fire',
        severity: 'critical',
        status: 'active',
        title: 'Fire preview (simulation)',
        location: 'QTSC 1 (B084)',
        detail: 'Editor preview',
        occurredAt: 'Preview',
        coordinates,
      }
    );
  });
  readonly dashboard = inject(DashboardMockService);
  readonly incidents = inject(ScenarioAlertService);
  readonly scenario = inject(FloodScenarioService);
  readonly weather = inject(WeatherService);
  private readonly map = inject(ArcgisMapService);
  private readonly truck = inject(FireTruckScenarioService);
  readonly focusingIncidentId = signal<string | null>(null);
  readonly focusMessage = signal('');
  private focusSequence = 0;

  @Input() panelsOpen = true;
  readonly incidentPanelMinimized = signal(false);
  private scenarioRunning = false;
  readonly selectedBuildingIncidentId = signal<string | null>(null);

  @Input() set scenarioActive(active: boolean) {
    if (active !== this.scenarioRunning) {
      this.incidentPanelMinimized.set(false);
    }
    if (!active) this.selectedBuildingIncidentId.set(null);
    this.scenarioRunning = active;
  }
  get scenarioActive(): boolean {
    return this.scenarioRunning;
  }

  minimizeIncidentPanel(): void {
    if (this.scenarioActive) this.incidentPanelMinimized.set(true);
  }

  restoreIncidentPanel(): void {
    this.incidentPanelMinimized.set(false);
  }

  /** Truck uses its CURRENT route position, not the static destination stored on the alert. */
  incidentCoordinates(
    incident: ScenarioIncident,
  ): { longitude: number; latitude: number } | undefined {
    return incident.category === 'truck'
      ? (this.truck.currentCoordinates() ?? incident.coordinates)
      : incident.coordinates;
  }

  /** Pan the existing SceneView. Does not interrupt or restart any simulation. */
  async focusIncident(incident: ScenarioIncident): Promise<void> {
    const coordinates = this.incidentCoordinates(incident);
    const view = this.map.getView();
    if (!view || view.destroyed || !coordinates) {
      this.focusMessage.set('Location is unavailable or the 3D map is not ready.');
      return;
    }
    const sequence = ++this.focusSequence;
    this.focusingIncidentId.set(incident.id);
    this.focusMessage.set('');
    try {
      if (incident.category === 'truck') {
        // This uses the already implemented route interpolation AND cancels
        // the scheduled overview shot so manual focus is not immediately undone.
        await this.truck.focusOnTruck();
      } else if (incident.category === 'fire') {
        // Reuse the calibrated B084 shot (building center, not flame billboard).
        await this.scenario.focusOnBuildingFire();
      } else {
        const { default: Point } = await import('@arcgis/core/geometry/Point.js');
        if (view.destroyed || sequence !== this.focusSequence) return;
        await view.goTo(
          {
            target: new Point({
              longitude: coordinates.longitude,
              latitude: coordinates.latitude,
              spatialReference: { wkid: 4326 },
            }),
            scale: 1700,
            heading: view.camera.heading,
            tilt: 58,
          },
          { duration: 1400, easing: 'cubic-in-out' },
        );
      }
    } catch (error) {
      if (!(error instanceof Error && error.name === 'AbortError')) {
        console.warn('[QTSC incident camera] Focus failed', error);
        this.focusMessage.set('Unable to move the camera to this location.');
      }
    } finally {
      if (sequence === this.focusSequence) this.focusingIncidentId.set(null);
    }
  }

  async copyCoordinates(lat: number, lon: number): Promise<void> {
    // Clipboard access requires a secure context; failure should not break the dashboard.
    try {
      await navigator.clipboard.writeText(`${lat.toFixed(6)}, ${lon.toFixed(6)}`);
    } catch (error) {
      console.warn('[Incident dashboard] Clipboard unavailable:', error);
    }
  }

  barHeight(value: number, metric: DashboardMetric): number {
    const max = Math.max(...metric.series.map((item) => item.value), 1);
    return Math.max(8, Math.round((value / max) * 100));
  }
}
