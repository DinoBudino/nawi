"""SBS · loans and deposits per office, for every type of supervised lender.

The SBS publishes one spreadsheet per lender type and month with the department, province
and district of every office and its direct loans (in thousands of soles). The index pages
at sbs.gob.pe block automated clients, but the files themselves live on
intranet2.sbs.gob.pe and download normally.

Loans are booked at the office that granted them, not where the borrower lives: a head
office concentrates loans from the whole city. The model therefore learns demand from
population and business variables, and uses these figures as its target and for the
customers already served (see `nawi.modeling`).

Financieras only publish figures by department, so they are not part of the district
totals.
"""

import logging
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from nawi.pipeline.base import PipelineContext, Source, StepResult
from nawi.text import normalize

log = logging.getLogger(__name__)

URL = "https://intranet2.sbs.gob.pe/estadistica/financiera/{year}/{month}/{code}-{abbr}{year}.XLS"
MONTHS = {
    1: ("Enero", "en"),
    2: ("Febrero", "fe"),
    3: ("Marzo", "ma"),
    4: ("Abril", "ab"),
    5: ("Mayo", "my"),
    6: ("Junio", "jn"),
    7: ("Julio", "jl"),
    8: ("Agosto", "ag"),
    9: ("Setiembre", "se"),
    10: ("Octubre", "oc"),
    11: ("Noviembre", "no"),
    12: ("Diciembre", "di"),
}


@dataclass(frozen=True)
class OfficeTable:
    code: str
    lender_type: str


# "Créditos directos y depósitos por oficina" for each lender type.
OFFICE_TABLES = (
    OfficeTable("B-2358", "bank"),
    OfficeTable("C-1234", "municipal"),  # cajas municipales (CMAC), incl. Caja Trujillo
    OfficeTable("C-2234", "rural"),  # cajas rurales
    OfficeTable("C-4228", "credit_company"),  # empresas de crédito (ex EDPYME)
)

# Banks whose business is micro and small-business lending, i.e. Caja Trujillo's market.
MICROFINANCE_BANKS = frozenset({"MIBANCO", "COMPARTAMOS BANCO", "ALFIN BANCO"})

# "Ranking de créditos directos por tipo de crédito" of banks: small and micro business
# loans per bank. Office tables only give total loans, so each bank office counts the
# bank's national share of small + micro business loans.
BANK_TYPES_TABLE = "B-2333"
# Office-table name → ranking-table name (after `_compact`).
OFFICE_TO_RANKING = {
    "BANCO DE CREDITO": "B. de Crédito del Perú",
    "BBVA": "B. BBVA Perú",
    "SCOTIABANK PERU": "Scotiabank Perú",
    "INTERBANK": "Interbank",
    "MIBANCO": "Mibanco",
    "COMPARTAMOS BANCO": "Compartamos Banco",
    "ALFIN BANCO": "Alfin Banco",
    "BANCO EFECTIVA": "B. Efectiva",
    "BANCO FALABELLA": "B. Falabella Perú",
    "BANCO GNB": "B. GNB",
    "BANCO PICHINCHA": "B. Pichincha",
    "BANCO RIPLEY": "B. Ripley",
    "BANBIF": "B. Interamericano de Finanzas",
    "SANTANDER PERU": "B. Santander Perú",
    "SANTANDER CONSUMER BANK": "Santander Consumer Bank",
    "BANCOM2": "BANCOM",
    "BANCO BCI": "Banco BCI Perú",
    "CITIBANK DEL PERU": "Citibank",
    "ICBC PERU BANK S.A.": "B. ICBC",
    "BANK OF CHINA (PERU)": "Bank of China",
}


def _compact(text: str) -> str:
    return "".join(ch for ch in normalize(str(text)) if ch.isalnum())


def read_bank_small_business(path: Path) -> pd.Series:
    """Small + micro business loans per bank (thousands of soles), keyed by compact name."""
    engine = "openpyxl" if zipfile.is_zipfile(path) else "xlrd"
    raw = pd.read_excel(path, header=None, engine=engine)
    totals: dict[str, float] = {}
    for r in range(len(raw)):
        for c in range(raw.shape[1]):
            label = normalize(str(raw.iat[r, c]))
            if label.startswith("creditos a pequenas empresas") or label.startswith(
                "creditos a microempresas"
            ):
                started = False
                for row in range(r + 1, min(r + 40, len(raw))):
                    rank, name, amount = raw.iat[row, c], raw.iat[row, c + 2], raw.iat[row, c + 3]
                    is_rank = isinstance(rank, int | float) and pd.notna(rank)
                    if started and (
                        isinstance(rank, str) or (isinstance(name, str) and "total" in name.lower())
                    ):
                        break  # next section (e.g. "Consumo Revolvente") or the total row
                    if is_rank and isinstance(name, str) and pd.notna(amount):
                        started = True
                        key = _compact(name).rstrip(".")
                        totals[key] = totals.get(key, 0.0) + float(amount)
    return pd.Series(totals, name="small_business_k")


def add_small_business_loans(offices: pd.DataFrame, bank_small: pd.Series) -> pd.DataFrame:
    """`small_business_loans_k`: all loans for cajas, rurales and credit companies; for each
    bank office, its loans times the bank's national share of small + micro business loans."""
    out = offices.copy()
    banks = out["lender_type"] == "bank"
    bank_totals = out[banks].groupby("company")["loans_k"].sum()
    share = {
        company: min(
            1.0, bank_small.get(_compact(OFFICE_TO_RANKING.get(company, company)), 0.0) / total
        )
        for company, total in bank_totals.items()
        if total > 0
    }
    out["small_business_share"] = 1.0
    out.loc[banks, "small_business_share"] = out.loc[banks, "company"].map(share).fillna(0.0)
    out["small_business_loans_k"] = out["loans_k"] * out["small_business_share"]
    return out


OFFICE_COLUMNS = [
    "lender_type",
    "company",
    "department",
    "province",
    "district",
    "office_code",
    "loans_k",
    "deposits_k",
    "is_microfinance",
]


def office_url(code: str, year: int, month: int) -> str:
    name, abbr = MONTHS[month]
    return URL.format(year=year, month=name, code=code, abbr=abbr)


def _find(labels: list[str], wanted: str, start: int = 0) -> int | None:
    key = normalize(wanted)
    return next((i for i, v in enumerate(labels) if i >= start and key in v), None)


def read_offices(path: Path, lender_type: str) -> pd.DataFrame:
    """One row per office from an SBS "por oficina" spreadsheet (.XLS or xlsx inside)."""
    engine = "openpyxl" if zipfile.is_zipfile(path) else "xlrd"
    raw = pd.read_excel(path, header=None, engine=engine)
    first = [normalize(str(v)) for v in raw.iloc[:, 0]]
    header = next(i for i, v in enumerate(first) if v.strip() == "empresa")
    top = [normalize(str(v)) for v in raw.iloc[header]]
    sub = [normalize(str(v)) for v in raw.iloc[header + 1]]

    loans_group = _find(top, "creditos directos")
    if loans_group is None:
        raise ValueError(f"{path.name}: no 'Créditos Directos' column")
    # Cajas: "Total" under the loans group. Banks: a separate "Total Créditos" column.
    loans_col = _find(top, "total creditos")
    if loans_col is None:
        loans_col = _find(sub, "total", loans_group)
    if loans_col is None:
        raise ValueError(f"{path.name}: no total loans column")
    deposits_col = _find(top, "total depositos")
    if deposits_col is None:  # banks: last "Total" under the deposits columns
        totals = [i for i, v in enumerate(sub) if v.strip() == "total" and i < loans_group]
        deposits_col = totals[-1] if totals else None

    body = raw.iloc[header + 2 :].copy()
    # Merged cells: company, department, province and district appear once per block.
    body.iloc[:, 0:4] = body.iloc[:, 0:4].ffill()
    out = pd.DataFrame(
        {
            "lender_type": lender_type,
            "company": body.iloc[:, 0].astype(str).str.strip(),
            "department": body.iloc[:, 1].astype(str).str.strip(),
            "province": body.iloc[:, 2].astype(str).str.strip(),
            "district": body.iloc[:, 3].astype(str).str.strip(),
            "office_code": body.iloc[:, 4],
            "loans_k": pd.to_numeric(body.iloc[:, loans_col], errors="coerce"),
            "deposits_k": (
                pd.to_numeric(body.iloc[:, deposits_col], errors="coerce")
                if deposits_col is not None
                else float("nan")
            ),
        }
    )
    keep = (
        out["loans_k"].notna()
        & out["district"].ne("nan")
        & ~out["company"].str.contains("total", case=False)
    )
    out = out[keep].reset_index(drop=True)
    out["is_microfinance"] = (lender_type != "bank") | out["company"].isin(MICROFINANCE_BANKS)
    return out[OFFICE_COLUMNS]


def district_key(department: str, province: str, district: str) -> str:
    """Join key between SBS names and INEI ubigeo names: no accents, case or punctuation."""
    return "|".join(
        "".join(ch for ch in normalize(part) if ch.isalnum())
        for part in (department, province, district)
    )


# Caja Trujillo's financial statements, read by modeling.finance for the unit economics
# (income, funding and administrative expenses, write-offs, borrowers).
UNIT_ECONOMICS_TABLES = ("C-1220", "C-1239", "C-1221", "C-1253", "C-1231")


class SbsSource(Source):
    name = "sbs"
    title = "SBS · loans and deposits per office"
    license = "SBS public statistics"
    raw_inputs = tuple(f"data/raw/sbs/{t.code}-*.XLS" for t in OFFICE_TABLES) + tuple(
        f"data/raw/sbs/{code}-*.XLS" for code in UNIT_ECONOMICS_TABLES
    )
    raw_tables = ("data/processed/sbs_offices.parquet",)
    core_tables = ("core.competitors",)

    def extract(self, ctx: PipelineContext) -> StepResult:
        year, month = ctx.settings.sbs_year, ctx.settings.sbs_month
        folder = ctx.raw_dir / "sbs"
        folder.mkdir(parents=True, exist_ok=True)

        def fetch(code: str) -> Path:
            url = office_url(code, year, month)
            path = folder / Path(url).name
            if not path.exists():
                log.info("downloading %s", url)
                request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(request, timeout=60) as response:
                    path.write_bytes(response.read())
            return path

        frames = [read_offices(fetch(t.code), t.lender_type) for t in OFFICE_TABLES]
        for code in UNIT_ECONOMICS_TABLES:  # only downloaded here; the model reads them
            fetch(code)
        offices = add_small_business_loans(
            pd.concat(frames, ignore_index=True),
            read_bank_small_business(fetch(BANK_TYPES_TABLE)),
        )
        if ctx.dry_run:
            return self.done("extract", len(offices), "dry run: nothing written")
        ctx.processed_dir.mkdir(parents=True, exist_ok=True)
        offices.to_parquet(ctx.processed_dir / "sbs_offices.parquet", index=False)
        return self.done(
            "extract",
            len(offices),
            f"{year}-{month:02d}: S/ {offices['small_business_loans_k'].sum() / 1e6:,.1f} bn "
            "in micro and small business loans",
        )

    def transform(self, ctx: PipelineContext) -> StepResult:
        return self.pending(
            "transform",
            "office points need coordinates; competitors per cell come from OSM banks/ATMs "
            "and SBS office counts per district (features step)",
        )
