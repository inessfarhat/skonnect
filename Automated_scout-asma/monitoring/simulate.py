"""
simulate.py
===========
Traffic simulation scripts for Scout MLOps monitoring.
Generates realistic load, error, and drift scenarios.

Usage:
    python simulate.py [traffic|errors|drift] [service_name]

Examples:
    python simulate.py traffic sponsoring
    python simulate.py errors budget
    python simulate.py drift environment
"""

import requests
import random
import time
import sys

BASE_URLS = {
    "activities":   "http://localhost:8001",
    "environment":  "http://localhost:8002",
    "fidelisation": "http://localhost:8003",
    "sponsoring":   "http://localhost:8004",
    "budget":       "http://localhost:8005",
    "emergency":    "http://localhost:8006",
}


def simulate_high_traffic(service: str = "sponsoring", n: int = 300) -> None:
    """Send a burst of health-check requests to simulate high traffic."""
    url = BASE_URLS[service]
    print(f"🔥 HIGH TRAFFIC on {url} — {n} requests at 20 req/s")
    for i in range(n):
        try:
            requests.get(f"{url}/health", timeout=2)
        except Exception as e:
            print(f"  Error: {e}")
        time.sleep(0.05)
    print("✅ High traffic simulation done")


def simulate_errors(service: str = "sponsoring", n: int = 80) -> None:
    """Send malformed payloads to trigger 4xx/5xx responses."""
    url = BASE_URLS[service]
    print(f"💥 ERROR SIMULATION on {url} — {n} bad requests")
    for i in range(n):
        try:
            requests.post(
                f"{url}/predict",
                json={"invalid": "payload", "bad_field": None},
                timeout=2,
            )
        except Exception as e:
            print(f"  Error: {e}")
        time.sleep(0.1)
    print("✅ Error simulation done")


def simulate_drift(service: str = "sponsoring", n: int = 150) -> None:
    """Send out-of-distribution feature vectors to trigger drift detection."""
    url = BASE_URLS[service]
    print(f"📉 DRIFT SIMULATION on {url} — {n} out-of-distribution requests")
    for i in range(n):
        payload = {f"feature_{j}": random.gauss(15, 8) for j in range(10)}
        try:
            requests.post(f"{url}/predict", json=payload, timeout=2)
        except Exception as e:
            print(f"  Error: {e}")
        time.sleep(0.08)
    print("✅ Drift simulation done")


if __name__ == "__main__":
    scenario = sys.argv[1] if len(sys.argv) > 1 else "traffic"
    service  = sys.argv[2] if len(sys.argv) > 2 else "sponsoring"

    if scenario == "traffic":
        simulate_high_traffic(service)
    elif scenario == "errors":
        simulate_errors(service)
    elif scenario == "drift":
        simulate_drift(service)
    else:
        print("Usage: python simulate.py [traffic|errors|drift] [service_name]")
