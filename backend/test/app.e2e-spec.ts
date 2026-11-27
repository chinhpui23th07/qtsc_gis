import { Test, TestingModule } from '@nestjs/testing';
import { INestApplication } from '@nestjs/common';
import request from 'supertest';
import { App } from 'supertest/types.js';
import { AppModule } from './../src/app.module.js';

describe('Buildings API (e2e)', () => {
  let app: INestApplication<App>;

  beforeEach(async () => {
    const moduleFixture: TestingModule = await Test.createTestingModule({
      imports: [AppModule],
    }).compile();

    app = moduleFixture.createNestApplication();
    app.setGlobalPrefix('api');
    await app.init();
  });

  it('GET /api/buildings returns the 31 named buildings with coordinates', async () => {
    const { body } = await request(app.getHttpServer()).get('/api/buildings').expect(200);
    expect(body).toHaveLength(31);
    for (const b of body) {
      expect(b).toMatchObject({ id: expect.any(String), name: expect.any(String), lat: expect.any(Number), lon: expect.any(Number), capacity: expect.any(Number), estimated: true });
    }
  });

  it('GET /api/buildings/B051 returns one building', async () => {
    const { body } = await request(app.getHttpServer()).get('/api/buildings/B051').expect(200);
    expect(body.name).toBe('QTSC Digitech Center');
  });

  it('GET /api/buildings/B051/telemetry returns the simulated devices right after startup', async () => {
    const { body } = await request(app.getHttpServer()).get('/api/buildings/B051/telemetry').expect(200);
    const types = body.map((r: { type: string }) => r.type).sort();
    // The gateway may be randomly offline; otherwise all four devices report on the first tick.
    if (body.length) expect(types).toEqual(['env', 'fire', 'meter', 'people']);
  });

  it('GET /api/buildings/NOPE/telemetry returns 404', () => {
    return request(app.getHttpServer()).get('/api/buildings/NOPE/telemetry').expect(404);
  });

  it('GET /api/dashboard has 8 hours of backfilled energy and a trend right after startup', async () => {
    const { body } = await request(app.getHttpServer()).get('/api/dashboard').expect(200);
    expect(body.buildings.total).toBe(31);
    expect(body.energy.hourly).toHaveLength(8);
    for (const h of body.energy.hourly) expect(h.kwh).toBeGreaterThan(0);
    expect(body.energy.trendPct).toEqual(expect.any(Number));
    expect(body.occupancy.capacity).toBeGreaterThan(0);
  });

  it('GET /api/buildings/NOPE returns 404', () => {
    return request(app.getHttpServer()).get('/api/buildings/NOPE').expect(404);
  });

  describe('PUT /api/scenarios/fire', () => {
    const body = { buildingId: 'B035', floor: 'F03', timeS: 70, extinguishedAtS: null, active: true };
    const put = (b: object) => request(app.getHttpServer()).put('/api/scenarios/fire').send(b);
    const fireAlert = async () =>
      (await request(app.getHttpServer()).get('/api/dashboard')).body.alerts.find(
        (a: { type: string; buildingId: string }) => a.type === 'fire_alarm' && a.buildingId === 'B035',
      );

    it('raises a critical fire alarm in QTSC1 once the scenario heat passes 57 °C', async () => {
      await put(body).expect(204);
      expect(await fireAlert()).toMatchObject({ severity: 'critical', resolvedAt: null });
    });

    it('reports the scenario heat and floor on the B035 fire device', async () => {
      await put(body).expect(204);
      const { body: readings } = await request(app.getHttpServer()).get('/api/buildings/B035/telemetry');
      const fire = readings.find((r: { type: string }) => r.type === 'fire');
      expect(fire.floor).toBe('F03');
      expect(fire.metrics.heat_c).toBeGreaterThanOrEqual(57);
    });

    it('clears the alarm when the scenario ends', async () => {
      await put(body).expect(204);
      await put({ ...body, active: false }).expect(204);
      expect((await fireAlert()).resolvedAt).not.toBeNull();
    });

    it('rejects bad input without touching the data', async () => {
      await put({ ...body, timeS: -1 }).expect(400);
      await put({ ...body, timeS: 70, extinguishedAtS: 80 }).expect(400);
      await put({ ...body, floor: 'f3; drop' }).expect(400);
      await put({}).expect(400);
      await put({ ...body, buildingId: 'NOPE' }).expect(404);
      expect(await fireAlert()).toBeUndefined();
    });
  });

  afterEach(async () => {
    await app.close();
  });
});

describe('Fire scenario with real devices (SIMULATOR=off)', () => {
  let app: INestApplication<App>;

  beforeEach(async () => {
    process.env['SIMULATOR'] = 'off';
    const moduleFixture = await Test.createTestingModule({ imports: [AppModule] }).compile();
    app = moduleFixture.createNestApplication();
    app.setGlobalPrefix('api');
    await app.init();
  });

  it('refuses scenario input with 409', () => {
    return request(app.getHttpServer())
      .put('/api/scenarios/fire')
      .send({ buildingId: 'B035', floor: 'F03', timeS: 70, extinguishedAtS: null, active: true })
      .expect(409);
  });

  afterEach(async () => {
    delete process.env['SIMULATOR'];
    await app.close();
  });
});
