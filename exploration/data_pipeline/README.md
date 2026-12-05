[English](README.md) | [简体中文](README.zh-CN.md)

> Archived exploration document: statuses, results and legacy paths reflect the recorded revision. See the [deployment guide](../../deployment/README.md) for the current application.

# Historical data and experiment scripts

`scripts/` retains the original numbered pipeline and comparison entry points. Run them from the repository root with the relocated script path. Script-to-script dynamic imports now resolve to this directory. Data still lives in the shared root `data/`, not here. These scripts may build or mutate datasets and are not part of cloud query serving. No rebuild was run during the organization change.

Previously tracked intermediate snapshots (maps, fetch status, citations and evaluation results) are archived in `../experiments/results/`. If resuming a historical pipeline from those snapshots, copy the required files back into root `data/processed/` without overwriting newer local outputs. A full pipeline rebuild generates its own intermediates. Deployment does not use these files.
