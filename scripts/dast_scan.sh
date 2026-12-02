#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p reports
rm -f reports/dast.json reports/dast-coverage.json

target=http://127.0.0.1:8080
curl_image=curlimages/curl:8.17.0
zap_image=ghcr.io/zaproxy/zaproxy:stable
work_dir=$(mktemp -d)
container=

cleanup() {
    if [[ -n "$container" ]]; then
        docker rm -f "$container" >/dev/null || true
    fi
    rm -rf "$work_dir"
}
trap cleanup EXIT

docker build --tag endurancefuel:ci .
docker pull "$curl_image"
docker pull "$zap_image"
docker image inspect --format '{{.Id}} {{json .RepoDigests}}' "$zap_image"
container=$(docker run --detach --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges=true --tmpfs /data:rw,nosuid,noexec,size=16m endurancefuel:ci)

request() {
    docker run --rm --network "container:$container" "$curl_image" \
        --fail --silent --show-error --max-time 5 "$@"
}

for attempt in {1..20}; do
    if health=$(request "$target/health" 2>/dev/null) && [[ "$health" == '{"status":"ok"}' ]]; then
        break
    fi
    if [[ "$attempt" == 20 ]]; then
        echo 'DAST: a API não respondeu ao GET /health.' >&2
        exit 1
    fi
    sleep 2
done

user=$(request --header 'Content-Type: application/json' \
    --data '{"name":"Atleta CI","email":"atleta@example.test","weight_kg":70,"daily_calorie_target":2400}' \
    "$target/users")
user_id=$(python3 -c 'import json, sys; value = json.load(sys.stdin)["id"]; assert type(value) is int and value > 0; print(value)' <<< "$user")
request --header 'Content-Type: application/json' \
    --data "{\"user_id\":$user_id,\"modality\":\"run\",\"distance_km\":10,\"duration_min\":60}" \
    "$target/workouts" >/dev/null
workouts=$(request "$target/workouts?modality=run&user_id=$user_id")
python3 -c 'import json, sys; items = json.load(sys.stdin); assert len(items) == 1 and items[0]["user_id"] == int(sys.argv[1])' "$user_id" <<< "$workouts"
echo 'DAST: fluxo com dados sintéticos confirmado em /health, /users e /workouts.'

# O diretório temporário precisa ser gravável pelo usuário da imagem do ZAP.
chmod 0777 "$work_dir"
status=0
docker run --rm --network "container:$container" \
    --env PYTHONDONTWRITEBYTECODE=1 \
    --volume "$work_dir:/zap/wrk" --volume "$PWD/scripts/zap_hook.py:/zap/wrk/zap_hook.py:ro" \
    "$zap_image" zap-baseline.py --autooff -t "$target" -m 1 -T 5 \
    --hook=/zap/wrk/zap_hook.py -J zap.json || status=$?

[[ ! -f "$work_dir/zap.json" ]] || cp "$work_dir/zap.json" reports/dast.json
[[ ! -f "$work_dir/coverage.json" ]] || cp "$work_dir/coverage.json" reports/dast-coverage.json
case "$status" in
    0|1|2) test -s reports/dast.json && test -s reports/dast-coverage.json ;;
    *) exit "$status" ;;
esac
