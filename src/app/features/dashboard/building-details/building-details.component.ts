import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';
import type { ScenarioIncident } from '../services/scenario-alert.service';
import { DEMO_FLOORS } from './building-details.data';

@Component({
  selector: 'app-building-details',
  standalone: true,
  templateUrl: './building-details.component.html',
  styleUrl: './building-details.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BuildingDetailsComponent {
  readonly incident = input.required<ScenarioIncident>();
  readonly closed = output<void>();
  readonly floors = DEMO_FLOORS;
  readonly fireLocations = computed(() => this.incident().fireLocations ?? []);
  readonly activeFireLocationCount = computed(
    () => this.fireLocations().filter((point) => point.state === 'burning').length,
  );
  readonly selectedLevel = signal(6);
  readonly floor = computed(
    () => this.floors.find((f) => f.level === this.selectedLevel()) ?? this.floors[0],
  );
  readonly total = this.floors.reduce((sum, f) => sum + f.people, 0);
  readonly capacity = this.floors.reduce((sum, f) => sum + f.capacity, 0);
  readonly occupancyPercent = Math.round((this.total / this.capacity) * 100);
  readonly rooms = computed(() => {
    const n = this.floor().people;
    return Array.from({ length: 4 }, (_, i) => Math.floor(n / 4) + (i < n % 4 ? 1 : 0));
  });
}
