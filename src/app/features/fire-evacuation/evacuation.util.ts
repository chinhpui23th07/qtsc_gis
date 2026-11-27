import type { EvacuationData, PersonRow, PersonState } from './evacuation.model';

const QUEUE_RING_M = 1.5;
const GOLDEN_ANGLE = 2.399963;

function gone(row: PersonRow, t: number): boolean {
  const [, , , , , , leaveS, outS] = row;
  return (leaveS !== null && t >= leaveS) || (outS !== null && t >= outS);
}

function movingAt(row: PersonRow, door: [number, number], t: number, index: number): { x: number; y: number; state: PersonState } {
  const [, x, y, , startS, doorS] = row;
  if (t < startS || doorS === null) return { x, y, state: 'waiting' };
  if (t < doorS) {
    const f = (t - startS) / (doorS - startS);
    return { x: x + (door[0] - x) * f, y: y + (door[1] - y) * f, state: 'walking' };
  }
  const angle = index * GOLDEN_ANGLE;
  return { x: door[0] + QUEUE_RING_M * Math.cos(angle), y: door[1] + QUEUE_RING_M * Math.sin(angle), state: 'queued' };
}

/** Where a person is drawn at scenario time t, or null once they have left the floor. */
export function personAt(row: PersonRow, door: [number, number], t: number, index: number): { x: number; y: number; state: PersonState } | null {
  if (gone(row, t)) return null;
  const trapS = row[9];
  if (row[8] && trapS !== null && t >= trapS) return { ...movingAt(row, door, trapS, index), state: 'trapped' };
  return movingAt(row, door, t, index);
}

function isTrapped(row: PersonRow, t: number): boolean {
  return !!row[8] && row[9] !== null && t >= row[9] && (row[7] === null || t < row[7]);
}

export function floorCounts(data: EvacuationData, t: number): Record<string, { inside: number; trapped: number }> {
  const counts = Object.fromEntries(data.floors.map((f) => [f.id, { inside: 0, trapped: 0 }]));
  for (const row of data.people) {
    if (gone(row, t)) continue;
    const entry = counts[data.floors[row[0]].id];
    entry.inside++;
    if (isTrapped(row, t)) entry.trapped++;
  }
  return counts;
}

export function totals(data: EvacuationData, t: number): { people: number; inside: number; trapped: number; out: number } {
  let out = 0;
  let trapped = 0;
  for (const row of data.people) {
    if (row[7] !== null && t >= row[7]) out++;
    else if (isTrapped(row, t)) trapped++;
  }
  return { people: data.people.length, inside: data.people.length - out, trapped, out };
}

export function stairSmoked(data: EvacuationData, stair: string, floorId: string, t: number): boolean {
  const from = data.stairs.find((s) => s.id === stair)?.smokeFrom[floorId];
  return from !== null && from !== undefined && t >= from;
}

export function parseEvacuation(json: unknown): EvacuationData {
  const data = json as Partial<EvacuationData> | null;
  if (!data || data.version !== 1 || !Array.isArray(data.floors) || !Array.isArray(data.people) || !Array.isArray(data.stairs)) {
    throw new Error('Invalid evacuation data');
  }
  return data as EvacuationData;
}
