# SlopCodeBench notes

Paper: https://arxiv.org/abs/2603.24755 (v2). Harness: https://github.com/SprocketLab/slop-code-bench
(pinned at `de70a47`). Problems: https://github.com/gabeorlanski/scb-problems (pinned at `9cd9ca3`).

## Structure
- 36 problems, 196 checkpoints in total (3 to 8 per problem). Python track only.
- Checkpoint *i* gives the agent spec `checkpoint_i.md` plus its own workspace from checkpoint *i-1*.
  Specs describe only the external contract (CLI / API); tests are hidden.
- Each problem dir: `config.yaml`, `checkpoint_N.md`, `tests/test_checkpoint_N.py`,
  `files/` (static assets), `solutions/checkpoint_N/` (reference solutions).

## Metrics
- Test groups: Core, Error, Functionality (hidden), Regression (all earlier checkpoints' tests).
- **Strict**: all tests incl. regression pass. **Iso.**: all non-regression tests pass.
  **Core**: core tests pass. Solve rates use a fixed denominator of 196.
- **Erosion**: share of complexity "mass" (CC × √SLOC) in functions with CC > 10.
- **Verbosity**: fraction of lines flagged by 137 AST-grep rules or by clone detection.

## Baselines
1. **Incremental** (the paper's setup): `slop-code run` with the `just-solve` prompt; the workspace carries forward.
2. **From scratch** (ours; not in the paper): at checkpoint *k*, start from an empty workspace and give the
   concatenation of specs 1..k. This uses the harness's `one_shot` mode, which joins the specs and
   evaluates against the last checkpoint's tests (including regression), applied to a copy of each problem
   truncated to its first *k* checkpoints. That is also 196 agent runs (one per problem and checkpoint), but each run at checkpoint k implements specs 1..k from nothing, so later runs cost more than incremental ones.

## Reported cost (paper, Table 1, just-solve, per checkpoint)
Opus 4.5 $2.53, Opus 4.6 $3.17, Opus 4.7 $2.17, Sonnet 4.6 $1.96, GPT 5.4 $0.72, GPT 5.5 $1.51.
Cost per checkpoint rises about 2.2× from the first to the last checkpoint of a problem.
