import { ChangeDetectionStrategy, Component, Input, inject } from '@angular/core';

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

  zoomTo(): void {
    void this.selection.zoomToSelection();
  }
}
