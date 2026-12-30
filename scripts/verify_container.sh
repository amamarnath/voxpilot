#!/usr/bin/env bash
# Dedicated local-only managed stack. Requires prebuilt images and PostgreSQL image.
set -euo pipefail
cd "$(dirname "$0")/.."
project=voxpilot-check
if [ -n "$(docker ps -a -q --filter "label=com.docker.compose.project=$project")" ] ||
   docker volume inspect "${project}_data" >/dev/null 2>&1; then
  echo "Refusing to touch an existing test stack or volume." >&2
  exit 1
fi
if curl --silent --connect-timeout 2 --max-time 3 --output /dev/null http://127.0.0.1:5179/; then
  echo "Port 5179 already in use; stop your own server first." >&2
  exit 1
fi
secret_dir=$(mktemp -d /tmp/voxpilot-check.XXXXXXXX)
chmod 700 "$secret_dir"
export VOXPILOT_DB_SECRET_FILE="$secret_dir/db"
export VP_SMOKE_CUSTOMER_PASSWORD=$(cat /proc/sys/kernel/random/uuid | tr -d '-')
export VP_SMOKE_OPERATOR_PASSWORD=$(cat /proc/sys/kernel/random/uuid | tr -d '-')
printf '%s' "$(cat /proc/sys/kernel/random/uuid | tr -d '-')" > "$VOXPILOT_DB_SECRET_FILE"
chown 10001:10001 "$VOXPILOT_DB_SECRET_FILE"
chmod 400 "$VOXPILOT_DB_SECRET_FILE"
export COMPOSE_PARALLEL_LIMIT=1
compose() { docker compose --env-file /dev/null -p "$project" -f compose.yaml -f compose.managed.yaml "$@"; }
cleanup() {
  compose down --volumes 2>/dev/null || true
  rm -f -- "$VOXPILOT_DB_SECRET_FILE"
  rmdir -- "$secret_dir" 2>/dev/null || true
}
trap cleanup EXIT
compose config --quiet
compose up --no-build -d --wait --wait-timeout 120
compose ps
python3 -c 'import json,os; print(json.dumps([["smoke-customer",os.environ["VP_SMOKE_CUSTOMER_PASSWORD"],"customer"],["smoke-operator",os.environ["VP_SMOKE_OPERATOR_PASSWORD"],"operator"]]))' |
  compose exec -T api python -c 'import json,sys; from voxpilot.config import Settings; from voxpilot.db.session import Store; from voxpilot.db.credentials import provision; s=Store.postgres(Settings().database_url.get_secret_value()); [provision(s,*entry) for entry in json.load(sys.stdin)]; s.close(); print("Managed fictional accounts provisioned")'
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:5179/ready >/dev/null; then break; fi
  sleep 2
done
python3 scripts/container_smoke.py --managed > "$secret_dir/smoke.json"
compose stop
compose up --no-build -d --wait --wait-timeout 120
for i in $(seq 1 45); do
  if curl -fsS http://127.0.0.1:5179/ready >/dev/null; then break; fi
  sleep 2
done
python3 scripts/container_smoke.py --managed --verify-persisted > "$secret_dir/restart.json"
python3 - "$secret_dir/smoke.json" "$secret_dir/restart.json" <<'PY'
import json
import sys
from pathlib import Path
r = json.loads(Path(sys.argv[1]).read_text())
r.update(json.loads(Path(sys.argv[2]).read_text()))
Path("reports/container_smoke.json").write_text(json.dumps(r, indent=2))
print(json.dumps(r, indent=2))
PY
rm -f -- "$secret_dir/smoke.json" "$secret_dir/restart.json"
