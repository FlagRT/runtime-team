#!/usr/bin/env bash
set -euo pipefail
case ${1:-} in
    ascend|p800|ppu) platform=$1; shift ;;
    *) echo "Usage: $0 {ascend|p800|ppu} --card <physical card index>"
       [[ ${1:-} == --help ]] && exit 0
       exit 2 ;;
esac
exec bash "$(dirname "${BASH_SOURCE[0]}")/$platform/start_workflow.sh" "$@"
