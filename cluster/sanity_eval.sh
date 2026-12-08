#!/bin/bash
#
# Free sanity check (no API calls): evaluate the reference solutions of one
# problem with the harness's local (non-Docker) environment. Every checkpoint
# should pass.
#   sbatch /data/lingo/jda/spec/scripts/sanity_eval.sh [problem]
#
#SBATCH --job-name=spec_sanity_eval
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
source $SPEC_ROOT/venv/bin/activate
cd $SPEC_ROOT/vendor/slop-code-bench

PROBLEM=${1:-file_backup}
for sol in $SCBENCH_PROBLEMS_PATH/$PROBLEM/solutions/checkpoint_*; do
  c=$(basename $sol | sed 's/checkpoint_//')
  slop-code --quiet --overwrite eval-snapshot $sol -p $PROBLEM -c $c \
    -e configs/environments/local-py.yaml \
    -o $SPEC_ROOT/outputs/sanity/$PROBLEM/checkpoint_$c --json
done
