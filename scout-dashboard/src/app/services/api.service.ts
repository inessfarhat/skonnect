import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Observable, throwError } from 'rxjs';
import { catchError, map } from 'rxjs/operators';

/**
 * Central API service — maps every backend microservice endpoint.
 *
 * NO silent fallbacks. Every method returns the real HTTP response or
 * throws so components can show proper error states.
 *
 * Dev proxy (proxy.conf.json):
 *   /api/activities  → http://localhost:8001
 *   /api/environment → http://localhost:8002
 *   /api/fidelisation→ http://localhost:8003
 *   /api/sponsoring  → http://localhost:8004
 *   /api/budget      → http://localhost:8005
 *   /api/emergency   → http://localhost:8006
 */
@Injectable({ providedIn: 'root' })
export class ApiService {

  private readonly ACTIVITIES   = '/api/activities';
  private readonly ENVIRONMENT  = '/api/environment';
  private readonly FIDELISATION = '/api/fidelisation';
  private readonly SPONSORING   = '/api/sponsoring';
  private readonly BUDGET       = '/api/budget';
  private readonly EMERGENCY    = '/api/emergency';

  constructor(private http: HttpClient) {}

  private handleError(url: string) {
    return (err: HttpErrorResponse): Observable<never> => {
      const msg = err.status === 0
        ? `Cannot reach ${url} — is the backend running?`
        : `${url} returned ${err.status}: ${err.statusText}`;
      console.error(msg, err);
      return throwError(() => new Error(msg));
    };
  }

  private get<T>(url: string): Observable<T> {
    return this.http.get<T>(url).pipe(catchError(this.handleError(url)));
  }

  private post<T>(url: string, body: unknown): Observable<T> {
    return this.http.post<T>(url, body).pipe(catchError(this.handleError(url)));
  }

  // ═══════════════════════════════════════════════════════════════
  // ACTIVITIES  (port 8001)
  // ═══════════════════════════════════════════════════════════════

  /** GET /activities — activity list from MLflow */
  getActivities(): Observable<Activity[]> {
    return this.get<Activity[]>(`${this.ACTIVITIES}/activities`);
  }

  getActivitiesHealth(): Observable<HealthStatus> {
    return this.get<HealthStatus>(`${this.ACTIVITIES}/health`);
  }

  /**
   * POST /predict/full
   * The model takes an activity_name (text) and runs TF-IDF + SVD + KMeans.
   * category is optional metadata.
   */
  predictActivityFull(activityName: string, category = 'Autre'): Observable<ActivityPrediction> {
    return this.post<ActivityPrediction>(
      `${this.ACTIVITIES}/predict/full`,
      { activity_name: activityName, category }
    );
  }

  predictActivityMonitoring(unitName: string, monthlyCounts: number[]): Observable<MonitoringResult> {
    return this.post<MonitoringResult>(
      `${this.ACTIVITIES}/predict/monitoring`,
      { unit_name: unitName, monthly_counts: monthlyCounts }
    );
  }

  // ═══════════════════════════════════════════════════════════════
  // ENVIRONMENT  (port 8002)
  // ═══════════════════════════════════════════════════════════════

  getEnvironmentData(): Observable<EnvironmentData> {
    return this.get<EnvironmentData>(`${this.ENVIRONMENT}/data`);
  }

  predictZone(zone: ZoneInput): Observable<ZonePrediction> {
    return this.post<ZonePrediction>(`${this.ENVIRONMENT}/predict`, zone);
  }

  // ═══════════════════════════════════════════════════════════════
  // FIDELISATION  (port 8003)
  // ═══════════════════════════════════════════════════════════════

  getFidelisationData(): Observable<FidelisationData> {
    return this.get<FidelisationData>(`${this.FIDELISATION}/data`);
  }

  getMembersBySeason(season: string): Observable<SeasonData> {
    const encoded = encodeURIComponent(season);
    return this.get<SeasonData>(`${this.FIDELISATION}/data/by-season?season=${encoded}`);
  }

  getAvailableSeasons(): Observable<{ seasons: string[] }> {
    return this.get<{ seasons: string[] }>(`${this.FIDELISATION}/data/seasons`);
  }

getUnitsData(): Observable<{ units: UnitSummary[] }> {
  return this.getFidelisationData().pipe(
    map(d => {
      const unitMap = new Map<string, UnitSummary & { _name: string }>();

      d.members.forEach(m => {
        const unitName = m.unit || 'Inconnu';
        if (!unitMap.has(unitName)) {
          // Extraire le numéro depuis "Unité 3" → 3, sinon index
          const idMatch = unitName.match(/\d+/);
          const uid = idMatch ? parseInt(idMatch[0]) : unitMap.size + 1;

          unitMap.set(unitName, {
            unit_id: uid,
            _name: unitName,
            member_count: 0,
            avg_score: 0,
            avg_presence: 0,
            avg_participation: 0,
            critique_count: 0,
            excellent_count: 0,
          });
        }
        const u = unitMap.get(unitName)!;
        u.member_count++;
        u.avg_score         += m.global_score;
        u.avg_presence      += m.presence_score;
        u.avg_participation += m.participation_score;
        if (m.score_label === 'Critique')  u.critique_count++;
        if (m.score_label === 'Excellent') u.excellent_count++;
      });

      const units = Array.from(unitMap.values()).map(u => ({
        ...u,
        avg_score:         Math.round(u.avg_score / u.member_count),
        avg_presence:      Math.round(u.avg_presence / u.member_count),
        avg_participation: Math.round(u.avg_participation / u.member_count),
      }));

      return { units };
    })
  );
}

  predictScoutFull(scout: ScoutInput): Observable<ScoutPrediction> {
    return this.post<ScoutPrediction>(`${this.FIDELISATION}/predict/full`, scout);
  }

  getScouts(): Observable<{ total: number; scouts: ScoutInput[] }> {
    return this.get(`${this.FIDELISATION}/data/scouts`);
  }

  // ═══════════════════════════════════════════════════════════════
  // SPONSORING  (port 8004)
  // ═══════════════════════════════════════════════════════════════

  getSponsoringHealth(): Observable<HealthStatus> {
    return this.get<HealthStatus>(`${this.SPONSORING}/health`);
  }

  optimizeSponsors(payload: SponsorRankingRequest): Observable<SponsorOptimizationResult> {
    return this.post<SponsorOptimizationResult>(
      `${this.SPONSORING}/optimize/shap-and-milp`, payload
    );
  }

  // ═══════════════════════════════════════════════════════════════
  // BUDGET  (port 8005)
  // ═══════════════════════════════════════════════════════════════

  getBudgetSummary(): Observable<BudgetSummary> {
    return this.get<BudgetSummary>(`${this.BUDGET}/summary`);
  }

  getBudgetLineItems(): Observable<BudgetLineItem[]> {
    return this.get<BudgetLineItem[]>(`${this.BUDGET}/line-items`);
  }

  getBudgetForecast(): Observable<BudgetForecastPoint[]> {
    
    return this.get<BudgetForecastPoint[]>(`${this.BUDGET}/forecast`);
  }

  forecastBudget(steps = 4, model = 'sarima'): Observable<BudgetForecastResponse> {
    return this.post<BudgetForecastResponse>(
      `${this.BUDGET}/forecast/predict`,
      { steps, model, return_conf_int: false }
    );
  }

  detectBudgetSignals(activities: BudgetActivityInput[]): Observable<SignalDetectResponse> {
    return this.post<SignalDetectResponse>(
      `${this.BUDGET}/signals/detect`,
      { activities }
    );
  }

  // ═══════════════════════════════════════════════════════════════
  // EMERGENCY  (port 8006)
  // ═══════════════════════════════════════════════════════════════

  getEmergencyHealth(): Observable<HealthStatus> {
    return this.get<HealthStatus>(`${this.EMERGENCY}/health`);
  }

  chatEmergency(message: string): Observable<ChatResponse> {
    return this.post<ChatResponse>(`${this.EMERGENCY}/chat`, { message });
  }

  getEmergencyAlerts(): Observable<EmergencyAlert[]> {
    return this.get<EmergencyAlert[]>(`${this.EMERGENCY}/alerts`);
  }
}

// ═══════════════════════════════════════════════════════════════
// TYPE DEFINITIONS  (matching exact backend response shapes)
// ═══════════════════════════════════════════════════════════════

export interface HealthStatus {
  status: string;
  [key: string]: unknown;
}

// ── Activities ──────────────────────────────────────────────────
export interface Activity {
  id: string;
  name: string;
  category: string;
  participantCount: number;
  date: string;
  status: string;
  risk_level: string;
  participation_score: number;
}

export interface ActivityPrediction {
  activity: string;
  inspiration_score: number;
  novelty_score: number;
  recommendation: string;
  cluster_id: number;
  cluster_label: string;
  similarity_max_tn: number;
}

export interface MonitoringResult {
  unit: string;
  risk_score: number;
  risk_level: string;
  alert: boolean;
  n_anomalies: number;
  n_inactive_months: number;
  n_surge_months: number;
  last_3m_average: number;
  z_scores: number[];
}

// ── Environment ─────────────────────────────────────────────────
export interface EnvironmentData {
  airQualityIndex: number;
  waterQualityStatus: string;
  noiseLevel: number;
  temperature: number;
  totalZones?: number;                  // ← ajoute
  topPollutedZones?: PollutedZone[];    // ← ajoute
  accuracy?: number;
  cv_mean?: number;
  silhouette_score?: number;
  trend: { date: string; aqi: number; noise: number; temperature: number }[];
}

export interface PollutedZone {          // ← nouvelle interface
  name: string;
  governorate: string;
  pollution_score: number;
  risk_level: string;
  pollution_type: string;
}

export interface ZoneInput {
  Pollution_Score: number;
  Valeur_Mesuree: number;
  Rayon_Impact_km: number;
  Niveau_Risque: string;
  Type_Pollution: string;
  jours_depuis_mesure?: number;
}

export interface ZonePrediction {
  succes: boolean;
  predictions: {
    kmeans: { cluster: number; label: string; priorite_score: number };
    random_forest: { niveau_risque: string; confidence: string };
    svm: { niveau_risque: string };
  };
  recommandation: string;
  urgence: string;
  sdgs: string[];
}

// ── Fidelisation ────────────────────────────────────────────────
export interface FidelisationData {
  totalMembers: number;
  loyaltyScore: number;
  activeMemberCount: number;
  participationRate: number;
  averageChurnProbability: number;
  labelDistribution: Record<string, number>;
  trend: { period: string; score: number }[];
  members: MemberRecord[];
}

export interface MemberRecord {
  id: string;
  name: string;
  unit: string;
  season: string;
  status: string;
  score_label: string;
  global_score: number;
  presence_score: number;
  participation_score: number;
  discipline_score: number;
  loyaltyScore: number;
  churnProbability: number;
  risk_label: string;
  segment: string;
  segment_label: string;
  participationRate: number;
  n_saisons: number;
  nb_accidents: number;
}

export interface SeasonData {
  season: string;
  total: number;
  members: SeasonMember[];
}

export interface SeasonMember {
  membre_id: number;
  name: string;
  unit_id: number;
  scout_season: string;
  global_score: number;
  score_label: string;
  presence_score: number;
  participation_score: number;
  discipline_score: number;
  nb_accidents: number;
  n_saisons: number;
  churn_probability: number;
  risk_label: string;
  segment: string;
}

export interface UnitSummary {
  unit_id: number;
  member_count: number;
  avg_score: number;
  avg_presence: number;
  avg_participation: number;
  critique_count: number;
  excellent_count: number;
}

export interface ScoutInput {
  membre_id: number;
  presence_score: number;
  participation_score: number;
  discipline_score: number;
  categories_visited: number;
  nb_accidents: number;
  scout_level_num: number;
  n_saisons: number;
}

export interface ScoutPrediction {
  membre_id: number;
  churn_probability: number;
  churn_label: string;
  segment: string;
  recommendation: string;
}

// ── Sponsoring ──────────────────────────────────────────────────
export interface SponsorRankingRequest {
  sponsors: SponsorTransaction[];
  budget_tnd?: number;
  max_sponsors?: number;
}

export interface SponsorTransaction {
  sponsor_id: string;
  name: string;
  industry: string;
  features: Record<string, number>;
}

export interface SponsorOptimizationResult {
  shap_ranking: { ranking: SponsorRankResult[]; total_sponsors: number };
  milp: {
    total_roi_tnd: number;
    budget_used_tnd: number;
    budget_total_tnd: number;
    nb_selected: number;
    selected_sponsors: SponsorRankResult[];
    conclusion: string;
  };
  status: string;
}

export interface SponsorRankResult {
  shap_rank: number;
  sponsor_id: string;
  name: string;
  industry: string;
  shap_predicted_value: number;
  classification: string;
  nlp_quality_avg: number;
  nb_transactions: number;
}

// ── Budget ──────────────────────────────────────────────────────
export interface BudgetSummary {
  totalBudget: number;
  totalSpent: number;
  remaining: number;
  currency: string;
  best_model?: string;
}

export interface BudgetLineItem {
  id: string;
  name: string;
  allocated: number;
  spent: number;
  remaining: number;
}

export interface BudgetForecastPoint {
  period: string;
  actual: number;
  forecasted: number;
}

export interface BudgetForecastResponse {
  season: string;
  forecast_season_budget_tnd: number;
  average_per_quarter_tnd: number;
  quarterly_forecast: { quarter: string; budget_tnd: number }[];
  trend: string;
  risk_level: string;
  decision: string;
  message: string;
}

export interface BudgetActivityInput {
  activity_id: number;
  activity_name: string;
  planned_budget: number;
  actual_expense: number;
  quarter: number;
  scout_season: string;
  category_label: string;
  unit_type: string;
}

export interface SignalDetectResponse {
  report_date: string;
  total: number;
  flagged: number;
  results: SignalResult[];
  summary: Record<string, number>;
  status: string;
}

export interface SignalResult {
  activity_id: number;
  activity_name: string;
  planned_budget: number;
  actual_expense: number;
  taux_execution: number;
  signal_score: number;
  signal_level: string;
  reason: string;
  recommendation: string;
}

// ── Emergency ───────────────────────────────────────────────────
export interface ChatResponse {
  response: string;
  alerts_count: number;
  urgency: string;
  action: string;
  confidence: string;
}

export interface EmergencyAlert {
  alert_type: string;
  confidence: number;
  status?: string;
  [key: string]: unknown;
}
