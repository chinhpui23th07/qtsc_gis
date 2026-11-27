import { Injectable, signal } from '@angular/core';

import type Layer from '@arcgis/core/layers/Layer.js';
import type GroupLayer from '@arcgis/core/layers/GroupLayer.js';

import type { DeferredSceneLayer, LayerItem } from '@core/arcgis/models/layer.model';

@Injectable({
  providedIn: 'root',
})
export class ArcgisLayerService {
  readonly layerItems = signal<LayerItem[]>([]);
  readonly layers = this.layerItems.asReadonly();

  private readonly layerRefs = new Map<string, Layer>();
  private readonly deferredLayers = new Map<string, DeferredSceneLayer>();

  initializeFromScene(
    scene: { layers: { toArray(): Layer[] } } | null,
    deferredLayers: readonly DeferredSceneLayer[] = [],
  ): void {
    this.layerRefs.clear();
    this.deferredLayers.clear();

    if (!scene) {
      this.layerItems.set([]);
      return;
    }

    const items: LayerItem[] = [];

    const addLayer = (layer: Layer): void => {
      // Runtime graphics layer is intentionally not exposed in the layer manager.
      if (this.isRuntimeLayer(layer)) return;
      // For grouped layers, include only the child layers.
      if (layer.type === 'group') {
        const group = layer as GroupLayer;

        for (const child of group.layers.toArray()) {
          addLayer(child);
        }

        return;
      }

      // Do not expose group parents in the UI list.
      this.layerRefs.set(layer.id, layer);

      items.push({
        id: layer.id,
        title: layer.title || layer.id,
        visible: layer.visible,
      });
    };

    for (const layer of scene.layers.toArray()) {
      addLayer(layer);
    }
    for (const deferred of deferredLayers) {
      const layer = deferred.layer;
      this.layerRefs.set(layer.id, layer);
      this.deferredLayers.set(layer.id, deferred);
      items.push({ id: layer.id, title: layer.title || layer.id, visible: false, onDemand: true });
    }

    this.layerItems.set(items);
  }

  initialize(scene: { layers: { toArray(): Layer[] } } | null): void {
    this.initializeFromScene(scene);
  }

  private isRuntimeLayer(layer: Layer): boolean {
    return layer.id === 'traffic-vehicles' || layer.id === 'pedestrian-simulation';
  }

  /** Register an optional runtime layer without rebuilding the whole layer menu. */
  registerLayer(layer: Layer): void {
    if (this.isRuntimeLayer(layer)) return;
    this.layerRefs.set(layer.id, layer);
    if (this.layerItems().some((item) => item.id === layer.id)) return;
    this.layerItems.update((items) => [
      ...items,
      {
        id: layer.id,
        title: layer.title || layer.id,
        visible: layer.visible,
      },
    ]);
  }

  unregisterLayer(layerId: string): void {
    this.layerRefs.delete(layerId);
    this.deferredLayers.delete(layerId);
    this.layerItems.update((items) => items.filter((item) => item.id !== layerId));
  }

  getLayer(id: string): Layer | undefined {
    return this.layerRefs.get(id);
  }

  toggleLayer(id: string): void {
    const layer = this.getLayer(id);

    if (!layer) return;

    this.setVisibility(layer, !layer.visible);

    this.layerItems.update((items) =>
      items.map((item) => (item.id === id ? { ...item, visible: layer.visible } : item)),
    );
  }

  toggle(id: string): void {
    this.toggleLayer(id);
  }

  setAllLayers(visible: boolean): void {
    this.layerRefs.forEach((layer) => {
      if (!visible || !this.deferredLayers.has(layer.id)) this.setVisibility(layer, visible);
    });

    this.layerItems.update((items) =>
      items.map((item) => ({
        ...item,
        visible: this.layerRefs.get(item.id)?.visible ?? false,
      })),
    );
  }

  private setVisibility(layer: Layer, visible: boolean): void {
    const deferred = this.deferredLayers.get(layer.id);
    if (visible) deferred?.attach();
    layer.visible = visible;
    if (!visible) deferred?.detach();
  }

  clear(): void {
    this.layerRefs.clear();
    this.deferredLayers.clear();
    this.layerItems.set([]);
  }
}
