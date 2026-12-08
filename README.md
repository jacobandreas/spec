# spec

A sandbox for exploring specification languages for agentic coding: specs that
are explainable, malleable, compositional, checkable and compilable. Ideas are
evaluated on [SlopCodeBench](https://arxiv.org/abs/2603.24755).

- `docs/`: notes on the setup, the benchmark, the spec language, and the lab notebook (`docs/notebook.html`).
- `speclang/`: spec language v0: language reference, compiler, and the translate / enrich / lower pipeline.
- `tasks/`: per-task I/O wrappers and interface descriptions.
- `cluster/`: SLURM scripts for setup, baselines and pipeline runs.
- `results/`: small result files (specs, generated code, test results) from runs recorded in the notebook.
