#!/usr/bin/env bash
# Rename this checkout from simworksfd → simworks-cli (run once from a terminal outside Cursor sandbox).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PARENT="$(dirname "${SRC}")"
DST="${PARENT}/simworks-cli"
if [[ "$(basename "${SRC}")" == "simworks-cli" ]]; then
  echo "already named simworks-cli: ${SRC}"
  exit 0
fi
if [[ -e "${DST}" ]]; then
  echo "error: target exists: ${DST}" >&2
  exit 1
fi
mv "${SRC}" "${DST}"
echo "renamed: ${SRC} -> ${DST}"
echo "Re-add the folder to your Cursor workspace if needed."
