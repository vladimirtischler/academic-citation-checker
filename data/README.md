# Data

Data files are **not stored in git** (too large, and model outputs are regenerated or archived
separately). This file says what belongs where and where to get it. Only `templates/` is in git.

```
data/
├── templates/   example rows of every table (in git) – format in docs/SCHEMA.md
├── raw/         model outputs, one folder per experiment – never edited by hand
├── processed/   tables derived from raw/ by notebooks/02_extract_references.py – 04_evaluate.py
├── cache/       Crossref / OpenAlex / GROBID answers (makes the analysis repeatable)
└── external/    other datasets (HALLMARK, CiteTracer, Walters & Wilder, …)
```

## Experiments (`raw/<experiment>/<model>/`)

Name: `<stage>_<yyyy-mm>_<hardware>`. Each model folder holds `runs.jsonl`, `logprobs.jsonl`,
`env_<model>.json`, `pip_freeze.txt` from `notebooks/01_generate_references`.

| Experiment | Models | Hardware / dtype | Design | Source / archive |
|---|---|---|---|---|
| `pilot_2026-12_kaggle-t4` | OLMo 3 7B Instruct, Qwen3 8B | Kaggle 2× T4, fp16 | pilot: T=0 ×1, T=0.7 ×5, 6 topics (36 runs/model) | Kaggle notebook output (versions: _fill in_) |

Rules:
- Never mix experiments (e.g. fp16 Kaggle pilot and bf16 RTX final runs) in one folder.
- Never edit files in `raw/`; everything derived goes to `processed/` or `results/`.
- Record the model commit hash (`model_revision` in runs.jsonl) and Kaggle version for each experiment.

## Archive
- Working copy: Kaggle (notebook outputs → Kaggle Datasets) + university OneDrive.
- Final data for the thesis: Zenodo (DOI cited in the thesis).

## External datasets (`external/`)
| Dataset | Use | Source | Licence |
|---|---|---|---|
| HALLMARK | validate classifier | github.com/rpatrik96/hallmark | MIT |
| CiteTracer | validate classifier | github.com/aaFrostnova/CiteTracer | check |
| Walters & Wilder 2023 | validate classifier | paper supplement | check |
| Agrawal et al. 2024 | external replication | github.com/microsoft/hallucinated-references | MIT |
