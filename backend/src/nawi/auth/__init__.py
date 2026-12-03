"""Sign-in: password hashing, signed session tokens and what each role may see.

Roles follow Caja Trujillo's field organisation: the zonal head (`jefe_zonal`) oversees a
sede, each branch leader (`lider`) runs one branch and hands zones to advisors (`asesor`).
"""

from nawi.auth.scope import Scope
from nawi.auth.security import (
    SESSION_COOKIE,
    create_token,
    hash_password,
    read_token,
    verify_password,
)

__all__ = [
    "SESSION_COOKIE",
    "Scope",
    "create_token",
    "hash_password",
    "read_token",
    "verify_password",
]
