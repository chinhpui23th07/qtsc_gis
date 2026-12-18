import { ChangeDetectionStrategy, Component, EventEmitter, Output, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { EnergyScenarioControlsComponent } from '../energy-scenario-controls.component';

@Component({
  selector: 'app-energy-carbon-dashboard',
  standalone: true,
  imports: [CommonModule, EnergyScenarioControlsComponent],
  templateUrl: './energy-carbon-dashboard.component.html',
  styleUrl: './energy-carbon-dashboard.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EnergyCarbonDashboardComponent {
  @Output() readonly closed = new EventEmitter<void>();
  readonly scenarioMode = signal(false);

  readonly demand = [
    { label: '00:00', value: 425 }, { label: '04:00', value: 312 },
    { label: '08:00', value: 850 }, { label: '12:00', value: 1150 },
    { label: '16:00', value: 1250 }, { label: '20:00', value: 900 },
  ];
  readonly emissions = [
    { label: 'Jul', value: 5.1 }, { label: 'Aug', value: 5.2 },
    { label: 'Sep', value: 4.5 }, { label: 'Oct', value: 4.2 },
    { label: 'Nov', value: 3.8 }, { label: 'Dec', value: 3.4 },
  ];
  readonly systems = [
    { label: 'HVAC', value: 8125 }, { label: 'Lighting', value: 1875 },
    { label: 'Equipment', value: 1875 }, { label: 'Other', value: 625 },
  ];

  toggleScenarioMode(): void { this.scenarioMode.update((active) => !active); }
  showCharts(): void { this.scenarioMode.set(false); }
  barWidth(value: number, max: number): number { return Math.max(4, (value / max) * 100); }
  barHeight(value: number, max: number): number { return Math.max(8, (value / max) * 100); }
}
