# Scout MLOps Monitoring Stack

Complete production monitoring solution for the Scout AI microservices platform.

## 📋 Overview

This monitoring stack provides:
- **Prometheus** metrics collection from all 6 API services
- **Grafana** dashboards for visualization
- **Alertmanager** for alert routing
- **Drift detection** for model performance monitoring
- **Traffic simulation** tools for testing

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Scout Services                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │Activities│ │Environment│ │Fidelisation│ │Sponsoring│    │
│  │  :8001   │ │  :8002   │ │  :8003   │ │  :8004   │      │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘      │
│       │            │            │            │              │
│  ┌────┴─────┐ ┌────┴─────┐                                 │
│  │  Budget  │ │ Emergency│                                 │
│  │  :8005   │ │  :8006   │                                 │
│  └────┬─────┘ └────┬─────┘                                 │
│       │            │                                        │
│       └────────────┴──────────────┐                        │
│                                    │                        │
│                              /metrics endpoint              │
└────────────────────────────────────┼────────────────────────┘
                                     │
                                     ▼
                            ┌─────────────────┐
                            │   Prometheus    │
                            │     :9090       │
                            │  - Scrapes      │
                            │  - Evaluates    │
                            │  - Stores       │
                            └────┬────────────┘
                                 │
                    ┌────────────┼────────────┐
                    │                         │
                    ▼                         ▼
          ┌──────────────────┐    ┌──────────────────┐
          │    Grafana       │    │  Alertmanager    │
          │     :3000        │    │     :9093        │
          │  - Dashboards    │    │  - Routes alerts │
          │  - Visualization │    │  - Webhooks      │
          └──────────────────┘    └──────────────────┘
```

## 📊 Metrics Collected

### Request Metrics
- `api_requests_total` - Total requests by service, endpoint, method, status
- `api_request_duration_seconds` - Request latency histogram (P50, P95, P99)

### Model Performance
- `model_accuracy` - Model accuracy vs baseline (0.82)
- `model_confidence_avg` - Average prediction confidence
- `model_predictions_total` - Total predictions by service and result

### Data Quality
- `data_drift_score` - KS statistic for distribution drift
- `data_missing_values_ratio` - Ratio of missing values in input data

## 🚨 Alert Rules

### HighLatency (Warning)
- **Condition**: P95 latency > 1.0 second for 2 minutes
- **Action**: Investigate slow endpoints

### HighErrorRate (Critical)
- **Condition**: 5xx error rate > 5% for 1 minute
- **Action**: Immediate investigation required

### AccuracyDegradation (Critical)
- **Condition**: Model accuracy < 0.77 for 1 minute
- **Action**: Trigger model retraining

### DataDriftDetected (Warning)
- **Condition**: Drift score > 0.3 for 2 minutes
- **Action**: Review input data distribution

### LowConfidence (Warning)
- **Condition**: Average confidence < 0.6 for 2 minutes
- **Action**: Review model predictions

## 🚀 Quick Start

### 1. Start the Stack

```bash
cd Automated_scout-asma
docker compose up --build -d
```

### 2. Verify Services

```bash
# Check all services are running
docker compose ps

# Verify metrics endpoints
curl http://localhost:8001/metrics  # Activities
curl http://localhost:8002/metrics  # Environment
curl http://localhost:8003/metrics  # Fidelisation
curl http://localhost:8004/metrics  # Sponsoring
curl http://localhost:8005/metrics  # Budget
curl http://localhost:8006/metrics  # Emergency

# Check health
curl http://localhost:8001/health
```

### 3. Access Dashboards

- **Prometheus**: http://localhost:9090
  - Check targets: http://localhost:9090/targets
  - All 6 services should show state "UP"

- **Grafana**: http://localhost:3000
  - Login: `admin` / `scout2026`
  - Import dashboard: `monitoring/grafana_dashboard.json`

- **Alertmanager**: http://localhost:9093

### 4. Run Simulations

```bash
# High traffic simulation (300 requests at 20 req/s)
python monitoring/simulate.py traffic sponsoring

# Error simulation (80 bad requests)
python monitoring/simulate.py errors budget

# Drift simulation (150 out-of-distribution requests)
python monitoring/simulate.py drift environment
```

## 📈 Grafana Dashboard

The dashboard includes 7 panels:

1. **Request Rate** - Requests per second by service
2. **P95 Latency** - 95th percentile latency by service
3. **Error Rate** - 5xx errors per second
4. **Model Accuracy** - Gauge with thresholds (red < 0.77, green > 0.82)
5. **Prediction Confidence** - Gauge with thresholds (red < 0.6, green > 0.75)
6. **Data Drift Score** - Time series with threshold at 0.3
7. **Missing Values** - Stat panel showing data quality

### Import Dashboard

1. Open Grafana at http://localhost:3000
2. Login with `admin` / `scout2026`
3. Click **+** → **Import dashboard**
4. Upload `monitoring/grafana_dashboard.json`
5. Select **Prometheus** as datasource
6. Click **Import**

## 🔧 Configuration Files

### prometheus.yml
- Scrape interval: 10 seconds
- Evaluation interval: 10 seconds
- Targets: All 6 API services on port 8000 (internal)
- Alert rules: `alert_rules.yml`

### alert_rules.yml
- 5 alert rules in `scout_alerts` group
- Severity levels: warning, critical
- Annotations with service labels and values

### alertmanager.yml
- Resolve timeout: 5 minutes
- Grouping: by alertname and service
- Receiver: `logs-only` webhook to http://localhost:5001/alerts

## 🧪 Testing

### Manual Testing

```bash
# Generate traffic
for i in {1..100}; do curl http://localhost:8001/health; done

# Trigger errors
curl -X POST http://localhost:8004/predict \
  -H "Content-Type: application/json" \
  -d '{"invalid": "payload"}'

# Check Prometheus metrics
curl http://localhost:8001/metrics | grep api_requests_total
```

### Automated Testing

```bash
# Run all simulations
python monitoring/simulate.py traffic activities
python monitoring/simulate.py errors environment
python monitoring/simulate.py drift fidelisation
```

## 📦 Files Structure

```
monitoring/
├── README.md                    # This file
├── prometheus.yml               # Prometheus configuration
├── alert_rules.yml              # Alert definitions
├── alertmanager.yml             # Alertmanager configuration
├── grafana_dashboard.json       # Grafana dashboard definition
├── drift_detector.py            # Drift detection utility
└── simulate.py                  # Traffic simulation scripts
```

## 🔍 Troubleshooting

### Prometheus targets are DOWN

```bash
# Check service logs
docker compose logs api-activities

# Verify metrics endpoint
curl http://localhost:8001/metrics

# Check network connectivity
docker compose exec prometheus wget -O- http://api-activities:8000/metrics
```

### Grafana shows "No data"

1. Verify Prometheus datasource is configured
2. Check Prometheus is scraping: http://localhost:9090/targets
3. Run traffic simulation to generate metrics
4. Verify time range in Grafana (last 15 minutes)

### Alerts not firing

```bash
# Check alert rules are loaded
curl http://localhost:9090/api/v1/rules

# Verify Alertmanager connection
curl http://localhost:9090/api/v1/alertmanagers

# Check Alertmanager status
curl http://localhost:9093/api/v2/status
```

## 📚 Additional Resources

- [Prometheus Documentation](https://prometheus.io/docs/)
- [Grafana Documentation](https://grafana.com/docs/)
- [Alertmanager Documentation](https://prometheus.io/docs/alerting/latest/alertmanager/)

## 🎯 Next Steps

1. **Custom Alerts**: Add service-specific alert rules
2. **Slack Integration**: Configure Alertmanager webhook for Slack
3. **Advanced Dashboards**: Create per-service detailed dashboards
4. **Log Aggregation**: Integrate with ELK or Loki for log analysis
5. **Distributed Tracing**: Add Jaeger or Zipkin for request tracing

## 📝 Notes

- All services expose metrics on `/metrics` endpoint
- Baseline accuracy: 0.82
- Baseline confidence: 0.75
- Metrics are retained for 15 days in Prometheus
- Grafana data is persisted in `grafana_data` volume
- Admin password: `scout2026` (change in production!)

---

**Version**: 1.0  
**Last Updated**: 2026-05-05  
**Maintainer**: Scout AI Team
