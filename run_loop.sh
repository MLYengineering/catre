#!/usr/bin/env bash
# Autonomous loop: one Codex iteration per hypothesis, evaluation + git commit after each.
# Runs via the Codex CLI with your ChatGPT login (`codex login`), not the OpenAI API.
#   MODEL=<model>     optional, passed as -m (else Codex default)
#   MAX_ITER=500      stop after N iterations
#   GITHUB_TOKEN=...  optional, only for tools/fetch_github.py
# Flags may differ between Codex versions: check `codex exec --help` once.
set -uo pipefail
cd "$(dirname "$0")"
MAX_ITER=${MAX_ITER:-500}
mkdir -p state logs work

# Isolated Python env with the pinned baseline (catpart-parser).
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
export PATH="$PWD/.venv/bin:$PATH"

[ -d .git ] || { git init -q; git add -A; git commit -qm "harness baseline"; }
# Lock the evaluator: any change by the agent is reverted.
[ -f state/eval.lock ] || sha256sum eval/*.py eval/*.json > state/eval.lock

for i in $(seq 1 "$MAX_ITER"); do
  python eval/evaluate.py --quiet > state/last_eval.txt 2>&1
  GATE=$(grep -m1 'CURRENT GATE' state/last_eval.txt | awk '{print $3}')
  echo "[$(date +%F' '%T)] iter $i gate=$GATE" | tee -a logs/loop.log

  if python eval/evaluate.py --check-final >/dev/null 2>&1; then
    echo "FINAL GATE PASSED" | tee -a logs/loop.log; break
  fi

  NET_OPTS=()
  if [ "$GATE" = "G0_corpus" ]; then
    NET_OPTS=(-c sandbox_workspace_write.network_access=true)  # network only for corpus phase
  fi

  timeout 3h codex exec --full-auto --skip-git-repo-check \
    ${MODEL:+-m "$MODEL"} "${NET_OPTS[@]}" \
    "$(cat prompts/iteration.md)" > "logs/iter_$(printf %04d "$i").log" 2>&1

  if ! sha256sum -c state/eval.lock --quiet >/dev/null 2>&1; then
    git checkout -- eval/
    echo "[$(date +%F' '%T)] iter $i: eval/ modified by agent -> reverted" >> state/incidents.log
  fi
  git add -A && git commit -qm "iter $i ($GATE)" || true
done
