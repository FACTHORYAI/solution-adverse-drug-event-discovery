"""The jobs of this solution: plain functions from named tables to named tables."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pyarrow as pa

from adverse_drug_event_discovery.jobs import build_knowledge_graph, drug_event_pairs, extract


@dataclass(frozen=True)
class JobSpec:
    """One job: its callable, its parameter class and its input and output tables."""

    name: str
    description: str
    run: Callable[..., dict[str, pa.Table]]
    params_cls: type
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    needs_model: bool = False


REGISTRY: dict[str, JobSpec] = {
    spec.name: spec
    for spec in (
        JobSpec(
            name="extract",
            description="Name the drugs and adverse events of each text.",
            run=extract.run,
            params_cls=extract.Params,
            inputs=extract.INPUTS,
            outputs=extract.OUTPUTS,
            needs_model=True,
        ),
        JobSpec(
            name="build_knowledge_graph",
            description="Build the drug and adverse-event graph as node and edge tables.",
            run=build_knowledge_graph.run,
            params_cls=build_knowledge_graph.Params,
            inputs=build_knowledge_graph.INPUTS,
            outputs=build_knowledge_graph.OUTPUTS,
        ),
        JobSpec(
            name="drug_event_pairs",
            description="Drug-event pairs with their reporting odds ratio and its interval.",
            run=drug_event_pairs.run,
            params_cls=drug_event_pairs.Params,
            inputs=drug_event_pairs.INPUTS,
            outputs=drug_event_pairs.OUTPUTS,
        ),
    )
}


def param_values(spec: JobSpec, args: Any) -> Any:
    """Build the job's Params instance from parsed command-line arguments."""
    values = {
        field.name: getattr(args, field.name)
        for field in spec.params_cls.__dataclass_fields__.values()
    }
    return spec.params_cls(**values)


def call_run(
    spec: JobSpec, inputs: dict[str, pa.Table], params: Any, model: Any
) -> dict[str, pa.Table]:
    """Call the job's run with the arguments its signature asks for."""
    if spec.needs_model:
        return spec.run(inputs=inputs, params=params, model=model)
    return spec.run(inputs=inputs, params=params)
