#!/usr/bin/env python3
"""
Prometheus metrics exporter for Salesforce Event Logs
Reads metrics from file and exposes them via HTTP endpoint
"""
from prometheus_client import start_http_server, CollectorRegistry, generate_latest
from prometheus_client.parser import text_string_to_metric_families
import time
import os

def read_metrics_from_file(filepath='/tmp/salesforce_metrics.prom'):
    """Read metrics from file"""
    if os.path.exists(filepath):
        with open(filepath, 'r') as f:
            return f.read()
    return ""

def serve_metrics(port=8002):
    """Serve metrics on HTTP endpoint"""
    print(f"Starting Prometheus metrics exporter on port {port}")
    print(f"Metrics available at http://localhost:{port}/metrics")
    
    # Start HTTP server
    start_http_server(port)
    
    # Keep running
    while True:
        time.sleep(60)

if __name__ == "__main__":
    serve_metrics()