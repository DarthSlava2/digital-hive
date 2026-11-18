"""Seed a reproducible historical telemetry window for the demo apiaries."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable
from urllib.parse import urlencode

from .simulator import ApiClient, ApiError, HiveRef, SensorSimulator, ensure_demo_structure

DEFAULT_END = datetime(2026, 1, 1, tzinfo=timezone.utc)
DEFAULT_DAYS = 60
DEFAULT_STEP_MINUTES = 360


def parse_timestamp(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid ISO timestamp: {value!r}") from exc
    if result.tzinfo is None:
        raise ValueError("--end must include a timezone, for example Z")
    return result.astimezone(timezone.utc)


def timestamps(end: datetime, days: int, step_minutes: int) -> list[datetime]:
    """Return an inclusive ascending UTC grid ending at ``end``."""
    if days <= 0:
        raise ValueError("days must be greater than zero")
    if step_minutes <= 0 or 1440 % step_minutes:
        raise ValueError("step_minutes must be a positive divisor of 1440")
    end = end.astimezone(timezone.utc)
    start = end - timedelta(days=days)
    step = timedelta(minutes=step_minutes)
    return [start + step * index for index in range(int((end - start) / step) + 1)]


def generate_history(
    hives: Iterable[HiveRef], seed: int, days: int = DEFAULT_DAYS,
    step_minutes: int = DEFAULT_STEP_MINUTES, end: datetime = DEFAULT_END,
) -> list[dict[str, Any]]:
    """Generate deterministic readings for every hive and timestamp."""
    if days <= 0:
        raise ValueError("days must be greater than zero")
    if step_minutes <= 0:
        raise ValueError("step_minutes must be greater than zero")
    grid = timestamps(end, days, step_minutes)
    simulator = SensorSimulator(hives, seed)
    return [reading for timestamp in grid for reading in simulator.generate_readings(timestamp)]


def reading_key(reading: dict[str, Any]) -> tuple[int, str]:
    timestamp = parse_timestamp(str(reading["ts"]))
    return int(reading["hive_id"]), timestamp.isoformat().replace("+00:00", "Z")


def seed_history(client: ApiClient, hives: list[HiveRef], readings: list[dict[str, Any]]) -> dict[str, int]:
    """Upload missing readings in daily batches; never overwrite or delete."""
    existing: set[tuple[int, str]] = set()
    for hive in hives:
        hive_readings = [r for r in readings if r["hive_id"] == hive.id]
        if not hive_readings:
            continue
        start = min(parse_timestamp(r["ts"]) for r in hive_readings)
        finish = max(parse_timestamp(r["ts"]) for r in hive_readings)
        query = urlencode({"from": start.isoformat(), "to": finish.isoformat(), "bucket": "raw"})
        path = f"/api/hives/{hive.id}/readings?{query}"
        existing.update(reading_key(item) for item in client.get(path))

    missing = [r for r in readings if reading_key(r) not in existing]
    batches: dict[str, list[dict[str, Any]]] = {}
    for reading in missing:
        day = parse_timestamp(reading["ts"]).date().isoformat()
        batches.setdefault(day, []).append(reading)
    sent = 0
    for day, batch in batches.items():
        response = client.post("/api/readings", {"readings": batch})
        sent += int(response.get("accepted", len(batch)))
        print(f"Sent {len(batch)} readings for {day}")
    return {"generated": len(readings), "skipped": len(readings) - len(missing), "sent": sent}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed deterministic demo telemetry history")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="History length in days")
    parser.add_argument("--step-minutes", type=int, default=DEFAULT_STEP_MINUTES, help="Measurement interval")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--end", default=DEFAULT_END.isoformat().replace("+00:00", "Z"), help="Inclusive UTC end timestamp")
    parser.add_argument("--dry-run", action="store_true", help="Generate and summarize without contacting the API")
    parser.add_argument("--once", action="store_true", help="Alias for --dry-run")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        end = parse_timestamp(args.end)
        dry_run = args.dry_run or args.once
        if args.days <= 0 or args.step_minutes <= 0:
            raise ValueError("--days and --step-minutes must be greater than zero")
        hives = ([HiveRef(i, (i - 1) // 15 + 1, (i - 1) % 15 + 1)
                  for i in range(1, 46)] if dry_run else ensure_demo_structure(ApiClient(args.url)))
        readings = generate_history(hives, args.seed, args.days, args.step_minutes, end)
        if dry_run:
            print(json.dumps({"generated": len(readings), "first": readings[0], "last": readings[-1]}, indent=2))
            return 0
        result = seed_history(ApiClient(args.url), hives, readings)
        print(json.dumps(result))
        return 0
    except (ApiError, ValueError) as exc:
        print(f"History seed failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
