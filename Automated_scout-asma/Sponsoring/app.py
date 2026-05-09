# =============================================================
# IMPORTS
# =============================================================
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, Literal, List, Dict
from pathlib import Path
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
import time
import numpy as np
import joblib
import shap
import pulp
import logging
import pyodbc
import calendar as _calendar
import requests as _requests_sp

# =============================================================
# DB + LOGGING
# =============================================================
DB_CONN_SP = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=host.docker.internal,1433;"
    "DATABASE=DWH_SCOUT;"
    "UID=sa;PWD=NewStrongPassword123!"
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# =============================================================
# MODELS
# =============================================================
MODELS_DIR = Path(__file__).parent / "models"

clf_model     = joblib.load(MODELS_DIR / "model_classification.pkl")
reg_model     = joblib.load(MODELS_DIR / "model_regression.pkl")
label_encoder = joblib.load(MODELS_DIR / "label_encoder.pkl")

reg_scaler = reg_model.named_steps['scaler']
xgb_reg    = reg_model.named_steps['reg']

shap_explainer = shap.TreeExplainer(xgb_reg)

clf_sc = clf_model.named_steps.get('sc') or clf_model.named_steps.get('scaler')
logger.info(f"[STARTUP] reg_scaler  n_features={reg_scaler.n_features_in_}")
logger.info(f"[STARTUP] clf_scaler  n_features={clf_sc.n_features_in_ if clf_sc else 'N/A'}")

# =============================================================
# FEATURES — ordre exact Colab
# =============================================================
REG_FEAT_HIST  = ['industry_enc', 'contribution_type_enc', 'sponsor_frequency',
                  'season_enc', 'category_id', 'mo', 'value_vs_industry_avg']
REG_FEAT_NLP   = ['nlp_avg_sentiment', 'nlp_avg_quality']
REG_FEAT_SCRAP = ['scraping_industry_avg', 'scraping_industry_nb']
REG_FEATURES   = REG_FEAT_HIST + REG_FEAT_NLP + REG_FEAT_SCRAP  # 11

CLF_FEAT_HIST  = ['industry_enc', 'sponsor_frequency', 'sponsor_avg_value',
                  'value_vs_industry_avg', 'season_enc', 'category_id', 'mo']
CLF_FEAT_NLP   = ['nlp_avg_sentiment', 'nlp_avg_quality', 'nlp_nb_posts']
CLF_FEAT_SCRAP = ['scraping_industry_avg', 'scraping_industry_nb']
CLF_FEATURES   = CLF_FEAT_HIST + CLF_FEAT_NLP + CLF_FEAT_SCRAP  # 12

# =============================================================
# CONSTANTES
# =============================================================
COST_RATIO    = 0.10
MAX_C_DEFAULT = 12

# =============================================================
# FASTAPI APP
# =============================================================
app = FastAPI(
    title="Sponsoring ML API",
    version="7.1.0",
    description=(
        "API de recommandation de sponsors :\n"
        "- /optimize/shap-and-milp  → Point principal : SHAP ranking + MILP\n"
        "  Envoyer TOUTES les transactions (pas agrégées) — l'API groupe par sponsor_id\n"
        "  comme le Colab : shap_df.groupby('sponsor_id').agg(mean)\n"
        "- /predict/shap/ranking    → SHAP ranking seul\n"
        "- /optimize/milp           → MILP seul\n"
        "- /predict/full            → Classif + Reg + SHAP pour 1 transaction"
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================
# PROMETHEUS METRICS — defined BEFORE any middleware that uses them
# =============================================================
SERVICE_NAME        = "sponsoring"
BASELINE_ACCURACY   = 0.82
BASELINE_CONFIDENCE = 0.75

REQUEST_COUNT = Counter(
    'api_requests_total',
    'Total API requests',
    ['service', 'endpoint', 'method', 'status']
)
REQUEST_LATENCY = Histogram(
    'api_request_duration_seconds',
    'Request latency in seconds',
    ['service', 'endpoint'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0]
)
MODEL_ACCURACY = Gauge(
    'model_accuracy',
    'Model accuracy vs baseline',
    ['service']
)
MODEL_CONFIDENCE = Gauge(
    'model_confidence_avg',
    'Avg prediction confidence',
    ['service']
)
DRIFT_SCORE = Gauge(
    'data_drift_score',
    'Data drift score',
    ['service']
)
MISSING_VALUES_RATIO = Gauge(
    'data_missing_values_ratio',
    'Missing values ratio',
    ['service']
)
PREDICTION_COUNT = Counter(
    'model_predictions_total',
    'Total predictions',
    ['service', 'result']
)

MODEL_ACCURACY.labels(service=SERVICE_NAME).set(BASELINE_ACCURACY)
MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(BASELINE_CONFIDENCE)
DRIFT_SCORE.labels(service=SERVICE_NAME).set(0.0)
MISSING_VALUES_RATIO.labels(service=SERVICE_NAME).set(0.0)

# =============================================================
# MIDDLEWARE — defined AFTER metrics so REQUEST_COUNT exists
# =============================================================
@app.middleware("http")
async def metrics_middleware(request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    REQUEST_COUNT.labels(
        service=SERVICE_NAME,
        endpoint=request.url.path,
        method=request.method,
        status=response.status_code
    ).inc()
    REQUEST_LATENCY.labels(
        service=SERVICE_NAME,
        endpoint=request.url.path
    ).observe(duration)
    return response

# =============================================================
# SCHEMAS PYDANTIC
# =============================================================
class SponsorFeatures(BaseModel):
    industry_enc:           float = Field(..., example=7.0)
    contribution_type_enc:  float = Field(..., example=1.0)
    sponsor_frequency:      float = Field(..., example=4.0)
    season_enc:             float = Field(..., example=3.0)
    category_id:            int   = Field(..., example=1)
    mo:                     int   = Field(..., example=10)
    value_vs_industry_avg:  float = Field(..., example=1.03)
    nlp_avg_sentiment:      float = Field(..., example=0.36)
    nlp_avg_quality:        float = Field(..., example=0.65)
    scraping_industry_avg:  float = Field(..., example=4140.0)
    scraping_industry_nb:   float = Field(..., example=6.0)
    sponsor_avg_value:      float = Field(..., example=4009.0)
    nlp_nb_posts:           float = Field(..., example=8.0)


class SponsorTransaction(BaseModel):
    sponsor_id: str
    name:       str
    industry:   str
    features:   SponsorFeatures


class RankingRequest(BaseModel):
    sponsors:     List[SponsorTransaction]
    budget_tnd:   Optional[float] = Field(None)
    max_sponsors: int             = Field(12)


class SponsorMILP(BaseModel):
    sponsor_id:           str
    name:                 str
    industry:             str
    shap_predicted_value: float
    nlp_quality_avg:      float = 0.5


class MILPRequest(BaseModel):
    sponsors:     List[SponsorMILP]
    budget_tnd:   Optional[float] = Field(None)
    max_sponsors: int             = Field(12)


class SponsorInput(BaseModel):
    industry_enc:           float = Field(..., example=7.0)
    contribution_type_enc:  float = Field(..., example=1.0)
    sponsor_frequency:      float = Field(..., example=4.0)
    sponsor_avg_value:      float = Field(..., example=4009.0)
    value_vs_industry_avg:  float = Field(..., example=1.03)
    season_enc:             float = Field(..., example=3.0)
    category_id:            int   = Field(..., example=1)
    mo:                     int   = Field(..., example=10)
    nlp_avg_sentiment:      float = Field(..., example=0.36)
    nlp_avg_quality:        float = Field(..., example=0.65)
    nlp_nb_posts:           float = Field(..., example=8.0)
    scraping_industry_avg:  float = Field(..., example=4140.0)
    scraping_industry_nb:   float = Field(..., example=6.0)


class ClassificationOutput(BaseModel):
    prediction_label:      Literal["HIGH", "LOW"]
    prediction_proba_high: float
    prediction_proba_low:  float
    status:                str


class RegressionOutput(BaseModel):
    predicted_value_tnd: float
    predicted_value_log: float
    status:              str


class SHAPFeature(BaseModel):
    feature:    str
    shap_value: float
    source:     Literal["SQL", "NLP", "Scraping"]
    direction:  Literal["positive", "negative"]


class SHAPOutput(BaseModel):
    predicted_value_tnd: float
    global_importance:   List[SHAPFeature]
    top3_features:       List[SHAPFeature]
    interpretation:      str
    status:              str


class SponsorRankResult(BaseModel):
    shap_rank:            int
    sponsor_id:           str
    name:                 str
    industry:             str
    shap_predicted_value: float
    classification:       Literal["HIGH", "LOW"]
    top3_features:        List[SHAPFeature]
    top3_explanation:     str
    nlp_quality_avg:      float
    nb_transactions:      int


class RankingOutput(BaseModel):
    ranking:        List[SponsorRankResult]
    total_sponsors: int
    status:         str


class MILPSponsorResult(BaseModel):
    sponsor_id:           str
    name:                 str
    industry:             str
    shap_rank:            int
    shap_predicted_value: float
    cost_to_acquire:      float
    adjusted_roi:         float
    roi_ratio:            float
    selected:             bool
    milp_status:          str
    milp_decision:        str
    milp_detail:          str


class MILPOutput(BaseModel):
    status_solver:       str
    total_roi_tnd:       float
    budget_used_tnd:     float
    budget_total_tnd:    float
    budget_pct_used:     float
    nb_selected:         int
    nb_max:              int
    selected_sponsors:   List[MILPSponsorResult]
    backup_sponsors:     List[MILPSponsorResult]
    shap_top1_confirmed: bool
    conclusion:          str
    status:              str


class ShapAndMilpOutput(BaseModel):
    shap_ranking: RankingOutput
    milp:         MILPOutput
    status:       str


class FullPredictionOutput(BaseModel):
    classification: ClassificationOutput
    regression:     RegressionOutput
    shap:           SHAPOutput
    status:         str


# =============================================================
# HELPERS
# =============================================================
def feature_source(feat: str) -> str:
    if feat in REG_FEAT_NLP:   return "NLP"
    if feat in REG_FEAT_SCRAP: return "Scraping"
    return "SQL"


def build_clf_vector(d: SponsorInput) -> np.ndarray:
    return np.array([[
        d.industry_enc, d.sponsor_frequency, d.sponsor_avg_value,
        d.value_vs_industry_avg, d.season_enc, d.category_id, d.mo,
        d.nlp_avg_sentiment, d.nlp_avg_quality, d.nlp_nb_posts,
        d.scraping_industry_avg, d.scraping_industry_nb,
    ]])


def build_clf_vector_from_avg(avg: dict) -> np.ndarray:
    return np.array([[
        avg['industry_enc'],
        avg['sponsor_frequency'],
        avg['sponsor_avg_value'],
        avg['value_vs_industry_avg'],
        avg['season_enc'],
        avg['category_id'],
        avg['mo'],
        avg['nlp_avg_sentiment'],
        avg['nlp_avg_quality'],
        avg['nlp_nb_posts'],
        avg['scraping_industry_avg'],
        avg['scraping_industry_nb'],
    ]])


def build_reg_vector(d: SponsorInput) -> np.ndarray:
    return np.array([[
        d.industry_enc, d.contribution_type_enc, d.sponsor_frequency,
        d.season_enc, d.category_id, d.mo, d.value_vs_industry_avg,
        d.nlp_avg_sentiment, d.nlp_avg_quality,
        d.scraping_industry_avg, d.scraping_industry_nb,
    ]])


def build_reg_vector_from_features(d: SponsorFeatures) -> np.ndarray:
    return np.array([[
        d.industry_enc, d.contribution_type_enc, d.sponsor_frequency,
        d.season_enc, d.category_id, d.mo, d.value_vs_industry_avg,
        d.nlp_avg_sentiment, d.nlp_avg_quality,
        d.scraping_industry_avg, d.scraping_industry_nb,
    ]])


def compute_shap_single(d_features: SponsorFeatures):
    X        = build_reg_vector_from_features(d_features)
    X_scaled = reg_scaler.transform(X)
    raw_shap = shap_explainer.shap_values(X_scaled)
    sv       = raw_shap[0] if not isinstance(raw_shap, list) else raw_shap[0][0]
    y_log    = float(xgb_reg.predict(X_scaled)[0])
    y_real   = float(np.expm1(y_log))
    return y_real, np.array(sv)


def build_shap_features(avg_shap: np.ndarray) -> List[SHAPFeature]:
    feats = [
        SHAPFeature(
            feature=f,
            shap_value=round(float(v), 4),
            source=feature_source(f),
            direction="positive" if v >= 0 else "negative"
        )
        for f, v in zip(REG_FEATURES, avg_shap)
    ]
    feats.sort(key=lambda x: abs(x.shap_value), reverse=True)
    return feats


def run_milp(
    sponsors_milp: List[SponsorMILP],
    budget_tnd: Optional[float],
    max_sponsors: int
) -> MILPOutput:
    n = len(sponsors_milp)

    costs        = [sp.shap_predicted_value * COST_RATIO for sp in sponsors_milp]
    adjusted_roi = [
        sp.shap_predicted_value * (1 + sp.nlp_quality_avg * 0.20)
        for sp in sponsors_milp
    ]

    budget = budget_tnd if budget_tnd else sum(costs) * 0.60
    MAX_C  = max_sponsors

    prob = pulp.LpProblem("Sponsor_MILP_SHAP", pulp.LpMaximize)
    x    = [pulp.LpVariable(f"x{i}", cat='Binary') for i in range(n)]

    prob += pulp.lpSum(adjusted_roi[i] * x[i] for i in range(n))
    prob += pulp.lpSum(costs[i]        * x[i] for i in range(n)) <= budget
    prob += pulp.lpSum(x[i]                   for i in range(n)) <= MAX_C
    prob.solve(pulp.PULP_CBC_CMD(msg=0))

    sel_idx     = [i for i in range(n) if x[i].value() == 1]
    total_roi   = pulp.value(prob.objective) or 0.0
    budget_used = sum(costs[i] for i in sel_idx)

    shap_top1_name      = sponsors_milp[0].name
    shap_top1_confirmed = 0 in sel_idx

    all_results = []
    for i, sp in enumerate(sponsors_milp):
        shap_rank = i + 1
        ratio     = adjusted_roi[i] / costs[i] if costs[i] > 0 else 0.0
        is_sel    = i in sel_idx

        if is_sel:
            milp_status   = "✅ CONFIRME SHAP"
            milp_decision = f"➜ MILP CONFIRME : contribue au ROI total ({total_roi:,.0f} TND)"
        else:
            milp_status   = "⚠️ ÉCARTE SHAP"
            milp_decision = (
                f"➜ MILP ÉCARTE : d'autres combinaisons maximisent mieux le ROI "
                f"sous contrainte budget={budget:,.0f} TND / max {MAX_C} sponsors"
            )

        milp_detail = (
            f"  Valeur SHAP    : {sp.shap_predicted_value:,.0f} TND\n"
            f"  Coût           : {costs[i]:,.0f} TND\n"
            f"  ROI ajusté NLP : {adjusted_roi[i]:,.0f} TND\n"
            f"  Ratio ROI/Coût : {ratio:.1f}x"
        )

        all_results.append(MILPSponsorResult(
            sponsor_id=sp.sponsor_id,
            name=sp.name,
            industry=sp.industry,
            shap_rank=shap_rank,
            shap_predicted_value=round(sp.shap_predicted_value, 2),
            cost_to_acquire=round(costs[i], 2),
            adjusted_roi=round(adjusted_roi[i], 2),
            roi_ratio=round(ratio, 2),
            selected=is_sel,
            milp_status=milp_status,
            milp_decision=milp_decision,
            milp_detail=milp_detail,
        ))

    selected_sponsors = [r for r in all_results if r.selected]
    not_selected      = [r for r in all_results if not r.selected]
    backup            = sorted(not_selected, key=lambda r: r.roi_ratio, reverse=True)[:3]

    if shap_top1_confirmed:
        conclusion = (
            f"✅ ACCORD TOTAL\n"
            f"  MILP confirme le #1 SHAP ('{shap_top1_name}')\n"
            f"  Budget suffisant + ROI maximal → recommandation fiable."
        )
    else:
        milp_roi   = sum(r.adjusted_roi for r in selected_sponsors)
        shap1_roi  = adjusted_roi[0]
        shap1_cost = costs[0]
        conclusion = (
            f"⚠️ DIVERGENCE DÉTECTÉE\n"
            f"  SHAP recommande '{shap_top1_name}' comme #1\n"
            f"  MILP ne le retient pas car :\n"
            f"  → Coût ({shap1_cost:,.0f} TND) trop élevé pour la contrainte budgétaire\n"
            f"  → ROI seul : {shap1_roi:,.0f} TND vs combinaison MILP : {milp_roi:,.0f} TND\n"
            f"  💡 Ce n'est pas un mauvais sponsor — contrainte budgétaire uniquement."
        )

    return MILPOutput(
        status_solver=pulp.LpStatus[prob.status],
        total_roi_tnd=round(total_roi, 2),
        budget_used_tnd=round(budget_used, 2),
        budget_total_tnd=round(budget, 2),
        budget_pct_used=round(budget_used / budget * 100, 1) if budget > 0 else 0.0,
        nb_selected=len(selected_sponsors),
        nb_max=MAX_C,
        selected_sponsors=selected_sponsors,
        backup_sponsors=backup,
        shap_top1_confirmed=shap_top1_confirmed,
        conclusion=conclusion,
        status="success"
    )


# =============================================================
# CORE : groupe transactions par sponsor_id + calcule moyenne
# =============================================================
def compute_ranking_from_transactions(
        transactions: List[SponsorTransaction]) -> List[dict]:
    CLF_ATTRS = [
        'industry_enc', 'sponsor_frequency', 'sponsor_avg_value',
        'value_vs_industry_avg', 'season_enc', 'category_id', 'mo',
        'nlp_avg_sentiment', 'nlp_avg_quality', 'nlp_nb_posts',
        'scraping_industry_avg', 'scraping_industry_nb',
    ]

    sponsor_data: Dict[str, dict] = {}

    for tx in transactions:
        sid          = tx.sponsor_id
        y_real, sv   = compute_shap_single(tx.features)

        if sid not in sponsor_data:
            sponsor_data[sid] = {
                "sponsor_id":  sid,
                "name":        tx.name,
                "industry":    tx.industry,
                "y_reals":     [],
                "shap_arrays": [],
                "clf_acc":     {attr: [] for attr in CLF_ATTRS},
            }

        sponsor_data[sid]["y_reals"].append(y_real)
        sponsor_data[sid]["shap_arrays"].append(sv)

        f = tx.features
        for attr in CLF_ATTRS:
            sponsor_data[sid]["clf_acc"][attr].append(float(getattr(f, attr)))

    results = []
    for sid, data in sponsor_data.items():
        nb_tx    = len(data["y_reals"])
        avg_y    = float(np.mean(data["y_reals"]))
        avg_shap = np.mean(data["shap_arrays"], axis=0)
        avg_clf  = {attr: float(np.mean(vals)) for attr, vals in data["clf_acc"].items()}

        X_clf          = build_clf_vector_from_avg(avg_clf)
        pred           = int(clf_model.predict(X_clf)[0])
        classification = "HIGH" if pred == 1 else "LOW"

        all_feats = build_shap_features(avg_shap)
        top3      = all_feats[:3]
        lines     = [
            f"{'▲' if f.direction == 'positive' else '▼'} "
            f"{f.feature} ({f.shap_value:+.3f}) [{f.source}]"
            for f in top3
        ]

        avg_nlp = float(np.mean(data["clf_acc"]["nlp_avg_quality"]))

        results.append({
            "sponsor_id":           sid,
            "name":                 data["name"],
            "industry":             data["industry"],
            "shap_predicted_value": avg_y,
            "classification":       classification,
            "top3_features":        top3,
            "top3_explanation":     " | ".join(lines),
            "nlp_quality_avg":      avg_nlp,
            "nb_transactions":      nb_tx,
        })

    results.sort(key=lambda x: x["shap_predicted_value"], reverse=True)
    return results


# =============================================================
# ROUTES
# =============================================================

@app.get("/metrics", tags=["Système"])
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health", tags=["Système"])
def health():
    clf_sc_h = clf_model.named_steps.get('sc') or clf_model.named_steps.get('scaler')
    return {
        "status":         "ok",
        "service":        SERVICE_NAME,
        "version":        "7.1.0",
        "clf_n_features": int(clf_sc_h.n_features_in_) if clf_sc_h else "N/A",
        "reg_n_features": int(reg_scaler.n_features_in_),
        "reg_features":   REG_FEATURES,
        "clf_features":   CLF_FEATURES,
        "cost_ratio":     COST_RATIO,
        "note":           "shap_predicted_value is in real TND (expm1 applied)",
    }


@app.post("/optimize/shap-and-milp", response_model=ShapAndMilpOutput, tags=["Principal"])
def shap_and_milp(req: RankingRequest):
    if not req.sponsors:
        raise HTTPException(status_code=400, detail="Liste de sponsors vide.")
    try:
        results = compute_ranking_from_transactions(req.sponsors)

        ranking = [
            SponsorRankResult(
                shap_rank=i + 1,
                sponsor_id=r["sponsor_id"],
                name=r["name"],
                industry=r["industry"],
                shap_predicted_value=round(r["shap_predicted_value"], 2),
                classification=r["classification"],
                top3_features=r["top3_features"],
                top3_explanation=r["top3_explanation"],
                nlp_quality_avg=round(r["nlp_quality_avg"], 4),
                nb_transactions=r["nb_transactions"],
            )
            for i, r in enumerate(results)
        ]

        ranking_out = RankingOutput(
            ranking=ranking, total_sponsors=len(ranking), status="success"
        )

        sponsors_milp = [
            SponsorMILP(
                sponsor_id=r.sponsor_id,
                name=r.name,
                industry=r.industry,
                shap_predicted_value=r.shap_predicted_value,
                nlp_quality_avg=r.nlp_quality_avg,
            )
            for r in ranking
        ]
        milp_out = run_milp(sponsors_milp, req.budget_tnd, req.max_sponsors)

        logger.info(
            f"[shap-and-milp] {len(ranking)} sponsors | "
            f"top1={ranking[0].name} ({ranking[0].shap_predicted_value:,.0f} TND) | "
            f"MILP budget={milp_out.budget_total_tnd:,.0f} TND | "
            f"ROI total={milp_out.total_roi_tnd:,.0f} TND | "
            f"sélectionnés={milp_out.nb_selected}"
        )

        PREDICTION_COUNT.labels(service=SERVICE_NAME, result=str(milp_out.status_solver)).inc()
        if ranking:
            MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(
                min(1.0, ranking[0].shap_predicted_value / max(r.shap_predicted_value for r in ranking))
            )

        return ShapAndMilpOutput(
            shap_ranking=ranking_out, milp=milp_out, status="success"
        )
    except Exception as e:
        logger.error(f"[shap-and-milp ERROR] {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"[shap-and-milp] {str(e)}")


@app.post("/predict/shap/ranking", response_model=RankingOutput, tags=["SHAP"])
def predict_shap_ranking(req: RankingRequest):
    if not req.sponsors:
        raise HTTPException(status_code=400, detail="Liste vide.")
    try:
        results = compute_ranking_from_transactions(req.sponsors)
        ranking = [
            SponsorRankResult(
                shap_rank=i + 1,
                sponsor_id=r["sponsor_id"],
                name=r["name"],
                industry=r["industry"],
                shap_predicted_value=round(r["shap_predicted_value"], 2),
                classification=r["classification"],
                top3_features=r["top3_features"],
                top3_explanation=r["top3_explanation"],
                nlp_quality_avg=round(r["nlp_quality_avg"], 4),
                nb_transactions=r["nb_transactions"],
            )
            for i, r in enumerate(results)
        ]
        return RankingOutput(ranking=ranking, total_sponsors=len(ranking), status="success")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"[shap/ranking] {str(e)}")


@app.post("/optimize/milp", response_model=MILPOutput, tags=["MILP"])
def optimize_milp(req: MILPRequest):
    if not req.sponsors:
        raise HTTPException(status_code=400, detail="Liste vide.")
    try:
        sponsors_sorted = sorted(
            req.sponsors,
            key=lambda s: s.shap_predicted_value,
            reverse=True
        )
        return run_milp(sponsors_sorted, req.budget_tnd, req.max_sponsors)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"[milp] {str(e)}")


@app.post("/predict/classification", response_model=ClassificationOutput, tags=["Prédiction"])
def predict_classification(data: SponsorInput):
    try:
        X     = build_clf_vector(data)
        proba = clf_model.predict_proba(X)[0]
        pred  = int(clf_model.predict(X)[0])
        return ClassificationOutput(
            prediction_label="HIGH" if pred == 1 else "LOW",
            prediction_proba_high=round(float(np.clip(proba[1], 0, 1)), 4),
            prediction_proba_low=round(float(np.clip(proba[0], 0, 1)), 4),
            status="success"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"[classification] {str(e)}")


@app.post("/predict/regression", response_model=RegressionOutput, tags=["Prédiction"])
def predict_regression(data: SponsorInput):
    try:
        X      = build_reg_vector(data)
        X_sc   = reg_scaler.transform(X)
        y_log  = float(xgb_reg.predict(X_sc)[0])
        y_real = float(np.expm1(y_log))
        return RegressionOutput(
            predicted_value_tnd=round(y_real, 2),
            predicted_value_log=round(y_log, 4),
            status="success"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"[regression] {str(e)}")


@app.post("/predict/shap", response_model=SHAPOutput, tags=["Prédiction"])
def predict_shap(data: SponsorInput):
    try:
        X        = build_reg_vector(data)
        X_scaled = reg_scaler.transform(X)
        raw_shap = shap_explainer.shap_values(X_scaled)
        sv       = raw_shap[0] if not isinstance(raw_shap, list) else raw_shap[0][0]
        y_log    = float(xgb_reg.predict(X_scaled)[0])
        y_real   = float(np.expm1(y_log))

        all_feats     = build_shap_features(np.array(sv))
        top3          = all_feats[:3]
        top_feat      = top3[0]
        direction_txt = "augmente" if top_feat.direction == "positive" else "diminue"

        return SHAPOutput(
            predicted_value_tnd=round(y_real, 2),
            global_importance=all_feats,
            top3_features=top3,
            interpretation=(
                f"Feature la plus influente : '{top_feat.feature}' [{top_feat.source}] "
                f"— {direction_txt} la valeur prédite (SHAP={top_feat.shap_value:+.3f}). "
                f"Valeur estimée : {y_real:,.0f} TND."
            ),
            status="success"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"[shap] {str(e)}")


@app.post("/predict/full", response_model=FullPredictionOutput, tags=["Prédiction"])
def predict_full(data: SponsorInput):
    return FullPredictionOutput(
        classification=predict_classification(data),
        regression=predict_regression(data),
        shap=predict_shap(data),
        status="success"
    )


# =============================================================
# DASHBOARD ROUTES
# =============================================================
MLFLOW_URL_SP = "http://mlflow:5000"


def _search_runs_sp(experiment_name: str):
    try:
        r = _requests_sp.get(
            f"{MLFLOW_URL_SP}/api/2.0/mlflow/experiments/get-by-name",
            params={"experiment_name": experiment_name}, timeout=5
        )
        if r.status_code != 200:
            return []
        exp_id = r.json()["experiment"]["experiment_id"]
        r2 = _requests_sp.post(
            f"{MLFLOW_URL_SP}/api/2.0/mlflow/runs/search",
            json={"experiment_ids": [exp_id], "max_results": 50}, timeout=5
        )
        return r2.json().get("runs", []) if r2.status_code == 200 else []
    except Exception:
        return []


def _ms(run, key, default=None):
    for m in run.get("data", {}).get("metrics", []):
        if m["key"] == key: return m["value"]
    return default


def _ps(run, key, default=None):
    for p in run.get("data", {}).get("params", []):
        if p["key"] == key: return p["value"]
    return default


def get_db_conn_sp():
    return pyodbc.connect(DB_CONN_SP)


@app.get("/data", tags=["Dashboard"])
def get_sponsoring_data():
    try:
        conn   = get_db_conn_sp()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                f.sponsor_id,
                s.name,
                s.industry,
                s.sponsor_code,
                COUNT(*)                                        as nb_transactions,
                SUM(TRY_CAST(f.estimated_value AS FLOAT))       as total_contributions,
                AVG(TRY_CAST(f.estimated_value AS FLOAT))       as avg_contribution,
                COUNT(DISTINCT f.activity_id)                   as nb_activities
            FROM dbo.Fact_Sponsoring f
            LEFT JOIN dbo.Dim_Sponsor s ON f.sponsor_id = s.sponsor_id
            GROUP BY f.sponsor_id, s.name, s.industry, s.sponsor_code
            ORDER BY SUM(TRY_CAST(f.estimated_value AS FLOAT)) DESC
        """)
        sponsor_rows = cursor.fetchall()

        cursor.execute("""
            SELECT contribution_type,
                   COUNT(*) as nb,
                   SUM(TRY_CAST(estimated_value AS FLOAT)) as total
            FROM dbo.Fact_Sponsoring
            GROUP BY contribution_type
        """)
        type_rows = cursor.fetchall()

        cursor.execute("""
            SELECT contribution_nature,
                   COUNT(*) as nb,
                   SUM(TRY_CAST(estimated_value AS FLOAT)) as total
            FROM dbo.Fact_Sponsoring
            GROUP BY contribution_nature
            ORDER BY SUM(TRY_CAST(estimated_value AS FLOAT)) DESC
        """)
        nature_rows = cursor.fetchall()

        cursor.execute("""
            SELECT t.year, t.month, t.scout_season,
                   SUM(TRY_CAST(f.estimated_value AS FLOAT)) as total
            FROM dbo.Fact_Sponsoring f
            LEFT JOIN dbo.Dim_Time t ON f.date_id = t.date_id
            WHERE t.year IS NOT NULL AND t.month IS NOT NULL
            GROUP BY t.year, t.month, t.scout_season
            ORDER BY t.year, t.month
        """)
        trend_rows = cursor.fetchall()
        conn.close()

        sponsors = []
        for row in sponsor_rows:
            total = float(row[5] or 0)
            sponsors.append({
                "id":                 str(row[0]),
                "name":               row[1] or f"Sponsor {row[0]}",
                "industry":           row[2] or "Non défini",
                "sponsor_code":       row[3] or "",
                "nb_transactions":    int(row[4] or 0),
                "contributionAmount": round(total, 2),
                "avg_contribution":   round(float(row[6] or 0), 2),
                "nb_activities":      int(row[7] or 0),
                "partnershipStatus":  "active" if total > 1000 else "pending",
            })

        contribution_types = {
            str(row[0]): {"count": int(row[1] or 0), "total": round(float(row[2] or 0), 2)}
            for row in type_rows
        }

        contribution_natures = {
            str(row[0]): {"count": int(row[1] or 0), "total": round(float(row[2] or 0), 2)}
            for row in nature_rows
        }

        trend = []
        for row in trend_rows:
            if row[0] and row[1]:
                trend.append({
                    "period":       f"{_calendar.month_abbr[int(row[1])]} {int(row[0])}",
                    "scout_season": str(row[2] or ""),
                    "total":        round(float(row[3] or 0), 2)
                })

        total_contributions = sum(s["contributionAmount"] for s in sponsors)
        active_count        = sum(1 for s in sponsors if s["partnershipStatus"] == "active")

        return {
            "activeSponsors":      active_count,
            "totalSponsors":       len(sponsors),
            "totalContributions":  round(total_contributions, 2),
            "currency":            "TND",
            "contributionTypes":   contribution_types,
            "contributionNatures": contribution_natures,
            "trend":               trend,
            "sponsors":            sponsors,
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")