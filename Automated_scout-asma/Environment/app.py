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
import json
import os
import pandas as pd
import requests as _requests
from datetime import datetime

# =============================================================
# MODELS
# =============================================================
MODELS_DIR = "models"

try:
    kmeans           = joblib.load(f"{MODELS_DIR}/kmeans.pkl")
    rf               = joblib.load(f"{MODELS_DIR}/random_forest.pkl")
    svm              = joblib.load(f"{MODELS_DIR}/svm.pkl")
    scaler_cluster   = joblib.load(f"{MODELS_DIR}/scaler_cluster.pkl")
    scaler_clf       = joblib.load(f"{MODELS_DIR}/scaler_clf.pkl")
    le               = joblib.load(f"{MODELS_DIR}/label_encoder.pkl")
    features_cluster = joblib.load(f"{MODELS_DIR}/features_cluster.pkl")
    features_clf     = joblib.load(f"{MODELS_DIR}/features_clf.pkl")
    with open(f"{MODELS_DIR}/metadata.json") as f:
        metadata = json.load(f)
    print("✓ Tous les modèles chargés")
except Exception as e:
    print(f"✗ Erreur chargement modèles : {e}")

# =============================================================
# FASTAPI APP
# =============================================================
app = FastAPI(
    title="Scout AI ML API",
    description="API de prediction ML pour les zones polluées en Tunisie",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# =============================================================
# PROMETHEUS METRICS — defined BEFORE middleware
# =============================================================
SERVICE_NAME        = "environment"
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
class ZoneInput(BaseModel):
    Pollution_Score:     float
    Valeur_Mesuree:      float
    Rayon_Impact_km:     float
    Niveau_Risque:       str
    Type_Pollution:      str
    jours_depuis_mesure: float = 365.0

# =============================================================
# ROUTES
# =============================================================
@app.get("/metrics", tags=["Système"])
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def root():
    return {
        "api":       "Scout AI ML API",
        "version":   "1.0.0",
        "status":    "running",
        "endpoints": ["/predict", "/health", "/models/info", "/docs"]
    }


@app.get("/health")
def health():
    return {
        "status":        "healthy",
        "service":       SERVICE_NAME,
        "models_loaded": ["kmeans", "random_forest", "svm"],
        "timestamp":     datetime.now().isoformat()
    }


@app.get("/models/info")
def models_info():
    return {
        "metadata": metadata,
        "models": {
            "kmeans":        "K-Means Clustering (3 clusters)",
            "random_forest": "Random Forest Classifier",
            "svm":           "SVM Classifier (kernel=rbf)"
        }
    }


@app.post("/predict")
def predict(zone: ZoneInput):
    try:
        risque_map = {'Faible': 1, 'Moyen': 2, 'Élevé': 3, 'Très élevé': 4}
        nettoyable = {
            'Déchets': 1.0, 'Plastique': 1.0, 'Sol': 0.8,
            'Eaux usées': 0.5, 'Air': 0.2, 'Industrielle': 0.3
        }

        risque_num       = risque_map.get(zone.Niveau_Risque, 2)
        nettoyable_score = nettoyable.get(zone.Type_Pollution, 0.5)
        priorite_scout   = round(
            zone.Pollution_Score * 0.45 +
            risque_num * 10 * 0.30 +
            nettoyable_score * 20 * 0.25, 2
        )

        X_cluster    = scaler_cluster.transform([[zone.Pollution_Score, risque_num, nettoyable_score, zone.Rayon_Impact_km]])
        cluster_raw  = int(kmeans.predict(X_cluster)[0])
        cluster_labels = {0: 'Priorité basse', 1: 'Priorité moyenne', 2: 'Priorité haute'}
        cluster_label  = cluster_labels.get(cluster_raw, 'Inconnu')

        X_clf         = scaler_clf.transform([[zone.Pollution_Score, zone.Valeur_Mesuree, zone.Rayon_Impact_km, risque_num, nettoyable_score, zone.jours_depuis_mesure]])
        rf_pred       = rf.predict(X_clf)[0]
        rf_proba      = rf.predict_proba(X_clf)[0]
        rf_label      = le.inverse_transform([rf_pred])[0]
        rf_confidence = round(float(max(rf_proba)) * 100, 1)

        PREDICTION_COUNT.labels(service=SERVICE_NAME, result=str(rf_label)).inc()
        MODEL_CONFIDENCE.labels(service=SERVICE_NAME).set(float(max(rf_proba)))

        svm_pred  = svm.predict(X_clf)[0]
        svm_label = le.inverse_transform([svm_pred])[0]

        sdg_map = {
            'Déchets':      ['ODD 11', 'ODD 15'],
            'Plastique':    ['ODD 14', 'ODD 15', 'ODD 11'],
            'Sol':          ['ODD 15', 'ODD 13'],
            'Eaux usées':   ['ODD 6',  'ODD 14'],
            'Air':          ['ODD 13', 'ODD 11'],
            'Industrielle': ['ODD 9',  'ODD 13', 'ODD 15']
        }
        sdgs = sdg_map.get(zone.Type_Pollution, ['ODD 15'])

        if cluster_raw == 2 and rf_label == 'Très élevé':
            recommandation = "ACTION URGENTE — Nettoyer dans les 30 jours"
            urgence        = "haute"
        elif cluster_raw >= 1:
            recommandation = "Planifier une action dans les 3 mois"
            urgence        = "moyenne"
        else:
            recommandation = "Surveiller — pas d'action immédiate requise"
            urgence        = "basse"

        return {
            "succes": True,
            "input":  zone.dict(),
            "predictions": {
                "kmeans":         {"cluster": cluster_raw, "label": cluster_label, "priorite_score": priorite_scout},
                "random_forest":  {"niveau_risque": rf_label, "confidence": f"{rf_confidence}%"},
                "svm":            {"niveau_risque": svm_label}
            },
            "recommandation": recommandation,
            "urgence":        urgence,
            "sdgs":           sdgs,
            "predicted_at":   datetime.now().isoformat()
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# =============================================================
# DASHBOARD ROUTES
# =============================================================
MLFLOW_URL = "http://mlflow:5000"
CSV_PATH   = Path(__file__).parent / "zones_enrichies.csv"

def _search_runs_env(experiment_name: str):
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
            json={"experiment_ids": [exp_id], "max_results": 50}, timeout=5
        )
        return r2.json().get("runs", []) if r2.status_code == 200 else []
    except Exception:
        return []


@app.get("/data", tags=["Dashboard"])
def get_env_data():
    try:
        df = pd.read_csv(CSV_PATH)

        avg_pollution = round(float(df["Pollution_Score"].mean()), 1)
        avg_valeur    = round(float(df["Valeur_Mesuree"].mean()), 1)
        avg_rayon     = round(float(df["Rayon_Impact_km"].mean()), 1)
        avg_jours     = round(float(df["jours_depuis_mesure"].mean()), 1)
        aqi           = round(avg_pollution * 1.5, 1)

        risque_counts = df["Niveau_Risque"].value_counts().to_dict()
        total         = len(df)
        pct_high      = (risque_counts.get("Très élevé", 0) + risque_counts.get("Élevé", 0)) / total
        water         = "poor" if pct_high > 0.5 else "moderate" if pct_high > 0.25 else "good"
        noise         = round(30 + avg_rayon * 5, 1)

        cluster_dist  = df["cluster_label"].value_counts().to_dict() if "cluster_label" in df.columns else {}
        pollution_types = df["Type_Pollution"].value_counts().to_dict()
        risk_levels   = df["Niveau_Risque"].value_counts().to_dict()

        trend = []
        if "Niveau_Risque_2" in df.columns:
            grouped = df.groupby("Niveau_Risque_2")["Pollution_Score"].mean()
            for label, val in grouped.items():
                trend.append({
                    "date":        label,
                    "aqi":         round(float(val) * 1.5, 1),
                    "noise":       round(30 + avg_rayon * 5, 1),
                    "temperature": 24.5
                })

        top_zones = []
        if "NOM_CT" in df.columns:
            top = df.nlargest(5, "Pollution_Score")[["NOM_CT", "GOUV", "Pollution_Score", "Niveau_Risque", "Type_Pollution"]]
            for _, row in top.iterrows():
                top_zones.append({
                    "name":            row["NOM_CT"],
                    "governorate":     row["GOUV"],
                    "pollution_score": round(float(row["Pollution_Score"]), 1),
                    "risk_level":      row["Niveau_Risque"],
                    "pollution_type":  row["Type_Pollution"]
                })

        return {
            "airQualityIndex":     aqi,
            "waterQualityStatus":  water,
            "noiseLevel":          noise,
            "temperature":         24.5,
            "totalZones":          total,
            "avgPollutionScore":   avg_pollution,
            "avgValeurMesuree":    avg_valeur,
            "avgRayonImpact":      avg_rayon,
            "riskLevels":          risk_levels,
            "pollutionTypes":      pollution_types,
            "clusterDistribution": cluster_dist,
            "topPollutedZones":    top_zones,
            "trend":               trend
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CSV error: {str(e)}")
        