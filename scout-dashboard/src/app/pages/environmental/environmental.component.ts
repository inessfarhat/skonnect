import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, EnvironmentData, ZoneInput, ZonePrediction } from '../../services/api.service';

@Component({
  selector: 'app-environmental',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './environmental.component.html',
  styleUrls: ['./environmental.component.scss']
})
export class EnvironmentalComponent implements OnInit {

  envData: EnvironmentData | null = null;
  loading = true;
  error = '';

  zone: ZoneInput = {
    Pollution_Score: 75,
    Valeur_Mesuree: 120,
    Rayon_Impact_km: 3,
    Niveau_Risque: 'Moyen',
    Type_Pollution: 'Plastique',
    jours_depuis_mesure: 365
  };
  zonePrediction: ZonePrediction | null = null;
  predicting = false;
  predError = '';

  readonly NIVEAUX = ['Faible', 'Moyen', 'Élevé', 'Très élevé'];
  readonly TYPES   = ['Déchets', 'Plastique', 'Sol', 'Eaux usées', 'Air', 'Industrielle'];

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.api.getEnvironmentData().subscribe({
      next: d => { this.envData = d; this.loading = false; },
      error: e => { this.error = e.message; this.loading = false; }
    });
  }

  predictZone(): void {
    this.predicting = true;
    this.zonePrediction = null;
    this.predError = '';
    this.api.predictZone(this.zone).subscribe({
      next: r => { this.zonePrediction = r; this.predicting = false; },
      error: e => { this.predError = e.message; this.predicting = false; }
    });
  }

  aqiColor(v: number): string {
    if (v >= 100) return 'var(--crimson-light)';
    if (v >= 75)  return 'var(--amber)';
    return 'var(--green-mid)';
  }

  aqiLabel(v: number): string {
    if (v >= 100) return 'Poor';
    if (v >= 75)  return 'Moderate';
    return 'Good';
  }

  urgenceColor(u: string): string {
    if (u === 'haute')   return 'var(--crimson-light)';
    if (u === 'moyenne') return 'var(--amber)';
    return 'var(--green-mid)';
  }

  barHeight(aqi: number): number {
    return Math.min(aqi * 0.7, 70);
  }

  downloadReport(): void {
    if (!this.envData) return;
    const lines = [
      'SCOUT ENVIRONMENTAL REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      `Air Quality Index: ${this.envData.airQualityIndex} (${this.aqiLabel(this.envData.airQualityIndex)})`,
      `Water Quality: ${this.envData.waterQualityStatus}`,
      `Noise Level: ${this.envData.noiseLevel} dB`,
      `Temperature: ${this.envData.temperature}°C`,
      `Total Zones: ${(this.envData as any).totalZones ?? '—'}`,
      '',
    ];
    if ((this.envData as any).topPollutedZones?.length) {
      lines.push('=== TOP POLLUTED ZONES ===', 'Name | Governorate | Score | Risk | Type');
      (this.envData as any).topPollutedZones.forEach((z: any) =>
        lines.push(`${z.name} | ${z.governorate} | ${z.pollution_score} | ${z.risk_level} | ${z.pollution_type}`)
      );
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const el = document.createElement('a');
    el.href = URL.createObjectURL(blob);
    el.download = `environment-report-${new Date().toISOString().slice(0,10)}.txt`;
    el.click();
  }
}
