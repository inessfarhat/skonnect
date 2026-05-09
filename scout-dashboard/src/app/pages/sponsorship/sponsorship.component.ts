import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { ApiService, HealthStatus } from '../../services/api.service';

export interface SponsorData {
  id: string;
  name: string;
  industry: string;
  sponsor_code: string;
  nb_transactions: number;
  contributionAmount: number;
  avg_contribution: number;
  nb_activities: number;
  partnershipStatus: string;
}

export interface SponsoringDashboard {
  activeSponsors: number;
  totalSponsors: number;
  totalContributions: number;
  currency: string;
  contributionTypes: Record<string, { count: number; total: number }>;
  contributionNatures: Record<string, { count: number; total: number }>;
  trend: { period: string; total: number }[];
  sponsors: SponsorData[];
}

@Component({
  selector: 'app-sponsorship',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './sponsorship.component.html',
  styleUrls: ['./sponsorship.component.scss']
})
export class SponsorshipComponent implements OnInit {

  health: HealthStatus | null = null;
  dashboard: SponsoringDashboard | null = null;
  loading = true;
  error: string | null = null;

  searchQuery = '';
  sortField: keyof SponsorData = 'contributionAmount';
  sortDir: 'asc' | 'desc' = 'desc';

  get sponsors(): SponsorData[] {
    return this.dashboard?.sponsors ?? [];
  }

  get filteredSponsors(): SponsorData[] {
    let list = [...this.sponsors];
    if (this.searchQuery.trim()) {
      const q = this.searchQuery.toLowerCase();
      list = list.filter(s => s.name.toLowerCase().includes(q) || s.industry.toLowerCase().includes(q));
    }
    list.sort((a, b) => {
      const av = a[this.sortField] as number | string;
      const bv = b[this.sortField] as number | string;
      const cmp = av < bv ? -1 : av > bv ? 1 : 0;
      return this.sortDir === 'asc' ? cmp : -cmp;
    });
    return list;
  }

  get contributionTypeKeys(): string[] {
    return this.dashboard ? Object.keys(this.dashboard.contributionTypes) : [];
  }

  get contributionNatureKeys(): string[] {
    return this.dashboard ? Object.keys(this.dashboard.contributionNatures) : [];
  }

  get maxTrend(): number {
    if (!this.dashboard?.trend.length) return 1;
    return Math.max(...this.dashboard.trend.map(t => t.total));
  }

  constructor(private api: ApiService, private http: HttpClient) {}

  ngOnInit(): void {
    this.api.getSponsoringHealth().subscribe({
      next: h => { this.health = h; },
      error: () => {}
    });
    this.loadDashboard();
  }

  loadDashboard(): void {
    this.loading = true;
    this.error = null;
    this.http.get<SponsoringDashboard>('/api/sponsoring/data').subscribe({
      next: data => { this.dashboard = data; this.loading = false; },
      error: err => { this.error = err?.message ?? 'Failed to load sponsoring data.'; this.loading = false; }
    });
  }

  sort(field: keyof SponsorData): void {
    if (this.sortField === field) {
      this.sortDir = this.sortDir === 'asc' ? 'desc' : 'asc';
    } else {
      this.sortField = field;
      this.sortDir = 'desc';
    }
  }

  sortIcon(field: keyof SponsorData): string {
    if (this.sortField !== field) return '↕';
    return this.sortDir === 'asc' ? '↑' : '↓';
  }

  classificationClass(status: string): string {
    if (!status) return 'badge-gray';
    const s = status.toLowerCase();
    if (s.includes('actif') || s.includes('active') || s === 'high') return 'badge-green';
    if (s.includes('prospect')) return 'badge-amber';
    return 'badge-gray';
  }

  formatCurrency(v: number): string {
    if (!v && v !== 0) return '—';
    return v.toLocaleString('fr-TN', { minimumFractionDigits: 0, maximumFractionDigits: 0 }) + ' TND';
  }

  formatPercent(part: number, total: number): string {
    if (!total) return '0%';
    return ((part / total) * 100).toFixed(1) + '%';
  }

  trackById(_: number, s: SponsorData): string { return s.id; }

  downloadReport(): void {
    if (!this.dashboard) return;
    const lines = [
      'SCOUT SPONSORING REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      `Active Sponsors: ${this.dashboard.activeSponsors} / ${this.dashboard.totalSponsors}`,
      `Total Contributions: ${this.formatCurrency(this.dashboard.totalContributions)}`,
      '',
      '=== SPONSORS ===',
      'Code | Name | Industry | Transactions | Avg Contribution | Total | Status',
      ...this.filteredSponsors.map(s =>
        `${s.sponsor_code} | ${s.name} | ${s.industry} | ${s.nb_transactions} | ${this.formatCurrency(s.avg_contribution)} | ${this.formatCurrency(s.contributionAmount)} | ${s.partnershipStatus}`
      ),
      '',
      '=== CONTRIBUTION TYPES ===',
      ...this.contributionTypeKeys.map(k =>
        `${k}: ${this.dashboard!.contributionTypes[k].count} contracts — ${this.formatCurrency(this.dashboard!.contributionTypes[k].total)}`
      ),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `sponsoring-report-${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
  }
}
