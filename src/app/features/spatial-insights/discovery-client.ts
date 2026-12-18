import { LocalRequest, type Evidence, type Position } from './insight-client';

export type Objective = 'total_gap' | 'corridor_gap';
export const groupNames = {
  spatial_conflict: 'Parking overlaps',
  spatial_gap: 'Tree gaps',
  cross_layer: 'Near routes',
  spatial_anomaly: 'Boundary crossings',
} as const;
export type GroupId = keyof typeof groupNames;
const criteria = {
  spatial_conflict: 'overlap_area', spatial_gap: 'total_gap',
  cross_layer: 'corridor_gap', spatial_anomaly: 'outside_area',
} as const satisfies Record<GroupId, string>;
export const metricNames = {
  overlap_area: 'Overlap', parking_area_in_scope: 'Parking area', overlap_share: 'Share',
  total_gap: 'Total gap', road_length_in_scope: 'Road in area', gap_share: 'Share',
  longest_gap: 'Longest gap', corridor_gap: 'Gap near routes',
  outside_area: 'Outside QTSC', crossing_parts_area: 'Full area of crossing parts',
  outside_share: 'Share outside QTSC',
} as const;

export interface Finding {
  insight_id: string;
  evidence_id: string;
  title: string;
  subject_id: string;
  rank: number;
  priority: 'first_review' | 'subsequent_review';
  metrics: Record<string, { value: number; unit: string }>;
  confidence: string;
  confidence_basis: string;
  limitation: string;
  next_action: string;
  sources: {dataset_id: string; dataset_version: string; feature_ids: string[]}[];
  feature_ids: string[];
}
export interface FindingGroup {
  kind: GroupId;
  criterion: typeof criteria[GroupId];
  status: 'blocked' | 'no_targets' | 'evaluated';
  blockers: string[];
  items: Finding[];
}
export interface ScanOptions {
  objective: Objective;
  tree_radius_m: number;
  corridor_radius_m: number;
  compare_radii: boolean;
}
export const inputLabels = {
  planting_constraints: 'verified planting constraints',
  proposed_location: 'a proposed planting location',
  candidate_sites: 'feasible candidate sites',
  budget: 'a planting budget',
} as const;
type Requirement = keyof typeof inputLabels;
interface SurveyPlan {
  objective: Objective;
  evidence_ids: string[];
  reason: string;
  field_checks: string[];
  required_inputs: {
    evaluate_proposal: Requirement[];
    spatial_optimization: Requirement[];
  };
}
export interface ScanResult {
  schema_version: '1.0';
  request_id: string;
  run_id: string;
  snapshot: string;
  objective: Objective;
  tree_radius_m: number;
  corridor_radius_m: number;
  area_m2: number | null;
  area_blocker: string | null;
  clipped: boolean;
  groups: FindingGroup[];
  survey?: SurveyPlan | null;
  coverage: {routes_total: number; gap_in_corridors_percent: number | null} | null;
  geojson: {type: 'FeatureCollection'; features: Evidence[]};
  sensitivity: {
    objective: Objective;
    rows: {seg_id: string; scores: {tree_radius_m: number; length_m: number; rank: number | null}[]}[];
    comparisons: {explanation: string; changed_segment_ids: string[]}[];
    limitation: string;
  } | null;
}

export function selectionFor(vertices: Position[] | null) {
  if (vertices === null) return { scope: 'whole_site' };
  if (new Set(vertices.map(p => p.join(','))).size < 3) {
    throw new Error('Choose at least three different points.');
  }
  const ring = vertices.slice();
  if (ring[0][0] !== ring.at(-1)![0] || ring[0][1] !== ring.at(-1)![1]) ring.push(ring[0]);
  return {scope: 'polygon', polygon: {type: 'Polygon', coordinates: [ring]}};
}

export function selectedFeatures(result: ScanResult, item: Finding | null): Evidence[] {
  const ids = new Set(item?.feature_ids);
  const features = result.geojson.features.filter(f => f.id === 'scope' ||
    (item && ids.has(f.id) && f.properties.evidence_id === item.evidence_id));
  if (item && (!ids.size || ids.size !== item.feature_ids.length ||
      features.filter(f => f.id !== 'scope').length !== ids.size)) {
    throw new Error('This evidence is unavailable. Scan again.');
  }
  return features;
}

function checkSurvey(data: ScanResult): void {
  const plan = data.survey;
  if (!plan) return;
  const group = data.groups[0];
  const leaders = group.items.filter(item => item.rank === 1);
  const needs = plan.required_inputs;
  if (plan.objective !== data.objective || group.status !== 'evaluated' ||
      !Array.isArray(plan.evidence_ids) || !leaders.length || leaders.length !== plan.evidence_ids.length ||
      !leaders.every((item, i) => item.evidence_id === plan.evidence_ids[i]) ||
      !plan.reason || !Array.isArray(plan.field_checks) || !plan.field_checks.length ||
      ![needs?.evaluate_proposal, needs?.spatial_optimization].every(keys =>
        Array.isArray(keys) && keys.length && keys.every(key => Object.hasOwn(inputLabels, key)))) {
    throw new Error('Survey priorities do not match this scan. Try again.');
  }
  for (const item of leaders) selectedFeatures(data, item);
}

interface AreaAnswer {
  request_id: string;
  run_id: string;
  evidence_id: string | null;
  status: 'explanation' | 'clarify' | 'unchanged' | 'recalculated';
  message: string;
  scan: ScanResult | null;
}

export class DiscoveryClient extends LocalRequest {
  async scan(vertices: Position[] | null, options: ScanOptions): Promise<ScanResult | null> {
    const data = await this.post<ScanResult>('discover', {
      selection: selectionFor(vertices), ...options, include_boundary_checks: true,
    });
    return data ? this.validate(data, options) : null;
  }

  async ask(result: ScanResult, item: Finding | null, question: string): Promise<AreaAnswer | null> {
    const evidence_id = item?.evidence_id ?? null;
    const answer = await this.post<AreaAnswer>('discover/follow-up', {
      run_id: result.run_id, evidence_id, question,
    });
    if (!answer) return null;
    if (answer.run_id !== result.run_id || answer.evidence_id !== evidence_id ||
        !['explanation', 'clarify', 'unchanged', 'recalculated'].includes(answer.status) ||
        !answer.message || (answer.status === 'explanation' && !item) ||
        (answer.status === 'recalculated') !== !!answer.scan) {
      throw new Error('Unexpected follow-up response. Scan again.');
    }
    const scan = answer.scan;
    if (scan) {
      const treeChanged = scan.tree_radius_m !== result.tree_radius_m;
      const corridorChanged = scan.corridor_radius_m !== result.corridor_radius_m;
      if (scan.request_id !== answer.request_id || scan.run_id === result.run_id ||
          scan.snapshot !== result.snapshot || scan.area_m2 !== result.area_m2 ||
          scan.clipped !== result.clipped || treeChanged === corridorChanged ||
          ![10, 15, 20].includes(scan.tree_radius_m) || ![5, 10, 15, 20].includes(scan.corridor_radius_m)) {
        throw new Error('Unexpected comparison. Scan again.');
      }
      this.validate(scan, {objective: result.objective, tree_radius_m: scan.tree_radius_m,
        corridor_radius_m: scan.corridor_radius_m, compare_radii: false});
    }
    return answer;
  }

  private validate(data: ScanResult, options: ScanOptions): ScanResult {
    if (data.schema_version !== '1.0' || !data.run_id || data.objective !== options.objective ||
        data.tree_radius_m !== options.tree_radius_m ||
        data.corridor_radius_m !== options.corridor_radius_m ||
        !Array.isArray(data.groups) || data.groups.length !== Object.keys(criteria).length ||
        new Set(data.groups.map(g => g.kind)).size !== data.groups.length ||
        data.groups[0].criterion !== options.objective ||
        !data.groups.every(g => Object.hasOwn(groupNames, g.kind) && g.criterion === criteria[g.kind] &&
          Array.isArray(g.items) &&
          g.items.every(item => Number.isFinite(item.metrics?.[g.criterion]?.value) &&
            Array.isArray(item.feature_ids) && item.feature_ids.length > 0)) ||
        data.geojson?.type !== 'FeatureCollection' || !Array.isArray(data.geojson.features) ||
        new Set(data.geojson.features.map(f => f.id)).size !== data.geojson.features.length ||
        (data.area_m2 === null ? data.geojson.features.length !== 0 :
          !data.geojson.features.some(f => f.id === 'scope' && f.properties.kind === 'boundary')) ||
        (data.sensitivity && (!options.compare_radii || data.sensitivity.objective !== options.objective))) {
      throw new Error('Unexpected discovery response. Try again.');
    }
    checkSurvey(data);
    return data;
  }
}
