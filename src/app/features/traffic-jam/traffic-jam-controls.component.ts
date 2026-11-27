import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, computed, inject } from '@angular/core';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { formatTravelDuration } from '@features/traffic/utils/travel-time.util';
import { TrafficJamService } from './services/traffic-jam.service';
import { delayPercent } from './utils/congestion.util';

/** Traffic-jam scenario section shown inside the Traffic Simulation panel. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-traffic-jam-controls',
  standalone: true,
  templateUrl: './traffic-jam-controls.component.html',
  styleUrl: './traffic-jam-controls.component.scss',
})
export class TrafficJamControlsComponent implements OnInit, OnDestroy {
  readonly jam = inject(TrafficJamService);
  private readonly map = inject(ArcgisMapService);
  readonly rushLevels = [1, 1.5, 2, 2.5, 3];
  readonly format = formatTravelDuration;
  readonly saving = computed(() => {
    const route = this.jam.route();
    return route?.ok ? delayPercent(route.usualNowSeconds, route.fastestSeconds) : 0;
  });

  ngOnInit(): void {
    const view = this.map.getView();
    if (view) void this.jam.attach(view);
  }

  ngOnDestroy(): void {
    this.jam.detach();
  }

  updateDestination(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLSelectElement) this.jam.destinationId.set(input.value);
  }

  updateSmart(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLInputElement) this.jam.setSmart(input.checked);
  }

  updateRush(event: Event): void {
    const input = event.target;
    if (input instanceof HTMLSelectElement) this.jam.setRush(Number(input.value));
  }
}
