from nawi.auth import Scope
from nawi.repositories.scoped import ScopedZones
from nawi.schemas import UserOut
from nawi.services.zones import certainty


def test_scope_cannot_expand_with_other_branch_and_excludes_unreliable(demo_repos):
    rows = demo_repos.zones.records_with_extras()
    own, extra = rows[0]
    reliable = own.model_copy(update={"minutes_by_branch": {"Mi tienda": 10, "Otra tienda": 5}})
    far = rows[1][0].model_copy(update={"minutes_by_branch": {"Mi tienda": 30, "Otra tienda": 5}})
    uncertain = rows[2][0].model_copy(
        update={
            "minutes_by_branch": {"Mi tienda": 5},
            "potential_p10": 0,
            "potential_p90": rows[2][0].potential_p50 * 2,
        }
    )

    class Repo:
        source = "demo"
        synthetic = True

        def records_with_extras(self):
            return [(reliable, extra), (far, extra), (uncertain, extra)]

    user = UserOut(
        id=1,
        username="lider",
        full_name="Líder",
        role="lider",
        role_label="Líder",
        branch="Mi tienda",
        sede="Sede 2",
    )
    scoped = ScopedZones(Repo(), Scope(user))
    # No distance cap (the travel-time filter decides), but minutes always count from the
    # user's own tienda: a nearer branch never brings a zone closer.
    assert [r.h3 for r in scoped.records()] == [reliable.h3, far.h3]
    assert scoped.get(uncertain.h3) is None
    assert all(certainty(r) >= 0.65 for r in scoped.records())
    assert scoped.records()[0].minutes_to_branch == 10
    assert scoped.records()[0].minutes_by_branch == {"Mi tienda": 10}
    assert scoped.get(far.h3)[0].minutes_to_branch == 30
    assert scoped.get(far.h3)[0].minutes_by_branch == {"Mi tienda": 30}
