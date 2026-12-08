#!/bin/bash
# Copy this repo's code and env.sh to the cluster (small files only).
set -e
cd "$(dirname "$0")/.."
R=slurm-login.csail.mit.edu:/data/lingo/jda/spec
ssh slurm-login.csail.mit.edu "mkdir -p /data/lingo/jda/spec/scripts /data/lingo/jda/spec/slurm_logs /data/lingo/jda/spec/code"
scp -q cluster/*.sh cluster/*.py $R/scripts/
scp -q -r speclang tasks $R/code/
scp -q env.sh $R/env.sh
ssh slurm-login.csail.mit.edu "chmod 600 /data/lingo/jda/spec/env.sh"
