/** B03 uses WGS84 throughout the web contract. All distances are in metres. */
export type Position = [number, number];
export const checks = ['site', 'utility_2d', 'building_2d', 'clearance_3d'] as const;
export type CheckId = typeof checks[number];
export interface Check {
  status: 'pass' | 'fail' | 'review' | 'unknown';
  reason: string;
  nearest_m: number | null;
  threshold_m: number | null;
  feature_ids: string[];
}
export type Shape =
  | { type: 'Point'; coordinates: Position }
  | { type: 'LineString'; coordinates: Position[] }
  | { type: 'Polygon'; coordinates: Position[][] }
  | { type: 'MultiPolygon'; coordinates: Position[][][] };

export interface Evidence {
  id: string;
  geometry: Shape;
  properties: {
    kind: string;
    evidence_id?: string;
    check?: CheckId;
    target_id?: string;
    source_id?: string;
    dataset_version?: string;
  };
}
export interface Analysis {
  status: 'evaluated';
  request_id: string;
  run_id: string;
  snapshot: string;
  rule_version: string;
  notice: string;
  explanation?: string;
  comparison?: {
    status: 'found' | 'blocked' | 'no_candidate';
    message: string;
    radius_m: number;
    step_m: number;
    sampled: number;
    shift_m: number | null;
    candidate: Analysis | null;
  } | null;
  checks: Record<CheckId, Check>;
  geojson: {type: 'FeatureCollection'; features: Evidence[]};
}
export type Reply = Analysis | {
  status: 'needs_input' | 'unsupported';
  field?: 'point' | 'action' | 'goal';
  message: string;
  request_id: string;
};

export function proposalPoint(result: Analysis): Position {
  const geometry = result.geojson.features.find(feature => feature.id === 'proposal')?.geometry;
  if (geometry?.type !== 'Point') throw new Error('The proposal point is missing.');
  return geometry.coordinates;
}

export function evidenceFor(result: Analysis, selected: CheckId | null): Evidence[] {
  const ids = selected && new Set(result.checks[selected].feature_ids);
  return result.geojson.features.filter(f => !ids || f.id === 'proposal' || ids.has(f.id));
}

// ArcGIS uses clockwise exteriors. The API emits counterclockwise GeoJSON exteriors.
export function arcgisRings(shape: Extract<Shape, {type: 'Polygon' | 'MultiPolygon'}>): Position[][] {
  const rings = shape.type === 'Polygon' ? shape.coordinates : shape.coordinates.flat();
  return rings.map(ring => [...ring].reverse());
}

export class LocalRequest {
  private sequence = 0;
  private controller?: AbortController;

  cancel(): void {
    this.sequence++;
    this.controller?.abort();
    this.controller = undefined;
  }

  protected async post<T extends {request_id: string}>(
    endpoint: 'analyze' | 'discover' | 'discover/energy' | 'discover/follow-up' | 'trees/optimize' | 'trees/verify' | 'assistant', payload: object,
  ): Promise<T | null> {
    this.cancel();
    const sequence = this.sequence;
    const prefix = endpoint === 'assistant' ? 'chat-' : endpoint === 'analyze' ? 'pole-' :
      endpoint.startsWith('trees/') ? 'trees-' : 'area-';
    const request_id = prefix + sequence;
    const controller = this.controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), endpoint === 'trees/optimize' ? 60000 :
      endpoint === 'assistant' ? 47000 : 15000);
    try {
      const response = await fetch('http://127.0.0.1:8000/' + endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({ ...payload, request_id }),
      });
      if (!response.ok) {
        if (endpoint === 'assistant') {
          const {detail} = await response.json().catch(() => ({}));
          const errors = new Map([
            ['private_text', 'Remove sensitive details and map identifiers, or clear the chat.'],
            ['not_configured', 'The server needs an OpenRouter key.'],
            ['invalid_key', 'OpenRouter rejected the server key.'],
            ['quota', 'The provider quota is exhausted.'],
            ['access_denied', 'OpenRouter denied access to the selected provider.'],
            ['rate_limit', 'The free model is busy or rate limited. Try later.'],
            ['timeout', 'The model timed out. Try again.'],
            ['unreachable', 'The server could not reach OpenRouter.'],
            ['invalid_answer', 'The model did not return a usable answer. Try rephrasing.'],
          ]);
          throw new Error(errors.get(detail) ?? 'The AI assistant is unavailable. Try again later.');
        }
        if (endpoint === 'discover/energy') {
          throw new Error(response.status === 422 ? 'Check the area. Draw a shape without crossing edges.' :
            'Building data or access could not be verified. Check the local service and retry.');
        }
        if (endpoint.startsWith('trees/')) {
          if (response.status === 409) throw new Error('Tree data or access changed. Compare again.');
          throw new Error(response.status === 422 ? 'Check your tree question or answer and try again.'
            : 'The service could not verify the tree data. Check local access and try again.');
        }
        if (endpoint === 'discover/follow-up') {
          throw new Error(response.status === 409
            ? 'This scan is unavailable or its access has changed. Scan again.'
            : 'Unable to verify this scan. Scan again.');
        }
        throw new Error(response.status === 422
          ? (endpoint === 'discover' ? 'Check the area. Draw a closed shape without crossing edges.'
            : 'Check the question and select a valid map point.')
          : 'The analysis service could not load the demo data.');
      }
      const result: T = await response.json();
      if (sequence !== this.sequence) return null;
      if (result?.request_id !== request_id) throw new Error('Unexpected response ID. Try again.');
      return result;
    } catch (error) {
      if (sequence !== this.sequence) return null;
      if (controller.signal.aborted) throw new Error('Analysis timed out. Try again.');
      if (error instanceof TypeError) throw new Error('Cannot reach the local analysis service on port 8000.');
      throw error;
    } finally {
      clearTimeout(timer);
      if (sequence === this.sequence) this.controller = undefined;
    }
  }
}

export class InsightClient extends LocalRequest {
  async analyze(point: Position | null, question: string): Promise<Reply | null> {
    const result = await this.post<Reply>('analyze', {
      ...(question.trim() ? { question: question.trim() } : { action: 'evaluate_utility_pole' }),
      ...(point ? { point: { type: 'Point', coordinates: point } } : {}),
    });
    if (!result) return null;
    if (!['evaluated', 'needs_input', 'unsupported'].includes(result.status) ||
        (result.status === 'evaluated' &&
          (!checks.every(id => Array.isArray(result.checks?.[id]?.feature_ids)) ||
           result.geojson?.type !== 'FeatureCollection' || !Array.isArray(result.geojson.features)))) {
      throw new Error('Unexpected analysis response. Try again.');
    }
    if (result.status === 'evaluated' && result.comparison?.status === 'found') {
      const other = result.comparison.candidate;
      if (!other || other.request_id !== result.request_id || other.snapshot !== result.snapshot ||
          other.rule_version !== result.rule_version || other.run_id === result.run_id ||
          !checks.every(key => Array.isArray(other.checks?.[key]?.feature_ids))) {
        throw new Error('The comparison is inconsistent. Try again.');
      }
      proposalPoint(other);
    }
    return result;
  }
}
