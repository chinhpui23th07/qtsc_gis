import { ChangeDetectionStrategy, Component, DestroyRef, inject } from '@angular/core';

import { FireSimService, type FirePhase } from '@features/fire-sim/services/fire-sim.service';

/** Playback bar for the FDS fire/smoke scenario. Loads its data only when opened. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-fire-sim-controls',
  standalone: true,
  templateUrl: './fire-sim-controls.component.html',
  styleUrl: './fire-sim-controls.component.scss',
})
export class FireSimControlsComponent {
  readonly fire = inject(FireSimService);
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
