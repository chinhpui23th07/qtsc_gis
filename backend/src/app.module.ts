import { Module } from '@nestjs/common';
import { BuildingsModule } from './buildings/buildings.module.js';
import { DashboardModule } from './dashboard/dashboard.module.js';
import { SimulatorModule } from './simulator/simulator.module.js';
import { TelemetryModule } from './telemetry/telemetry.module.js';

@Module({
  imports: [BuildingsModule, TelemetryModule, SimulatorModule, DashboardModule],
})
export class AppModule {}
