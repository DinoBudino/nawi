"""Read access to Ñawi data, independent of where it lives.

`get_repositories()` returns PostGIS-backed repositories when the database is up and the
pipeline has produced data, and synthetic demo repositories otherwise. Callers never need
to know which one they got (only `source` tells them).
"""

from nawi.repositories.base import BranchRepository, Repositories, ZoneRepository
from nawi.repositories.factory import get_repositories

__all__ = ["BranchRepository", "Repositories", "ZoneRepository", "get_repositories"]
