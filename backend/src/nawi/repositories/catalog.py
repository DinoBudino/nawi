"""Where the catalogue of products and capture actions is kept.

PostGIS (`app.catalog_items`) when the database is up; in memory otherwise, so the demo
and the tests work without one (changes are then lost on restart). Both start from
`DEFAULT_CATALOG` when empty.
"""

from sqlalchemy import Engine, delete, func, insert, select, update
from sqlalchemy.orm import Session

from nawi.db.models import CatalogItemRow
from nawi.schemas import CatalogItem, CatalogItemIn
from nawi.services.catalog import DEFAULT_CATALOG


class InMemoryCatalogRepository:
    persistent = False

    def __init__(self) -> None:
        self._items = {i + 1: item for i, item in enumerate(DEFAULT_CATALOG)}
        self._next = len(self._items) + 1

    def all(self) -> list[CatalogItem]:
        return [CatalogItem(id=i, **item.model_dump()) for i, item in self._items.items()]

    def create(self, item: CatalogItemIn) -> CatalogItem:
        item_id, self._next = self._next, self._next + 1
        self._items[item_id] = item
        return CatalogItem(id=item_id, **item.model_dump())

    def update(self, item_id: int, item: CatalogItemIn) -> CatalogItem | None:
        if item_id not in self._items:
            return None
        self._items[item_id] = item
        return CatalogItem(id=item_id, **item.model_dump())

    def delete(self, item_id: int) -> bool:
        return self._items.pop(item_id, None) is not None


def _to_item(row: CatalogItemRow) -> CatalogItem:
    return CatalogItem(
        id=row.id,
        kind=row.kind,  # type: ignore[arg-type]
        name=row.name,
        action=row.action,
        description=row.description,
        criteria=row.criteria,  # type: ignore[arg-type]
        priority=row.priority,
        active=row.active,
    )


def _values(item: CatalogItemIn) -> dict[str, object]:
    return item.model_dump(mode="json")


class PostgisCatalogRepository:
    persistent = True

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        with engine.begin() as conn:  # first use: load the starting catalogue
            if not conn.scalar(select(func.count()).select_from(CatalogItemRow)):
                conn.execute(insert(CatalogItemRow), [_values(i) for i in DEFAULT_CATALOG])

    def all(self) -> list[CatalogItem]:
        with Session(self.engine) as session:
            rows = session.scalars(select(CatalogItemRow).order_by(CatalogItemRow.id))
            return [_to_item(r) for r in rows]

    def create(self, item: CatalogItemIn) -> CatalogItem:
        with self.engine.begin() as conn:
            item_id = conn.execute(
                insert(CatalogItemRow).values(**_values(item)).returning(CatalogItemRow.id)
            ).scalar_one()
        return CatalogItem(id=item_id, **item.model_dump())

    def update(self, item_id: int, item: CatalogItemIn) -> CatalogItem | None:
        with self.engine.begin() as conn:
            changed = conn.execute(
                update(CatalogItemRow).where(CatalogItemRow.id == item_id).values(**_values(item))
            ).rowcount
        return CatalogItem(id=item_id, **item.model_dump()) if changed else None

    def delete(self, item_id: int) -> bool:
        with self.engine.begin() as conn:
            return bool(
                conn.execute(delete(CatalogItemRow).where(CatalogItemRow.id == item_id)).rowcount
            )
