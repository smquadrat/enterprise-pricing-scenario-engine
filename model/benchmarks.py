"""Public list-price benchmarks, priced at the deal's own token mix and cache rate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from model.economics import CostInputs


def load_benchmarks(path: str | Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(Path(path).read_text())
    return data


def model_api_table(benchmarks: dict[str, Any], costs: CostInputs) -> pd.DataFrame:
    """List cost per unit for each public model at the deal's input/output mix and cache hit rate."""
    rows = []
    for m in benchmarks["model_apis"]:
        cached_input = m["input"] * (1 - costs.prompt_cache_hit_rate * (1 - m["cache_read_multiplier"]))
        blended = costs.input_token_share * cached_input + costs.output_token_share * m["output"]
        rows.append(
            {
                "Model": m["model"],
                "Tier": m["tier"].title(),
                "Input $/M": m["input"],
                "Output $/M": m["output"],
                "Cache Read": f"{m['cache_read_multiplier']:.2f}x",
                "Blended $/M at Deal Mix": blended,
                "Source": m["source"],
            }
        )
    return pd.DataFrame(rows)


def seat_product_table(benchmarks: dict[str, Any]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Product": s["product"],
                "List $ / Month": s["price_monthly"],
                "Billing": s["billing"],
                "Included Usage": s["usage"],
                "Source": s["source"],
            }
            for s in benchmarks["seat_products"]
        ]
    )
