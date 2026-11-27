import {
  ChangeDetectionStrategy,
  Component,
  EventEmitter,
  Output,
  computed,
  inject,
} from '@angular/core';
import { FloodScenarioService } from './services/flood-scenario.service';
import { FLOOD_SCENARIO_CONFIG } from './config/flood-scenario.config';
import { FIRE_TRUCK_SCENARIO_CONFIG } from '@features/scenarios/fire-truck/config/fire-truck-scenario.config';
import { WeatherVisualizationService } from '@features/weather/services/weather-visualization.service';

function formatSeconds(totalSeconds: number): string {
  const safe = Math.max(0, Math.round(totalSeconds));
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`;
}

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-flood-scenario-controls',
  standalone: true,
  templateUrl: './flood-scenario-controls.component.html',
  styleUrl: './flood-scenario-controls.component.scss',
})
export class FloodScenarioControlsComponent {
  @Output() readonly closed = new EventEmitter<void>();
  /** Request the main dashboard to hide when a valid scenario run starts. */
  @Output() readonly started = new EventEmitter<void>();
  /** Restore the dashboard after Stop & Restore Map or a startup failure. */
  @Output() readonly restored = new EventEmitter<void>();
  readonly scenario = inject(FloodScenarioService);
  readonly weatherVisualization = inject(WeatherVisualizationService);
  readonly fireAndTruck = FLOOD_SCENARIO_CONFIG.includeBuildingFireAndTruck;
  readonly minTruckSpeed = FIRE_TRUCK_SCENARIO_CONFIG.minSpeedKmH;
  readonly maxTruckSpeed = FIRE_TRUCK_SCENARIO_CONFIG.maxSpeedKmH;

  readonly isRunning = computed(() =>
    ['starting', 'raining', 'rising', 'flooding', 'burning', 'dispatching', 'driving'].includes(
      this.scenario.phase(),
    ),
  );

  readonly focusButtonLabel = computed(() => {
    const status = this.scenario.truckStatus();
    if (status === 'focusing' || status === 'driving' || status === 'completed') {
      return 'Focus Fire Truck';
    }
    return this.scenario.fireActive() ? 'Focus QTSC 1 Fire' : 'Focus Flood Area';
  });

  readonly truckDistanceDriven = computed(() => Math.round(this.scenario.truckDistanceMeters()));
  readonly truckDistanceLeft = computed(() =>
    Math.max(
      0,
      Math.round(this.scenario.truckTotalDistanceMeters() - this.scenario.truckDistanceMeters()),
    ),
  );
  readonly truckEta = computed(() => {
    const totalMeters = this.scenario.truckTotalDistanceMeters();
    const speedKmH = this.scenario.truckSpeedKmH();
    if (totalMeters <= 0 || speedKmH <= 0) return '00:00';
    return formatSeconds((totalMeters * 3.6) / speedKmH);
  });

  async start(): Promise<void> {
    // start() synchronously moves the phase to "starting" when the SceneView is ready.
    // An invalid start leaves phase as "idle", so do not hide the dashboard then.
    const startPromise = this.scenario.start();
    if (this.scenario.phase() !== 'idle') {
      this.started.emit();
    }

    try {
      await startPromise;
    } finally {
      // The scenario service restores the map and sets "idle" if asset loading fails.
      if (this.scenario.phase() === 'idle') {
        this.restored.emit();
      }
    }
  }

  focus(): void {
    if (['focusing', 'driving', 'completed'].includes(this.scenario.truckStatus())) {
      void this.scenario.focusOnFireTruck();
    } else if (this.scenario.fireActive()) {
      void this.scenario.focusOnBuildingFire();
    } else {
      void this.scenario.focusOnFlood();
    }
  }

  reset(): void {
    this.scenario.stop();
    this.restored.emit();
  }

  onTruckSpeedInput(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLInputElement) this.scenario.setTruckSpeed(Number(input.value));
  }
}
