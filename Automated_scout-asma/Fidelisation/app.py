# =============================================================
# IMPORTS
# =============================================================
from fastapi import FastAPI, HTTPException
from fastapi.responses import Response, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pathlib import Path
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
import time
import json
import os
import subprocess
import pyodbc
import pandas as pd
import numpy as np
from typing import List
from datetime import datetime

# =============================================================
# DB + PATHS
# =============================================================
DB_CONN_FID = (
    "DRIVER={ODBC Driver 17 for SQL Server};"
    "SERVER=host.docker.internal,1433;"
    "DATABASE=DWH_SCOUT;"
    "UID=sa;PWD=NewStrongPassword123!"
)

BASE_DIR   = Path(__file__).resolve().parent
DATA_DIR   = BASE_DIR / "data"
LOG_DIR    = BASE_DIR / "logs"
MODELS_DIR = BASE_DIR / "models"

DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# =============================================================
# LOCAL MODELS
# =============================================================
from model_churn import predict_churn
from model_segmentation import predict_segment
from model_recommendation import generate_recommendation

# =============================================================
# FASTAPI APP
# =============================================================
app = FastAPI(
    title="Scout ML API",
    description="Pipeline ML Churn + Segmentation + Recommandation",
    version="4.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================
# PROMETHEUS METRICS — defined BEFORE middleware
# =============================================================
SERVICE_NAME        = "fidelisation"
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
MODEL_ACCURACY       = Gauge('model_accuracy', 'Model accuracy vs baseline', ['service'])
MODEL_CONFIDENCE     = Gauge('model_confidence_avg', 'Avg prediction confidence', ['service'])
DRIFT_SCORE          = Gauge('data_drift_score', 'Data drift score', ['service'])
MISSING_VALUES_RATIO = Gauge('data_missing_values_ratio', 'Missing values ratio', ['service'])
PREDICTION_COUNT     = Counter('model_predictions_total', 'Total predictions', ['service', 'result'])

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
class ScoutData(BaseModel):
    membre_id:            int
    presence_score:       float
    participation_score:  float
    discipline_score:     float
    categories_visited:   float
    nb_accidents:         float
    scout_level_num:      float
    n_saisons:            float

# =============================================================
# HELPERS
# =============================================================
def save_log(result: dict):
    log_path = DATA_DIR / "predictions_log.json"
    logs = []
    if log_path.exists():
        try:
            with open(log_path, "r", encoding="utf-8") as f:
                logs = json.load(f)
        except:
            logs = []
    logs.append(result)
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(logs, f, indent=2, ensure_ascii=False)

def get_db_conn_fid():
    return pyodbc.connect(DB_CONN_FID)

# =============================================================
# ROUTES
# =============================================================
@app.get("/metrics", tags=["Système"])
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def dashboard():
    page = BASE_DIR / "dashboard.html"
    if page.exists():
        return FileResponse(page)
    return {"message": "Scout ML API running", "docs": "/docs"}


@app.get("/health")
def health():
    return {
        "status":    "ok",
        "service":   SERVICE_NAME,
        "timestamp": datetime.now().isoformat(),
        "models_loaded": {
            "churn":        (MODELS_DIR / "churn_model.pkl").exists(),
            "segmentation": (MODELS_DIR / "segmentation_model.pkl").exists()
        }
    }


@app.post("/predict/churn")
def churn_endpoint(data: ScoutData):
    try:
        result = predict_churn(data.dict())
        return {**result, "membre_id": data.membre_id, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/predict/segment")
def segment_endpoint(data: ScoutData):
    try:
        result = predict_segment(data.dict())
        return {**result, "membre_id": data.membre_id, "timestamp": datetime.now().isoformat()}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/predict/full")
def full_pipeline(data: ScoutData):
    try:
        churn_result = predict_churn(data.dict())
        seg_result   = predict_segment(data.dict())
        reco_result  = generate_recommendation(
            churn_result["churn_probability"],
            seg_result["segment"],
            int(data.n_saisons)
        )

        result = {
            "membre_id": data.membre_id,
            "timestamp": datetime.now().isoformat(),
            **churn_result,
            **seg_result,
            **reco_result
        }

        save_log(result)
        PREDICTION_COUNT.labels(service=SERVICE_NAME, result=str(churn_result.get("risk_label", "unknown"))).inc()
        MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(float(1.0 - churn_result.get("churn_probability", 0.25)))
        return result

    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/predict")
def predict_alias(data: ScoutData):
    return full_pipeline(data)


@app.post("/predict/batch")
def batch_pipeline(scouts: List[ScoutData]):
    results = []
    for data in scouts:
        try:
            churn_result = predict_churn(data.dict())
            seg_result   = predict_segment(data.dict())
            reco_result  = generate_recommendation(
                churn_result["churn_probability"],
                seg_result["segment"],
                int(data.n_saisons)
            )
            r = {
                "membre_id": data.membre_id,
                "timestamp": datetime.now().isoformat(),
                **churn_result, **seg_result, **reco_result,
                "status": "success"
            }
            save_log(r)
            results.append(r)
        except Exception as e:
            results.append({"membre_id": data.membre_id, "status": "error", "error": str(e)})
    return {"total": len(results), "results": results}


@app.get("/logs/predictions")
def get_logs(limit: int = 20):
    log_path = DATA_DIR / "predictions_log.json"
    if not log_path.exists():
        return {"count": 0, "predictions": []}
    with open(log_path, encoding="utf-8") as f:
        logs = json.load(f)
    return {"count": len(logs), "predictions": logs[-limit:]}


@app.post("/retrain/trigger")
def retrain_trigger():
    try:
        log_file = LOG_DIR / f"retrain_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        result   = subprocess.run(
            ["python", "train_and_save.py"],
            capture_output=True, text=True, timeout=300
        )
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(result.stdout + result.stderr)
        if result.returncode != 0:
            raise HTTPException(500, result.stderr[-500:])
        return {"status": "success", "log_file": str(log_file)}
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "timeout retrain")


@app.get("/logs/retrain")
def get_retrain_logs():
    files = sorted(os.listdir(LOG_DIR))
    return {"count": len(files), "files": files}


@app.get("/data/scouts")
def get_scouts_from_csv():
    csv_path = DATA_DIR / "model1_scores_real.csv"
    if not csv_path.exists():
        raise HTTPException(404, "CSV non trouvé")

    features = ["membre_id","presence_score","participation_score","discipline_score",
                "categories_visited","nb_accidents","scout_level_num","n_saisons"]
    df = pd.read_csv(csv_path)[features].dropna()
    df["membre_id"] = df["membre_id"].astype(int)
    return {"total": len(df), "scouts": df.to_dict("records")}


@app.get("/data", tags=["Dashboard"])
def get_fidelisation_data():
    csv_path = DATA_DIR / "model1_scores_real.csv"
    if not csv_path.exists():
        raise HTTPException(404, f"CSV not found at {csv_path}")

    df = pd.read_csv(csv_path)
    df_latest = (
        df.sort_values("season_order", ascending=False)
          .groupby("membre_id").first().reset_index()
    )
    df_latest["scout_level_num"] = df_latest["scout_level_num"].fillna(1.0)

    db_members = {}
    db_units   = {}
    try:
        conn   = get_db_conn_fid()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT membre_id, membre_code, name, date_of_birth, scout_level, role_id
            FROM dbo.Dim_membre
        """)
        for row in cursor.fetchall():
            db_members[row[0]] = {
                "membre_code":   row[1],
                "name":          row[2],
                "date_of_birth": str(row[3])[:10] if row[3] else None,
                "scout_level":   row[4],
                "role_id":       row[5]
            }
        cursor.execute("SELECT unit_id, unit_name, unit_type FROM dbo.Dim_Unit")
        for row in cursor.fetchall():
            db_units[row[0]] = {"unit_name": row[1], "unit_type": row[2]}
        conn.close()
    except Exception:
        db_members = {}
        db_units   = {}

    FEATURES = ["presence_score","participation_score","discipline_score",
                "categories_visited","nb_accidents","scout_level_num","n_saisons"]

    members = []
    for _, row in df_latest.iterrows():
        mid  = int(row["membre_id"])
        data = {f: float(row[f]) for f in FEATURES}
        data["membre_id"] = mid

        try:
            churn = predict_churn(data)
            seg   = predict_segment(data)
        except Exception:
            churn = {"churn_probability": 0.0, "risk_label": "Inconnu"}
            seg   = {"cluster_id": 0, "segment": "Inconnu"}

        db_info   = db_members.get(mid, {})
        unit_info = db_units.get(int(row.get("unit_id", 1)), {})
        real_name = db_info.get("name") or str(row.get("name", f"Scout {mid}"))
        label     = str(row.get("score_label", "À surveiller"))
        status    = "active" if label in ["Excellent", "Bien"] else "inactive"
        seg_map   = {"Très Loyal": "premium", "Irrégulier": "standard", "À Risque": "at_risk"}

        members.append({
            "id":                  str(mid),
            "membre_code":         db_info.get("membre_code", ""),
            "name":                real_name,
            "date_of_birth":       db_info.get("date_of_birth"),
            "scout_level":         db_info.get("scout_level", ""),
            "unit":                unit_info.get("unit_name", f"Unité {int(row.get('unit_id', 1))}"),
            "unit_type":           unit_info.get("unit_type", ""),
            "season":              str(row.get("scout_season", "")),
            "status":              status,
            "score_label":         label,
            "global_score":        round(float(row.get("global_score", 0)), 1),
            "presence_score":      round(float(row["presence_score"]), 1),
            "participation_score": round(float(row["participation_score"]), 1),
            "discipline_score":    round(float(row["discipline_score"]), 1),
            "loyaltyScore":        round(float(row.get("global_score", 0)), 1),
            "churnProbability":    churn["churn_probability"],
            "risk_label":          churn["risk_label"],
            "segment":             seg_map.get(seg["segment"], "standard"),
            "segment_label":       seg["segment"],
            "participationRate":   round(float(row["participation_score"]) / 100, 3),
            "n_saisons":           int(row["n_saisons"]),
            "nb_accidents":        int(row["nb_accidents"]),
        })

    total        = len(members)
    active_count = sum(1 for m in members if m["status"] == "active")
    avg_loyalty  = round(sum(m["loyaltyScore"] for m in members) / total, 1) if total else 0
    avg_churn    = round(sum(m["churnProbability"] for m in members) / total, 3) if total else 0
    avg_part     = round(sum(m["participationRate"] for m in members) / total, 3) if total else 0
    label_counts = df_latest["score_label"].value_counts().to_dict()

    trend_df = (
        df.groupby("scout_season")["global_score"].mean()
          .reset_index().sort_values("scout_season")
    )
    trend = [
        {"period": str(r["scout_season"]), "score": round(float(r["global_score"]), 1)}
        for _, r in trend_df.iterrows()
    ]

    return {
        "totalMembers":            total,
        "activeMemberCount":       active_count,
        "loyaltyScore":            avg_loyalty,
        "participationRate":       avg_part,
        "averageChurnProbability": avg_churn,
        "labelDistribution":       label_counts,
        "trend":                   trend,
        "members":                 members,
    }