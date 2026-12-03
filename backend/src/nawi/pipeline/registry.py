"""The ordered list of pipeline steps. Add new steps and sources here."""

from collections.abc import Iterable

from nawi.pipeline.base import Source, Stage, Step
from nawi.pipeline.core.grid import GridStep
from nawi.pipeline.core.k_anonymity import KAnonymityStep
from nawi.pipeline.features.build import BuildFeaturesStep, TravelTimeStep
from nawi.pipeline.modeling.steps import ExplainStep, PredictStep, TrainStep
from nawi.pipeline.sources.census import CensusSource
from nawi.pipeline.sources.meta_population import MetaPopulationSource
from nawi.pipeline.sources.open_buildings import OpenBuildingsSource
from nawi.pipeline.sources.osm import OsmSource
from nawi.pipeline.sources.sbs import SbsSource
from nawi.pipeline.sources.sunat import SunatSource
from nawi.pipeline.sources.sunat_businesses import SunatBusinessesSource
from nawi.pipeline.sources.synthetic_portfolio import SyntheticPortfolioSource

SOURCES: tuple[Source, ...] = (
    CensusSource(),
    MetaPopulationSource(),
    OpenBuildingsSource(),
    SbsSource(),
    SunatSource(),
    OsmSource(),
    SunatBusinessesSource(),
    SyntheticPortfolioSource(),
)

STEPS: tuple[Step, ...] = (
    *(step for source in SOURCES for step in source.steps() if step.stage is Stage.RAW),
    GridStep(),
    *(step for source in SOURCES for step in source.steps() if step.stage is Stage.CORE),
    KAnonymityStep(),
    BuildFeaturesStep(),
    TravelTimeStep(),
    TrainStep(),
    PredictStep(),
    ExplainStep(),
)


def select(stage: Stage | None = None, only: Iterable[str] = ()) -> list[Step]:
    """Steps of a stage (or all), optionally filtered by step or source name."""
    wanted = set(only)
    unknown = wanted - {s.name for s in STEPS} - {s.name for s in SOURCES}
    if unknown:
        raise ValueError(f"Unknown step or source: {', '.join(sorted(unknown))}")
    return [
        step
        for step in STEPS
        if (stage is None or step.stage is stage)
        and (not wanted or step.name in wanted or step.name.split(".")[0] in wanted)
    ]
