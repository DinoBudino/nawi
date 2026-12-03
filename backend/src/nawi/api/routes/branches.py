from fastapi import APIRouter

from nawi.api.deps import ReposDep
from nawi.schemas import BranchesResponse

router = APIRouter(tags=["branches"])


@router.get("/branches")
def list_branches(repos: ReposDep) -> BranchesResponse:
    repo = repos.branches
    return BranchesResponse(source=repo.source, synthetic=repo.synthetic, branches=repo.all())
