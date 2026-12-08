#!/bin/bash
#
# Baseline 1 (incremental, the paper's setup): the agent extends its own
# workspace checkpoint by checkpoint.
#   sbatch run_incremental.sh <provider/model> [problem ...]   (no problems = all 36)
#
# Costs API money: estimate the cost and get approval before submitting.
#
#SBATCH --job-name=spec_incremental
#SBATCH --account=lingo
#SBATCH --partition=tig-cpu
#SBATCH --qos=tig-main
#SBATCH --time=2-00:00:00
#SBATCH --output=/data/lingo/jda/spec/slurm_logs/%x_%j.log
#SBATCH --error=/data/lingo/jda/spec/slurm_logs/%x_%j.err
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
set -ex
source /data/lingo/jda/spec/env.sh
source $SPEC_ROOT/venv/bin/activate
cd $SPEC_ROOT/vendor/slop-code-bench

MODEL=$1; shift
PROBLEM_ARGS=$(for p in "$@"; do echo -n "--problem $p "; done)
slop-code run \
  --agent configs/agents/claude_code.yaml \
  --model $MODEL \
  --environment configs/environments/local-py.yaml \
  --prompt configs/prompts/just-solve.jinja \
  $PROBLEM_ARGS \
  thinking=high \
  version=2.1.337 \
  save_dir=$SPEC_ROOT/outputs/incremental
