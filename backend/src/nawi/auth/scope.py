"""What each role may see. Every service that returns people or progress filters through here.

asesor      their own clients, activities and assigned zones
lider       everything in their branch (tienda)
jefe_zonal  every branch of their sede
"""

from dataclasses import dataclass

from nawi.geo.branches import TRUJILLO_BRANCHES
from nawi.schemas import UserOut


@dataclass(frozen=True)
class Scope:
    user: UserOut

    @property
    def role(self) -> str:
        return self.user.role

    def branches(self) -> set[str]:
        """Branches this user can see."""
        if self.role == "jefe_zonal":
            return {b.name for b in TRUJILLO_BRANCHES if b.sede == self.user.sede}
        return {self.user.branch} if self.user.branch else set()

    def can_see_branch(self, branch: str) -> bool:
        return branch in self.branches()

    def only_advisor(self) -> int | None:
        """The advisor id results must be limited to, or None when the role sees a branch."""
        return self.user.id if self.role == "asesor" else None
