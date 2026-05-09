import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, FidelisationData, MemberRecord, SeasonMember } from '../../services/api.service';

@Component({
  selector: 'app-members',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './members.component.html',
  styleUrls: ['./members.component.scss']
})
export class MembersComponent implements OnInit {

  // ── Main data (latest season per member) ──────────────────
  data: FidelisationData | null = null;
  loading = true;
  error = '';

  // ── Season view ───────────────────────────────────────────
  seasons: string[] = [];
  selectedSeason = 'Saison 2025-2026';
  seasonData: SeasonMember[] = [];
  seasonLoading = false;
  seasonError = '';

  // ── Filters ───────────────────────────────────────────────
  filter = 'all';
  filters = ['all', 'Excellent', 'Bien', 'À surveiller', 'Critique'];
  searchQuery = '';

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    // Load available seasons
    this.api.getAvailableSeasons().subscribe({
      next: r => {
        this.seasons = r.seasons;
        if (r.seasons.length) {
          // Default to most recent
          this.selectedSeason = r.seasons[r.seasons.length - 1];
        }
      },
      error: () => {}
    });

    // Load main dashboard data (latest season per member)
    this.api.getFidelisationData().subscribe({
      next: d => { this.data = d; this.loading = false; },
      error: e => { this.error = e.message; this.loading = false; }
    });

    // Load default season view
    this.loadSeason();
  }

  loadSeason(): void {
    this.seasonLoading = true;
    this.seasonError = '';
    this.seasonData = [];
    this.api.getMembersBySeason(this.selectedSeason).subscribe({
      next: r => { this.seasonData = r.members; this.seasonLoading = false; },
      error: e => { this.seasonError = e.message; this.seasonLoading = false; }
    });
  }

  get filteredMembers(): MemberRecord[] {
    if (!this.data) return [];
    let list = this.data.members;
    if (this.filter !== 'all') {
      list = list.filter(m => m.score_label === this.filter);
    }
    if (this.searchQuery.trim()) {
      const q = this.searchQuery.toLowerCase();
      list = list.filter(m => m.name.toLowerCase().includes(q) || m.unit.toLowerCase().includes(q));
    }
    return list;
  }

  get criticalCount(): number {
    return this.data?.members.filter(m => m.score_label === 'Critique').length ?? 0;
  }

  get excellentCount(): number {
    return this.data?.members.filter(m => m.score_label === 'Excellent').length ?? 0;
  }

  labelBadge(label: string): string {
    if (label === 'Excellent')    return 'badge-green';
    if (label === 'Bien')         return 'badge-blue';
    if (label === 'À surveiller') return 'badge-amber';
    if (label === 'Critique')     return 'badge-red';
    return 'badge-gray';
  }

  segmentBadge(seg: string): string {
    if (seg === 'premium')  return 'badge-green';
    if (seg === 'at_risk')  return 'badge-red';
    return 'badge-amber';
  }

  churnColor(p: number): string {
    if (p >= 0.7)  return 'var(--crimson-light)';
    if (p >= 0.4)  return 'var(--amber)';
    return 'var(--green-mid)';
  }

  scoreColor(s: number): string {
    if (s >= 65) return 'var(--green-mid)';
    if (s >= 45) return 'var(--amber)';
    return 'var(--crimson-light)';
  }

  riskBadge(r: string): string {
    if (r === 'Critique')     return 'badge-red';
    if (r === 'À Risque')     return 'badge-red';
    if (r === 'À surveiller') return 'badge-amber';
    return 'badge-green';
  }

  downloadReport(): void {
    if (!this.data) return;
    const lines = [
      'SCOUT MEMBERS & LOYALTY REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
      `Total Members: ${this.data.totalMembers}`,
      `Avg Score: ${this.data.loyaltyScore}`,
      `Avg Churn Risk: ${(this.data.averageChurnProbability * 100).toFixed(0)}%`,
      '',
      '=== SCORE DISTRIBUTION ===',
      ...Object.entries(this.data.labelDistribution).map(([k, v]) => `${k}: ${v}`),
      '',
      '=== MEMBERS (latest season) ===',
      'Name | Unit | Score | Label | Churn Risk | Segment',
      ...this.filteredMembers.map(m =>
        `${m.name} | ${m.unit} | ${m.global_score} | ${m.score_label} | ${(m.churnProbability * 100).toFixed(0)}% | ${m.segment_label}`
      )
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `members-report-${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
  }
}
