"""Caja Trujillo's unit economics from SBS statistics, used for the profitability filter.

All ratios are annual and relative to the loan portfolio. They come from the SBS tables of
cajas municipales (cumulative January-October flows, annualised x 12/10):

- C-1220 total financial income        → yield
- C-1239 total financial expenses      → funding cost
- C-1221 total administrative expenses → operating cost
- C-1253 monthly write-offs (x 12)     → expected credit loss
- C-1231 number of borrowers           → average loan per borrower (ticket)

Two zone adjustments are assumptions, stated so they can be challenged with Caja Trujillo:
credit loss grows where income is lower, and operating cost grows with travel time from
the branch (advisors spend more time per customer).
"""

import warnings
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

ENTITY = "cmac trujillo"


@dataclass(frozen=True)
class UnitEconomics:
    period: str
    loans_soles: float
    borrowers: int
    yield_rate: float
    funding_rate: float
    operating_rate: float
    credit_loss_rate: float

    @property
    def ticket(self) -> float:
        """Average loan per borrower, in soles."""
        return self.loans_soles / self.borrowers

    @property
    def net_rate(self) -> float:
        return self.yield_rate - self.funding_rate - self.operating_rate - self.credit_loss_rate

    def as_dict(self) -> dict:
        return asdict(self) | {"ticket": round(self.ticket), "net_rate": round(self.net_rate, 4)}


def _entity_row(path: Path) -> list:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(path, header=None, engine="xlrd")
    for i in range(len(df)):
        if ENTITY in str(df.iat[i, 0]).lower():
            return df.iloc[i].tolist()
    raise ValueError(f"{path.name}: no row for {ENTITY}")


def _last_number(row: list) -> float:
    return float(next(v for v in reversed(row) if pd.notna(v) and str(v).strip() != ""))


def load_unit_economics(sbs_dir: Path, loans_soles: float, year: int, month: int) -> UnitEconomics:
    """Read Caja Trujillo's row in each table; `loans_soles` comes from the office table."""
    abbr = {10: "oc", 11: "no", 12: "di", 9: "se"}.get(month)
    if abbr is None:
        raise ValueError("add the month abbreviation for this period")
    suffix = f"{abbr}{year}.XLS"
    annualise = 12 / month  # flows are cumulative since January
    income = _last_number(_entity_row(sbs_dir / f"C-1220-{suffix}")) * 1000 * annualise
    expenses = _last_number(_entity_row(sbs_dir / f"C-1239-{suffix}")) * 1000 * annualise
    admin = _last_number(_entity_row(sbs_dir / f"C-1221-{suffix}")) * 1000 * annualise
    write_offs = _last_number(_entity_row(sbs_dir / f"C-1253-{suffix}")) * 1000 * 12  # monthly
    borrowers = int(_last_number(_entity_row(sbs_dir / f"C-1231-{suffix}")))
    return UnitEconomics(
        period=f"{year}-{month:02d}",
        loans_soles=loans_soles,
        borrowers=borrowers,
        yield_rate=income / loans_soles,
        funding_rate=expenses / loans_soles,
        operating_rate=admin / loans_soles,
        credit_loss_rate=write_offs / loans_soles,
    )


# Zone adjustments (assumptions, see module docstring).
LOSS_INCOME_ELASTICITY = 1.0  # loss x (reference income / zone income) ** elasticity
OPEX_PER_10_MINUTES = 0.15  # +15 % operating cost for every 10 minutes from the branch


def zone_net_rate(
    econ: UnitEconomics, income: pd.Series, minutes: pd.Series, reference_income: float
) -> pd.Series:
    """Annual net margin per sol lent in each zone, after funding, losses and costs."""
    loss = econ.credit_loss_rate * (reference_income / income.clip(lower=1)) ** (
        LOSS_INCOME_ELASTICITY
    )
    opex = econ.operating_rate * (1 + OPEX_PER_10_MINUTES * minutes.fillna(0) / 10)
    return econ.yield_rate - econ.funding_rate - loss - opex
