import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, HealthStatus, EmergencyAlert, ChatResponse } from '../../services/api.service';

@Component({
  selector: 'app-emergency-onsite',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './emergency-onsite.component.html',
  styleUrls: ['./emergency-onsite.component.scss']
})
export class EmergencyOnsiteComponent implements OnInit {

  health: HealthStatus | null = null;
  healthError = '';
  alerts: EmergencyAlert[] = [];
  alertsError = '';

  chatMessage = '';
  chatHistory: { role: 'user' | 'bot'; text: string; urgency?: string }[] = [];
  sending = false;
  chatError = '';

  constructor(private api: ApiService) {}

  ngOnInit(): void {
    this.api.getEmergencyHealth().subscribe({
      next: h => { this.health = h; },
      error: e => { this.healthError = e.message; }
    });
    this.api.getEmergencyAlerts().subscribe({
      next: a => { this.alerts = a; },
      error: e => { this.alertsError = e.message; }
    });

    this.chatHistory.push({
      role: 'bot',
      text: 'Scout Safety Assistant ready. Describe a situation in natural language — the XGBoost model will assess urgency and recommend action.'
    });
  }

  sendMessage(): void {
    const msg = this.chatMessage.trim();
    if (!msg || this.sending) return;
    this.chatHistory.push({ role: 'user', text: msg });
    this.chatMessage = '';
    this.sending = true;
    this.chatError = '';

    this.api.chatEmergency(msg).subscribe({
      next: (res: ChatResponse) => {
        this.chatHistory.push({
          role: 'bot',
          text: res.response,
          urgency: res.urgency
        });
        this.sending = false;
      },
      error: (e) => {
        this.chatError = e.message;
        this.chatHistory.push({
          role: 'bot',
          text: `⚠ API error: ${e.message}`
        });
        this.sending = false;
      }
    });
  }

  onKeydown(e: KeyboardEvent): void {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); this.sendMessage(); }
  }

  urgencyColor(u?: string): string {
    if (u === 'CRITICAL') return 'var(--crimson)';
    if (u === 'HIGH')     return '#ea580c';
    if (u === 'MEDIUM')   return 'var(--amber)';
    return 'var(--green-mid)';
  }
}
