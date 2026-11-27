import { describe, expect, it } from 'vitest';
import type { EvacuationData, PersonRow } from './evacuation.model';
import { floorCounts, parseEvacuation, personAt, stairSmoked, totals } from './evacuation.util';

// [floor, x, y, stair, start, door, leave, out, trapped, trapS]
const walker: PersonRow = [0, 0, 0, 'W', 100, 110, 130, 200, 0, null];
const trappedRow: PersonRow = [0, 10, 0, 'E', 100, null, null, 900, 1, 105];
const DOOR: [number, number] = [10, 0];

const data: EvacuationData = {
  version: 1,
  meta: { generatedAt: '', assumptions: [], totals: { people: 2, trappedPeak: 1, allOutS: 900 } },
  floors: [{ id: 'F04', label: 'Floor 4', outline: [], walls: [], cores: [], occupants: 2 }],
  stairs: [{ id: 'W', smokeFrom: { F04: 300 } }, { id: 'E', smokeFrom: { F04: null } }],
  people: [walker, trappedRow],
};

describe('personAt', () => {
  it('waits at its desk before reacting', () => expect(personAt(walker, DOOR, 50, 0)).toEqual({ x: 0, y: 0, state: 'waiting' }));
  it('walks straight to the stair door', () => {
    const p = personAt(walker, DOOR, 105, 0)!;
    expect(p.state).toBe('walking');
    expect(p.x).toBeCloseTo(5);
  });
  it('queues on a ring around the door', () => {
    const p = personAt(walker, DOOR, 120, 3)!;
    expect(p.state).toBe('queued');
    expect(Math.hypot(p.x - 10, p.y)).toBeCloseTo(1.5);
  });
  it('is gone once in the stair', () => expect(personAt(walker, DOOR, 130, 0)).toBeNull());
  it('stays where it was trapped until rescued', () => {
    const at = personAt(trappedRow, DOOR, 500, 0)!;
    expect(at.state).toBe('trapped');
    expect(at).toEqual(personAt(trappedRow, DOOR, 800, 0));
    expect(personAt(trappedRow, DOOR, 900, 0)).toBeNull();
  });
});

describe('floorCounts / totals', () => {
  it('counts people on the floor and the trapped', () => {
    expect(floorCounts(data, 50)['F04']).toEqual({ inside: 2, trapped: 0 });
    expect(floorCounts(data, 150)['F04']).toEqual({ inside: 1, trapped: 1 });
    expect(totals(data, 150)).toEqual({ people: 2, inside: 2, trapped: 1, out: 0 });
    expect(totals(data, 950)).toEqual({ people: 2, inside: 0, trapped: 0, out: 2 });
  });
  it('gives the same answer when time goes backwards', () => {
    floorCounts(data, 500);
    expect(floorCounts(data, 100)).toEqual(floorCounts(data, 100));
    expect(totals(data, 100)).toEqual({ people: 2, inside: 2, trapped: 0, out: 0 });
  });
});

describe('stairSmoked', () => {
  it('turns on at smokeFrom, never when null', () => {
    expect(stairSmoked(data, 'W', 'F04', 299)).toBe(false);
    expect(stairSmoked(data, 'W', 'F04', 300)).toBe(true);
    expect(stairSmoked(data, 'E', 'F04', 9999)).toBe(false);
  });
});

describe('parseEvacuation', () => {
  it('rejects another version', () => expect(() => parseEvacuation({ version: 2 })).toThrow('Invalid evacuation data'));
});
