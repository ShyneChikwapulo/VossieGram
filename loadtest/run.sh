#!/usr/bin/env bash
# Usage: loadtest/run.sh <label>. Runs the baseline three times and saves each full result.
set -euo pipefail
cd "$(dirname "$0")/.."
label=${1:?give a label, for example paginated}
article=$(docker compose exec -T web python manage.py shell --no-imports -v 0 \
  -c "from news.models import Article; print(Article.objects.get(external_id='load-000001').pk)")

for run in 1 2 3; do
  docker compose restart web
  sleep 30
  result="loadtest/results/$label-$run.txt"
  { uptime; docker run --rm --network container:vossiegram-web-1 -v "$PWD/loadtest:/scripts:ro" \
      grafana/k6 run --quiet -e ARTICLE_ID="$article" /scripts/baseline.js; } > "$result" 2>&1 \
    || [ $? -eq 99 ]  # 99 means a check failed, which is a result worth keeping
  echo "== run $run"
  grep -E 'load averages|\{ page:|checks_succeeded' "$result"
done
