import { Controller, Get, Param } from '@nestjs/common';
import type { Building } from './building.model.js';
import { BuildingsService } from './buildings.service.js';

@Controller('buildings')
export class BuildingsController {
  constructor(private readonly buildingsService: BuildingsService) {}

  @Get()
  findAll(): Building[] {
    return this.buildingsService.findAll();
  }

  @Get(':id')
  findOne(@Param('id') id: string): Building {
    return this.buildingsService.findOne(id);
  }
}
