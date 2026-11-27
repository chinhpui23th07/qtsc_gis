import { Injectable, NotFoundException } from '@nestjs/common';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { estimateBuilding } from './building-estimates.js';
import type { Building } from './building.model.js';

// shortcut: reads the web app's JSON files (npm scripts run from backend/), move to PostGIS in step 4.
const REPO_ROOT = resolve(process.cwd(), '..');
const NAMES_FILE = resolve(REPO_ROOT, 'public/traffic/building-destinations.json');
const COORDS_FILE = resolve(REPO_ROOT, 'simulation/buildings.json');

const readJson = <T>(file: string): T => JSON.parse(readFileSync(file, 'utf8')) as T;

@Injectable()
export class BuildingsService {
  private readonly buildings: Building[];

  constructor() {
    // Named list (31) gives the scope and real names; the SUMO file gives coordinates.
    const names = readJson<{ id: string; name: string }[]>(NAMES_FILE);
    const coords = new Map(
      readJson<{ id: string; lat: number; lon: number }[]>(COORDS_FILE).map((b) => [b.id, b]),
    );
    this.buildings = names.map(({ id, name }) => {
      const point = coords.get(id);
      if (!point) throw new Error(`Building ${id} has no coordinates in ${COORDS_FILE}`);
      return estimateBuilding({ id, name, lat: point.lat, lon: point.lon });
    });
  }

  findAll(): Building[] {
    return this.buildings;
  }

  findOne(id: string): Building {
    const building = this.buildings.find((b) => b.id === id);
    if (!building) throw new NotFoundException(`Building ${id} not found`);
    return building;
  }
}
