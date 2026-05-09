import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ApiService, BudgetSummary, BudgetLineItem, BudgetForecastPoint, BudgetForecastResponse } from '../../services/api.service';

@Component({
  selector: 'app-budget',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './budget.component.html',
  styleUrls: ['./budget.component.scss']
})
export class BudgetComponent implements OnInit {

  summary: BudgetSummary | null = null;
  summaryError = '';

  lineItems: BudgetLineItem[] = [];
  lineItemsError = '';

  forecast: BudgetForecastPoint[] = [];
  forecastError = '';

  forecastResponse: BudgetForecastResponse | null = null;
  forecastResponseError = '';

  loading = true;
  private _done = 0;

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.api.getBudgetSummary().subscribe({
      next: d => { this.summary = d; this.tick(); },
      error: e => { this.summaryError = e.message; this.tick(); }
    });
    this.api.getBudgetLineItems().subscribe({
      next: d => { this.lineItems = d; this.tick(); },
      error: e => { this.lineItemsError = e.message; this.tick(); }
    });
    this.api.getBudgetForecast().subscribe({
      next: d => { this.forecast = d; this.tick(); },
      error: e => { this.forecastError = e.message; this.tick(); }
    });
    this.api.forecastBudget(4, 'sarima').subscribe({
      next: d => { this.forecastResponse = d; },
      error: e => { this.forecastResponseError = e.message; }
    });
  }

  private tick(): void { if (++this._done >= 3) this.loading = false; }

  get spentPct(): number {
    if (!this.summary?.totalBudget) return 0;
    return Math.round((this.summary.totalSpent / this.summary.totalBudget) * 100);
  }

  itemPct(item: BudgetLineItem): number {
    return item.allocated ? Math.round((item.spent / item.allocated) * 100) : 0;
  }

  barColor(pct: number): string {
    if (pct >= 90) return 'var(--crimson-light)';
    if (pct >= 70) return 'var(--amber)';
    return 'var(--green-mid)';
  }

  trendBadge(t: string): string {
    if (t === 'INCREASING') return 'badge-red';
    if (t === 'DECREASING') return 'badge-green';
    return 'badge-amber';
  }

  riskBadge(r: string): string {
    if (r === 'HIGH') return 'badge-red';
    if (r === 'MEDIUM') return 'badge-amber';
    return 'badge-green';
  }

  downloadReport(): void {
    const lines = [
      'SCOUT BUDGET & FINANCE REPORT',
      `Generated: ${new Date().toLocaleString()}`,
      '',
    ];
    if (this.summary) {
      lines.push(
        '=== SUMMARY ===',
        `Total Budget: ${this.summary.totalBudget.toLocaleString()} TND`,
        `Total Spent: ${this.summary.totalSpent.toLocaleString()} TND`,
        `Remaining: ${this.summary.remaining.toLocaleString()} TND`,
        `Utilization: ${this.spentPct}%`,
        ''
      );
    }
    if (this.lineItems.length) {
      lines.push('=== LINE ITEMS ===', 'Name | Allocated | Spent | Remaining | %');
      this.lineItems.forEach(i =>
        lines.push(`${i.name} | ${i.allocated.toLocaleString()} | ${i.spent.toLocaleString()} | ${i.remaining.toLocaleString()} | ${this.itemPct(i)}%`)
      );
      lines.push('');
    }
    if (this.forecastResponse) {
      lines.push(
        '=== SARIMA FORECAST ===',
        `Season: ${this.forecastResponse.season}`,
        `Forecast Total: ${this.forecastResponse.forecast_season_budget_tnd.toLocaleString()} TND`,
        `Trend: ${this.forecastResponse.trend}`,
        `Risk: ${this.forecastResponse.risk_level}`,
        `Decision: ${this.forecastResponse.decision}`,
        ''
      );
      this.forecastResponse.quarterly_forecast.forEach(q =>
        lines.push(`${q.quarter}: ${q.budget_tnd.toLocaleString()} TND`)
      );
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/plain' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `budget-report-${new Date().toISOString().slice(0,10)}.txt`;
    a.click();
  }
}
