"""Demo users for the pilot: one zonal head for Sede 2, a leader per branch, their advisors."""

from dataclasses import dataclass

import numpy as np

from nawi.geo.branches import PILOT_BRANCH, SEDE_2, TRUJILLO_BRANCHES
from nawi.synthetic.names import full_name

# Short handles for usernames, e.g. "asesor.larco2".
BRANCH_HANDLES = {
    "Sede Institucional": "institucional",
    "Ag. La Hermelinda": "hermelinda",
    "Ag. Óvalo Larco": "larco",
    "Ag. La Esperanza": "esperanza",
    "Ag. Av. Perú": "peru",
    "Ag. Capricornio": "capricornio",
    "Ag. El Milagro": "milagro",
}
PILOT_ADVISORS = 6
OTHER_ADVISORS = 2


@dataclass(frozen=True)
class PersonSeed:
    username: str
    full_name: str
    role: str
    branch: str | None
    sede: str
    supervisor: str | None  # username of the boss
    team: str | None = None


def sede_branches(sede: str = SEDE_2) -> list[str]:
    return [b.name for b in TRUJILLO_BRANCHES if b.sede == sede]


def demo_people(seed: int = 42) -> list[PersonSeed]:
    rng = np.random.default_rng(seed)
    people = [PersonSeed("jefe.zonal", full_name(rng), "jefe_zonal", None, SEDE_2, None)]
    for branch in sede_branches():
        handle = BRANCH_HANDLES[branch]
        leader = f"lider.{handle}"
        people.append(PersonSeed(leader, full_name(rng), "lider", branch, SEDE_2, "jefe.zonal"))
        count = PILOT_ADVISORS if branch == PILOT_BRANCH else OTHER_ADVISORS
        for i in range(1, count + 1):
            # The pilot branch splits its advisors into two teams.
            team = f"Equipo {'A' if i <= count / 2 else 'B'}" if count > 3 else "Equipo A"
            people.append(
                PersonSeed(
                    f"asesor.{handle}{i}", full_name(rng), "asesor", branch, SEDE_2, leader, team
                )
            )
    return people
