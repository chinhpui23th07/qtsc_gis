import { LocalRequest, type Evidence } from './insight-client';

export const methods = {
  branch_and_bound: 'Solver',
  greedy: 'Greedy',
  random: 'Random',
} as const;
type Method = keyof typeof methods;

export interface TreeLayout {
  method: Method;
  placed: number;
  ids: string[];
  added_m2: number | null;
  after_m2: number | null;
}

export interface TreeSite extends Evidence {
  geometry: Extract<Evidence['geometry'], {type: 'Point'}>;
  properties: {kind: 'tree'; segment: string; added_m2: number; nearest_m: number};
}

export interface TreeComparison {
  status: 'compared';
  solver_status: 'optimal' | 'feasible' | 'unconfirmed' | 'infeasible' | 'insufficient_candidates';
  run_id: string;
  request_id: string;
  instant: string;
  stamp: string;
  versions: Record<string, string>;
  requested: number;
  eligible: number;
  witness_size: number;
  spacing_m: number;
  seed: number;
  before_m2: number;
  sidewalk_m2: number;
  upper_m2: number | null;
  best_methods: Method[];
  layouts: TreeLayout[];
  geojson: {type: 'FeatureCollection'; features: Evidence[]};
  notice: string;
}
export interface TreeNotice {
  request_id: string;
  status: 'needs_input' | 'unsupported' | 'data_gap';
  field: string | null;
  message: string;
}
export type Answer = {field: string; answer: string};

export function sitesFor(data: TreeComparison, row: TreeLayout): TreeSite[] {
  const items = new Map(data.geojson.features.map(f => [f.id, f]));
  return row.ids.map(id => {
    const site = items.get(id) as TreeSite | undefined;
    if (!site || site.geometry.type !== 'Point' || site.properties.kind !== 'tree' ||
        !Number.isFinite(site.properties.added_m2) || site.properties.added_m2 < 0 ||
        !Number.isFinite(site.properties.nearest_m) || !site.geometry.coordinates.every(Number.isFinite)) {
      throw new Error('Missing tree location. Compare again.');
    }
    const shade = items.get(id + '-shade');
    if ((site.properties.added_m2 > 0) !== !!shade ||
        (shade && (shade.properties.target_id !== id || shade.properties.kind !== 'added_shade' ||
          !['Polygon', 'MultiPolygon'].includes(shade.geometry.type)))) {
      throw new Error('Tree shade evidence is inconsistent. Compare again.');
    }
    return site;
  });
}

function valid(data: TreeComparison): boolean {
  if (!data.stamp || !data.instant || !data.run_id || !Number.isInteger(data.requested) || data.requested < 1 ||
      data.geojson?.type !== 'FeatureCollection' || !Array.isArray(data.geojson.features) ||
      new Set(data.geojson.features.map(f => f.id)).size !== data.geojson.features.length ||
      data.layouts?.length !== 3 || new Set(data.layouts.map(row => row.method)).size !== 3) return false;
  return data.layouts.every(row => {
    if (!Object.hasOwn(methods, row.method)) return false;
    if (row.added_m2 === null) return !row.ids.length && row.after_m2 === null && row.placed < data.requested;
    const sites = sitesFor(data, row);
    const sum = sites.reduce((total, f) => total + f.properties.added_m2, 0);
    return row.placed === data.requested && sites.length === data.requested &&
      new Set(row.ids).size === data.requested && row.after_m2 !== null &&
      Math.abs(row.after_m2 - data.before_m2 - row.added_m2) < 1e-6 && Math.abs(sum - row.added_m2) < 1e-6;
  });
}

export class TreeClient extends LocalRequest {
  async optimize(question: string, answers: Answer[]) {
    const reply = await this.post<TreeComparison | TreeNotice>('trees/optimize', {question, answers});
    if (!reply) return null;
    if (reply.status === 'compared' ? !valid(reply) :
        !['needs_input', 'unsupported', 'data_gap'].includes(reply.status) || !reply.message) {
      throw new Error('Unexpected tree comparison. Try again.');
    }
    return reply;
  }

  async verify({stamp, instant}: TreeComparison): Promise<boolean> {
    const reply = await this.post<{request_id: string; stamp: string; instant: string}>(
      'trees/verify', {stamp, instant},
    );
    if (!reply) return false;
    if (reply.stamp !== stamp || reply.instant !== instant) throw new Error('Tree inputs changed. Compare again.');
    return true;
  }
}
