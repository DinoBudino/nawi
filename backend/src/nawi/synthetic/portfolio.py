"""Synthetic loan portfolio, credit bureau (RCC) and advisor activity for the pilot.

Pure functions: they take the zones (from the model) and the users, and return plain rows.
`nawi.synthetic.store` loads the inputs from the database and writes the result.

Calibration (Caja Trujillo, SBS October 2026, see `nawi.modeling.finance`):
- loan amounts follow a log-normal around the Caja's average loan per borrower (S/ ~13 500);
- annual rates (TEA) of 22-48 %, higher for smaller loans, in line with micro-lending;
- about 15 % of loans already repaid (renewal opportunities) and the rest split into
  current, refinanced, overdue (31-120 days) and in court (> 120 days).
Accounting accounts follow the SBS chart: 1401 current, 1404 refinanced, 1405 overdue,
1406 in court. Risk ratings follow the SBS micro-business days-past-due bands.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import numpy as np
import pandas as pd

from nawi.geo.branches import PILOT_BRANCH, SEDE_2
from nawi.services.zones import RELIABLE_CERTAINTY, SCOPE_MINUTES
from nawi.synthetic.names import full_name, phone, unique_digits
from nawi.synthetic.products import BUSINESS, PERSONAL, PRODUCTS

LEDGER = {"vigente": "1401", "refinanciado": "1404", "vencido": "1405", "judicial": "1406"}
STATUS_SHARES = {  # share of all loans in the portfolio
    "cancelado": 0.15,
    "vigente": 0.67,
    "refinanciado": 0.05,
    "vencido": 0.09,
    "judicial": 0.04,
}
TERMS = (6, 9, 12, 18, 24, 36)
OTHER_LENDERS = (
    "Mibanco", "CMAC Piura", "CMAC Arequipa", "CMAC Huancayo", "CMAC Sullana",
    "Financiera Confianza", "Compartamos Financiera", "Financiera Proempresa",
    "BCP", "Interbank", "BBVA", "Scotiabank", "Caja Raíz",
)  # fmt: skip
OWN_LENDER = "Caja Trujillo"
RATINGS = ("Normal", "CPP", "Deficiente", "Dudoso", "Pérdida")
RCC_PROSPECTS = 3000  # people with credit elsewhere across Sede 2 zones (reduced scale)
PILOT_RADIUS_MINUTES = 25  # where the pilot branch's clients live
BUSINESS_SHARE = 0.7  # a micro-lender's portfolio is mostly business loans
CHANNELS = ("visita", "llamada", "whatsapp")
RESULT_SHARES = {
    "contactado": 0.30,
    "no_contesta": 0.25,
    "interesado": 0.20,
    "solicitud": 0.10,
    "desembolsado": 0.08,
    "rechazado": 0.07,
}
HISTORY_DAYS = 14
CLIENT_SHARE = 0.35  # of the seeded team's activities, the share with its own clients
ASSIGNMENT_DAYS_AHEAD = 14  # the seeded assignment runs two more weeks from the seed date
ASSIGN_MINUTES = 20  # leaders hand out profitable zones this close to their branch
LIMA = timezone(timedelta(hours=-5))


@dataclass(frozen=True)
class Advisor:
    id: int
    username: str
    branch: str
    leader_id: int | None = None
    team_id: int | None = None


@dataclass
class SyntheticData:
    clients: list[dict]
    debtors: list[dict]
    debts: list[dict]
    activities: list[dict]
    assignments: list[dict]
    goals: list[dict]


def rating_for(days_past_due: int) -> str:
    """SBS rating bands for micro and small business loans."""
    if days_past_due <= 8:
        return "Normal"
    if days_past_due <= 30:
        return "CPP"
    if days_past_due <= 60:
        return "Deficiente"
    if days_past_due <= 120:
        return "Dudoso"
    return "Pérdida"


def monthly_rate(tea: float) -> float:
    return (1 + tea) ** (1 / 12) - 1


def installment(principal: float, tea: float, term: int) -> float:
    """French (fixed) instalment."""
    i = monthly_rate(tea)
    return principal * i / (1 - (1 + i) ** -term)


def remaining_principal(principal: float, tea: float, term: int, paid: int) -> float:
    i = monthly_rate(tea)
    quota = installment(principal, tea, term)
    grown = (1 + i) ** paid
    return max(principal * grown - quota * (grown - 1) / i, 0.0)


def _months_before(day: date, months: int) -> date:
    return day - timedelta(days=round(months * 30.44))


def _money(value: float) -> Decimal:
    return Decimal(str(round(value, 2)))


def _jitter(rng: np.random.Generator, lat: float, lng: float) -> tuple[float, float]:
    return lat + float(rng.uniform(-0.002, 0.002)), lng + float(rng.uniform(-0.002, 0.002))


def _pick_cells(rng: np.random.Generator, cells: pd.DataFrame, n: int) -> pd.DataFrame:
    weights = cells["population"].clip(lower=1).to_numpy(dtype=float)
    idx = rng.choice(len(cells), size=n, p=weights / weights.sum())
    return cells.iloc[idx].reset_index(drop=True)


def _loan(rng: np.random.Generator, ticket: float, status: str, as_of: date) -> dict:
    sigma = 0.7
    amount = float(rng.lognormal(math.log(ticket) - sigma**2 / 2, sigma))
    amount = float(np.clip(round(amount, -2), 1000, 150_000))
    small = amount < 20_000
    term = int(rng.choice(TERMS[:4] if small else TERMS[2:]))
    tea = float(rng.uniform(0.32, 0.48) if small else rng.uniform(0.22, 0.36))
    quota = installment(amount, tea, term)

    if status == "cancelado":
        disbursed = _months_before(as_of, term + int(rng.integers(0, 13)))
        cancelled = disbursed + timedelta(days=round(term * 30.44 * rng.uniform(0.7, 1.0)))
        paid, dpd, balance = term, 0, 0.0
    else:
        elapsed = int(rng.integers(1, term))
        disbursed = _months_before(as_of, elapsed)
        cancelled = None
        if status == "vigente":
            dpd = int(rng.integers(1, 31)) if rng.random() < 0.2 else 0
        elif status == "refinanciado":
            dpd = int(rng.integers(0, 16))
        elif status == "vencido":
            dpd = int(rng.integers(31, 121))
        else:  # judicial
            dpd = int(rng.integers(121, 721))
        late = math.ceil(dpd / 30) if dpd else 0
        paid = max(elapsed - late, 0)
        balance = remaining_principal(amount, tea, term, paid)

    buckets = dict.fromkeys(("vigente", "vencido", "judicial", "refinanciado"), 0.0)
    if status != "cancelado":
        buckets[status] = balance
    family = BUSINESS if rng.random() < BUSINESS_SHARE else PERSONAL
    return {
        "product": str(rng.choice(PRODUCTS[family])),
        "product_family": family,
        "disbursed_amount": _money(amount),
        "balance": _money(sum(round(v, 2) for v in buckets.values())),
        "balance_current": _money(buckets["vigente"]),
        "balance_overdue": _money(buckets["vencido"]),
        "balance_judicial": _money(buckets["judicial"]),
        "balance_refinanced": _money(buckets["refinanciado"]),
        "accounting_status": status,
        "ledger_account": LEDGER.get(status, "-"),
        "installment_amount": _money(quota),
        "interest_rate": _money(tea * 100),
        "disbursed_on": disbursed,
        "term_installments": term,
        "installments_paid": paid,
        "days_past_due": dpd,
        "cancelled_on": cancelled,
    }


def _other_debts(rng: np.random.Generator, dni: str, ticket: float, period: str, k: int):
    for _ in range(k):
        rating = str(rng.choice(RATINGS, p=[0.80, 0.08, 0.05, 0.04, 0.03]))
        dpd = {
            "Normal": 0,
            "CPP": int(rng.integers(9, 31)),
            "Deficiente": int(rng.integers(31, 61)),
            "Dudoso": int(rng.integers(61, 121)),
            "Pérdida": int(rng.integers(121, 400)),
        }[rating]
        kind = str(rng.choice(["Microempresa", "Pequeña empresa", "Consumo"], p=[0.6, 0.15, 0.25]))
        yield {
            "dni": dni,
            "entity": str(rng.choice(OTHER_LENDERS)),
            "credit_type": kind,
            "balance": _money(float(rng.lognormal(math.log(ticket * 0.7), 0.8))),
            "rating": rating,
            "days_past_due": dpd,
            "period": period,
        }


def generate(
    cells: pd.DataFrame,
    advisors: list[Advisor],
    ticket: float,
    as_of: date,
    seed: int = 42,
    businesses: pd.DataFrame | None = None,
) -> SyntheticData:
    """Build every synthetic row.

    `businesses` (ruc, h3): SUNAT businesses on the map; the assigned team's history mixes
    activities with its own clients and with the businesses of its zone.

    `cells` needs: h3, lat, lng, population, served, gap, is_profitable, nearest_branch,
    sede2 (bool: a Sede 2 branch within ASSIGN_MINUTES), pilot_minutes (to the pilot branch) and
    minutes_by_branch ({branch: minutes}).
    """
    rng = np.random.default_rng(seed)
    period = f"{as_of:%Y-%m}"
    taken_dni: set[str] = set()
    pilot_advisors = [a for a in advisors if a.branch == PILOT_BRANCH]
    if not pilot_advisors:
        raise ValueError("No advisors for the pilot branch: run `nawi seed users` first")

    # ── portfolio of the pilot branch ─────────────────────────────────────
    n = int(rng.integers(100, 151))
    near = cells[cells["pilot_minutes"] <= PILOT_RADIUS_MINUTES]
    homes = _pick_cells(rng, near, n)
    statuses = rng.choice(list(STATUS_SHARES), size=n, p=list(STATUS_SHARES.values()))
    dnis = unique_digits(rng, n, 8, taken_dni)
    operations = unique_digits(rng, n, 6, set())
    clients: list[dict] = []
    for i in range(n):
        lat, lng = _jitter(rng, homes.at[i, "lat"], homes.at[i, "lng"])
        advisor = pilot_advisors[i % len(pilot_advisors)]
        clients.append(
            {
                "operation": operations[i],
                "dni": dnis[i],
                "full_name": full_name(rng),
                "phone": phone(rng),
                "account_number": f"001-{int(rng.integers(10**9, 10**10))}",
                **_loan(rng, ticket, str(statuses[i]), as_of),
                "advisor_id": advisor.id,
                "branch": PILOT_BRANCH,
                "sede": SEDE_2,
                "h3": homes.at[i, "h3"],
                "lat": lat,
                "lng": lng,
            }
        )

    # ── credit bureau: the clients ... ────────────────────────────────────
    debtors: list[dict] = []
    debts: list[dict] = []
    for c in clients:
        family = c.pop("product_family")
        debtors.append({k: c[k] for k in ("dni", "full_name", "phone", "h3", "lat", "lng")})
        if c["accounting_status"] != "cancelado":
            debts.append(
                {
                    "dni": c["dni"],
                    "entity": OWN_LENDER,
                    "credit_type": "Microempresa" if family == BUSINESS else "Consumo",
                    "balance": c["balance"],
                    "rating": rating_for(c["days_past_due"]),
                    "days_past_due": c["days_past_due"],
                    "period": period,
                }
            )
        if rng.random() < 0.45:
            debts.extend(_other_debts(rng, c["dni"], ticket, period, int(rng.integers(1, 3))))

    # ... and people with credit elsewhere in Sede 2 zones (the prospects). The RCC lists
    # every kind of debtor (consumer loans too), so they follow population, not the model's
    # micro-loan customers already served.
    zone = cells[cells["sede2"] & (cells["population"] > 0)].reset_index(drop=True)
    scale = RCC_PROSPECTS / float(zone["population"].sum())
    counts = rng.poisson(zone["population"].to_numpy(dtype=float) * scale)
    prospect_dnis = unique_digits(rng, int(counts.sum()), 8, taken_dni)
    k = 0
    for row, count in zip(zone.itertuples(), counts, strict=True):
        for _ in range(int(count)):
            dni = prospect_dnis[k]
            k += 1
            lat, lng = _jitter(rng, row.lat, row.lng)
            debtors.append(
                {
                    "dni": dni,
                    "full_name": full_name(rng),
                    "phone": phone(rng),
                    "h3": row.h3,
                    "lat": lat,
                    "lng": lng,
                }
            )
            debts.extend(_other_debts(rng, dni, ticket, period, int(rng.integers(1, 4))))

    # ── one zone handed to one team, goals and two weeks of that team's activity ──
    # The demo starts almost empty: a single team of the pilot tienda works one zone (with its
    # history, so progress is not blank) and every other advisor is free to be assigned live.
    pilot_team = [a for a in advisors if a.branch == PILOT_BRANCH and a.team_id is not None]
    pilot_team = [a for a in pilot_team if a.team_id == pilot_team[0].team_id] if pilot_team else []
    assignments: list[dict] = []
    if pilot_team:
        # Only zones the leader and the advisor can see on their map (same rule as the API).
        minutes = cells["minutes_by_branch"].map(lambda m: (m or {}).get(PILOT_BRANCH, 999))
        reliable = cells["certainty"] >= RELIABLE_CERTAINTY if "certainty" in cells else True
        candidates = cells[(minutes <= SCOPE_MINUTES) & reliable & cells["is_profitable"]]
        if len(candidates):
            first = pilot_team[0]
            assignments.append(
                {
                    "h3": candidates.sort_values("gap", ascending=False)["h3"].iloc[0],
                    "branch": PILOT_BRANCH,
                    "assigned_by": first.leader_id,
                    "active": True,
                    "team_id": first.team_id,
                    "advisor_id": None,
                    # A real period, so the rest of the month is free to plan.
                    "starts_on": as_of - timedelta(days=HISTORY_DAYS),
                    "ends_on": as_of + timedelta(days=ASSIGNMENT_DAYS_AHEAD),
                }
            )
    working = {a.id for a in pilot_team} if assignments else set()

    goals = [
        {
            "advisor_id": a.id,
            "period": period,
            "target_contacts": 140 if a.branch == PILOT_BRANCH else 110,
            "target_disbursements": 14 if a.branch == PILOT_BRANCH else 10,
            "target_amount": _money(180_000 if a.branch == PILOT_BRANCH else 120_000),
        }
        for a in advisors
    ]

    person_cell = {d["dni"]: d["h3"] for d in debtors}
    own_clients: dict[int, list[str]] = {}
    for c in clients:
        own_clients.setdefault(c["advisor_id"], []).append(c["dni"])
    # Advisors only see their own clients and the businesses of their zone (not RCC prospects).
    zone_rucs: list[str] = []
    if assignments and businesses is not None and len(businesses):
        in_zone = businesses[businesses["h3"] == assignments[0]["h3"]]
        zone_rucs = sorted(in_zone["ruc"].astype(str))
    ruc_cell = {r: assignments[0]["h3"] for r in zone_rucs}

    activities: list[dict] = []
    results, shares = list(RESULT_SHARES), list(RESULT_SHARES.values())
    for a in advisors:
        if a.id not in working:  # the others start at zero
            continue
        mine = own_clients.get(a.id, [])
        if not mine and not zone_rucs:
            continue
        for back in range(HISTORY_DAYS, 0, -1):
            day = as_of - timedelta(days=back)
            if day.weekday() == 6:  # no field work on Sundays
                continue
            for _ in range(int(rng.poisson(5))):
                # Roughly a third with their clients, the rest canvassing the zone.
                use_client = bool(mine) and (not zone_rucs or rng.random() < CLIENT_SHARE)
                dni = str(rng.choice(mine)) if use_client else None
                ruc = None if use_client else str(rng.choice(zone_rucs))
                result = str(rng.choice(results, p=shares))
                at = datetime.combine(
                    day, time(int(rng.integers(9, 18)), int(rng.integers(0, 60))), LIMA
                )
                amount = (
                    _money(round(float(rng.lognormal(math.log(ticket * 0.8), 0.6)), -2))
                    if result == "desembolsado"
                    else None
                )
                activities.append(
                    {
                        "dni": dni,
                        "ruc": ruc,
                        "advisor_id": a.id,
                        "at": at,
                        "channel": str(rng.choice(CHANNELS, p=[0.5, 0.3, 0.2])),
                        "result": result,
                        "amount": amount,
                        "notes": None,
                        "h3": person_cell.get(dni) if dni else ruc_cell[ruc],
                        "is_synthetic": True,
                    }
                )

    return SyntheticData(clients, debtors, debts, activities, assignments, goals)
