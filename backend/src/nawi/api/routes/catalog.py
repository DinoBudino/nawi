from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from nawi.api.deps import ReposDep, SettingsDep, require_role
from nawi.schemas import CatalogItem, CatalogItemIn, CatalogResponse, Coverage
from nawi.services import zones as zone_service
from nawi.services.catalog import PRODUCT_NAMES, catalog_fields, coverage

# The catalogue is for branch leaders and the zonal head, not advisors.
CATALOG_ROLES = [require_role("lider", "jefe_zonal")]
router = APIRouter(prefix="/catalog", tags=["catalog"], dependencies=CATALOG_ROLES)


def _check_writable(settings: SettingsDep) -> None:
    if settings.catalog_read_only:
        raise HTTPException(
            status_code=403, detail="El catálogo es de solo lectura en esta versión publicada"
        )


def _shown(item: CatalogItem) -> bool:
    """What "Criterios" lists and edits: the Caja's own products and its capture actions,
    never a rule on nearby lenders."""
    if any(c.field == "competitors" for c in item.criteria):
        return False
    return item.kind == "action" or item.name in PRODUCT_NAMES


def _check_unique(repos: ReposDep, item: CatalogItemIn, item_id: int | None = None) -> None:
    # Products come from the Caja's list; actions are named by whoever edits the criteria.
    if item.kind == "product" and item.name not in PRODUCT_NAMES:
        raise HTTPException(422, "Selecciona un producto predefinido de la Caja")
    if not item.name.strip():
        raise HTTPException(422, "Escribe el nombre de la acción")
    if any(c.field == "competitors" for c in item.criteria):
        raise HTTPException(422, "La cercanía de otras entidades no es un criterio")
    taken = {(i.kind, i.name.strip().lower()) for i in repos.catalog.all() if i.id != item_id}
    if (item.kind, item.name.strip().lower()) in taken:
        raise HTTPException(status_code=409, detail=f"Ya existe «{item.name}» en el catálogo")


Branch = Annotated[str | None, Query(max_length=80)]


def _profitable_zones(repos: ReposDep, branch: str | None):
    """(record, extras, certainty) of every profitable zone, minutes from `branch`."""
    out = []
    for record, extras in repos.zones.records_with_extras():
        if record.is_profitable:
            record = zone_service.at_branch(record, branch)
            out.append((record, extras, zone_service.certainty(record)))
    return out


@router.get("")
def list_catalog(repos: ReposDep, settings: SettingsDep, branch: Branch = None) -> CatalogResponse:
    """Products and capture actions, the zone figures their criteria can use, and how many
    profitable zones each one reaches."""
    items = [i for i in repos.catalog.all() if _shown(i)]
    zones = _profitable_zones(repos, branch)
    reach = coverage(items, zones)
    return CatalogResponse(
        items=items,
        fields=catalog_fields(),
        persistent=repos.catalog.persistent,
        read_only=settings.catalog_read_only,
        coverage={
            item.id: Coverage(applies=a, shown=s, total=len(zones))
            for item, (a, s) in zip(items, reach, strict=True)
        },
    )


@router.post("/preview")
def preview_item(
    item: CatalogItemIn,
    repos: ReposDep,
    item_id: Annotated[int | None, Query()] = None,
    branch: Branch = None,
) -> Coverage:
    """Coverage an item would have if saved (replacing `item_id` when editing)."""
    others = [i for i in repos.catalog.all() if i.id != item_id]
    zones = _profitable_zones(repos, branch)
    applies, shown = coverage([*others, item], zones)[-1]
    return Coverage(applies=applies, shown=shown, total=len(zones))


@router.post("", status_code=201)
def create_item(item: CatalogItemIn, repos: ReposDep, settings: SettingsDep) -> CatalogItem:
    _check_writable(settings)
    _check_unique(repos, item)
    return repos.catalog.create(item)


@router.put("/{item_id}")
def update_item(
    item_id: int, item: CatalogItemIn, repos: ReposDep, settings: SettingsDep
) -> CatalogItem:
    _check_writable(settings)
    _check_unique(repos, item, item_id)
    updated = repos.catalog.update(item_id, item)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")
    return updated


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, repos: ReposDep, settings: SettingsDep) -> None:
    _check_writable(settings)
    if not repos.catalog.delete(item_id):
        raise HTTPException(status_code=404, detail=f"Item {item_id} not found")
