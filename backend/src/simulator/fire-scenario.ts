import { BadRequestException } from '@nestjs/common';

/** Scenario clock sent by the web Fire Simulation panel. */
export interface FireScenario {
  buildingId: string;
  floor: string;
  timeS: number;
  extinguishedAtS: number | null;
  active: boolean;
}

const MAX_TIME_S = 86_400;
const isTime = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= MAX_TIME_S;

/** Request body from the browser: untrusted, so every field is checked before it can reach the data. */
export function parseFireScenario(body: unknown): FireScenario {
  const b = (body ?? {}) as Record<string, unknown>;
  const problems: string[] = [];
  if (typeof b['buildingId'] !== 'string' || !/^[A-Z0-9]{1,10}$/.test(b['buildingId'])) problems.push('buildingId');
  if (typeof b['floor'] !== 'string' || !/^[A-Z0-9-]{1,10}$/.test(b['floor'])) problems.push('floor');
  if (!isTime(b['timeS'])) problems.push(`timeS must be 0..${MAX_TIME_S}`);
  const ext = b['extinguishedAtS'];
  if (ext !== null && !(isTime(ext) && isTime(b['timeS']) && ext <= b['timeS'])) problems.push('extinguishedAtS must be null or 0..timeS');
  if (typeof b['active'] !== 'boolean') problems.push('active');
  if (problems.length) throw new BadRequestException(`Invalid fire scenario: ${problems.join(', ')}`);
  return b as unknown as FireScenario;
}
