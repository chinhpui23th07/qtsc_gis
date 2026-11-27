import { ChangeDetectionStrategy, Component, DestroyRef, inject } from '@angular/core';

import { FireSimService, type FirePhase } from '@features/fire-sim/services/fire-sim.service';
import { FireScenarioSyncService } from '@features/fire-sim/services/fire-scenario-sync.service';
import { FireScenarioPanelComponent } from '@features/fire-scenario/fire-scenario-panel.component';
import { FireScenarioService } from '@features/fire-scenario/fire-scenario.service';

/** Playback bar for the FDS fire/smoke scenario. Loads its data only when opened. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-fire-sim-controls',
  standalone: true,
  imports: [FireScenarioPanelComponent],
  templateUrl: './fire-sim-controls.component.html',
  styleUrl: './fire-sim-controls.component.scss',
})
export class FireSimControlsComponent {
  readonly fire = inject(FireSimService);
  private readonly sync = inject(FireScenarioSyncService); // reports the fire to the backend dashboard
  readonly scenario = inject(FireScenarioService); // pre-built QTSC1 fire scenario (floors, truck, traffic)
  readonly speeds = [1, 2, 5, 10];
  readonly phaseLabels: Record<FirePhase, string> = {
    growing: 'Fire growing',
    burning: 'Burning — waiting for fire truck',
    extinguishing: 'Extinguishing',
    out: 'Fire out',
  };

  /** Seconds since ignition as m:ss. */
  clock(seconds: number): string {
    const s = Math.floor(seconds);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  }

  constructor() {
    inject(DestroyRef).onDestroy(() => this.fire.destroy());
  }

  toggle(): void {
    if (this.fire.status() === 'closed' || this.fire.status() === 'error') void this.fire.open();
    else this.fire.close();
  }

  togglePlay(): void {
    if (this.fire.playing()) this.fire.pause();
    else this.fire.play();
  }

  onSeek(event: Event): void {
    this.fire.pause();
    this.fire.seek(Number((event.target as HTMLInputElement).value));
  }
}
