#!/usr/bin/env bash
set -euo pipefail
platform=ascend
source "$(dirname "${BASH_SOURCE[0]}")/../common/host.sh"
parse_card "$@"
[[ $card =~ ^[0-7]$ ]] || { echo '910C physical card must be 0..7' >&2; exit 2; }
container=rag-ljy-vllm-910c
export RAG_WORKFLOW_GENERATION_DIE=$((2 * card))
export RAG_WORKFLOW_EMBEDDING_DIE=$((2 * card + 1))
cd "$project"
if container_exists; then
    config=$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}{{json .Config.Cmd}}' "$container")
    if ! grep -Fxq "RAG_WORKFLOW_GENERATION_DIE=$RAG_WORKFLOW_GENERATION_DIE" <<< "$config" ||
       ! grep -Fxq "RAG_WORKFLOW_EMBEDDING_DIE=$RAG_WORKFLOW_EMBEDDING_DIE" <<< "$config" ||
       ! grep -Eq 'scripts/runtime/(start_vllm_workflow.py|ascend/start_services.sh)' <<< "$config"; then
        echo "$container has another device mapping or entrypoint. No changes made." >&2
        exit 1
    fi
    docker start "$container" >/dev/null
else
    docker compose --env-file .env -f ../compose.base.yml -f docker_compose/compose.vllm.yml \
        -f docker_compose/compose.onerec.yml up -d --no-deps --no-recreate runtime-dev
fi
# Model initialization can take several minutes. Do not start a second supervisor.
# Allow the supervisor's three consecutive 600 s readiness waits plus container startup.
deadline=$((SECONDS + 1860))
while (( SECONDS < deadline )); do
    state=$(docker inspect --format '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$container")
    if [[ $state == "running healthy" ]]; then
        echo "WORKFLOW=ready card=$card"
        exit 0
    fi
    [[ $state == "running "* ]] || break
    sleep 2
done
echo "RAG is not healthy ($state). Check docker logs $container" >&2
exit 1
