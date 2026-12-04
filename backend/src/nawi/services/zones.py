"""Zone prioritisation: the same rules whether data comes from the demo or the model."""

from collections.abc import Sequence
from typing import Literal

from nawi.repositories.base import ZoneRepository
from nawi.schemas import (
    CatalogItem,
    CatalogItemIn,
    RankingPage,
    RankingPageRequest,
    UnprofitableZone,
    Zone,
    ZoneDetail,
    ZoneFilters,
    ZoneRecord,
    ZonesResponse,
    ZonesSummary,
)
from nawi.text import normalize


def priority(record: ZoneRecord, inclusion_weight: float) -> float:
    """Weighted blend: 0 = pure growth, 1 = pure financial inclusion."""
    blended = (
        1 - inclusion_weight
    ) * record.growth_score + inclusion_weight * record.inclusion_score
    return round(blended, 3)


def certainty(record: ZoneRecord) -> float:
    """1 when the p10-p90 interval is tight relative to p50, 0 when it is as wide as p50."""
    if record.potential_p50 <= 0:
        return 0.0
    width = (record.potential_p90 - record.potential_p10) / record.potential_p50
    return round(max(0.0, min(1.0, 1 - width)), 3)


def _branch_key(name: str) -> str:
    """Comparable branch name: 'Ag. La Esperanza' and 'la esperanza' both give 'laesperanza'."""
    key = "".join(ch for ch in normalize(name) if ch.isalnum())
    for prefix in ("agencia", "ag"):
        if key.startswith(prefix) and len(key) > len(prefix) + 2:
            return key[len(prefix) :]
    return key


def match_branch(name: str, branches: list[str]) -> str | None:
    """The branch in `branches` that `name` refers to (exact, then partial), or None."""
    wanted = _branch_key(name)
    keys = {_branch_key(b): b for b in branches}
    if wanted in keys:
        return keys[wanted]
    partial = [b for k, b in keys.items() if wanted and (wanted in k or k in wanted)]
    return partial[0] if len(partial) == 1 else None


def at_branch(record: ZoneRecord, branch: str | None) -> ZoneRecord:
    """The record with `minutes_to_branch` measured from `branch` (when known)."""
    if not branch or not record.minutes_by_branch:
        return record
    found = match_branch(branch, list(record.minutes_by_branch))
    if found is None:
        return record
    return record.model_copy(update={"minutes_to_branch": record.minutes_by_branch[found]})


def to_zone(record: ZoneRecord, inclusion_weight: float, activity: int | None = None) -> Zone:
    return Zone(
        **record.model_dump(),
        priority=priority(record, inclusion_weight),
        certainty=certainty(record),
        economic_activity=activity,
    )


def _matches(record: ZoneRecord, filters: ZoneFilters) -> bool:
    if filters.query:
        wanted = normalize(filters.query)
        if wanted not in normalize(record.name) and wanted not in normalize(record.district):
            return False
    if filters.only_profitable and not record.is_profitable:
        return False
    if filters.max_minutes is not None:
        minutes = record.minutes_to_branch
        if minutes is None or minutes > filters.max_minutes:
            return False
    return True


# A non-profitable zone is drawn as an inclusion candidate when it has at least this gap and
# a branch within these minutes; smaller or farther ones stay hidden (see unprofitable_reason).
# Every role works with zones that have a reliable estimate (certainty). How far from the
# tienda is the user's choice (travel-time filter, up to 2 h 30 min).
RELIABLE_CERTAINTY = 0.65
# The synthetic assignments (seed portfolio) hand out zones this close to the tienda.
SCOPE_MINUTES = 15

INCLUSION_MIN_GAP = 500
INCLUSION_MAX_MINUTES = 30


def unprofitable_reason(record: ZoneRecord) -> Literal["saturated", "inclusion"] | None:
    """Why a non-profitable zone is still worth drawing, or None to leave it hidden."""
    if record.is_profitable:
        return None
    if record.gap == 0:
        return "saturated"
    nearest = min(record.minutes_by_branch.values()) if record.minutes_by_branch else None
    nearest = nearest if nearest is not None else record.minutes_to_branch
    if record.gap >= INCLUSION_MIN_GAP and nearest is not None and nearest <= INCLUSION_MAX_MINUTES:
        return "inclusion"
    return None


def list_zones(repo: ZoneRepository, filters: ZoneFilters) -> ZonesResponse:
    activity = {r.h3: e.businesses for r, e in repo.records_with_extras()}
    records = [at_branch(r, filters.branch) for r in repo.records()]
    zones = sorted(
        (
            to_zone(r, filters.inclusion_weight, activity.get(r.h3))
            for r in records
            if _matches(r, filters)
        ),
        key=lambda z: z.priority,
        reverse=True,
    )[: filters.limit]
    # The map also draws non-profitable zones within the same filters, apart from the ranking.
    unprofitable: list[UnprofitableZone] = []
    hidden = 0
    if filters.only_profitable:
        nearby = filters.model_copy(update={"only_profitable": False})
        for r in records:
            if r.is_profitable or not _matches(r, nearby):
                continue
            reason = unprofitable_reason(r)
            if reason is None:
                hidden += 1
            else:
                zone = to_zone(r, filters.inclusion_weight, activity.get(r.h3))
                unprofitable.append(UnprofitableZone(**zone.model_dump(), reason=reason))
    return ZonesResponse(
        source=repo.source,
        synthetic=repo.synthetic,
        filters=filters,
        summary=ZonesSummary(
            evaluated=len(records),
            profitable=sum(r.is_profitable for r in records),
            shown=len(zones),
            total_gap=sum(z.gap for z in zones),
            hidden_unprofitable=hidden,
        ),
        zones=zones,
        unprofitable=unprofitable,
    )


def ranking_page(repo: ZoneRepository, request: RankingPageRequest) -> RankingPage:
    """Return only the requested ranking slice after applying every visible list filter."""
    filters = request.filters.model_copy(update={"only_profitable": True, "limit": None})
    activity = {r.h3: e.businesses for r, e in repo.records_with_extras()}
    allowed = set(request.allowed_h3) if request.allowed_h3 is not None else None
    records = (at_branch(record, filters.branch) for record in repo.records())
    ranked = (
        to_zone(record, filters.inclusion_weight, activity.get(record.h3))
        for record in records
        if _matches(record, filters)
    )
    zones = sorted(ranked, key=lambda zone: zone.priority, reverse=True)
    filtered = [
        zone
        for zone in zones
        if (request.district is None or zone.district == request.district)
        and (not request.high_gap or zone.gap >= 500)
        and (not request.reliable or zone.certainty >= 0.65)
        and (allowed is None or zone.h3 in allowed)
    ]
    return RankingPage(
        zones=filtered[request.offset : request.offset + request.page_size],
        total=len(filtered),
    )


def get_zone(
    repo: ZoneRepository,
    h3: str,
    inclusion_weight: float,
    branch: str | None = None,
    catalog: Sequence[CatalogItem | CatalogItemIn] | None = None,
) -> ZoneDetail | None:
    """A zone's card. Products and actions come from `catalog` (the Caja's, see
    services/catalog.py); without one, the starting catalogue."""
    from nawi.services.catalog import DEFAULT_CATALOG, recommend  # avoid an import cycle

    found = repo.get(h3)
    if found is None:
        return None
    record, extras = found
    record = at_branch(record, branch)
    zone = to_zone(record, inclusion_weight, extras.businesses)
    products, actions, product_reasons, action_reasons = recommend(
        DEFAULT_CATALOG if catalog is None else catalog, record, extras, zone.certainty
    )
    return ZoneDetail(
        **zone.model_dump(exclude={"population", "businesses"}),
        **extras.model_dump(),
        suggested_products=products,
        capture_actions=actions,
        product_reasons=product_reasons,
        action_reasons=action_reasons,
    )


RULES_SOURCE = (
    "criteria from the product and action catalogue the Caja configures in Nawi, not the model"
)
SERVED_IS = (
    "estimate of customers already served by all financial institutions (province credit "
    "spread by population and nearness to financial points), not the Caja's own customers"
)
