import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { TrafficSnapshot } from '@features/traffic/services/traffic-snapshot';
import type { RecordedTraffic } from './fire-scenario.model';
import { trafficAt } from './fire-scenario.util';
import { createReplaySource } from './traffic-replay-source';

const traffic: RecordedTraffic = {
  version: 1, dt: 1, crosswalks: [[':c0', [[106, 10], [106.0001, 10]], 2.4]],
  signalHeads: [['s1', 106, 10, 90, 'vehicle']],
  snapshots: [
    { time: 0, vehicles: [['a', 'sedan', 0, 10, 0], ['fire_truck', 'fire_truck', 1, 1, 0]], signals: 'G' },
    { time: 1, vehicles: [['a', 'sedan', 2, 10, 0], ['fire_truck', 'fire_truck', 1, 1, 0]], signals: 'r' },
  ],
};

describe('createReplaySource', () => {
  let wall = 0;
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  function listen(scenarioTime: () => number) {
    const source = createReplaySource(traffic, scenarioTime, () => wall);
    const messages: TrafficSnapshot[] = [];
    source.onmessage = (event) => messages.push(JSON.parse(event.data) as TrafficSnapshot);
    return { source, messages };
  }

  it('emits a snapshot every 100 ms at the current scenario time', () => {
    const { source, messages } = listen(() => 0.5);
    vi.advanceTimersByTime(250);
    expect(messages).toHaveLength(2);
    expect(messages[0].vehicles[0]).toEqual(trafficAt(traffic, 0.5)[0]);
    expect(messages[0].signals?.[0][5]).toBe('G');
    expect(messages[0].crosswalks).toEqual(traffic.crosswalks);
    source.close();
  });

  it('stops after close', () => {
    const { source, messages } = listen(() => 0);
    vi.advanceTimersByTime(100);
    source.close();
    vi.advanceTimersByTime(1000);
    expect(messages).toHaveLength(1);
  });

  it('stamps snapshots with wall-clock seconds so the renderer interpolates over 100 ms at any speed', () => {
    const { source, messages } = listen(() => 0);
    wall = 1000;
    vi.advanceTimersByTime(100);
    wall = 1100;
    vi.advanceTimersByTime(100);
    expect(messages[1].time - messages[0].time).toBeCloseTo(0.1);
    source.close();
  });

  it('flashes the fire truck lights every half second', () => {
    const { source, messages } = listen(() => 0);
    wall = 200;
    vi.advanceTimersByTime(100);
    wall = 700;
    vi.advanceTimersByTime(100);
    const truckKind = (snapshot: TrafficSnapshot) => snapshot.vehicles.find((v) => v[0] === 'fire_truck')![1];
    expect(truckKind(messages[0])).toBe('fire_truck');
    expect(truckKind(messages[1])).toBe('fire_truck_lit');
    source.close();
  });
});
