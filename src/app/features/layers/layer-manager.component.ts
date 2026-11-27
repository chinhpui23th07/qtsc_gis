import { ChangeDetectionStrategy,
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

  // The bulk action can restore basic layers without loading on-demand assets.
  readonly allLayersVisible = computed(() => {
    const layers = this.layerService.layers();
    const basic = layers.filter((layer) => !layer.onDemand);
    return basic.length ? basic.every((layer) => layer.visible) : layers.some((layer) => layer.visible);
  });

  readonly canToggleAll = computed(() =>
    this.layerService.layers().some((layer) => !layer.onDemand || layer.visible),
  );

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

  /** Hide all visible layers or restore basic layers. */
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
