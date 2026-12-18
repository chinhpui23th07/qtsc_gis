import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, computed, inject, input, signal } from '@angular/core';
import {
  DiscoveryClient, groupNames, inputLabels, metricNames, selectedFeatures, type Finding, type GroupId,
  type Objective, type ScanResult,
} from './discovery-client';
import type { Position } from './insight-client';
import { EnergyClient, type EnergyResult, type EnergyView } from './energy-client';
import { EnergyResultsComponent } from './energy-results.component';
import type { attachInsights } from './insight-map';

type AreaOverlay = Pick<Awaited<ReturnType<typeof attachInsights>>, 'drawArea' | 'showArea' | 'showEnergy'>;

@Component({
  selector: 'app-area-discovery',
  standalone: true,
  imports: [EnergyResultsComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './area-discovery.component.html',
  styleUrl: './area-discovery.component.scss',
})
export class AreaDiscoveryComponent {
  readonly overlay = input.required<AreaOverlay>();
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly client = new DiscoveryClient();
  private readonly energyClient = new EnergyClient();
  readonly energyMode = signal(false);
  readonly energyResult = signal<(EnergyResult & {initialView?: EnergyView}) | null>(null);
  private revision = 0;
  readonly vertices = signal<Position[] | null>(null);
  readonly drawing = signal(false);
  readonly busy = signal(false);
  readonly asking = signal(false);
  readonly question = signal('');
  readonly answer = signal('');
  readonly error = signal('');
  readonly objective = signal<Objective>('total_gap');
  readonly tree = signal(10);
  readonly corridor = signal(10);
  readonly result = signal<ScanResult | null>(null);
  readonly selected = signal<Finding | null>(null);
  readonly filter = signal<GroupId | 'all'>('all');
  readonly limit = signal(4);
  readonly names = groupNames;
  readonly survey = computed(() => {
    const result = this.result();
    const plan = result?.survey;
    if (!result || !plan) return null;
    const group = result.groups[0];
    if (this.filter() !== 'all' && this.filter() !== group.kind) return null;
    return {
      plan,
      items: group.items.filter(item => plan.evidence_ids.includes(item.evidence_id)),
      evaluation: plan.required_inputs.evaluate_proposal.map(key => inputLabels[key]).join(', '),
      optimization: plan.required_inputs.spatial_optimization.map(key => inputLabels[key]).join(', '),
    };
  });
  readonly visible = computed(() => this.result()?.groups.filter(
    group => this.filter() === 'all' || this.filter() === group.kind,
  ) ?? []);
  readonly leaders = computed(() => this.result()?.sensitivity?.rows.filter(
    row => row.scores.some(score => score.rank === 1),
  ) ?? []);
  readonly canScan = computed(() => {
    const points = this.vertices();
    return !points || points.length >= 3;
  });

  constructor() {
    inject(DestroyRef).onDestroy(() => this.cancel());
  }

  private cancel(): void {
    this.revision++;
    this.client.cancel();
    this.energyClient.cancel();
    this.busy.set(false);
    this.asking.set(false);
    this.answer.set('');
    this.question.set('');
  }

  private clear(): void {
    this.cancel();
    this.energyResult.set(null);
    this.result.set(null);
    this.selected.set(null);
    this.error.set('');
    this.limit.set(4);
    this.filter.set('all');
  }

  setEnergy(active: boolean): void {
    if (this.energyMode() === active) return;
    this.clear();
    this.energyMode.set(active);
    this.overlay().drawArea(this.vertices() ?? []);
  }

  setArea(custom: boolean): void {
    this.clear();
    this.vertices.set(custom ? [] : null);
    this.drawing.set(custom);
    this.overlay().drawArea([]);
  }

  reset(): void {
    this.energyMode.set(false);
    this.setArea(false);
    this.objective.set('total_gap');
    this.tree.set(10);
    this.corridor.set(10);
  }

  addPoint(point: Position | null): void {
    if (!this.drawing()) return;
    if (!point) {
      this.error.set('Select a visible surface on the map.');
      return;
    }
    const points = this.vertices() ?? [];
    if (points.some(p => p[0] === point[0] && p[1] === point[1])) return;
    this.error.set('');
    this.vertices.set([...points, point]);
    this.overlay().drawArea(this.vertices()!);
  }

  undo(): void {
    const points = this.vertices();
    if (!points?.length) return;
    this.clear();
    this.drawing.set(true);
    this.vertices.set(points.slice(0, -1));
    this.overlay().drawArea(this.vertices()!);
  }

  change(objective: Objective, tree: number, corridor: number): void {
    if (objective === this.objective() && tree === this.tree() && corridor === this.corridor()) return;
    this.objective.set(objective);
    this.tree.set(tree);
    this.corridor.set(corridor);
    if (this.result() || this.busy()) void this.scan();
  }

  async scan(compare = false, initialGroup: GroupId | 'all' = 'all', view?: EnergyView | null): Promise<void> {
    if (!this.canScan()) return;
    this.clear();
    const revision = this.revision;
    this.drawing.set(false);
    this.busy.set(true);
    try {
      this.overlay().drawArea(this.vertices() ?? []);
      if (this.energyMode()) {
        const energy = await this.energyClient.scan(this.vertices());
        if (revision !== this.revision || !energy) return;
        if (energy.area_m2 === null) {
          this.error.set('This area lies outside QTSC. Choose another area.');
          this.drawing.set(!!this.vertices());
        } else {
          this.energyResult.set(view ? {...energy, initialView: view} : energy);
        }
        return;
      }
      const response = await this.client.scan(this.vertices(), {
        objective: this.objective(), tree_radius_m: this.tree(),
        corridor_radius_m: this.corridor(), compare_radii: compare,
      });
      if (revision !== this.revision || !response) return;
      // A previous pole or finding may still be in close-up.
      this.overlay().showArea(selectedFeatures(response, null), true, this.host.nativeElement?.closest('aside'));
      this.result.set(response);
      this.filter.set(initialGroup);
    } catch (error) {
      if (revision !== this.revision) return;
      this.drawing.set(!!this.vertices());
      this.error.set(error instanceof Error ? error.message : 'Discovery unavailable. Try again.');
    } finally {
      if (revision === this.revision) this.busy.set(false);
    }
  }

  async ask(question: string): Promise<void> {
    const result = this.result();
    if (!result || !question.trim() || this.asking()) return;
    this.cancel();
    const revision = this.revision;
    this.error.set('');
    this.asking.set(true);
    try {
      const reply = await this.client.ask(result, this.selected(), question.trim());
      if (revision !== this.revision || !reply) return;
      if (reply.scan) {
        this.overlay().showArea(selectedFeatures(reply.scan, null), true);
        this.tree.set(reply.scan.tree_radius_m);
        this.corridor.set(reply.scan.corridor_radius_m);
        this.selected.set(null);
        this.limit.set(4);
        this.filter.set('all');
        this.result.set(reply.scan);
      }
      this.answer.set(reply.message);
    } catch (error) {
      if (revision !== this.revision) return;
      this.clear();
      this.overlay().drawArea(this.vertices() ?? []);
      this.error.set(error instanceof Error ? error.message : 'Scan again to check access.');
    } finally {
      if (revision === this.revision) this.asking.set(false);
    }
  }

  filterBy(group: GroupId | 'all'): void {
    this.filter.set(group);
    this.limit.set(4);
    this.focus(null);
  }

  focus(item: Finding | null, fit = false): void {
    const result = this.result();
    if (!result) return;
    this.cancel();
    const active = this.selected() === item ? null : item;
    try {
      this.overlay().showArea(selectedFeatures(result, active), !!active || fit);
      this.selected.set(active);
      this.error.set('');
    } catch {
      this.overlay().drawArea([]);
      this.selected.set(null);
      this.error.set('Unable to show this evidence. Please scan again.');
    }
  }

  metric(value: number, unit: string): string {
    return (value > 0 && value < 0.005 ? '<0.01' : value.toFixed(2)) + ' ' + unit;
  }

  details(item: Finding): string[] {
    return Object.entries(item.metrics).map(([key, measure]) =>
      (metricNames[key as keyof typeof metricNames] ?? key) + ' · ' +
      this.metric(measure.value, measure.unit));
  }
}
