import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ApiService } from '../../services/api.service';

@Component({
  selector: 'app-emergency-regional',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './emergency-regional.component.html',
  styleUrls: ['./emergency-regional.component.scss']
})
export class EmergencyRegionalComponent implements OnInit {

  regions = [
    { name: 'Tunis Nord', units: 4, alerts: 0, status: 'normal' },
    { name: 'Tunis Sud', units: 3, alerts: 1, status: 'warning' },
    { name: 'Ariana', units: 5, alerts: 0, status: 'normal' },
    { name: 'Sfax', units: 6, alerts: 0, status: 'normal' },
    { name: 'Sousse', units: 4, alerts: 2, status: 'alert' },
    { name: 'Bizerte', units: 3, alerts: 0, status: 'normal' },
  ];

  constructor(private api: ApiService) {}

  ngOnInit(): void {}

  statusClass(s: string): string {
    if (s === 'alert') return 'badge-red';
    if (s === 'warning') return 'badge-amber';
    return 'badge-green';
  }
}
