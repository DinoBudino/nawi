"""Request-local zone access, shared by map, assistant, planning and exports."""

from nawi.auth import Scope
from nawi.repositories.base import ZoneRepository
from nawi.services.catalog import PRODUCT_NAMES
from nawi.services.zones import (
    RELIABLE_CERTAINTY,
    SCOPE_MINUTES,
    at_branch,
    certainty,
    match_branch,
)


class ScopedCatalog:
    def __init__(self, repo):
        self._repo = repo
        self.persistent = repo.persistent

    def all(self):
        return [
            i
            for i in self._repo.all()
            if (i.kind != "product" or i.name in PRODUCT_NAMES)
            and not any(c.field == "competitors" for c in i.criteria)
        ]

    def create(self, item):
        return self._repo.create(item)

    def update(self, item_id, item):
        return self._repo.update(item_id, item)

    def delete(self, item_id):
        return self._repo.delete(item_id)


class ScopedZones:
    def __init__(self, repo: ZoneRepository, scope: Scope):
        self.source = repo.source
        self.synthetic = repo.synthetic
        self._rows = {}
        for record, extras in repo.records_with_extras():
            if certainty(record) < RELIABLE_CERTAINTY:
                continue
            if scope.role != "jefe_zonal":
                branch = scope.user.branch
                if not branch or not record.minutes_by_branch:
                    continue
                found = match_branch(branch, list(record.minutes_by_branch))
                if found is None or record.minutes_by_branch[found] > SCOPE_MINUTES:
                    continue
                record = at_branch(record, branch)
                record = record.model_copy(
                    update={"minutes_by_branch": {found: record.minutes_to_branch}}
                )
            extras = extras.model_copy(
                update={"drivers": [d for d in extras.drivers if d.feature != "competitor_offices"]}
            )
            self._rows[record.h3] = (record, extras)

    def records(self):
        return [r for r, _ in self._rows.values()]

    def records_with_extras(self):
        return list(self._rows.values())

    def get(self, h3):
        return self._rows.get(h3)
