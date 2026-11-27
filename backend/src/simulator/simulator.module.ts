import { Module } from '@nestjs/common';
import { BuildingsModule } from '../buildings/buildings.module.js';
import { TelemetryModule } from '../telemetry/telemetry.module.js';
import { FireScenarioController } from './fire-scenario.controller.js';
import { SimulatorService } from './simulator.service.js';

@Module({
  imports: [BuildingsModule, TelemetryModule],
  controllers: [FireScenarioController],
  providers: [SimulatorService],
  exports: [SimulatorService],
})
export class SimulatorModule {}
