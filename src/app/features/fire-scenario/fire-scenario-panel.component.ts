import { ChangeDetectionStrategy, Component, inject } from '@angular/core';

import { EvacuationService } from '@features/fire-evacuation/evacuation.service';
import { FireScenarioService } from './fire-scenario.service';

/** Timeline of the pre-built QTSC1 fire scenario, shown inside the Fire Simulation panel. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-fire-scenario-panel',
  standalone: true,
  templateUrl: './fire-scenario-panel.component.html',
  styleUrl: './fire-scenario-panel.component.scss',
})
export class FireScenarioPanelComponent {
  readonly scenario = inject(FireScenarioService);
  readonly evacuation = inject(EvacuationService);

  clock(seconds: number): string {
    const s = Math.max(0, Math.ceil(seconds));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }
}
