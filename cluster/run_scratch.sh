#!/bin/bash
#
# Baseline 2 (from scratch): for checkpoint k, start from an empty workspace
# and give the agent specs 1..k concatenated. Uses problem copies built by
# make_scratch_problems.py and the harness's one_shot mode.
#   sbatch run_scratch.sh <provider/model> <k> [problem ...]
# Problems with fewer than k checkpoints don't exist under k{k} and are skipped.
#
# Costs API money: estimate the cost and get approval before submitting.
#
#SBATCH --job-name=spec_scratch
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

MODEL=$1; K=$2; shift 2
export SCBENCH_PROBLEMS_PATH=$SPEC_ROOT/scratch_problems/k$K
PROBLEM_ARGS=$(for p in "$@"; do echo -n "--problem $p "; done)
slop-code run \
  --agent configs/agents/claude_code.yaml \
  --model $MODEL \
  --environment configs/environments/local-py.yaml \
  --prompt configs/prompts/just-solve.jinja \
  $PROBLEM_ARGS \
  thinking=high \
  version=2.1.337 \
  one_shot.enabled=true \
  'one_shot.prefix=Next checkpoint ({{ idx }}):' \
  save_dir=$SPEC_ROOT/outputs/scratch/k$K
