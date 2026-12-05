[English](VALIDATION.md) | [简体中文](VALIDATION.zh-CN.md)

# Reorganization validation — 2026-12-05

Scope: select Group A and reorganize the repository. No new benchmark answers, embedding jobs, index rebuilds, or cloud deployment were run.

Completed checks:

- Six deployment contracts passed: method alias/dedup/scope, short subqueries, one original-prompt answer, budget/empty evidence, empty questions, and absence of historical audit/on-demand-ingestion modules.
- The same six contracts passed from an isolated copy of the deployment files, outside repository package paths.
- Twenty-one historical contracts passed after relocation.
- Group A generator request messages, parameters and returned result match the archived original-prompt path on a fixture. Focused-recall source is byte-identical to `a0d5849`.
- All migrated Python source files parse; archived dynamic chunking/LaTeX/fetch imports and historical CLI help resolve after relocation.
- Deployment UI renders with abstract dense unchecked and no historical-mode selector. The UI test generates no answer.
- Local Qwen endpoint health, model alias, template and tokenizer checks passed with zero generation calls.
- Actual original A/B assets were checked: 10,679 paper IDs, 10,679 abstract vectors, 419,133 full-text vectors; metadata/index counts and paper coverage agree. SHA256 values are recorded in `configs/assets.json` without machine-local paths.
- Docker Compose configuration parses. The deployment build context excludes exploration/data/local runtime artifacts.

Limits: Docker daemon was not running, so image build and container/cloud startup were not tested. These remain deployment-time checks, not completed cloud acceptance. Data-version changes (including titlefix-v1), optional abstract dense, different LLMs/devices or package platforms are not covered by the historical 14-question answer-quality figures.
