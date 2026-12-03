from fastapi import APIRouter

from nawi.agent.assistant import answer
from nawi.api.deps import ReposDep, SettingsDep
from nawi.schemas import AssistantRequest, AssistantResponse

router = APIRouter(tags=["assistant"])


@router.post("/assistant")
def ask(body: AssistantRequest, repos: ReposDep, settings: SettingsDep) -> AssistantResponse:
    return answer(body.message, repos, settings, body.context)
