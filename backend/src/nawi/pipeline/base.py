"""Building blocks shared by every pipeline step."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from typing import ClassVar

from sqlalchemy import Engine

from nawi.config import Settings, get_settings
from nawi.paths import PROCESSED_DATA_DIR, RAW_DATA_DIR


class Stage(StrEnum):
    """Pipeline stages, in execution order."""

    RAW = "raw"  # download / read each source as-is into the `raw` schema
    CORE = "core"  # clean and map onto the H3 grid (`core` schema)
    FEATURES = "features"  # per-cell model inputs (`analytics.cell_features`)
    MODELING = "modeling"  # train, predict, explain (`analytics.*`)


class Status(StrEnum):
    DONE = "done"
    PENDING = "pending"  # the step exists but is not implemented yet
    FAILED = "failed"


@dataclass(frozen=True)
class StepResult:
    step: str
    status: Status
    rows: int = 0
    detail: str = ""


@dataclass
class PipelineContext:
    """Everything a step may need. Built once per run and passed to each step."""

    settings: Settings = field(default_factory=get_settings)
    raw_dir: Path = RAW_DATA_DIR
    processed_dir: Path = PROCESSED_DATA_DIR
    dry_run: bool = False

    @cached_property
    def engine(self) -> Engine:
        from nawi.db import get_engine

        return get_engine()


class Step(ABC):
    """A unit of pipeline work.

    Subclasses declare metadata as class attributes and implement `run`. Keep steps
    idempotent: running one twice must leave the database in the same state.
    """

    name: ClassVar[str]
    stage: ClassVar[Stage]
    summary: ClassVar[str]
    inputs: ClassVar[tuple[str, ...]] = ()  # files under data/raw or upstream tables
    outputs: ClassVar[tuple[str, ...]] = ()  # tables written by the step
    depends_on: ClassVar[tuple[str, ...]] = ()  # names of steps that must run first

    @abstractmethod
    def run(self, ctx: PipelineContext) -> StepResult: ...

    def pending(self, todo: str) -> StepResult:
        return StepResult(self.name, Status.PENDING, detail=f"TODO: {todo}")

    def done(self, rows: int, detail: str = "") -> StepResult:
        return StepResult(self.name, Status.DONE, rows=rows, detail=detail)


class Source(ABC):
    """An external data source. Contributes one RAW step and one CORE step.

    To implement a source, fill in `extract` (file/API → `raw.<table>`) and
    `transform` (`raw.<table>` → `core.*` on the H3 grid). Everything else is wired up.
    """

    name: ClassVar[str]
    title: ClassVar[str]
    license: ClassVar[str] = "check before redistributing"
    raw_inputs: ClassVar[tuple[str, ...]] = ()
    raw_tables: ClassVar[tuple[str, ...]] = ()
    core_tables: ClassVar[tuple[str, ...]] = ()

    @abstractmethod
    def extract(self, ctx: PipelineContext) -> StepResult: ...

    @abstractmethod
    def transform(self, ctx: PipelineContext) -> StepResult: ...

    def pending(self, method: str, todo: str) -> StepResult:
        return StepResult(f"{self.name}.{method}", Status.PENDING, detail=f"TODO: {todo}")

    def done(self, method: str, rows: int, detail: str = "") -> StepResult:
        return StepResult(f"{self.name}.{method}", Status.DONE, rows=rows, detail=detail)

    def steps(self) -> list[Step]:
        return [_SourceStep(self, Stage.RAW), _SourceStep(self, Stage.CORE)]


class _SourceStep(Step):
    """Adapts a `Source` method to the `Step` interface."""

    def __init__(self, source: Source, stage: Stage) -> None:
        self.source = source
        self.stage = stage  # type: ignore[misc]
        is_raw = stage is Stage.RAW
        self.name = f"{source.name}.{'extract' if is_raw else 'transform'}"  # type: ignore[misc]
        self.summary = f"{source.title} → {'raw' if is_raw else 'core'}"  # type: ignore[misc]
        self.inputs = source.raw_inputs if is_raw else source.raw_tables  # type: ignore[misc]
        self.outputs = source.raw_tables if is_raw else source.core_tables  # type: ignore[misc]
        self.depends_on = () if is_raw else (f"{source.name}.extract", "grid")  # type: ignore[misc]

    def run(self, ctx: PipelineContext) -> StepResult:
        method = self.source.extract if self.stage is Stage.RAW else self.source.transform
        return method(ctx)
