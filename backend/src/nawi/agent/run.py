"""Records what the agent does during one answer: tool calls, map actions and the plan."""

from typing import Any

from pydantic import TypeAdapter

from nawi.agent.tools import Toolbox
from nawi.schemas import CapturePlan, MapAction, ToolCall

_action = TypeAdapter(MapAction)


class AgentRun:
    def __init__(self, toolbox: Toolbox) -> None:
        self.toolbox = toolbox
        self.tool_calls: list[ToolCall] = []
        self.results: list[Any] = []  # what each tool returned, aligned with tool_calls
        self.actions: list[MapAction] = []
        self.plan: CapturePlan | None = None

    def call(self, name: str, /, **arguments: Any) -> Any:
        result = self.toolbox.call(name, arguments)
        self.tool_calls.append(ToolCall(name=name, arguments=arguments))
        self.results.append(result)
        if isinstance(result, dict):
            if "action" in result:
                self.actions.append(_action.validate_python(result))
            if "plan" in result:
                self.plan = CapturePlan(**result["plan"])
        return result
