"""Repositories backed by the synthetic demo data (`nawi.demo`)."""

from nawi.demo.synthetic import BRANCHES, zone_extras, zone_records
from nawi.schemas import BranchOut, DataSource, ZoneExtras, ZoneRecord


class DemoZoneRepository:
    source: DataSource = "demo"
    synthetic = True

    def records(self) -> list[ZoneRecord]:
        return list(zone_records())

    def get(self, h3: str) -> tuple[ZoneRecord, ZoneExtras] | None:
        record = next((r for r in zone_records() if r.h3 == h3), None)
        return (record, zone_extras()[h3]) if record else None

    def records_with_extras(self) -> list[tuple[ZoneRecord, ZoneExtras]]:
        extras = zone_extras()
        return [(r, extras[r.h3]) for r in zone_records()]


class DemoBranchRepository:
    source: DataSource = "demo"
    synthetic = True

    def all(self) -> list[BranchOut]:
        return [BranchOut(**b) for b in BRANCHES]
