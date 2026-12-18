import {
  ChangeDetectionStrategy,
  Component,
  EventEmitter,
  Input,
  Output,
  inject,
} from '@angular/core';
import { EnergyScenarioService } from './services/energy-scenario.service';
import type { EnergyIssueId, EnergyOperationId } from './models/energy-scenario.model';

@Component({
  selector: 'app-energy-scenario-controls',
  standalone: true,
  templateUrl: './energy-scenario-controls.component.html',
  styleUrl: './energy-scenario-controls.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '[class.energy-inline]': 'inline' },
})
export class EnergyScenarioControlsComponent {
  @Input() inline = false;
  @Output() readonly closed = new EventEmitter<void>();
  readonly energy = inject(EnergyScenarioService);
  readonly hourlyProfile = [
    38, 34, 30, 28, 28, 32, 48, 66, 78, 82, 86, 89, 87, 84, 82, 88, 91, 85, 72, 64, 58, 51, 45, 40,
  ];

  selectIssue(id: EnergyIssueId): void {
    this.energy.selectIssue(id);
  }
  toggleOperation(id: EnergyOperationId): void {
    this.energy.toggleOperation(id);
  }
  isOperationSelected(id: EnergyOperationId): boolean {
    return this.energy.selectedOperations().includes(id);
  }
  barHeight(value: number): number {
    return Math.max(8, value);
  }
  format(value: number, digits = 0): string {
    return new Intl.NumberFormat('en-US', { maximumFractionDigits: digits }).format(value);
  }
  percent(value: number): string {
    return `${value.toFixed(1)}%`;
  }
}
