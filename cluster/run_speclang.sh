#!/bin/bash
#
# Spec-language pipeline on migrate_configs, then evaluation with the benchmark tests.
#   sbatch run_speclang.sh <run_name> <k>
# Uses the documentation for checkpoints 1..k (concatenated) and scores against checkpoint k's tests.
#
# Costs API money (a few dollars at most): get approval before submitting.
#
#SBATCH --job-name=spec_speclang
#SBATCH --account=lingo
#SBATCH --partition=tig-cpu
#SBATCH --qos=tig-main
#SBATCH --time=01:00:00
#SBATCH --output=/data/lingo/jda/spec/slurm_logs/%x_%j.log
#SBATCH --error=/data/lingo/jda/spec/slurm_logs/%x_%j.err
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
set -ex
source /data/lingo/jda/spec/env.sh
source $SPEC_ROOT/venv/bin/activate
pip install -q -U anthropic  # the harness only needs >=0.72; the pipeline needs a recent SDK

RUN=$1; K=$2
PROBLEM=$SCBENCH_PROBLEMS_PATH/migrate_configs
TASK=$SPEC_ROOT/code/tasks/migrate_configs
OUT=$SPEC_ROOT/outputs/speclang/migrate_configs/$RUN/checkpoint_$K
DOCS=$(for i in $(seq 1 $K); do echo $PROBLEM/checkpoint_$i.md; done)

# 1-3. translate, enrich, lower
python $SPEC_ROOT/code/speclang/pipeline.py --doc $DOCS --interface $TASK/interface.md --out $OUT

# Assemble the program: generated pure code + hand-written I/O wrapper.
mkdir -p $OUT/snapshot
cp $OUT/spec_generated.py $OUT/snapshot/
cp $TASK/scaffold.py $OUT/snapshot/migrate.py
cp $TASK/requirements.txt $OUT/snapshot/

# Evaluate with the benchmark's tests for checkpoint K.
cd $SPEC_ROOT/vendor/slop-code-bench
slop-code --quiet --overwrite eval-snapshot $OUT/snapshot -p migrate_configs -c $K \
  -e configs/environments/local-py.yaml -o $OUT/eval --json > $OUT/eval.json
python - <<PY
import json
d = json.load(open("$OUT/eval.json"))
print("PASS  ", d["pass_counts"])
print("TOTAL ", d["total_counts"])
PY
