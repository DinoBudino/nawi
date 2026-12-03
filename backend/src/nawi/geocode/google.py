"""Google Geocoding as a last resort, behind five locks so it never costs money by surprise.

1. Off by default: nothing is requested unless the caller passes ``max_requests > 0``
   (the CLI flag ``--google-max N``).
2. Dry run: ``dry_run=True`` only counts what would be requested.
3. Hard cap: ``max_requests`` may not exceed ``MONTHLY_CAP`` and a monthly counter in
   ``geocode_usage.json`` (all runs of the month together) stops before the cap. The counter
   is written before each request, so a crash never under-counts.
4. Cache: every answered query is kept in ``geocode_cache.parquet`` and never asked again.
5. Pipeline only: the app and the assistant never import this module (a test checks it).

The key comes from ``GOOGLE_GEOCODING_API_KEY`` and is never logged or put in an error.
"""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

MONTHLY_CAP = 5_000  # well under the free monthly allowance of the Geocoding API
ENDPOINT = "https://maps.googleapis.com/maps/api/geocode/json"
GOOD_TYPES = {"ROOFTOP", "RANGE_INTERPOLATED", "GEOMETRIC_CENTER"}  # not APPROXIMATE
CACHE_COLUMNS = ["query", "lat", "lng", "location_type", "status", "at"]

Fetch = Callable[[str, str], dict]  # (query, key) → Google's JSON answer


class BudgetError(RuntimeError):
    """A request would break one of the locks."""


@dataclass
class GoogleRun:
    results: dict[str, tuple[float, float] | None] = field(default_factory=dict)
    from_cache: int = 0
    requested: int = 0
    would_request: int = 0  # dry run: how many would go to Google
    not_requested: int = 0  # left out by max_requests or the monthly cap
    used_this_month: int = 0


def month_key(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y-%m")


def read_usage(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    return {k: int(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}


def _write_usage(path: Path, usage: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(usage, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def read_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=CACHE_COLUMNS)
    return pd.read_parquet(path)


def _fetch_google(query: str, key: str) -> dict:
    params = urllib.parse.urlencode(
        {
            "address": query,
            "components": "country:PE|administrative_area:La Libertad",
            "region": "pe",
            "key": key,
        }
    )
    try:
        with urllib.request.urlopen(f"{ENDPOINT}?{params}", timeout=20) as response:
            return json.loads(response.read())
    except Exception as exc:  # never let the URL (with the key) reach a log
        raise RuntimeError(f"Google Geocoding request failed: {type(exc).__name__}") from None


def geocode(
    queries: Iterable[str],
    *,
    max_requests: int = 0,
    dry_run: bool = True,
    api_key: str | None = None,
    usage_path: Path,
    cache_path: Path,
    fetch: Fetch | None = None,
    now: datetime | None = None,
) -> GoogleRun:
    """Positions for written addresses: cache first, then Google within every lock."""
    if max_requests < 0 or max_requests > MONTHLY_CAP:
        raise BudgetError(f"max_requests must be between 0 and {MONTHLY_CAP}")
    run = GoogleRun()
    cache = read_cache(cache_path)
    cached = {
        r.query: (None if pd.isna(r.lat) else (float(r.lat), float(r.lng)))
        for r in cache.itertuples(index=False)
    }
    pending: list[str] = []
    for query in dict.fromkeys(q for q in queries if q):
        if query in cached:
            run.results[query] = cached[query]
            run.from_cache += 1
        else:
            pending.append(query)

    month = month_key(now)
    usage = read_usage(usage_path)
    run.used_this_month = usage.get(month, 0)
    allowed = max(0, min(max_requests, MONTHLY_CAP - run.used_this_month))
    to_ask = pending[:allowed]
    run.not_requested = len(pending) - len(to_ask)
    if dry_run or not to_ask:
        run.would_request = len(to_ask)
        return run
    if not api_key:
        raise BudgetError("GOOGLE_GEOCODING_API_KEY is not set")

    fetch = fetch or _fetch_google
    new_rows = []
    try:
        for query in to_ask:
            if usage.get(month, 0) >= MONTHLY_CAP:  # re-checked before every request
                run.not_requested += len(to_ask) - run.requested
                break
            usage[month] = usage.get(month, 0) + 1
            _write_usage(usage_path, usage)  # count first, then ask
            run.requested += 1
            answer = fetch(query, api_key)
            status = answer.get("status", "")
            if status == "OVER_QUERY_LIMIT" or status == "REQUEST_DENIED":
                raise BudgetError(f"Google answered {status}; stopping")
            best = next(
                (r for r in answer.get("results", [])
                 if r.get("geometry", {}).get("location_type") in GOOD_TYPES),
                None,
            )  # fmt: skip
            point = None
            location_type = ""
            if best:
                loc = best["geometry"]["location"]
                point = (float(loc["lat"]), float(loc["lng"]))
                location_type = best["geometry"]["location_type"]
            run.results[query] = point
            new_rows.append(
                {
                    "query": query,
                    "lat": point[0] if point else None,
                    "lng": point[1] if point else None,
                    "location_type": location_type,
                    "status": status,
                    "at": (now or datetime.now(UTC)).isoformat(),
                }
            )
    finally:
        if new_rows:
            cache = pd.concat([cache, pd.DataFrame(new_rows)], ignore_index=True)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache.to_parquet(cache_path, index=False)
        run.used_this_month = usage.get(month, 0)
    return run
