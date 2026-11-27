import { spawn, type ChildProcess } from 'node:child_process';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import type { Response } from 'express';

class LiveTrafficFeed {
  private readonly clients = new Set<Response>();
  private worker?: ChildProcess;
  private latest?: string;
  private idleTimer?: ReturnType<typeof setTimeout>;

  subscribe(response: Response): void {
    clearTimeout(this.idleTimer);
    response.status(200).set({
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache, no-transform',
      'X-Accel-Buffering': 'no',
    });
    response.flushHeaders();
    response.write('retry: 4000\n\n');
    this.clients.add(response);
    response.on('close', () => {
      this.clients.delete(response);
      if (!this.clients.size) {
        this.idleTimer = setTimeout(() => this.stop(), 30_000);
        this.idleTimer.unref();
      }
    });
    if (this.latest) response.write(this.latest);
    if (!this.worker) this.start();
  }

  /** Forwards a validated scenario command to SUMO. Returns false when no simulation is running. */
  command(body: unknown): boolean {
    const stdin = this.worker?.stdin;
    const command = parseTrafficCommand(body);
    if (!stdin?.writable || !command) return false;
    stdin.write(JSON.stringify(command) + '\n');
    return true;
  }

  private start(): void {
    const script = join(process.cwd(), 'simulation', 'live_traffic.py');
    const child = spawn(process.env['QTSC_PYTHON'] || 'python3', [script], {
      stdio: ['pipe', 'pipe', 'inherit'],
    });
    this.worker = child;
    const kill = () => child.kill();
    process.once('exit', kill);
    createInterface({ input: child.stdout }).on('line', (line) => {
      if (this.worker !== child || !line.startsWith('{')) return;
      this.latest = `data: ${line}\n\n`;
      for (const client of this.clients) {
        if (!client.writableNeedDrain) client.write(this.latest);
      }
    });
    child.on('error', (error) => console.error('[QTSC traffic]', error.message));
    child.on('close', () => {
      process.off('exit', kill);
      if (this.worker !== child) return;
      this.worker = undefined;
      this.latest = undefined;
      for (const client of this.clients) client.end();
    });
  }

  private stop(): void {
    this.worker?.kill();
    this.worker = undefined;
    this.latest = undefined;
  }
}

type LngLatInput = [number, number];
export type TrafficCommand =
  | { type: 'block'; lon: number; lat: number }
  | { type: 'clear' }
  | { type: 'rush'; factor: number }
  | { type: 'smart'; enabled: boolean }
  | { type: 'route'; id: number; from: LngLatInput; to: LngLatInput }
  | { type: 'route'; id: number; from: LngLatInput; building: string };

/** Validates untrusted request bodies before they reach the SUMO process. */
export function parseTrafficCommand(body: unknown): TrafficCommand | undefined {
  const value = body as Record<string, unknown> | null;
  const finite = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n);
  const point = (p: unknown): p is LngLatInput =>
    Array.isArray(p) && p.length === 2 && finite(p[0]) && finite(p[1]) && Math.abs(p[0]) <= 180 && Math.abs(p[1]) <= 90;
  switch (value?.['type']) {
    case 'block':
      return point([value['lon'], value['lat']]) ? { type: 'block', lon: value['lon'] as number, lat: value['lat'] as number } : undefined;
    case 'clear':
      return { type: 'clear' };
    case 'rush':
      return finite(value['factor']) ? { type: 'rush', factor: Math.min(3, Math.max(1, value['factor'])) } : undefined;
    case 'smart':
      return typeof value['enabled'] === 'boolean' ? { type: 'smart', enabled: value['enabled'] } : undefined;
    case 'route':
      if (!finite(value['id']) || !point(value['from'])) return undefined;
      if (typeof value['building'] === 'string' && /^B\d{1,4}$/.test(value['building'])) {
        return { type: 'route', id: value['id'], from: value['from'], building: value['building'] };
      }
      return point(value['to']) ? { type: 'route', id: value['id'], from: value['from'], to: value['to'] } : undefined;
    default:
      return undefined;
  }
}

// Keep one simulation even when Angular reloads the dev server module.
const host = globalThis as typeof globalThis & { qtscLiveTraffic?: LiveTrafficFeed };
export const liveTrafficFeed = host.qtscLiveTraffic ??= new LiveTrafficFeed();
