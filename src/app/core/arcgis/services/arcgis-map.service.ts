import { Injectable } from '@angular/core';

import type SceneView from '@arcgis/core/views/SceneView.js';
import type WebScene from '@arcgis/core/WebScene.js';

import { arcgisConfig } from '@core/arcgis/config/arcgis.config';

@Injectable({ providedIn: 'root' })
export class ArcgisMapService {
  private view?: SceneView;
  private scene?: WebScene;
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

    const view = new SceneView({
      container,
      map: scene,
      qualityProfile: 'medium',
      popupEnabled: false,
    });

    view.ui.components = [];
    try {
      await view.when();
      if (generation !== this.generation) {
        throw new Error('Map initialization canceled.');
      }
      this.view = view;
      this.scene = scene;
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

  destroy(): void {
    this.generation++;
    this.view?.destroy();
    this.view = undefined;
    this.scene = undefined;
  }
}
