# Setup: where things live and how the eval scaffold works

## Local (this Dropbox folder)
- `env.sh`: API keys (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`) and cluster paths. Not in git; `cluster/sync.sh` copies it to the cluster.
- `cluster/`: every script that runs on the cluster. `cluster/sync.sh` copies them to `/data/lingo/jda/spec/scripts/`.
- `outputs` → `~/code_nobackup/spec/outputs` (outside Dropbox), for results copied back from the cluster.
- `docs/`: these notes and the lab notebook (`notebook.html`).

## Cluster (`slurm-login.csail.mit.edu`, data under `/data/lingo/jda/spec`)
| Path | Contents |
|---|---|
| `venv/` | Python 3.12 virtualenv with the harness (`slop-code`) and `uv` installed |
| `vendor/slop-code-bench/` | harness, pinned at `de70a47` |
| `vendor/scb-problems/` | the 36 problems, pinned at `9cd9ca3` (`SCBENCH_PROBLEMS_PATH`) |
| `scratch_problems/k{k}/` | truncated problem copies for the from-scratch baseline |
| `tools/` | Node v22.21.0, Claude Code 2.1.337, Codex CLI 0.174.0 |
| `outputs/` | run outputs (`sanity/`, `incremental/`, `scratch/k{k}/`) |
| `slurm_logs/` | job logs |

Jobs run on partition `tig-cpu` with QoS `tig-main` and account `lingo`. All downloads happen inside jobs, never on the login node.

### Scripts (in `cluster/`)
- `setup.sh`: one-time job. Clones the harness and problems, creates the venv, and runs `uv sync` into it. Takes about 11 min.
- `install_agents.sh`: one-time job. Installs Node and the agent CLIs into `tools/`. Takes about 2 min.
- `make_scratch_problems.py`: builds `scratch_problems/` (fast; run on the login node).
- `sanity_eval.sh [problem]`: evaluates a problem's reference solutions with no API calls. About 3 min per checkpoint.
- `run_incremental.sh <provider/model> [problems...]`: baseline 1. Costs API money.
- `run_scratch.sh <provider/model> <k> [problems...]`: baseline 2 for checkpoint k. Costs API money.

## Differences from the paper's setup
- **No containers.** The compute nodes have no Docker, so we use the harness's `local-py` environment. The agent (Claude Code with `bypassPermissions`) and the tests run directly on the compute node in a fresh per-checkpoint workspace. The agent's `HOME` is `/tmp/agent_home` on the node. This gives weaker isolation than the paper's fresh container per checkpoint.
- **Agent version.** We use whatever CLI version is installed in `tools/`, currently Claude Code 2.1.337. The paper pinned per-model versions. Run scripts pass `version=2.1.337`, but in local mode that only labels the output directory.
- **Model configs.** The harness ships configs up to `opus-5` / `sonnet-5` (`configs/models/`). Newer models, such as Opus 5.5, need a new YAML file there before use.

## Verified so far
- Reference solutions for `file_backup` pass every test at all 4 checkpoints under the local runtime (job 3358753).
- `slop-code run --dry-run` accepts the from-scratch overrides (`one_shot.enabled=true`, `save_dir=...`) and loads `scratch_problems/k3`.
- No agent has been run yet, so the agent side of the local runtime is untested.

## Rough cost guide (to be refined before any launch)
The paper reports about $2 to $3 per checkpoint for Opus/Sonnet 4.x with Claude Code. One full incremental run (196 checkpoints) is therefore about $400 to $600. The from-scratch baseline is also 196 runs, but later runs rebuild everything, so expect more.
