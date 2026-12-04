import pytest
from fastapi.testclient import TestClient

from nawi.api.deps import GUEST, current_user, get_repositories
from nawi.api.main import create_app
from nawi.repositories import Repositories
from nawi.repositories.demo import DemoBranchRepository, DemoZoneRepository


def pytest_collection_modifyitems(config, items):
    """Skip `@pytest.mark.db` tests when no database is reachable."""
    from nawi.db import is_available

    if any("db" in item.keywords for item in items) and not is_available():
        skip = pytest.mark.skip(reason="database not available")
        for item in items:
            if "db" in item.keywords:
                item.add_marker(skip)


@pytest.fixture
def demo_repos() -> Repositories:
    class ReliableDemo(DemoZoneRepository):
        """Known reliable zones for API/agent behavior; low confidence is tested separately."""

        def records_with_extras(self):
            return [
                (
                    r.model_copy(
                        update={
                            "potential_p10": round(r.potential_p50 * 0.9),
                            "potential_p90": round(r.potential_p50 * 1.1),
                        }
                    ),
                    e,
                )
                for r, e in super().records_with_extras()
            ]

        def records(self):
            return [r for r, _ in self.records_with_extras()]

        def get(self, h3):
            return next(((r, e) for r, e in self.records_with_extras() if r.h3 == h3), None)

    return Repositories(zones=ReliableDemo(), branches=DemoBranchRepository())


@pytest.fixture
def client(demo_repos) -> TestClient:
    """API client wired to demo repositories, independent of any local database."""
    app = create_app()
    app.dependency_overrides[get_repositories] = lambda: demo_repos
    app.dependency_overrides[current_user] = lambda: GUEST  # signed in as the zonal head
    return TestClient(app)


@pytest.fixture
def no_openai_key(monkeypatch):
    from nawi.config import get_settings

    monkeypatch.setattr(get_settings(), "openai_api_key", "")
