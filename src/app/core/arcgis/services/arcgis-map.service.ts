import { Injectable } from '@angular/core';

import type GroupLayer from '@arcgis/core/layers/GroupLayer.js';
import type Layer from '@arcgis/core/layers/Layer.js';
import type SceneView from '@arcgis/core/views/SceneView.js';
import type WebScene from '@arcgis/core/WebScene.js';

import { arcgisConfig } from '@core/arcgis/config/arcgis.config';
import type { DeferredSceneLayer } from '@core/arcgis/models/layer.model';

const STARTUP_LAYER_TITLES = new Set([
  'qtsc roads mock', 'qtsc parking mock', 'road', 'roads', 'parking', 'đường', 'bãi xe',
]);

/** Remove deferred layers before the SceneView creates any layer views. */
function prepareStartupLayers(scene: WebScene): DeferredSceneLayer[] {
  const deferred: DeferredSceneLayer[] = [];
  function visit(layers: WebScene['layers'], parents: readonly GroupLayer[]): void {
    layers.toArray().forEach((layer: Layer, index) => {
      if (layer.type === 'group') {
        const group = layer as GroupLayer;
        group.visibilityMode = 'independent';
        visit(group.layers, [...parents, group]);
        return;
      }

      const title = (layer.title ?? '').trim().toLowerCase().replace(/[_\s-]+/g, ' ');
      if (STARTUP_LAYER_TITLES.has(title)) {
        for (const parent of parents) parent.visible = true;
        layer.visible = true;
        return;
      }
      layer.visible = false;
      layers.remove(layer);
      deferred.push({
        layer,
        attach: () => {
          for (const parent of parents) parent.visible = true;
          if (!layers.includes(layer)) layers.add(layer, Math.min(index, layers.length));
        },
        detach: () => { layers.remove(layer); },
      });
    });
  }
  visit(scene.layers, []);
  return deferred;
}

/** `?quality=medium|high` tries a higher ArcGIS quality profile (more memory before it unloads features); default low. */
export function urlQualityProfile(search: string): 'low' | 'medium' | 'high' {
  const value = new URLSearchParams(search).get('quality');
  return value === 'medium' || value === 'high' ? value : 'low';
}

@Injectable({ providedIn: 'root' })
export class ArcgisMapService {
  private view?: SceneView;
  private scene?: WebScene;
  private deferredLayers: DeferredSceneLayer[] = [];
  private generation = 0;

  async initializeMap(container: HTMLDivElement): Promise<SceneView> {
    if (this.view) {
      await this.view.when();
      return this.view;
    }

    const generation = this.generation;
    const [{ default: esriConfig }, { default: WebScene }, { default: SceneView }] =
      await Promise.all([
        import('@arcgis/core/config.js'),
        import('@arcgis/core/WebScene.js'),
        import('@arcgis/core/views/SceneView.js'),
      ]);

    esriConfig.portalUrl = arcgisConfig.portalUrl;

    const scene = new WebScene({
      portalItem: {
        id: arcgisConfig.webSceneId,
      },
    });

    await scene.load();
    if (generation !== this.generation) throw new Error('Map initialization canceled.');
    const deferredLayers = prepareStartupLayers(scene);

    const view = new SceneView({
      container,
      map: scene,
      popupEnabled: false,
      qualityProfile: urlQualityProfile(globalThis.location?.search ?? ''),
    });

    view.ui.components = [];
    try {
      await view.when();
      if (generation !== this.generation) {
        throw new Error('Map initialization canceled.');
      }
      this.view = view;
      this.scene = scene;
      this.deferredLayers = deferredLayers;
      return view;
    } catch (error) {
      view.destroy();
      throw error;
    }
  }

  async initialize(container: HTMLDivElement): Promise<SceneView> {
    return this.initializeMap(container);
  }

  getScene(): WebScene | null {
    return this.scene ?? null;
  }

  getView(): SceneView | null {
    return this.view ?? null;
  }

  getDeferredLayers(): readonly DeferredSceneLayer[] {
    return this.deferredLayers;
  }

  destroy(): void {
    this.generation++;
    this.view?.destroy();
    this.view = undefined;
    this.scene = undefined;
    this.deferredLayers = [];
  }
}
