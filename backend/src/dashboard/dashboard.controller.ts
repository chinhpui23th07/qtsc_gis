import { Controller, Get, type MessageEvent, Sse } from '@nestjs/common';
import { interval, map, merge, startWith, throttleTime, type Observable } from 'rxjs';
import type { DashboardSnapshot } from './dashboard.model.js';
import { DashboardService } from './dashboard.service.js';

const PUSH_EVERY_MS = 10_000;

@Controller('dashboard')
export class DashboardController {
  constructor(private readonly dashboard: DashboardService) {}

  /** One snapshot, for a page load or a quick check. */
  @Get()
  current(): DashboardSnapshot {
    return this.dashboard.snapshot();
  }

  /** Server-Sent Events: a snapshot now, every 10 s, and at once (at most twice a second) when an alert starts or ends. */
  @Sse('live')
  live(): Observable<MessageEvent> {
    return merge(
      interval(PUSH_EVERY_MS).pipe(startWith(0)),
      this.dashboard.changes$.pipe(throttleTime(500, undefined, { leading: true, trailing: true })),
    ).pipe(map(() => ({ data: this.dashboard.snapshot() })));
  }
}
