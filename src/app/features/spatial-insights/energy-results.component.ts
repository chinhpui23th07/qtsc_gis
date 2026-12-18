import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, input, signal } from '@angular/core';
import { levels, type EnergyBuilding, type EnergyMetric, type EnergyResult, type EnergyView } from './energy-client';
import type { attachInsights } from './insight-map';

type EnergyOverlay = Pick<Awaited<ReturnType<typeof attachInsights>>, 'showEnergy' | 'drawArea'>;
type Filter = EnergyView['level'];

@Component({
  selector: 'app-energy-results',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './energy-results.component.html',
  styleUrl: './energy-results.component.scss',
})
export class EnergyResultsComponent {
  readonly data = input.required<EnergyResult & {initialView?: EnergyView}>();
  readonly overlay = input.required<EnergyOverlay>();
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private zoom?: (id: string | null) => void;
  private readonly format = new Intl.NumberFormat('en-US', {maximumFractionDigits: 2});
  readonly levels = levels;
  readonly labels = {high: 'High', warning: 'Warning', normal: 'Normal'};
  readonly metric = signal<EnergyMetric>('energy');
  readonly filter = signal<Filter>('all');
  readonly top = signal<number | null>(null);
  readonly query = signal('');
  readonly limit = signal(6);
  readonly selected = signal<EnergyBuilding | null>(null);
  readonly error = signal('');
  readonly units = computed(() => this.metric() === 'energy' ? 'kWh/day' : 'kg CO₂/day');
  readonly limits = computed(() => this.metric() === 'energy' ? this.data().energy_limits : this.data().co2_limits);
  readonly counts = computed(() => {
    const values = {high: 0, warning: 0, normal: 0};
    for (const b of this.data().buildings) values[b[this.metric()].level]++;
    return values;
  });
  readonly visible = computed(() => {
    const metric = this.metric();
    const filter = this.filter();
    const rows = this.data().buildings.filter(b => filter === 'all' || b[metric].level === filter ||
      (filter === 'alerts' && b[metric].level !== 'normal')).sort((a, b) =>
        a[metric].rank - b[metric].rank || a.building_id.localeCompare(b.building_id));
    const top = this.top();
    if (!top || rows.length <= top) return rows;
    const lastRank = rows[top - 1][metric].rank;
    return rows.filter(row => row[metric].rank <= lastRank);
  });
  readonly matches = computed(() => {
    const q = this.query().trim().toUpperCase();
    return this.visible().filter(b => b.building_id.includes(q));
  });

  ngOnChanges(): void {
    const view = this.data().initialView;
    this.metric.set(view?.metric ?? 'energy');
    this.filter.set(view?.level ?? 'all');
    this.top.set(view?.top ?? null);
    this.selected.set(this.visible().find(row => row.building_id === view?.building_id) ?? null);
    this.draw();
    if (view?.building_id && !this.selected()) this.error.set('Building unavailable. Ask again for updated results.');
  }

  number(value: number): string { return this.format.format(value); }

  changeMetric(metric: EnergyMetric): void {
    if (metric === this.metric()) return;
    this.metric.set(metric);
    this.draw();
  }

  filterBy(filter: Filter): void {
    this.top.set(null);
    this.filter.set(this.filter() === filter ? 'all' : filter);
    this.draw();
  }

  search(text: string): void {
    this.query.set(text);
    this.limit.set(6);
  }

  private draw(): void {
    this.search('');
    this.error.set('');
    const previous = this.selected();
    const rows = this.visible();
    if (previous && !rows.includes(previous)) this.selected.set(null);
    const features = new Map(this.data().geojson.features.map(f => [f.id, f]));
    const items = rows.map(row => ({
      feature: features.get(row.building_id)!, marker: row.marker, level: row[this.metric()].level,
    }));
    try {
      this.zoom = this.overlay().showEnergy(features.get('scope')!, items, id => {
        if (this.host.nativeElement.closest('[hidden]')) return;
        const row = rows.find(b => b.building_id === id);
        if (row) {
          this.search('');
          this.focus(row);
        }
      }, this.host.nativeElement.closest('aside'), !this.selected());
      if (this.selected()) this.zoom(this.selected()!.building_id);
    } catch {
      this.overlay().drawArea([]);
      this.zoom = undefined;
      this.error.set('Map highlights are unavailable. The ranked list is still available.');
    }
  }

  focus(row: EnergyBuilding | null): void {
    this.selected.set(row);
    this.zoom?.(row?.building_id ?? null);
    if (row) requestAnimationFrame(() => {
      if (this.selected() === row) this.host.nativeElement.querySelector('.evidence')?.scrollIntoView({block: 'nearest'});
    });
  }
}
