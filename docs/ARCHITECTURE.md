# Architecture

![How it is built](diagrams/architecture.png)

The same structure as a Mermaid diagram, which GitHub renders inline:

```mermaid
flowchart LR
    subgraph Inputs
        A[Deal presets<br/>scenarios/*.json]
        B[Public list prices<br/>data/benchmarks.json]
        C[Deal-desk inputs<br/>Streamlit sidebar]
    end
    subgraph Model["Model layer: pure Python, validated with Pydantic"]
        P[Pricing<br/>tiers.py]
        E[Unit economics and cohort<br/>economics.py]
        G[Approval policy and fix<br/>economics.py]
        R[Commit and ramp<br/>commit.py, ramp.py]
        K[Packaging<br/>packaging.py]
        S[Sensitivity<br/>sensitivity.py]
    end
    subgraph Outputs
        U[Streamlit app<br/>6 views]
        M[Approval memo<br/>Markdown export]
        T[CI<br/>pytest, ruff, mypy]
    end
    A --> P
    C --> P
    B --> K
    P --> E --> G
    E --> R
    E --> K
    E --> S
    G --> U
    G --> M
    R --> U
    K --> U
    S --> U
    Model --> T
```

## Regenerating the diagrams

The PNG and SVG diagrams in `docs/diagrams/` are generated from the model by this script:

```bash
python scripts/build_diagrams.py          # SVG
python scripts/build_diagrams.py --png    # SVG and PNG (requires playwright)
```
