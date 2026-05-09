# Scout Dashboard — Full Stack Integration

Angular frontend + 6 Python FastAPI microservices, all wired together via Docker Compose.

## Architecture

```
scout-dashboard (Angular :4200)
    ↕ nginx proxy
├── api-activities   (FastAPI :8001)  — Activity scoring, clustering, monitoring
├── api-environment  (FastAPI :8002)  — Pollution zone prediction
├── api-fidelisation (FastAPI :8003)  — Churn prediction, member segmentation
├── api-sponsoring   (FastAPI :8004)  — SHAP ranking + MILP optimization
├── api-budget       (FastAPI :8005)  — SARIMA forecast + weak signal detection
├── api-emergency    (FastAPI :8006)  — Safety chatbot (XGBoost + NLP)
└── mlflow           (:5001)          — ML experiment tracking
```

## Quick Start (Docker — recommended)

```bash
cd Automated_scout-asma
docker compose up --build
```

Then open **http://localhost:4200**

All backend APIs are proxied through nginx — no CORS issues.

## Development Mode (Angular dev server)

Run the backends first:
```bash
cd Automated_scout-asma
docker compose up --build --scale scout-dashboard=0
```

Then in a separate terminal:
```bash
cd scout-dashboard
npm install
npm start
```

The Angular dev server uses `proxy.conf.json` to forward `/api/*` calls to the correct backend ports.

Open **http://localhost:4200**

## API Endpoints Summary

| Service       | Port | Key Endpoints |
|---------------|------|---------------|
| Activities    | 8001 | `GET /activities`, `POST /predict/full`, `POST /predict/monitoring` |
| Environment   | 8002 | `GET /data`, `POST /predict` |
| Fidelisation  | 8003 | `GET /data`, `POST /predict/full`, `GET /data/scouts` |
| Sponsoring    | 8004 | `POST /optimize/shap-and-milp`, `GET /health` |
| Budget        | 8005 | `GET /summary`, `GET /line-items`, `GET /forecast`, `POST /forecast/predict`, `POST /signals/detect` |
| Emergency     | 8006 | `POST /chat`, `GET /health`, `GET /alerts` |
| MLflow        | 5001 | Web UI for experiment tracking |

## Pages & Their Backend Connections

| Page | Route | Backend |
|------|-------|---------|
| Dashboard | `/overview` | All services (health check) |
| Activities | `/activities` | Activities API (:8001) |
| Budget | `/budget` | Budget API (:8005) |
| Members | `/members` | Fidelisation API (:8003) |
| Environmental | `/environmental` | Environment API (:8002) |
| Emergency | `/emergency/onsite` | Emergency API (:8006) |
| Sponsorship | `/sponsorship` | Sponsoring API (:8004) |
| Scout Profile | `/scout-personal` | Fidelisation API (:8003) |
| Unit Performance | `/unit-performance` | Activities API (:8001) |
| Regional Emergency | `/emergency/regional` | Emergency API (:8006) |

## Fallback Behavior

All API calls have graceful fallbacks — if a backend is unreachable, the UI shows realistic static data instead of breaking. This lets you develop the frontend without all backends running.
