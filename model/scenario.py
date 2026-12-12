"""Scenario presets: one JSON file per deal archetype, validated on load."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from model.commit import CommitTerms
from model.economics import CohortAssumptions, CostInputs, GuardrailPolicy
from model.packaging import Tier
from model.ramp import RampTerms
from model.tiers import DealTerms


class Scenario(BaseModel):
    """A named preset: deal terms plus cost, cohort, policy and packaging assumptions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    description: str
    story: str = ""
    unit_label: str
    deal: DealTerms
    costs: CostInputs
    cohort: CohortAssumptions
    policy: GuardrailPolicy = Field(default_factory=GuardrailPolicy)
    commit: CommitTerms
    ramp: RampTerms
    packaging: list[Tier] = Field(..., min_length=2)


def load_scenario(path: str | Path) -> Scenario:
    return Scenario.model_validate(json.loads(Path(path).read_text()))


def load_scenarios(directory: str | Path) -> dict[str, Scenario]:
    """Load every *.json preset in a directory, keyed by name, in file-name order."""
    out: dict[str, Scenario] = {}
    for p in sorted(Path(directory).glob("*.json")):
        s = load_scenario(p)
        out[s.name] = s
    return out
