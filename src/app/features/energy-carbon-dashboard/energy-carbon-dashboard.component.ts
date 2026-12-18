import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';

interface EnergyBar {
  readonly label: string;
  readonly value: number;
  readonly display: string;
}

@Component({
  selector: 'app-energy-carbon-dashboard',
  standalone: true,
  templateUrl: './energy-carbon-dashboard.component.html',
  styleUrl: './energy-carbon-dashboard.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EnergyCarbonDashboardComponent {
  @Input() visible = false;
  @Input() buildingName = 'TMA Tower – Lab 6';
  @Output() closed = new EventEmitter<void>();

  readonly dailyEnergy: EnergyBar[] = [
    { label: '00:00', value: 34, display: '425' },
    { label: '04:00', value: 25, display: '312' },
    { label: '08:00', value: 68, display: '850' },
    { label: '12:00', value: 92, display: '1,150' },
    { label: '16:00', value: 100, display: '1,250' },
    { label: '20:00', value: 72, display: '900' },
  ];

  readonly systemMix: EnergyBar[] = [
    { label: 'HVAC', value: 65, display: '8,125' },
    { label: 'Lighting', value: 15, display: '1,875' },
    { label: 'Equipment', value: 15, display: '1,875' },
    { label: 'Other', value: 5, display: '625' },
  ];

  readonly monthlyCarbon: EnergyBar[] = [
    { label: 'Jul', value: 78, display: '4.9 t' },
    { label: 'Aug', value: 84, display: '5.2 t' },
    { label: 'Sep', value: 72, display: '4.5 t' },
    { label: 'Oct', value: 67, display: '4.2 t' },
    { label: 'Nov', value: 61, display: '3.8 t' },
    { label: 'Dec', value: 55, display: '3.4 t' },
  ];

  readonly comparison: EnergyBar[] = [
    { label: 'Baseline', value: 100, display: '12,500 kWh' },
    { label: 'Optimized', value: 78, display: '9,750 kWh' },
  ];
}
