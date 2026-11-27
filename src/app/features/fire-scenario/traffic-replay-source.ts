import type { SnapshotSource, TrafficSnapshot } from '@features/traffic/services/traffic-snapshot';
import type { RecordedTraffic } from './fire-scenario.model';
import { signalsAt, trafficAt } from './fire-scenario.util';

const EMIT_MS = 100;
const FLASH_MS = 1000;

/**
 * Feeds recorded SUMO traffic to LiveTrafficService as if it were the live stream. Positions follow the
 * scenario clock; `time` is wall-clock seconds, so the renderer's own 100 ms interpolation stays smooth at
 * any playback speed and while paused.
 */
export function createReplaySource(
  traffic: RecordedTraffic,
  scenarioTime: () => number,
  now: () => number = () => performance.now(),
): SnapshotSource {
  const source: SnapshotSource = {
    onmessage: null,
    close: () => clearInterval(timer),
  };
  const timer = setInterval(() => {
    const t = scenarioTime();
    const lit = now() % FLASH_MS >= FLASH_MS / 2;
    const snapshot: TrafficSnapshot = {
      time: now() / 1000,
      vehicles: trafficAt(traffic, t).map((v) => (lit && v[1] === 'fire_truck' ? [v[0], 'fire_truck_lit', v[2], v[3], v[4]] : v)),
      signals: signalsAt(traffic, t),
      crosswalks: traffic.crosswalks,
    };
    source.onmessage?.(new MessageEvent('message', { data: JSON.stringify(snapshot) }));
  }, EMIT_MS);
  return source;
}
