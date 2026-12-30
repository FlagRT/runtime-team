#!/usr/bin/env bash
# Host entry point for an existing NFCorpus deployment. Never recreate a database.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
usage() {
    echo "Usage: $0 [ascend|p800|ppu] [--card N] [--smoke] [--external-db]"
    echo "Run without arguments to select a platform and physical card."
    echo "See scripts/runtime/README.md for model, image and database prerequisites."
}
die() { echo "$*" >&2; exit 2; }
platform= card= smoke=0 external_db=0
while (($#)); do
    case $1 in
        -h|--help) usage; exit 0 ;;
        ascend|npu|p800|ppu) [[ -z $platform ]] || die "Choose one platform"; platform=$1 ;;
        --card) [[ -n ${2:-} && -z $card ]] || die "Supply --card N once"; card=$2; shift ;;
        --smoke) smoke=1 ;;
        --external-db) external_db=1 ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done
if [[ -z $platform ]]; then
    [[ -t 0 ]] || die "Specify ascend, p800 or ppu in non-interactive mode."
    printf '1) Ascend 910C (NPU)\n2) Kunlun P800 (XPU)\n3) T-Head PPU\n'
    read -rp 'Platform [1-3]: ' platform
fi
case $platform in
    ascend|npu|1) platform=ascend; milvus=rag-ljy-milvus; es=rag-ljy-elasticsearch; port=8088 ;;
    p800|2) platform=p800; milvus=rag-ljy-milvus-p800; es=rag-ljy-es-p800; port=${P800_API_PORT:-8088} ;;
    ppu|3) platform=ppu; milvus=rag-ljy-milvus-ppu112; es=rag-ljy-es-ppu112; port=${PPU_API_PORT:-8088} ;;
    *) die "Unknown platform" ;;
esac
if [[ -z $card ]]; then
    [[ -t 0 ]] || die "Specify --card N in non-interactive mode."
    read -rp 'Physical card number: ' card
fi
[[ $card =~ ^(0|[1-9][0-9]*)$ ]] || die "Expected a nonnegative physical card number"
if [[ $platform == ascend && ! $card =~ ^[0-7]$ ]]; then die "910C physical card must be 0..7"; fi

# The original PPU card-0 deployment predates the per-card naming convention.
if [[ $platform == ppu && $card == 0 && -z ${PPU_CONTAINER:-} ]] &&
   docker container inspect rag-ljy-ppu112 >/dev/null 2>&1; then
    export PPU_CONTAINER=rag-ljy-ppu112
fi

if (( ! external_db )); then
    dbs=("${RAG_MILVUS_CONTAINER:-$milvus}" "${RAG_ES_CONTAINER:-$es}")
    for db in "${dbs[@]}"; do
        docker container inspect "$db" >/dev/null || die "Check Docker access and existing database $db (see scripts/runtime/README.md)"
    done
    for db in "${dbs[@]}"; do
        if [[ $(docker inspect -f '{{.State.Status}}' "$db") == exited ]]; then docker start "$db"; fi
        for ((i=0; i<90; i++)); do
            state=$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}no-check{{end}}' "$db")
            [[ $state == 'running starting' ]] || break
            sleep 2
        done
        [[ $state == 'running healthy' || $state == 'running no-check' ]] || die "$db is not ready ($state)"
    done
fi
echo "Starting $platform on physical card $card"
bash scripts/runtime/start_workflow.sh "$platform" --card "$card"
if (( smoke )); then
    python3 scripts/runtime/common/smoke.py "$platform" "$card" "$port"
fi
