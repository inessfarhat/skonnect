import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { ApiService, FidelisationData, BudgetSummary, Activity, EnvironmentData } from '../../services/api.service';

interface ServiceStatus {
  name: string;
  port: number;
  endpoint: string;
  status: 'checking' | 'ok' | 'error';
  detail: string;
}

@Component({
  selector: 'app-overview',
  standalone: true,
  imports: [CommonModule, RouterModule],
  templateUrl: './overview.component.html',
  styleUrls: ['./overview.component.scss']
})
export class OverviewComponent implements OnInit {

  kpis = [
    { label: 'Total Members',    value: '—', delta: 'Loading…', trend: 'up', error: false },
    { label: 'Active Units',     value: '—', delta: 'Loading…', trend: 'up', error: false },
    { label: 'Activities YTD',   value: '—', delta: 'Loading…', trend: 'up', error: false },
    { label: 'Budget Remaining', value: '—', delta: 'Loading…', trend: 'up', error: false },
  ];

  // Initialise with all 6 services so index access is safe
  services: ServiceStatus[] = [
    { name: 'Activities',   port: 8001, endpoint: '/activities', status: 'checking', detail: '' },
    { name: 'Environment',  port: 8002, endpoint: '/data',       status: 'checking', detail: '' },
    { name: 'Fidelisation', port: 8003, endpoint: '/data',       status: 'checking', detail: '' },
    { name: 'Sponsoring',   port: 8004, endpoint: '/health',     status: 'checking', detail: '' },
    { name: 'Budget',       port: 8005, endpoint: '/summary',    status: 'checking', detail: '' },
    { name: 'Emergency',    port: 8006, endpoint: '/health',     status: 'checking', detail: '' },
  ];

  // Snapshot data for mini-charts
  memberData: FidelisationData | null = null;
  budgetData: BudgetSummary | null = null;
  activityData: Activity[] = [];
  envData: EnvironmentData | null = null;

  lastRefresh = '';

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.lastRefresh = new Date().toLocaleTimeString();
    this.loadAll();
  }

  loadAll(): void {
    this.lastRefresh = new Date().toLocaleTimeString();

    // Fidelisation
    this.api.getFidelisationData().subscribe({
      next: d => {
        this.memberData = d;
        this.kpis[0].value = d.totalMembers.toString();
        this.kpis[0].delta = `Avg score: ${d.loyaltyScore}/100`;
        this.services[2].status = 'ok';
        this.services[2].detail = `${d.totalMembers} members loaded`;
      },
      error: e => {
        this.kpis[0].value = '—'; this.kpis[0].delta = 'API error'; this.kpis[0].error = true;
        this.services[2].status = 'error'; this.services[2].detail = e.message;
      }
    });

    // Activities
    this.api.getActivities().subscribe({
      next: acts => {
        this.activityData = acts;
        this.kpis[2].value = acts.length.toString();
        const active = acts.filter(a => a.status === 'active').length;
        this.kpis[2].delta = `${active} active now`;
        this.services[0].status = 'ok';
        this.services[0].detail = `${acts.length} activities`;
      },
      error: e => {
        this.kpis[2].value = '—'; this.kpis[2].delta = 'API error'; this.kpis[2].error = true;
        this.services[0].status = 'error'; this.services[0].detail = e.message;
      }
    });

    // Budget
    this.api.getBudgetSummary().subscribe({
      next: b => {
        this.budgetData = b;
        const pct = b.totalBudget > 0 ? Math.round((b.remaining / b.totalBudget) * 100) : 0;
        this.kpis[3].value = `${pct}%`;
        this.kpis[3].delta = `${b.remaining.toLocaleString()} TND left`;
        this.kpis[3].trend = pct < 20 ? 'down' : 'up';
        this.services[4].status = 'ok';
        this.services[4].detail = `${b.remaining.toLocaleString()} TND remaining`;
      },
      error: e => {
        this.kpis[3].value = '—'; this.kpis[3].delta = 'API error'; this.kpis[3].error = true;
        this.services[4].status = 'error'; this.services[4].detail = e.message;
      }
    });

    // Environment
    this.api.getEnvironmentData().subscribe({
      next: d => {
        this.envData = d;
        this.services[1].status = 'ok';
        this.services[1].detail = `AQI: ${d.airQualityIndex} · ${d.totalZones ?? '—'} zones`;
      },
      error: e => { this.services[1].status = 'error'; this.services[1].detail = e.message; }
    });

    // Sponsoring
    this.api.getSponsoringHealth().subscribe({
      next: h => {
        this.services[3].status = h.status === 'ok' ? 'ok' : 'error';
        this.services[3].detail = h.status;
      },
      error: e => { this.services[3].status = 'error'; this.services[3].detail = e.message; }
    });

    // Emergency
    this.api.getEmergencyHealth().subscribe({
      next: h => {
        this.services[5].status = h.status === 'ok' ? 'ok' : 'error';
        this.services[5].detail = h['xgboost_loaded'] ? 'XGBoost loaded' : 'Degraded';
      },
      error: e => { this.services[5].status = 'error'; this.services[5].detail = e.message; }
    });

    // Units count from fidelisation
    this.api.getUnitsData().subscribe({
      next: u => {
        this.kpis[1].value = u.units.length.toString();
        this.kpis[1].delta = `${u.units.length} units active`;
      },
      error: () => {
        this.kpis[1].value = '—'; this.kpis[1].error = true;
      }
    });
  }

  get onlineCount(): number { return this.services.filter(s => s.status === 'ok').length; }
  get errorCount(): number  { return this.services.filter(s => s.status === 'error').length; }

  get spentPct(): number {
    if (!this.budgetData?.totalBudget) return 0;
    return Math.round((this.budgetData.totalSpent / this.budgetData.totalBudget) * 100);
  }

  get criticalMembers(): number {
    return this.memberData?.members.filter(m => m.score_label === 'Critique').length ?? 0;
  }

  statusColor(s: string): string {
    if (s === 'ok')      return 'var(--green-mid)';
    if (s === 'error')   return 'var(--crimson-light)';
    return 'var(--amber)';
  }

  statusBg(s: string): string {
    if (s === 'ok')    return '#f0fdf4';
    if (s === 'error') return '#fdf0f0';
    return '#fffbeb';
  }

  barColor(pct: number): string {
    if (pct >= 90) return 'var(--crimson-light)';
    if (pct >= 70) return 'var(--amber)';
    return 'var(--green-mid)';
  }

  downloadReport(): void {
    const lines: string[] = [
      'SCOUT DASHBOARD — OVERVIEW REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      '=== KPIs ===',
      ...this.kpis.map(k => `${k.label}: ${k.value} (${k.delta})`),
      '',
      '=== SERVICE STATUS ===',
      ...this.services.map(s => `${s.name} (:${s.port}) — ${s.status.toUpperCase()} — ${s.detail}`),
    ];
    if (this.budgetData) {
      lines.push('', '=== BUDGET ===',
        `Total: ${this.budgetData.totalBudget.toLocaleString()} TND`,
        `Spent: ${this.budgetData.totalSpent.toLocaleString()} TND`,
        `Remaining: ${this.budgetData.remaining.toLocaleString()} TND`);
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `scout-overview-${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
  }
}
