#!/bin/bash
#
# One-time setup, run as a SLURM job so all downloads happen on a compute node:
#   sbatch /data/lingo/jda/spec/scripts/setup.sh
#
#SBATCH --job-name=spec_setup
#SBATCH --account=lingo
#SBATCH --partition=tig-cpu
#SBATCH --qos=tig-main
#SBATCH --time=00:30:00
#SBATCH --output=/data/lingo/jda/spec/slurm_logs/%x_%j.log
#SBATCH --error=/data/lingo/jda/spec/slurm_logs/%x_%j.err
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
set -ex
source /data/lingo/jda/spec/env.sh
cd $SPEC_ROOT

# Pinned commits (the versions read when designing the scaffold, Dec 2026).
SCB_COMMIT=de70a47        # SprocketLab/slop-code-bench
PROBLEMS_COMMIT=9cd9ca3   # gabeorlanski/scb-problems

mkdir -p vendor tools outputs
[ -d vendor/slop-code-bench ] || git clone https://github.com/SprocketLab/slop-code-bench.git vendor/slop-code-bench
[ -d vendor/scb-problems ]    || git clone https://github.com/gabeorlanski/scb-problems.git vendor/scb-problems
git -C vendor/slop-code-bench checkout -q $SCB_COMMIT
git -C vendor/scb-problems checkout -q $PROBLEMS_COMMIT

# Single virtualenv at $SPEC_ROOT/venv; uv installs the harness into it.
[ -d venv ] || python3 -m venv venv
source venv/bin/activate
pip install -q uv
cd vendor/slop-code-bench
UV_PROJECT_ENVIRONMENT=$SPEC_ROOT/venv uv sync
slop-code --help | head -5
python --version
