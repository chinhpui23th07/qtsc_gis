import { Module } from '@nestjs/common';
import { BuildingsModule } from '../buildings/buildings.module.js';
import { TelemetryModule } from '../telemetry/telemetry.module.js';
import { DashboardController } from './dashboard.controller.js';
import { DashboardService } from './dashboard.service.js';

@Module({
  imports: [BuildingsModule, TelemetryModule],
  controllers: [DashboardController],
  providers: [DashboardService],
})
export class DashboardModule {}
