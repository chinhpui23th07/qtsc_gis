// Test host for the production panel. All ArcGIS resources and data stay local.
import {Component, signal} from '@angular/core';
import {bootstrapApplication} from '@angular/platform-browser';
import config from '@arcgis/core/config.js';
import WebScene from '@arcgis/core/WebScene.js';
import SceneView from '@arcgis/core/views/SceneView.js';
import GraphicsLayer from '@arcgis/core/layers/GraphicsLayer.js';
import Graphic from '@arcgis/core/Graphic.js';
import Polygon from '@arcgis/core/geometry/Polygon.js';
import {ArcgisMapService} from '@core/arcgis/services/arcgis-map.service';
import {SpatialInsightsComponent} from './panel/spatial-insights.component';
import {arcgisRings} from './panel/insight-client';

@Component({
  selector: 'test-host', standalone: true, imports: [SpatialInsightsComponent],
  template: `@if (open()) { <app-spatial-insights (closed)="open.set(false)" /> }
    @else { <button style="position:absolute" (click)="open.set(true)">Open Spatial Insights</button> }`,
})
class TestHost {
  readonly open = signal(true);
}

async function main() {
  config.assetsPath = location.origin + '/assets';
  config.portalUrl = location.origin + '/portal';
  const site = await (await fetch('/context.json')).json();
  const context = new GraphicsLayer({id: 'test-context', elevationInfo: {mode: 'on-the-ground'}});
  for (const row of [...site.sidewalks, ...site.buildings]) {
    context.add(new Graphic({
      geometry: new Polygon({rings: arcgisRings(row.geometry), spatialReference: {wkid: 4326}}),
      symbol: row.height ? {
        type: 'polygon-3d', symbolLayers: [{type: 'extrude', size: row.height,
          material: {color: '#657e90'}}],
      } : {type: 'simple-fill', color: '#83948e', outline: {color: '#a7b3b3', width: 0.4}},
    }));
  }
  const scene = new WebScene({basemap: null, ground: {layers: [], surfaceColor: '#203949'}, layers: [context]});
  const view = new SceneView({
    container: 'map', map: scene, viewingMode: 'local', qualityProfile: 'low', popupEnabled: false,
    camera: {position: {longitude: 106.629, latitude: 10.854, z: 1800}, tilt: 0},
    spatialReference: {wkid: 3857},
    environment: {background: {type: 'color', color: '#132838'}, atmosphereEnabled: false, starsEnabled: false},
  });
  view.ui.components = [];
  await view.when();
  (window as any).sceneView = view;
  await bootstrapApplication(TestHost, {providers: [{provide: ArcgisMapService, useValue: {getView: () => view}}]});
}

main().catch(error => { console.error(error); document.body.dataset.failure = String(error); });
