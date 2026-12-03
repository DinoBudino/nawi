"""Choose between database and demo repositories."""

from sqlalchemy import exists, select
from sqlalchemy.exc import SQLAlchemyError

from nawi.db import get_engine, is_available
from nawi.db.models import Branch, CatalogItemRow, Prediction
from nawi.repositories.base import (
    BranchRepository,
    CatalogRepository,
    Repositories,
    ZoneRepository,
)
from nawi.repositories.catalog import InMemoryCatalogRepository, PostgisCatalogRepository
from nawi.repositories.demo import DemoBranchRepository, DemoZoneRepository
from nawi.repositories.postgis import PostgisBranchRepository, PostgisZoneRepository


def _has_rows(model: type) -> bool:
    try:
        with get_engine().connect() as conn:
            return bool(conn.scalar(select(exists().select_from(model))))
    except SQLAlchemyError:  # tables missing: migrations not applied yet
        return False


# Without a database the catalogue lives in memory for the life of the process, so edits
# made in the app survive between requests.
_MEMORY_CATALOG = InMemoryCatalogRepository()


def _catalog_table_exists() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(select(CatalogItemRow.id).limit(1))
        return True
    except SQLAlchemyError:  # migration not applied yet
        return False


def get_repositories() -> Repositories:
    zones: ZoneRepository = DemoZoneRepository()
    branches: BranchRepository = DemoBranchRepository()
    catalog: CatalogRepository = _MEMORY_CATALOG
    if is_available():
        if _has_rows(Prediction):
            zones = PostgisZoneRepository(get_engine())
        if _has_rows(Branch):
            branches = PostgisBranchRepository(get_engine())
        if _catalog_table_exists():
            catalog = PostgisCatalogRepository(get_engine())
    return Repositories(zones=zones, branches=branches, catalog=catalog)
