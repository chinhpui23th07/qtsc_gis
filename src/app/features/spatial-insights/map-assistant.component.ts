import { ChangeDetectionStrategy, Component, DestroyRef, inject, input, output, signal } from '@angular/core';
import { LocalRequest } from './insight-client';
import type { EnergyView } from './energy-client';

const actions = {
  scan_routes: 'Scan QTSC near walking routes', scan_gaps: 'Scan QTSC for tree gaps',
  parking: 'Check QTSC parking overlaps', boundary: 'Check QTSC boundary crossings',
  pole: 'Open utility pole checks', nearby: 'Find a nearby alternative',
  explain_pole: 'Explain selected point', explain_rank: 'Explain selected finding',
  trees: 'Open tree planning', energy: 'Open Energy & Carbon · All QTSC', none: '',
} as const;
type Action = keyof typeof actions;
const statuses = {
  answerable: 'General answer', ready_for_tool: 'Ready for review', needs_input: 'Input needed',
  ambiguous: 'Please clarify', data_gap: 'Missing data', access_denied: 'Access unavailable',
  unsupported: 'Unsupported request',
} as const;
const tasks = {
  discover_insights: 'Discover Insights', evaluate_proposal: 'Evaluate Proposal',
  spatial_optimization: 'Spatial Optimization',
} as const;
export interface MapSuggestion {
  action: Action;
  tree_count?: number | null;
  energy_view?: EnergyView | null;
}
interface Turn extends MapSuggestion {
  question: string; message: string; model: string;
  category: 'general' | 'out_of_scope' | 'gis';
  task: keyof typeof tasks | null;
  status: keyof typeof statuses;
}

function validView(answer: Omit<Turn, 'question'>): boolean {
  const view = answer.energy_view;
  if (answer.action !== 'energy') return view == null;
  return !!view && answer.task === 'discover_insights' && answer.status === 'ready_for_tool' &&
    answer.tree_count == null && ['energy', 'co2'].includes(view.metric) &&
    ['all', 'alerts', 'high', 'warning', 'normal'].includes(view.level) &&
    (view.top === null || (Number.isInteger(view.top) && view.top >= 1 && view.top <= 100)) &&
    (view.building_id === null || (typeof view.building_id === 'string' && /^B[0-9]{3}$/.test(view.building_id)
      && view.level === 'all' && view.top === null));
}

class AssistantClient extends LocalRequest {
  async send(question: string, turns: Turn[], has_point: boolean, has_finding: boolean): Promise<Turn | null> {
    const history = turns.slice(-3).map(({question, message}) => ({question, message}));
    const answer = await this.post<Omit<Turn, 'question'> & {request_id: string}>(
      'assistant', {question, history, has_point, has_finding});
    if (!answer) return null;
    if (!validView(answer) || !Object.hasOwn(actions, answer.action) || !Object.hasOwn(statuses, answer.status) ||
        !['general', 'out_of_scope', 'gis'].includes(answer.category) ||
        (answer.task !== null && !Object.hasOwn(tasks, answer.task)) ||
        (answer.action !== 'none' && (answer.category !== 'gis' || !answer.task ||
          !['ready_for_tool', 'needs_input'].includes(answer.status))) ||
        (answer.action === 'trees' && (!Number.isInteger(answer.tree_count) ||
          (answer.tree_count ?? 0) < 1 || (answer.tree_count ?? 0) > 9999)) ||
        typeof answer.message !== 'string' ||
        !answer.message.trim() || typeof answer.model !== 'string' || !answer.model.trim()) {
      throw new Error('Unexpected assistant reply. Please try again.');
    }
    const {message, action, model, category, status, task, tree_count} = answer;
    const turn = {question, message, action, model, category, status, task, tree_count};
    return answer.energy_view ? {...turn, energy_view: answer.energy_view} : turn;
  }
}

@Component({
  selector: 'app-map-assistant', standalone: true, changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './map-assistant.component.html', styleUrl: './map-assistant.component.scss',
})
export class MapAssistantComponent {
  readonly ready = input(false);
  readonly hasPoint = input(false);
  readonly hasFinding = input(false);
  readonly requested = output<MapSuggestion>();
  readonly actions = actions;
  readonly tasks = tasks;
  readonly statuses = statuses;
  readonly samples = [
    'Which streets have tree gaps near walking routes?',
    'Which buildings have high CO₂ emissions?',
    'How much electricity does B137 use?',
    'How can I check a utility pole location?',
    'Where can I plant 30 trees to improve shade?',
  ];
  readonly turns = signal<Turn[]>([]);
  readonly draft = signal('');
  readonly busy = signal(false);
  readonly error = signal('');
  private readonly client = new AssistantClient();
  private revision = 0;

  constructor() {
    inject(DestroyRef).onDestroy(() => this.cancel());
  }

  cancel(): void {
    this.revision++;
    this.client.cancel();
    this.busy.set(false);
  }

  clear(): void {
    this.cancel();
    this.draft.set('');
    this.turns.set([]);
    this.error.set('');
  }

  async send(): Promise<void> {
    const question = this.draft().trim();
    if (!question || this.busy()) return;
    const revision = ++this.revision;
    this.busy.set(true);
    this.error.set('');
    try {
      const turn = await this.client.send(question, this.turns(), this.hasPoint(), this.hasFinding());
      if (!turn || revision !== this.revision) return;
      this.turns.set([...this.turns(), turn].slice(-4));
      this.draft.set('');
    } catch (error) {
      if (revision === this.revision) {
        this.error.set(error instanceof Error ? error.message : 'Assistant unavailable.');
      }
    } finally {
      if (revision === this.revision) this.busy.set(false);
    }
  }
}
