import {
  ChangeDetectionStrategy,
  Component,
  EventEmitter,
  Input,
  Output,
  inject,
} from '@angular/core';

import { ArcgisFeatureSelectionService } from '@core/arcgis/services/arcgis-feature-selection.service';
import { CameraLiveComponent } from '@features/camera-live/camera-live.component';
import { BuildingDetailsComponent } from '@features/building-details/building-details.component';

@Component({
  changeDetection: ChangeDetectionStrategy.OnPush,
  selector: 'app-feature-details',
  standalone: true,
  imports: [CameraLiveComponent, BuildingDetailsComponent],
  templateUrl: './feature-details.component.html',
  styleUrl: './feature-details.component.scss',
})
export class FeatureDetailsComponent {
  readonly selection = inject(ArcgisFeatureSelectionService);

  @Input() panelsOpen = true;
  @Input() energyDashboardOpen = false;
  @Output() readonly energyDashboardRequested = new EventEmitter<void>();

  isTmaBuilding(feature: {
    kind: string;
    id: string;
    title: string;
    attributes?: Record<string, unknown>;
  }): boolean {
    if (feature.kind !== 'building') return false;
    const identity =
      `${feature.id} ${feature.title} ${Object.values(feature.attributes ?? {}).join(' ')}`.toLowerCase();
    return identity.includes('b137') || (identity.includes('tma') && identity.includes('lab 6'));
  }

  zoomTo(): void {
    void this.selection.zoomToSelection();
  }
}
