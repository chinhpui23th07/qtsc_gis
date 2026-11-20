import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output, inject } from '@angular/core';
import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { CameraTourRouteService } from './services/camera-tour-route.service';
import { CameraTourService } from './services/camera-tour.service';

/** Camera controls compose the tour and route editor without owning a SceneView. */
@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-camera-tour-controls',
  standalone: true,
  templateUrl: './camera-tour-controls.component.html',
})
export class CameraTourControlsComponent {
  @Input({ required: true }) loading = false;
  @Output() readonly closed = new EventEmitter<void>();

  readonly cameraTour = inject(CameraTourService);
  readonly routeEditor = inject(CameraTourRouteService);
  private readonly featureSelection = inject(ArcgisFeatureSelectionService);

  readonly tourStatus = this.cameraTour.status;
  readonly tourPhase = this.cameraTour.phase;
  readonly tourProgress = this.cameraTour.progress;
  readonly tourError = this.cameraTour.errorMessage;
  readonly routeMessage = this.routeEditor.message;
  readonly routeError = this.routeEditor.errorMessage;
  readonly routeEditing = this.routeEditor.isEditing;
  readonly waypointCount = this.routeEditor.waypointCount;

  closeTourPanel(): void {
    this.closed.emit();
  }

  startTour(): void {
    if (
      this.loading ||
      this.tourStatus() === 'preparing' ||
      this.tourStatus() === 'running'
    ) {
      return;
    }

    this.routeEditor.stopEditing();
    void this.cameraTour.start();
  }

  stopTour(): void {
    this.cameraTour.stop();
  }

  // ==========================================
  // CAMERA ROUTE EDITOR
  // ==========================================

  toggleRouteEditor(): void {
    if (this.loading) {
      return;
    }

    if (this.routeEditing()) {
      this.routeEditor.stopEditing();
    } else {
      this.cameraTour.stop();
      this.featureSelection.clearSelection();
      void this.routeEditor.startEditing();
    }
  }

  undoLastRoutePoint(): void {
    this.routeEditor.undoLastPoint();
  }

  clearCameraRoute(): void {
    this.routeEditor.clearRoute();
  }

  exportCameraRoute(): void {
    this.routeEditor.exportRoute();
  }

  importRoute(event: Event): void {
    const target = event.target;

    if (!(target instanceof HTMLInputElement)) {
      return;
    }

    const file = target.files?.[0] ?? null;
    target.value = '';

    if (file) {
      void this.routeEditor.importRouteFile(file);
    }
  }

}
