#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# A and B share all initial parameter digests, architecture, and vocabulary.
cp ../prose-long-budget/EVAL-A-0.json.gz EVAL-B-0.json.gz
cp ../prose-long-budget/CROSS-A-0.json.gz CROSS-B-0.json.gz
cp ../prose-long-budget/EVAL-A-0-independent.json.gz EVAL-B-0-regression-144.json.gz
cp ../prose-depth-6m/EVAL-A-0-independent.json.gz EVAL-B-0-regression-145.json.gz
