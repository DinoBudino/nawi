"""FastAPI dependencies. Override them in tests with `app.dependency_overrides`."""

from typing import Annotated

from fastapi import Depends

from nawi.config import Settings, get_settings
from nawi.repositories import Repositories, get_repositories

SettingsDep = Annotated[Settings, Depends(get_settings)]
ReposDep = Annotated[Repositories, Depends(get_repositories)]
