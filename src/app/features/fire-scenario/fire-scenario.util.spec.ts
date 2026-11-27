import { describe, expect, it } from 'vitest';
import type { FireScenario, RecordedTraffic, ScenarioFloor } from './fire-scenario.model';
import { countdown, floorStateAt, parseScenario, signalsAt, trafficAt, truckAt } from './fire-scenario.util';

const floor: ScenarioFloor = {
  id: 'F04', label: 'Floor 4', use: 'office', z: [11.5, 14.7], fireLoad: 420,
  changes: [[100, 'smoke'], [200, 'ignited'], [900, 'extinguishing'], [1000, 'out']],
};

const traffic: RecordedTraffic = {
  version: 1, dt: 1, crosswalks: [],
  signalHeads: [['s1', 106, 10, 90, 'vehicle'], ['s2', 106.1, 10.1, 270, 'pedestrian']],
  snapshots: [
    { time: 0, vehicles: [['a', 'sedan', 0, 10, 350]], signals: 'Gr' },
    { time: 1, vehicles: [['a', 'sedan', 2, 12, 10], ['b', 'suv', 5, 5, 90]], signals: 'yr' },
  ],
};

describe('floorStateAt', () => {
  it('is normal before the first change', () => expect(floorStateAt(floor, 50)).toBe('normal'));
  it('takes a state exactly at its change time', () => expect(floorStateAt(floor, 200)).toBe('ignited'));
  it('stays out after the last change', () => expect(floorStateAt(floor, 5000)).toBe('out'));
});

describe('trafficAt', () => {
  it('interpolates the position linearly', () => {
    const [a] = trafficAt(traffic, 0.5);
    expect(a[2]).toBeCloseTo(1);
    expect(a[3]).toBeCloseTo(11);
  });

  it('turns the short way round through north', () => {
    expect(trafficAt(traffic, 0.5)[0][4]).toBeCloseTo(0);
  });

  it('clamps to the recorded range', () => {
    expect(trafficAt(traffic, -5)).toEqual(traffic.snapshots[0].vehicles);
    expect(trafficAt(traffic, 99)).toEqual(traffic.snapshots[1].vehicles);
  });

  it('shows a vehicle that only exists in the later snapshot where it is', () => {
    expect(trafficAt(traffic, 0.5).find((v) => v[0] === 'b')).toEqual(['b', 'suv', 5, 5, 90]);
  });
});

describe('signalsAt', () => {
  it('rebuilds heads with the state of the snapshot at or before t', () => {
    expect(signalsAt(traffic, 0.9)).toEqual([
      ['s1', 106, 10, 90, 'vehicle', 'G'], ['s2', 106.1, 10.1, 270, 'pedestrian', 'r'],
    ]);
    expect(signalsAt(traffic, 1)[0][5]).toBe('y');
  });
});

describe('countdown', () => {
  const scenario = { truck: { arrivalS: 700 } } as FireScenario;
  it('counts down to the arrival', () => expect(countdown(scenario, 640)).toBe(60));
  it('is null once the truck has arrived', () => expect(countdown(scenario, 700)).toBeNull());
});

describe('parseScenario', () => {
  it('rejects another version', () => expect(() => parseScenario({ version: 2 })).toThrow('Invalid fire scenario'));
  it('rejects a file without floors', () => expect(() => parseScenario({ version: 1, truck: {}, events: [] })).toThrow('Invalid fire scenario'));
});

describe('truckAt', () => {
  const withTruck: RecordedTraffic = {
    ...traffic,
    snapshots: [
      { time: 0, vehicles: [['a', 'sedan', 0, 10, 0]], signals: 'Gr' },
      { time: 1, vehicles: [['fire_truck', 'fire_truck', 106.6, 10.85, 45]], signals: 'Gr' },
    ],
  };
  it('is null before the truck is on the map', () => expect(truckAt(withTruck, 0)).toBeNull());
  it('finds the truck once it is in the traffic', () => expect(truckAt(withTruck, 1)?.[2]).toBe(106.6));
});
