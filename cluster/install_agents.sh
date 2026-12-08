#!/bin/bash
#
# Install Node.js plus the Claude Code and Codex CLIs natively (no Docker on
# the compute nodes). They go under $SPEC_ROOT/tools; env.sh puts them on PATH.
#   sbatch /data/lingo/jda/spec/scripts/install_agents.sh
#
#SBATCH --job-name=spec_install_agents
#SBATCH --account=lingo
#SBATCH --partition=tig-cpu
#SBATCH --qos=tig-main
#SBATCH --time=00:20:00
#SBATCH --output=/data/lingo/jda/spec/slurm_logs/%x_%j.log
#SBATCH --error=/data/lingo/jda/spec/slurm_logs/%x_%j.err
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
set -ex
source /data/lingo/jda/spec/env.sh
mkdir -p $SPEC_ROOT/tools && cd $SPEC_ROOT/tools

NODE_VERSION=v22.21.0
if [ ! -d node ]; then
  curl -fsSL https://nodejs.org/dist/$NODE_VERSION/node-$NODE_VERSION-linux-x64.tar.xz | tar -xJ
  mv node-$NODE_VERSION-linux-x64 node
fi
npm install -g --prefix $SPEC_ROOT/tools @anthropic-ai/claude-code @openai/codex
node --version
claude --version
codex --version
