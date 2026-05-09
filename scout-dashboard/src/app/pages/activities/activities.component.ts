import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, Activity, ActivityPrediction, MonitoringResult } from '../../services/api.service';

@Component({
  selector: 'app-activities',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './activities.component.html',
  styleUrls: ['./activities.component.scss']
})
export class ActivitiesComponent implements OnInit {

  // ── Activity list ──────────────────────────────────────────────
  activities: Activity[] = [];
  loadingList = true;
  listError = '';

  // ── AI Scorer ─────────────────────────────────────────────────
  // The backend /predict/full takes activity_name (text fed to TF-IDF)
  // and an optional category label.
  // We let the user pick a CATEGORY from the dropdown — the category
  // name itself is what gets scored (e.g. "Environnement & Nature").
  selectedCategory = '';
  customText = '';
  prediction: ActivityPrediction | null = null;
  predicting = false;
  predError = '';

  // ── Monitoring ────────────────────────────────────────────────
  monitoringUnit = 'Unité Grumbalia 1';
  monthlyCounts = '8,12,10,6,14,9';
  monitoring: MonitoringResult | null = null;
  monitoring_loading = false;
  monitoringError = '';

  readonly CATEGORIES = [
    'Solidarité & Social',
    'Environnement & Nature',
    'Formation & Éducatif',
    'Événement & Traditionnel',
    'Sport & Aventure',
    'Culture & Patrimoine',
  ];

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.loadActivities();
  }

  loadActivities(): void {
    this.loadingList = true;
    this.listError = '';
    this.api.getActivities().subscribe({
      next: (data) => { this.activities = data; this.loadingList = false; },
      error: (err) => { this.listError = err.message; this.loadingList = false; }
    });
  }

  // Score a category name through the ML model
  scoreCategory(): void {
    const text = this.customText.trim() || this.selectedCategory;
    if (!text) return;
    this.predicting = true;
    this.prediction = null;
    this.predError = '';
    this.api.predictActivityFull(text, this.selectedCategory).subscribe({
      next: (r) => { this.prediction = r; this.predicting = false; },
      error: (err) => { this.predError = err.message; this.predicting = false; }
    });
  }

  runMonitoring(): void {
    const counts = this.monthlyCounts.split(',').map(s => parseFloat(s.trim())).filter(n => !isNaN(n));
    if (counts.length < 3) { this.monitoringError = 'Enter at least 3 monthly values.'; return; }
    this.monitoring_loading = true;
    this.monitoring = null;
    this.monitoringError = '';
    this.api.predictActivityMonitoring(this.monitoringUnit, counts).subscribe({
      next: (r) => { this.monitoring = r; this.monitoring_loading = false; },
      error: (err) => { this.monitoringError = err.message; this.monitoring_loading = false; }
    });
  }

  // ── Computed ──────────────────────────────────────────────────
  get completedCount(): number { return this.activities.filter(a => a.status === 'completed').length; }
  get activeCount(): number    { return this.activities.filter(a => a.status === 'active').length; }
  get plannedCount(): number   { return this.activities.filter(a => a.status === 'planned').length; }

  get avgScore(): string {
    if (!this.activities.length) return '—';
    const avg = this.activities.reduce((s, a) => s + (a.participation_score || 0), 0) / this.activities.length;
    return (avg * 100).toFixed(0) + '%';
  }

  scoreColor(v: number): string {
    if (v >= 0.7) return 'var(--green-mid)';
    if (v >= 0.45) return 'var(--amber)';
    return 'var(--crimson-light)';
  }

  riskBadge(r: string): string {
    if (r === 'high') return 'badge-red';
    if (r === 'medium') return 'badge-amber';
    return 'badge-green';
  }

  statusBadge(s: string): string {
    if (s === 'completed') return 'badge-green';
    if (s === 'active') return 'badge-blue';
    return 'badge-amber';
  }

  riskLevelBadge(r: string): string {
    if (r === 'CRITIQUE' || r?.includes('CRITIQUE')) return 'badge-red';
    if (r === 'ATTENTION' || r?.includes('ATTENTION')) return 'badge-amber';
    return 'badge-green';
  }

  downloadReport(): void {
    const lines = [
      'SCOUT ACTIVITIES REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      `Total: ${this.activities.length} | Completed: ${this.completedCount} | Active: ${this.activeCount}`,
      `Avg Score: ${this.avgScore}`,
      '',
      '=== ACTIVITIES ===',
      'Name | Category | Participants | Status | Risk | Score',
      ...this.activities.map(a =>
        `${a.name} | ${a.category} | ${a.participantCount} | ${a.status} | ${a.risk_level} | ${(a.participation_score * 100).toFixed(0)}%`
      )
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const el = document.createElement('a');
    el.href = URL.createObjectURL(blob);
    el.download = `activities-report-${new Date().toISOString().slice(0,10)}.txt`;
    el.click();
  }
}
