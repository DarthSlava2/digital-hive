"""Generate demo apiaries, hives, and sensor readings."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

SCENARIOS = ("swarm", "overheat", "co2", "lid_open", "fall")
APIARY_NAMES = ("Demo Apiary 1", "Demo Apiary 2", "Demo Apiary 3")


@dataclass(frozen=True)
class HiveRef:
    id: int
    apiary_id: int
    number: int
    scenario: str | None = None


class ApiError(RuntimeError):
    """An API request failed with an actionable message."""


class ApiClient:
    def __init__(self, base_url: str, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        request = Request(
            f"{self.base_url}{path}",
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json", "X-Demo-Seed": "true"},
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read())
        except HTTPError as exc:
            detail = exc.read().decode(errors="replace").strip()
            raise ApiError(f"API {method} {path} returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ApiError(f"Cannot reach API at {self.base_url}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ApiError(f"API {method} {path} returned invalid JSON") from exc

    def get(self, path: str) -> Any:
        return self.request("GET", path)

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self.request("POST", path, body)


def ensure_demo_structure(client: ApiClient) -> list[HiveRef]:
    """Create missing demo records, preserving existing records by identity."""
    apiaries = {item["name"]: item for item in client.get("/api/apiaries")}
    result: list[HiveRef] = []
    for apiary_index, name in enumerate(APIARY_NAMES, 1):
        apiary = apiaries.get(name)
        if apiary is None:
            apiary = client.post("/api/apiaries", {
                "name": name, "region": "Полевой демонстрационный участок", "lat": 54.68 + apiary_index * 0.018,
                "lon": 56.20 + apiary_index * 0.022,
            })
        elif apiary.get("region") == "Demo":
            apiary = client.request("PATCH", f"/api/apiaries/{apiary['id']}", {
                "region": "Полевой демонстрационный участок",
                "lat": 54.68 + apiary_index * 0.018,
                "lon": 56.20 + apiary_index * 0.022,
            })
        hives = {item["number"]: item for item in client.get(f"/api/apiaries/{apiary['id']}/hives")}
        for number in range(1, 16):
            hive = hives.get(number)
            if hive is None:
                hive = client.post("/api/hives", {
                    "apiary_id": apiary["id"], "number": number,
                    "scheme_x": (number - 1) % 5 / 4, "scheme_y": (number - 1) // 5 / 2,
                })
            result.append(HiveRef(hive["id"], apiary["id"], number, SCENARIOS[len(result) % 5]))
    return result


def demo_hives() -> list[HiveRef]:
    """Return the deterministic 3 x 15 structure used by dry-run."""
    return [HiveRef(i, (i - 1) // 15 + 1, (i - 1) % 15 + 1, SCENARIOS[(i - 1) % 5]) for i in range(1, 46)]


class SensorSimulator:
    def __init__(self, hives: Iterable[HiveRef], seed: int):
        self.hives = list(hives)
        self.random = random.Random(seed)
        self.weight = {hive.id: self.random.uniform(42.0, 58.0) for hive in self.hives}

    def generate_readings(self, timestamp: datetime) -> list[dict[str, Any]]:
        timestamp = timestamp.astimezone(timezone.utc)
        readings = []
        for hive in self.hives:
            r = self.random
            temp, humidity, co2 = 34.5 + r.gauss(0, .45), 60 + r.gauss(0, 2.5), 4300 + r.gauss(0, 350)
            sound_db, sound_freq, tilt = 48 + r.gauss(0, 2), 220 + r.gauss(0, 18), max(0, r.gauss(1.2, .45))
            lid_open, weight = False, self.weight[hive.id] + r.gauss(0, .04)
            if hive.scenario == "swarm":
                sound_db, sound_freq = 72 + r.gauss(0, 1), 450 + r.gauss(0, 8)
            elif hive.scenario == "overheat":
                temp = 38 + r.gauss(0, .3)
            elif hive.scenario == "co2":
                co2 = 12000 + r.gauss(0, 300)
            elif hive.scenario == "lid_open":
                lid_open, sound_db = True, 58 + r.gauss(0, 2)
            elif hive.scenario == "fall":
                tilt, weight = 20 + r.gauss(0, 1), self.weight[hive.id] - 2 + r.gauss(0, .05)
            readings.append({
                "hive_id": hive.id, "ts": timestamp.isoformat().replace("+00:00", "Z"),
                "temp_in": round(temp, 2), "temp_out": round(15 + r.gauss(0, 2), 2),
                "humidity": round(max(0, humidity), 2), "co2_ppm": round(max(0, co2), 2),
                "weight_kg": round(weight, 2), "sound_db": round(max(0, sound_db), 2),
                "sound_freq_hz": round(max(0, sound_freq), 2), "tilt_deg": round(tilt, 2), "lid_open": lid_open,
            })
        return readings


def generate_payload(hives: Iterable[HiveRef], seed: int, timestamp: datetime | None = None) -> dict[str, Any]:
    timestamp = timestamp or datetime(2026, 1, 1, tzinfo=timezone.utc)
    return {"readings": SensorSimulator(hives, seed).generate_readings(timestamp)}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate demo telemetry for Digital Hive")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--duration", type=float, default=60, help="Run time in seconds")
    parser.add_argument("--interval", type=float, default=30, help="Seconds between batches")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--dry-run", action="store_true", help="Print one payload without contacting the API")
    parser.add_argument("--once", action="store_true", help="Send one batch and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.interval <= 0 or args.duration < 0:
        print("--interval must be > 0 and --duration must be >= 0", file=sys.stderr)
        return 2
    try:
        hives = demo_hives() if args.dry_run else ensure_demo_structure(ApiClient(args.url))
        simulator = SensorSimulator(hives, args.seed)
        if args.dry_run:
            print(json.dumps({"readings": simulator.generate_readings(datetime.now(timezone.utc))}, indent=2))
            return 0
        client, sent = ApiClient(args.url), 0
        deadline = time.monotonic() + args.duration
        while sent == 0 or (not args.once and time.monotonic() < deadline):
            payload = {"readings": simulator.generate_readings(datetime.now(timezone.utc))}
            response = client.post("/api/readings", payload)
            print(f"Sent {response.get('accepted', len(payload['readings']))} readings")
            sent += 1
            if args.once or time.monotonic() >= deadline:
                break
            time.sleep(min(args.interval, max(0, deadline - time.monotonic())))
        return 0
    except KeyboardInterrupt:
        print("Stopped.")
        return 130
    except ApiError as exc:
        print(f"Simulator failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
