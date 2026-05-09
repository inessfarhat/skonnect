import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, UnitSummary, MonitoringResult } from '../../services/api.service';

interface UnitWithMonitoring extends UnitSummary {
  monitoring?: MonitoringResult;
  monitoringLoading?: boolean;
}

@Component({
  selector: 'app-unit-performance',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './unit-performance.component.html',
  styleUrls: ['./unit-performance.component.scss']
})
export class UnitPerformanceComponent implements OnInit {

  units: UnitWithMonitoring[] = [];
  loading = true;
  error = '';

  // Monitoring panel
  selectedUnit: UnitWithMonitoring | null = null;
  monthlyCounts = '8,12,10,6,14,9';
  monitoringError = '';

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.api.getUnitsData().subscribe({
      next: r => {
        this.units = r.units.map(u => ({ ...u, monitoring: undefined, monitoringLoading: false }));
        this.loading = false;
      },
      error: e => { this.error = e.message; this.loading = false; }
    });
  }

  runMonitoring(unit: UnitWithMonitoring): void {
    const counts = this.monthlyCounts.split(',').map(s => parseFloat(s.trim())).filter(n => !isNaN(n));
    if (counts.length < 3) { this.monitoringError = 'Enter at least 3 monthly values.'; return; }
    this.monitoringError = '';
    unit.monitoringLoading = true;
    this.api.predictActivityMonitoring(`Unité ${unit.unit_id}`, counts).subscribe({
      next: r => { unit.monitoring = r; unit.monitoringLoading = false; },
      error: e => { this.monitoringError = e.message; unit.monitoringLoading = false; }
    });
  }

  selectUnit(unit: UnitWithMonitoring): void {
    this.selectedUnit = this.selectedUnit?.unit_id === unit.unit_id ? null : unit;
  }

  scoreColor(s: number): string {
    if (s >= 65) return 'var(--green-mid)';
    if (s >= 45) return 'var(--amber)';
    return 'var(--crimson-light)';
  }

  riskColor(r: string): string {
    if (r?.includes('CRITIQUE')) return 'var(--crimson)';
    if (r?.includes('ATTENTION')) return 'var(--amber)';
    return 'var(--green-mid)';
  }

  riskBadge(r: string): string {
    if (r?.includes('CRITIQUE')) return 'badge-red';
    if (r?.includes('ATTENTION')) return 'badge-amber';
    return 'badge-green';
  }

  get totalMembers(): number { return this.units.reduce((s, u) => s + u.member_count, 0); }
  get totalCritique(): number { return this.units.reduce((s, u) => s + u.critique_count, 0); }
  get avgScore(): number {
    if (!this.units.length) return 0;
    return Math.round(this.units.reduce((s, u) => s + u.avg_score, 0) / this.units.length);
  }

  downloadReport(): void {
    const lines = [
      'SCOUT UNIT PERFORMANCE REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      `Total Members: ${this.totalMembers}`,
      `Avg Score: ${this.avgScore}`,
      `Critical Members: ${this.totalCritique}`,
      '',
      '=== UNITS ===',
      'Unit ID | Members | Avg Score | Avg Presence | Avg Participation | Critique | Excellent',
      ...this.units.map(u =>
        `Unit ${u.unit_id} | ${u.member_count} | ${u.avg_score} | ${u.avg_presence}% | ${u.avg_participation}% | ${u.critique_count} | ${u.excellent_count}`
      )
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `unit-performance-${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
  }
}
