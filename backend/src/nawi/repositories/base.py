"""Repository interfaces: where data comes from, without business rules."""

from dataclasses import dataclass, field
from typing import Protocol

from nawi.schemas import BranchOut, CatalogItem, CatalogItemIn, DataSource, ZoneExtras, ZoneRecord


class ZoneRepository(Protocol):
    source: DataSource
    synthetic: bool

    def records(self) -> list[ZoneRecord]:
        """Every scored zone, unfiltered and unsorted."""
        ...

    def get(self, h3: str) -> tuple[ZoneRecord, ZoneExtras] | None:
        """One zone with its card fields, or None if it has no score."""
        ...

    def records_with_extras(self) -> list[tuple[ZoneRecord, ZoneExtras]]:
        """Every scored zone with its card fields."""
        ...


class BranchRepository(Protocol):
    source: DataSource
    synthetic: bool

    def all(self) -> list[BranchOut]: ...


class CatalogRepository(Protocol):
    persistent: bool

    def all(self) -> list[CatalogItem]: ...
    def create(self, item: CatalogItemIn) -> CatalogItem: ...
    def update(self, item_id: int, item: CatalogItemIn) -> CatalogItem | None: ...
    def delete(self, item_id: int) -> bool: ...


def _memory_catalog() -> CatalogRepository:
    from nawi.repositories.catalog import InMemoryCatalogRepository  # avoid an import cycle

    return InMemoryCatalogRepository()


@dataclass(frozen=True)
class Repositories:
    zones: ZoneRepository
    branches: BranchRepository
    catalog: CatalogRepository = field(default_factory=_memory_catalog)
