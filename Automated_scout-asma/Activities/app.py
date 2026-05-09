# =============================================================
# IMPORTS
# =============================================================
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
import time
import joblib
import numpy as np
import mlflow
import logging
import os
import requests as _requests
import pyodbc
from datetime import datetime
from sklearn.preprocessing import normalize
from sklearn.metrics.pairwise import cosine_similarity

# =============================================================
# LOGGING + MLFLOW
# =============================================================
BASE_DIR = Path(__file__).resolve().parent
LOG_DIR  = Path("/app/logs")
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    filename=str(LOG_DIR / "api.log"),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)
log = logging.getLogger(__name__)

MLFLOW_URI = os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
try:
    mlflow.set_tracking_uri(MLFLOW_URI)
    mlflow.set_experiment("scout-predictions")
    MLFLOW_OK = True
    log.info(f"MLflow connecté : {MLFLOW_URI}")
except Exception as e:
    MLFLOW_OK = False
    log.warning(f"MLflow non disponible : {e}")

# =============================================================
# MODELS
# =============================================================
M         = Path("/app/models")
tfidf     = joblib.load(M / "tfidf.pkl")
svd       = joblib.load(M / "svd.pkl")
emb_tn    = np.load(M / "emb_tn.npy")
clf_trans = joblib.load(M / "transferability.pkl")
km        = joblib.load(M / "kmeans.pkl")
iforest   = joblib.load(M / "iforest.pkl")
log.info("Tous les modèles chargés")

DB_CONN = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=host.docker.internal,1433;"
    "DATABASE=DWH_SCOUT;"
    "UID=sa;PWD=NewStrongPassword123!"
)

# =============================================================
# FASTAPI APP
# =============================================================
app = FastAPI(title="Scout ML API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# =============================================================
# PROMETHEUS METRICS — defined BEFORE middleware
# =============================================================
SERVICE_NAME        = "activities"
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
MODEL_ACCURACY = Gauge('model_accuracy', 'Model accuracy vs baseline', ['service'])
MODEL_CONFIDENCE = Gauge('model_confidence_avg', 'Avg prediction confidence', ['service'])
DRIFT_SCORE = Gauge('data_drift_score', 'Data drift score', ['service'])
MISSING_VALUES_RATIO = Gauge('data_missing_values_ratio', 'Missing values ratio', ['service'])
PREDICTION_COUNT = Counter('model_predictions_total', 'Total predictions', ['service', 'result'])

MODEL_ACCURACY.labels(service=SERVICE_NAME).set(BASELINE_ACCURACY)
MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(BASELINE_CONFIDENCE)
DRIFT_SCORE.labels(service=SERVICE_NAME).set(0.0)
MISSING_VALUES_RATIO.labels(service=SERVICE_NAME).set(0.0)

# =============================================================
# MIDDLEWARE — after metrics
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
# SCHEMAS
# =============================================================
class ActivityInput(BaseModel):
    activity_name: str
    category: str = "Autre"

class MonitoringInput(BaseModel):
    unit_name: str
    monthly_counts: list[float]

# =============================================================
# HELPERS
# =============================================================
def embed(text: str):
    return normalize(svd.transform(tfidf.transform([text])))

def pad(X, n: int):
    if X.shape[1] < n:
        return np.hstack([X, np.zeros((1, n - X.shape[1]))])
    return X[:, :n]

def log_mlflow(run_name: str, params: dict, metrics: dict):
    if not MLFLOW_OK:
        return
    try:
        with mlflow.start_run(run_name=run_name):
            for k, v in params.items():   mlflow.log_param(k, v)
            for k, v in metrics.items():  mlflow.log_metric(k, v)
    except Exception as e:
        log.warning(f"MLflow log échoué : {e}")

# =============================================================
# ROUTES
# =============================================================
@app.get("/metrics", tags=["Système"])
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
def health():
    return {
        "status":    "ok",
        "service":   SERVICE_NAME,
        "models":    "loaded",
        "mlflow":    MLFLOW_URI,
        "mlflow_ok": MLFLOW_OK,
        "version":   "2.0",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/predict/full")
def full(data: ActivityInput):
    try:
        X        = embed(data.activity_name)
        sim      = cosine_similarity(X, emb_tn)
        max_sim  = float(sim.max())
        mean_sim = float(sim.mean())
        novelty  = round(1 - max_sim, 4)
        score    = round(0.6 * novelty + 0.4 * mean_sim, 4)
        cid      = int(km.predict(pad(X, km.n_features_in_))[0])

        names = {
            0: "Solidarité & Social",
            1: "Environnement & Nature",
            2: "Formation & Éducatif",
            3: "Événement & Traditionnel"
        }

        result = {
            "activity":           data.activity_name,
            "inspiration_score":  score,
            "novelty_score":      novelty,
            "recommendation":     "✅ Très inspirant" if score > 0.5 else "🟡 Moyen" if score > 0.35 else "❌ Peu pertinent",
            "cluster_id":         cid,
            "cluster_label":      names.get(cid, f"Groupe {cid}"),
            "similarity_max_tn":  round(max_sim, 4)
        }

        log_mlflow(
            run_name=f"predict_{datetime.now().strftime('%H%M%S')}",
            params={"activity_name": data.activity_name, "category": data.category, "model_version": "v1.0"},
            metrics={"inspiration_score": score, "novelty_score": novelty, "similarity_tn": max_sim, "cluster_id": float(cid)}
        )

        PREDICTION_COUNT.labels(service=SERVICE_NAME, result=str(result.get("recommendation", "unknown"))).inc()
        MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(float(score))
        log.info(f"FULL | {data.activity_name} | score={score}")
        return result

    except Exception as e:
        log.error(f"ERREUR /predict/full | {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/monitoring")
def monitoring(data: MonitoringInput):
    try:
        if len(data.monthly_counts) < 3:
            raise HTTPException(400, "Minimum 3 mois requis")

        counts = np.array(data.monthly_counts, dtype=float)
        mean   = counts.mean()
        std    = counts.std() + 1e-6
        z      = (counts - mean) / std

        from sklearn.ensemble import IsolationForest as IF
        diff     = np.diff(counts, prepend=counts[0])
        roll     = np.convolve(counts, np.ones(3)/3, mode='same')
        X_if     = np.column_stack([counts, diff, roll])
        local_if = IF(contamination=0.15, random_state=42)
        local_if.fit(X_if)
        n_anom = int((local_if.predict(X_if) == -1).sum())

        last3 = float(counts[-3:].mean())
        risk  = int((z < -1.5).sum())*3 + int((z > 2.0).sum()) + n_anom*1.5
        if last3      == 0: risk += 5
        if counts[-1] == 0: risk += 3
        risk = round(risk, 1)

        log.info(f"MONITOR | {data.unit_name} | risk={risk}")
        return {
            "unit":               data.unit_name,
            "risk_score":         risk,
            "risk_level":         "🔴 CRITIQUE" if risk >= 8 else "🟡 ATTENTION" if risk >= 3 else "🟢 SAIN",
            "alert":              risk >= 3,
            "n_anomalies":        n_anom,
            "n_inactive_months":  int((z < -1.5).sum()),
            "n_surge_months":     int((z > 2.0).sum()),
            "last_3m_average":    round(last3, 2),
            "z_scores":           z.tolist()
        }
    except Exception as e:
        log.error(f"ERREUR /predict/monitoring | {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/inspiration")
def inspiration(data: ActivityInput):
    try:
        X        = embed(data.activity_name)
        sim      = cosine_similarity(X, emb_tn)
        max_sim  = float(sim.max())
        mean_sim = float(sim.mean())
        novelty  = round(1 - max_sim, 4)
        score    = round(0.6 * novelty + 0.4 * mean_sim, 4)

        log.info(f"INSPIRATION | {data.activity_name} | score={score}")
        return {
            "activity":          data.activity_name,
            "inspiration_score": score,
            "novelty_score":     novelty,
            "similarity_tn":     round(max_sim, 4),
            "recommendation":    "✅ Très inspirant" if score > 0.5 else "🟡 Moyen" if score > 0.35 else "❌ Peu pertinent"
        }
    except Exception as e:
        log.error(f"ERREUR /predict/inspiration | {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/transferability")
def transferability(data: ActivityInput):
    try:
        X       = embed(data.activity_name)
        max_sim = float(cosine_similarity(X, emb_tn).max())
        fv      = pad(np.hstack([X, [[max_sim]]]), clf_trans.n_features_in_)
        pred    = int(clf_trans.predict(fv)[0])
        proba   = float(clf_trans.predict_proba(fv)[0].max())

        log.info(f"TRANSFER | {data.activity_name} | pred={pred}")
        return {
            "activity":    data.activity_name,
            "transferable": bool(pred),
            "confidence":   round(proba, 3),
            "label":        "🟢 Haut potentiel" if pred == 1 else "🔴 Faible potentiel"
        }
    except Exception as e:
        log.error(f"ERREUR /predict/transferability | {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/predict/cluster")
def cluster(data: ActivityInput):
    try:
        X   = pad(embed(data.activity_name), km.n_features_in_)
        cid = int(km.predict(X)[0])
        names = {
            0: "Solidarité & Social",
            1: "Environnement & Nature",
            2: "Formation & Éducatif",
            3: "Événement & Traditionnel"
        }
        log.info(f"CLUSTER | {data.activity_name} | cluster={cid}")
        return {
            "activity":      data.activity_name,
            "cluster_id":    cid,
            "cluster_label": names.get(cid, f"Groupe {cid}")
        }
    except Exception as e:
        log.error(f"ERREUR /predict/cluster | {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/logs/last")
def last_logs():
    try:
        log_file = LOG_DIR / "api.log"
        lines = log_file.read_text(encoding="utf-8").splitlines()
        return {"logs": lines[-20:]}
    except:
        return {"logs": []}


# =============================================================
# DASHBOARD ROUTES
# =============================================================
MLFLOW_URL = "http://mlflow:5000"

def _search_runs(experiment_name: str):
    try:
        r = _requests.get(
            f"{MLFLOW_URL}/api/2.0/mlflow/experiments/get-by-name",
            params={"experiment_name": experiment_name}, timeout=5
        )
        if r.status_code != 200:
            return []
        exp_id = r.json()["experiment"]["experiment_id"]
        r2 = _requests.post(
            f"{MLFLOW_URL}/api/2.0/mlflow/runs/search",
            json={"experiment_ids": [exp_id], "max_results": 100}, timeout=5
        )
        return r2.json().get("runs", []) if r2.status_code == 200 else []
    except Exception:
        return []

def _metric(run, key, default=None):
    for m in run.get("data", {}).get("metrics", []):
        if m["key"] == key: return m["value"]
    return default

def _param(run, key, default=None):
    for p in run.get("data", {}).get("params", []):
        if p["key"] == key: return p["value"]
    return default


@app.get("/activities", tags=["Dashboard"])
def get_activities():
    try:
        conn   = pyodbc.connect(DB_CONN)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                a.id, a.activity_code, a.activity_name,
                a.category_id, c.category_code, c.category_label,
                COUNT(DISTINCT f.membre_id) as participant_count,
                COUNT(DISTINCT f.unit_id)   as unit_count
            FROM dbo.Dim_Activity a
            LEFT JOIN dbo.Dim_Category_Activity c ON a.category_id = c.id
            LEFT JOIN dbo.Fact_Activity f ON a.id = f.id_activity
            GROUP BY a.id, a.activity_code, a.activity_name, a.category_id, c.category_code, c.category_label
            ORDER BY a.id
        """)
        rows = cursor.fetchall()
        conn.close()

        activities = []
        for row in rows:
            activities.append({
                "id":                  str(row[0]),
                "activity_code":       row[1],
                "name":                row[2],
                "category_id":         row[3],
                "category":            row[5] or "Non défini",
                "category_code":       row[4],
                "participantCount":    row[6] or 0,
                "unit_count":          row[7] or 0,
                "status":              "completed",
                "risk_level":          "low",
                "participation_score": round(min((row[6] or 0) / 50, 1.0), 2)
            })

        log.info(f"✅ /activities — {len(activities)} activités")
        return activities

    except Exception as e:
        log.error(f"❌ /activities DB error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"DB error: {str(e)}")
        