"""How much do the figures move when OpenStreetMap's financial points change?

    uv run python -m nawi.modeling.sensitivity            # current method (5 nearest points)
    uv run python -m nawi.modeling.sensitivity 1 3 5      # compare several counts of points

Reads the pipeline's inputs (run it first) and writes nothing. Only "already served" depends
on the financial points, so the potential is predicted once and every scenario recomputes
served, gap, margin and the ranking from Ag. La Esperanza at <= 15 minutes. Results are in
docs/model-card.md, "Sensibilidad a OpenStreetMap".
"""

import sys

import numpy as np
import pandas as pd

from nawi.geo.branches import TRUJILLO_BRANCHES
from nawi.modeling.cells import _haversine_km
from nawi.modeling.finance import zone_net_rate
from nawi.modeling.scoring import ACCESS_HALF_KM, ACCESS_POINTS, _rank
from nawi.modeling.store import CELLS_FILE, load_model
from nawi.pipeline.base import PipelineContext
from nawi.pipeline.modeling.steps import _context

BRANCH = "Ag. La Esperanza"
NEAR_MINUTES = 15
INCLUSION_WEIGHT = 0.4  # the app's default
REPS = 200
SCENARIOS = ("remove5", "add5", "swap5", "remove10")


class Experiment:
    def __init__(self, seed: int = 7):
        ctx = PipelineContext()
        c = _context(ctx)
        cells = pd.read_parquet(ctx.processed_dir / CELLS_FILE)
        osm, econ = c["data"]["osm"], c["econ"]
        self.rng = np.random.default_rng(seed)
        self.ticket = econ.ticket
        self.per_capita = float(c["trujillo"]["micro_loans_per_capita"])
        self.points = osm[osm["kind"] == "financial"][["lat", "lng"]].to_numpy()
        self.shops = osm[osm["kind"] == "business"][["lat", "lng"]].to_numpy()
        self.branches = np.array([[b.lat, b.lng] for b in TRUJILLO_BRANCHES])
        self.lat, self.lng = cells["lat"].to_numpy()[:, None], cells["lng"].to_numpy()[:, None]
        self.pop = cells["population"].to_numpy()
        self.income = cells["income_per_capita"]
        potential = load_model(ctx.processed_dir).predict(cells)["potential_p50"].to_numpy()
        self.potential = (potential * self.pop / self.ticket).round()
        self.net = zone_net_rate(
            econ,
            income=self.income,
            minutes=cells["minutes_to_branch"],
            reference_income=float(np.average(self.income, weights=self.pop)),
        ).to_numpy()
        self.near = np.array([m[BRANCH] <= NEAR_MINUTES for m in cells["minutes_by_branch"]])

    def score(self, points: np.ndarray, k: int) -> dict:
        pts = np.vstack([points, self.branches])
        d = np.sort(_haversine_km(self.lat, self.lng, pts[:, 0], pts[:, 1]), axis=1)
        access = (1 / (1 + (d[:, :k] / ACCESS_HALF_KM) ** 2)).mean(axis=1)
        served = np.round(
            self.per_capita * self.pop * access / np.average(access, weights=self.pop) / self.ticket
        )
        gap = np.clip(self.potential - served, 0, None)
        margin = np.round(gap * self.ticket * self.net)
        penetration = np.divide(
            served, self.potential, out=np.zeros_like(served), where=self.potential > 0
        )
        growth = _rank(pd.Series(np.clip(margin, 0, None))).to_numpy()
        inclusion = (
            _rank(pd.Series(-penetration)) + _rank(pd.Series(d[:, 0])) + _rank(-self.income)
        ).to_numpy() / 3
        priority = (1 - INCLUSION_WEIGHT) * growth + INCLUSION_WEIGHT * inclusion
        shown = np.where(self.near & (margin > 0))[0]
        return {
            "gap": gap,
            "zones": len(shown),
            "total_gap": int(gap[shown].sum()),
            "top10": set(shown[np.argsort(-priority[shown], kind="stable")][:10]),
        }

    def perturbed(self, scenario: str) -> np.ndarray:
        n = len(self.points)
        m = max(1, round(n * (0.10 if scenario == "remove10" else 0.05)))
        pts = self.points
        if scenario != "add5":
            pts = np.delete(pts, self.rng.choice(n, m, replace=False), axis=0)
        if scenario in ("add5", "swap5"):  # new points appear where there is commerce
            pts = np.vstack([pts, self.shops[self.rng.choice(len(self.shops), m, replace=False)]])
        return pts

    def table(self, k: int) -> pd.DataFrame:
        base = self.score(self.points, k)
        rows = [
            {
                "scenario": "base",
                "zones": base["zones"],
                "total_gap": f"{base['total_gap']:,}",
                "top10_kept": "10",
                "zone_gap_change": "-",
            }
        ]
        runs = {s: [self.perturbed(s) for _ in range(REPS)] for s in SCENARIOS}
        runs["leave_one_out"] = [np.delete(self.points, i, axis=0) for i in range(len(self.points))]
        with_gap = base["gap"] > 50
        for name, variants in runs.items():
            res = [self.score(p, k) for p in variants]
            change = [
                np.median(np.abs(r["gap"] - base["gap"])[with_gap] / base["gap"][with_gap])
                for r in res
            ]
            kept = [len(r["top10"] & base["top10"]) for r in res]
            zones, gaps = [r["zones"] for r in res], [r["total_gap"] for r in res]
            rows.append(
                {
                    "scenario": name,
                    "zones": f"{min(zones)} to {max(zones)}",
                    "total_gap": f"{min(gaps):,} to {max(gaps):,}",
                    "top10_kept": f"{min(kept)} to {max(kept)} (median {np.median(kept):.0f})",
                    "zone_gap_change": f"median {np.median(change):.1%}",
                }
            )
        return pd.DataFrame(rows)


def main(counts: list[int]) -> None:
    experiment = Experiment()
    print(
        f"{len(experiment.points)} OSM financial points + {len(experiment.branches)} branches; "
        f"{BRANCH} <= {NEAR_MINUTES} min, {REPS} runs per scenario\n"
    )
    for k in counts:
        print(f"=== access from the {k} nearest point(s) ===")
        print(experiment.table(k).to_string(index=False), "\n")


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or [ACCESS_POINTS])
