"""Render the metrics snapshot in the Prometheus text exposition format."""

from __future__ import annotations

from typing import Any

from prometheus_client import CollectorRegistry, Gauge, generate_latest

_CIRCUIT_VALUE = {"CLOSED": 0, "HALF_OPEN": 1, "OPEN": 2}


def render(metrics: dict[str, Any]) -> bytes:
    # A registry per call keeps the endpoint stateless: nothing leaks between scrapes.
    registry = CollectorRegistry()

    latency = Gauge(
        "marketpulse_scrape_duration_ms",
        "Scrape duration percentiles by window and engine.",
        ["window", "engine", "quantile"],
        registry=registry,
    )
    success = Gauge(
        "marketpulse_scrape_success_ratio",
        "Share of successful scrapes by window and engine.",
        ["window", "engine"],
        registry=registry,
    )
    for window, report in metrics["scrapes"].items():
        for engine, summary in {"all": report["overall"], **report["by_engine"]}.items():
            if summary["success_rate"] is not None:
                success.labels(window, engine).set(summary["success_rate"])
            for quantile in ("p50", "p95", "p99"):
                value = summary[f"{quantile}_ms"]
                if value is not None:
                    latency.labels(window, engine, quantile).set(value)

    queue = Gauge("marketpulse_queue_tasks", "Huey tasks by state.", ["state"], registry=registry)
    for state, count in metrics["queue"].items():
        queue.labels(state).set(count)

    circuit = Gauge(
        "marketpulse_circuit_state",
        "Circuit breaker state per profile (0 closed, 1 half-open, 2 open).",
        ["profile"],
        registry=registry,
    )
    for row in metrics["circuits"]:
        circuit.labels(row["profile"]).set(_CIRCUIT_VALUE[row["state"]])

    deliveries = Gauge(
        "marketpulse_delivery_failures_24h",
        "Failed outbound deliveries in the last 24 hours.",
        ["provider"],
        registry=registry,
    )
    for provider, row in metrics["deliveries"].items():
        deliveries.labels(provider).set(row["failed"])

    Gauge(
        "marketpulse_quarantine_pending",
        "Prices waiting for operator review.",
        registry=registry,
    ).set(metrics["quarantine_pending"])

    incidents = Gauge(
        "marketpulse_open_incidents", "Open CRM incidents.", ["severity"], registry=registry
    )
    for severity, count in metrics["open_incidents"].items():
        incidents.labels(severity).set(count)

    return generate_latest(registry)
