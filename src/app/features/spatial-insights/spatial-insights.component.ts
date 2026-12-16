import { ChangeDetectionStrategy, Component, DestroyRef, Injector, afterNextRender, inject, output, signal, viewChild } from '@angular/core';
import { MapAssistantComponent, type MapSuggestion } from './map-assistant.component';
import { ArcgisMapService } from '@core/arcgis/services/arcgis-map.service';
import { checks, InsightClient, proposalPoint, type Analysis, type CheckId, type Position } from './insight-client';
import { attachInsights } from './insight-map';
import { AreaDiscoveryComponent } from './area-discovery.component';
import { TreePlanningComponent } from './tree-planning.component';

@Component({
  selector: 'app-spatial-insights',
  standalone: true,
  imports: [AreaDiscoveryComponent, TreePlanningComponent, MapAssistantComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './spatial-insights.component.html',
  styleUrl: './spatial-insights.component.scss',
})
export class SpatialInsightsComponent {
  readonly closed = output<void>();
  private readonly maps = inject(ArcgisMapService);
  private readonly client = new InsightClient();
  private readonly destroyRef = inject(DestroyRef);
  protected overlay?: Awaited<ReturnType<typeof attachInsights>>;
  readonly mode = signal<'pole' | 'discover' | 'trees'>('pole');
  protected readonly areaPanel = viewChild(AreaDiscoveryComponent);
  private readonly assistant = viewChild(MapAssistantComponent);
  private readonly injector = inject(Injector);
  readonly chatOpen = signal(false);
  private readonly treePanel = viewChild(TreePlanningComponent);

  readonly checks = checks;
  readonly comparisonKeys = ['utility_2d', 'building_2d'] as const;
  readonly titles = {
    site: 'Site boundary', utility_2d: 'Underground lines',
    building_2d: 'Buildings', clearance_3d: '3D clearance',
  };
  readonly examples: { label: string; point: Position }[] = [
    { label: 'A', point: [106.62875675019478, 10.854109865341961] },
    { label: 'B', point: [106.62879333277269, 10.854109671710061] },
  ];
  readonly point = signal<Position | null>(null);
  readonly result = signal<Analysis | null>(null);
  readonly selected = signal<CheckId | null>(null);
  readonly busy = signal(false);
  readonly ready = signal(false);
  readonly error = signal('');
  readonly prompt = signal('');
  readonly confirmAction = signal(false);
  readonly question = signal('');
  readonly previous = signal<Analysis | null>(null);
  readonly original = signal<Analysis | null>(null);
  readonly clarifyGoal = signal(false);

  constructor() {
    afterNextRender(() => void this.connect());
    this.destroyRef.onDestroy(() => {
      this.client.cancel();
      this.overlay?.destroy();
    });
  }

  private async connect(): Promise<void> {
    try {
      const view = this.maps.getView();
      if (!view) throw new Error();
      const overlay = await attachInsights(view, p => {
        if (this.chatOpen()) return;
        if (this.mode() === 'trees') return;
        if (this.mode() === 'discover') {
          this.areaPanel()?.addPoint(p);
          return;
        }
        if (p) void this.analyze(p);
        else this.prompt.set('Select a visible surface on the map.');
      });
      if (this.destroyRef.destroyed) return overlay.destroy();
      this.overlay = overlay;
      this.ready.set(true);
    } catch {
      if (!this.destroyRef.destroyed) this.error.set('Map tools could not load. Close this panel and try again.');
    }
  }

  toggleChat(): void {
    if (this.chatOpen()) this.assistant()?.cancel();
    this.chatOpen.set(!this.chatOpen());
  }

  applySuggestion({action, tree_count, energy_view}: MapSuggestion): void {
    if (!this.ready() || !this.chatOpen() || action === 'none') return;
    if (action === 'energy' && !energy_view) return;
    if (action === 'pole' || action === 'nearby' || action === 'explain_pole') {
      this.switchMode('pole');
      if (this.point() && !this.busy() && action !== 'pole') {
        this.ask(action === 'nearby' ? 'Find a better spot nearby.' : 'Why this location?');
      }
      return;
    }
    if (action === 'explain_rank') {
      this.toggleChat();
      const panel = this.areaPanel();
      if (panel?.selected()) void panel.ask('Why this rank?');
      return;
    }
    this.switchMode(action === 'trees' ? 'trees' : 'discover');
    // Wait for the target panel to mount. Only local controls can supply GIS inputs.
    afterNextRender(() => {
      if (this.chatOpen() || this.destroyRef.destroyed) return;
      if (action === 'trees') {
        const panel = this.treePanel();
        if (!panel) return;
        if (tree_count) {
          panel.clear();
          panel.custom.set(false);
          panel.count.set(String(tree_count));
        }
        return;
      }
      const panel = this.areaPanel();
      if (!panel) return;
      panel.reset();
      if (action === 'energy') {
        panel.setEnergy(true);
        void panel.scan(false, 'all', energy_view);
        return;
      }
      const group = {
        scan_gaps: 'spatial_gap', scan_routes: 'cross_layer',
        parking: 'spatial_conflict', boundary: 'spatial_anomaly',
      } as const;
      if (action === 'scan_routes') panel.change('corridor_gap', 10, 10);
      void panel.scan(false, group[action]);
    }, {injector: this.injector});
  }

  switchMode(mode: 'pole' | 'discover' | 'trees'): void {
    if (this.chatOpen()) this.toggleChat();
    if (this.mode() === mode) return;
    if (this.mode() === 'discover') this.areaPanel()?.reset();
    if (this.mode() === 'trees') this.treePanel()?.reset();
    this.reset();
    this.mode.set(mode);
  }

  reset(): void {
    this.client.cancel();
    this.busy.set(false);
    this.result.set(null);
    this.previous.set(null);
    this.original.set(null);
    this.clarifyGoal.set(false);
    this.point.set(null);
    this.selected.set(null);
    this.prompt.set('');
    this.error.set('');
    this.confirmAction.set(false);
    this.question.set('');
    this.overlay?.mark(null);
  }

  ask(question: string): void {
    this.question.set(question);
    void this.analyze();
  }

  compare(alternative: boolean): void {
    const first = this.original();
    const second = first?.comparison?.candidate;
    if (!first || !second) return;
    const [current, other] = alternative ? [second, first] : [first, second];
    this.overlay?.show(current, null, true, other);
    this.point.set(proposalPoint(current));
    this.selected.set(null);
    this.previous.set(other);
    this.result.set(current);
  }

  async analyze(point = this.point(), zoom = false): Promise<void> {
    if (!this.overlay) return;
    const before = this.result();
    this.original.set(null);
    this.clarifyGoal.set(false);
    const moved = point && point.some((x, i) => x !== this.point()?.[i]);
    this.previous.set(null);
    this.point.set(point);
    this.result.set(null);
    this.selected.set(null);
    this.error.set('');
    this.prompt.set('');
    this.confirmAction.set(false);
    this.busy.set(true);
    try {
      this.overlay.mark(point);
      const reply = await this.client.analyze(point, this.question());
      if (!reply || this.destroyRef.destroyed) return;
      this.busy.set(false);
      if (reply.status !== 'evaluated') {
        this.prompt.set(reply.message);
        this.confirmAction.set(reply.field === 'action');
        this.clarifyGoal.set(reply.field === 'goal');
        return;
      }
      if (reply.explanation) this.question.set('');
      if (reply.comparison) {
        this.original.set(reply);
        if (reply.comparison.candidate) {
          this.compare(true);
          return;
        }
      }
      this.overlay.show(reply, null, zoom);
      if (moved && before && before.snapshot === reply.snapshot && before.rule_version === reply.rule_version) {
        this.previous.set(before);
      }
      this.result.set(reply);
    } catch (error) {
      this.client.cancel();
      this.busy.set(false);
      this.error.set(error instanceof Error ? error.message : 'Analysis unavailable. Try again.');
    }
  }

  focus(id: CheckId): void {
    const result = this.result();
    if (!result || !result.checks[id].feature_ids.length) return;
    const active = this.selected() === id ? null : id;
    this.selected.set(active);
    this.overlay?.show(result, active, !!active, this.original()?.comparison?.candidate
      ? this.previous() ?? undefined : undefined);
  }

  distance(metres: number | null): string {
    if (metres === null) return 'Unknown';
    return metres > 0 && metres < 0.001 ? '<0.001 m' : metres.toFixed(3) + ' m';
  }

  assets(id: CheckId): string {
    return this.result()?.geojson.features.filter(f => f.properties.check === id &&
      (f.properties.kind === 'buildings' || f.properties.kind === 'underground_utilities'))
      .map(f => f.id.split(':').at(-1)).join(', ') ?? '';
  }
}
