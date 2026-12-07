#!/usr/bin/env bash
# Compatibility wrapper — prefer scripts/install.sh (GitHub defaults).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "${ROOT}/install.sh" "$@"
