import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, computed, inject, input, signal } from '@angular/core';
import { TreeClient, methods, sitesFor, type Answer, type TreeComparison, type TreeLayout, type TreeNotice } from './tree-client';
import type { attachInsights } from './insight-map';

type TreeOverlay = Pick<Awaited<ReturnType<typeof attachInsights>>, 'showTrees' | 'mark'>;

@Component({
  selector: 'app-tree-planning',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './tree-planning.component.html',
  styleUrl: './tree-planning.component.scss',
})
export class TreePlanningComponent {
  readonly overlay = input.required<TreeOverlay>();
  readonly methods = methods;
  readonly sources = [
    {id: 'sidewalks', name: 'Simulated sidewalks'}, {id: 'survey_zones', name: 'Survey strips'},
    {id: 'buildings', name: 'Buildings and heights'}, {id: 'existing_canopy', name: 'Existing crowns'},
    {id: 'proposed_canopy', name: 'Proposed crown'}, {id: 'solar_position', name: 'Sun angles'},
    {id: 'scenario', name: 'Scenario'}, {id: 'screening', name: 'Screening rules'},
  ];
  readonly count = signal('50');
  readonly clock = signal('12:00');
  readonly custom = signal(false);
  readonly question = signal('I want to plant 50 trees at QTSC to improve the walking experience.');
  readonly answer = signal('');
  readonly notice = signal<TreeNotice | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly result = signal<TreeComparison | null>(null);
  readonly active = signal<TreeLayout | null>(null);
  readonly selected = signal<string | null>(null);
  readonly sites = computed(() => {
    const data = this.result(), row = this.active();
    return data && row ? sitesFor(data, row) : [];
  });
  readonly site = computed(() => this.sites().find(s => s.id === this.selected()));
  private readonly client = new TreeClient();
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private answers: Answer[] = [];
  private revision = 0;

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.revision++;
      this.client.cancel();
    });
  }

  clear(): void {
    this.revision++;
    this.client.cancel();
    this.answers = [];
    this.answer.set('');
    this.busy.set(false);
    this.notice.set(null);
    this.error.set('');
    this.result.set(null);
    this.active.set(null);
    this.selected.set(null);
    this.overlay().mark(null);
  }

  reset(): void {
    this.clear();
    this.count.set('50');
    this.clock.set('12:00');
    this.custom.set(false);
    this.question.set('I want to plant 50 trees at QTSC to improve the walking experience.');
  }

  async compare(): Promise<void> {
    const previous = this.notice();
    const answers = this.answers.slice();
    const field = previous?.status === 'needs_input' && previous.field;
    if (field) {
      if (!this.answer().trim()) return;
      answers.push({field, answer: this.answer().trim()});
    }
    const question = this.custom() ? this.question().trim() :
      `Find locations for ${this.count()} trees at QTSC to maximize shaded sidewalk area at ${this.clock()} on June 1, 2030.`;
    if (!this.custom() && (!/^[1-9]\d*$/.test(this.count()) ||
        !/^(0[789]|1[0-7]):[0-5]\d$/.test(this.clock()))) {
      this.error.set('Use a positive whole number and a time from 07:00 through 17:59.');
      return;
    }
    const revision = ++this.revision;
    this.result.set(null);
    this.active.set(null);
    this.selected.set(null);
    this.overlay().mark(null);
    this.error.set('');
    this.busy.set(true);
    try {
      const reply = await this.client.optimize(question, answers);
      if (!reply || revision !== this.revision) return;
      this.answer.set('');
      this.answers = answers;
      this.notice.set(null);
      if (reply.status !== 'compared') {
        this.notice.set(reply);
        return;
      }
      this.result.set(reply);
      const best = reply.layouts.find(row => row.method === 'branch_and_bound' && row.ids.length);
      if (best) this.render(reply, best, null);
    } catch (error) {
      if (revision === this.revision) {
        this.result.set(null);
        this.error.set(error instanceof Error ? error.message : 'Comparison failed.');
      }
    } finally {
      if (revision === this.revision) this.busy.set(false);
    }
  }

  async select(row: TreeLayout, id: string | null = null): Promise<void> {
    const data = this.result();
    if (!data || !data.layouts.includes(row) || !row.ids.length || (id && !row.ids.includes(id))) return;
    const revision = ++this.revision;
    this.busy.set(true);
    try {
      if (await this.client.verify(data) && revision === this.revision) this.render(data, row, id);
    } catch (error) {
      if (revision !== this.revision) return;
      this.clear();
      this.error.set(error instanceof Error ? error.message : 'Unable to verify tree data.');
    } finally {
      if (revision === this.revision) this.busy.set(false);
    }
  }

  private render(data: TreeComparison, row: TreeLayout, id: string | null): void {
    const sites = sitesFor(data, row);
    const shades = data.geojson.features.filter(f => f.properties.kind === 'added_shade' &&
      row.ids.includes(f.properties.target_id ?? ''));
    // Draw all dots above the shade patches and the focused tree last for camera targeting.
    const ordered = [...shades, ...sites.filter(s => s.id !== id), ...sites.filter(s => s.id === id)];
    const host = this.host.nativeElement;
    this.overlay().showTrees(ordered, id, key => void this.select(row, key), host?.closest('aside'));
    this.active.set(row);
    this.selected.set(id);
    if (host) requestAnimationFrame(() => {
      if (!host.isConnected || this.active() !== row || this.selected() !== id) return;
      host.querySelector(id ? '.detail' : '.plans')?.scrollIntoView({block: 'nearest'});
    });
  }

  gain(value: number): string {
    const close = this.result()?.layouts.some(row => row.added_m2 !== null &&
      Math.abs(row.added_m2 - value) > 1e-6 && row.added_m2.toFixed(2) === value.toFixed(2));
    return this.area(value, close ? 3 : 2);
  }

  area(value: number, decimals = 2): string {
    return value > 0 && value < 0.01 ? '<0.01 m²' : value.toLocaleString('en-US',
      {minimumFractionDigits: decimals, maximumFractionDigits: decimals}) + ' m²';
  }
}
