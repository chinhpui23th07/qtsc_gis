import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import { FireScenarioService } from '@features/fire-scenario/fire-scenario.service';
import { FLOOR_COLORS } from '@features/fire-scenario/floor-overlay';
import { EvacuationService } from './evacuation.service';
import { stairSmoked } from './evacuation.util';

/** True north in the QTSC1 model frame: the model is turned 26° counter-clockwise from grid north. */
const NORTH = [Math.sin((26 * Math.PI) / 180), Math.cos((26 * Math.PI) / 180)];
const FIRE_FLOOR = 'F03';

/** Floor-by-floor evacuation of QTSC1 with a 2D plan of the selected floor (metres, model frame, y up). */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-evacuation-panel',
  standalone: true,
  templateUrl: './evacuation-panel.component.html',
  styleUrl: './evacuation-panel.component.scss',
})
export class EvacuationPanelComponent {
  readonly evac = inject(EvacuationService);
  private readonly scenario = inject(FireScenarioService);

  readonly floorsTopDown = computed(() => [...(this.evac.data()?.floors ?? [])].reverse());
  readonly box = computed(() => {
    const segments = this.evac.floor()?.outline ?? [];
    const xs = segments.flatMap((s) => [s[0], s[2]]);
    const ys = segments.flatMap((s) => [s[1], s[3]]);
    return xs.length ? { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) } : { x0: 0, y0: 0, x1: 1, y1: 1 };
  });
  /** The plan is drawn inside a y-flipped group, so the view box covers -y. */
  readonly viewBox = computed(() => {
    const b = this.box();
    return `${b.x0 - 2} ${-b.y1 - 2} ${b.x1 - b.x0 + 4} ${b.y1 - b.y0 + 4}`;
  });
  readonly north = computed(() => {
    const b = this.box();
    const x = b.x1 - 3;
    const y = b.y1 - 4;
    return { x, y, x2: x + NORTH[0] * 3, y2: y + NORTH[1] * 3 };
  });
  readonly tint = computed(() => FLOOR_COLORS[this.scenario.floors()[this.evac.floorId()] ?? 'normal'] ?? null);

  fireColor(floorId: string): string {
    return FLOOR_COLORS[this.scenario.floors()[floorId] ?? 'normal']?.[0] ?? 'transparent';
  }

  aboveFire(floorId: string): boolean {
    return floorId > FIRE_FLOOR && floorId.startsWith('F');
  }

  stairColor(id: string): string {
    if (id === 'LIFT') return '#5b6675';
    const data = this.evac.data();
    return data && stairSmoked(data, id, this.evac.floorId(), this.evac.clock()) ? '#a14b4b' : '#3bb273';
  }

  dotColor(state: string): string {
    return state === 'trapped' ? '#ff5252' : state === 'waiting' ? '#ffffff' : '#4fc3f7';
  }

  clock(seconds: number): string {
    const s = Math.max(0, Math.floor(seconds));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }
}
