import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  EventEmitter,
  HostListener,
  Input,
  Output,
  inject,
  signal,
  computed,
} from '@angular/core';

import { ArcgisLayerService } from '@core/arcgis/services/arcgis-layer.service';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-layer-manager',
  standalone: true,
  templateUrl: './layer-manager.component.html',
  styleUrl: './layer-manager.component.scss',
})
export class LayerManagerComponent {
  // Compact mode is used by the floating circular Quick Actions menu.
  @Input() compact = false;
  @Output() layerPanelOpened = new EventEmitter<void>();

  private readonly host = inject(ElementRef<HTMLElement>);

  readonly layerService = inject(ArcgisLayerService);

  readonly isLayerMenuOpen = signal(false);

  // Whether every managed layer is currently visible.
  readonly allLayersVisible = computed(() => {
    const layers = this.layerService.layers();
    return layers.length > 0 && layers.every((layer) => layer.visible);
  });

  readonly visibleLayerCount = computed(
    () => this.layerService.layers().filter((layer) => layer.visible).length,
  );

  // ==========================================
  // LAYER DROPDOWN
  // ==========================================

  toggleLayerMenu(): void {
    const willOpen = !this.isLayerMenuOpen();
    this.isLayerMenuOpen.set(willOpen);
    if (willOpen) {
      this.layerPanelOpened.emit();
    }
  }

  closeLayerMenu(): void {
    this.isLayerMenuOpen.set(false);
  }

  // ==========================================
  // LAYER VISIBILITY
  // ==========================================

  toggleLayer(id: string): void {
    this.layerService.toggle(id);
  }

  /** One button: hide all when all are visible, otherwise show all. */
  toggleAllLayers(): void {
    this.layerService.setAllLayers(!this.allLayersVisible());
  }

  // ==========================================
  // KEYBOARD CONTROL
  // ==========================================

  @HostListener('document:keydown.escape')
  onEscape(): void {
    this.closeLayerMenu();
  }

  // ==========================================
  // CLICK OUTSIDE
  // ==========================================

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    const target = event.target;

    if (target instanceof Node && !this.host.nativeElement.contains(target)) {
      this.closeLayerMenu();
    }
  }
}
