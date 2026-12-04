from fastapi import APIRouter

from nawi.agent.assistant import answer
from nawi.api.deps import ReposDep, ScopeDep, SettingsDep
from nawi.schemas import AssistantRequest, AssistantResponse
from nawi.services.viewer import viewer_for

router = APIRouter(tags=["assistant"])


@router.post("/assistant")
def ask(
    body: AssistantRequest, repos: ReposDep, scope: ScopeDep, settings: SettingsDep
) -> AssistantResponse:
    return answer(body.message, repos, settings, body.context, viewer=viewer_for(scope))
