import { Body, Controller, HttpCode, Put } from '@nestjs/common';
import { BuildingsService } from '../buildings/buildings.service.js';
import { parseFireScenario } from './fire-scenario.js';
import { SimulatorService } from './simulator.service.js';

@Controller('scenarios')
export class FireScenarioController {
  constructor(
    private readonly buildings: BuildingsService,
    private readonly simulator: SimulatorService,
  ) {}

  /** The web fire panel reports its scenario clock here; the simulator heats that building's detector. */
  @Put('fire')
  @HttpCode(204)
  fire(@Body() body: unknown): void {
    const scenario = parseFireScenario(body);
    this.buildings.findOne(scenario.buildingId); // 404 for unknown buildings
    this.simulator.setFireScenario(scenario);
  }
}
