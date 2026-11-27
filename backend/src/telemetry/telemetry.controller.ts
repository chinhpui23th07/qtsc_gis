import { Controller, Get, Param } from '@nestjs/common';
import { BuildingsService } from '../buildings/buildings.service.js';
import type { Reading } from './reading.model.js';
import { TelemetryService } from './telemetry.service.js';

@Controller('buildings/:id/telemetry')
export class TelemetryController {
  constructor(
    private readonly buildings: BuildingsService,
    private readonly telemetry: TelemetryService,
  ) {}

  /** Latest value of each device in the building. */
  @Get()
  latest(@Param('id') id: string): Reading[] {
    this.buildings.findOne(id); // 404 for unknown buildings
    return this.telemetry.latest(id);
  }

  /** Every reading of the last hour. */
  @Get('history')
  history(@Param('id') id: string): Reading[] {
    this.buildings.findOne(id);
    return this.telemetry.recent(id);
  }
}
