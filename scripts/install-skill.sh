#!/usr/bin/env bash
# Install skills/simworks-cli/SKILL.md into selected AI agent skill dirs.
#
# Usage:
#   ./scripts/install-skill.sh                  # interactive (TTY) or all existing dirs
#   ./scripts/install-skill.sh --interactive
#   ./scripts/install-skill.sh --agents cursor,codex,opencode
#   ./scripts/install-skill.sh --all            # every known agent (create dirs)
#   ./scripts/install-skill.sh --all-existing   # only dirs that already exist
#   ./scripts/install-skill.sh --list
#   SIMWORKS_CLI_SKILL_AGENTS=cursor,codex ./scripts/install-skill.sh
#
# Env:
#   SIMWORKS_CLI_SKILL_SRC   override path/URL to SKILL.md
#   SIMWORKS_CLI_SKILL_AGENTS  comma-separated agent ids (non-interactive)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="simworks-cli"
LEGACY_NAMES=("simworksfd" "simworks")
DEFAULT_SKILL_SRC="${ROOT}/skills/simworks-cli/SKILL.md"
RAW_SKILL_URL="${SIMWORKS_CLI_SKILL_URL:-https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/skills/simworks-cli/SKILL.md}"

# id|display_name|path
AGENT_CATALOG=(
  "cursor|Cursor|${HOME}/.cursor/skills"
  "claude|Claude Code|${HOME}/.claude/skills"
  "codex|Codex|${HOME}/.codex/skills"
  "opencode|OpenCode|${HOME}/.config/opencode/skills"
  "copilot|GitHub Copilot|${HOME}/.copilot/skills"
  "gemini|Gemini CLI|${HOME}/.gemini/skills"
  "gemini-ag|Gemini Antigravity|${HOME}/.gemini/antigravity/skills"
  "agents|Agents (generic)|${HOME}/.agents/skills"
  "continue|Continue|${HOME}/.continue/skills"
  "trae|Trae|${HOME}/.trae/skills"
  "trae-cn|Trae CN|${HOME}/.trae-cn/skills"
  "qoder|Qoder|${HOME}/.qoder/skills"
  "qoder-cn|Qoder CN|${HOME}/.qoder-cn/skills"
  "lingma|Lingma|${HOME}/.lingma/skills"
  "cherrystudio|Cherry Studio|${HOME}/.cherrystudio/skills"
  "doubao|Doubao|${HOME}/DoubaoWork/skills"
)

MODE="" # interactive | agents | all | all-existing | list
SELECTED_IDS=()
SKILL_SRC="${SIMWORKS_CLI_SKILL_SRC:-}"

usage() {
  sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'
}

agent_field() {
  # $1=entry $2=1|2|3
  local entry="$1" field="$2"
  echo "${entry}" | cut -d'|' -f"${field}"
}

find_agent_by_id() {
  local want="$1" entry id
  for entry in "${AGENT_CATALOG[@]}"; do
    id="$(agent_field "${entry}" 1)"
    if [[ "${id}" == "${want}" ]]; then
      echo "${entry}"
      return 0
    fi
  done
  return 1
}

list_agents() {
  local i=1 entry id label path marker
  printf "%-4s %-14s %-22s %s\n" "#" "id" "name" "path"
  for entry in "${AGENT_CATALOG[@]}"; do
    id="$(agent_field "${entry}" 1)"
    label="$(agent_field "${entry}" 2)"
    path="$(agent_field "${entry}" 3)"
    if [[ -d "${path}" ]]; then
      marker="[exists]"
    else
      marker="[missing]"
    fi
    printf "%-4s %-14s %-22s %s %s\n" "${i})" "${id}" "${label}" "${path}" "${marker}"
    i=$((i + 1))
  done
}

resolve_skill_src() {
  if [[ -n "${SKILL_SRC}" ]]; then
    :
  elif [[ -f "${DEFAULT_SKILL_SRC}" ]]; then
    SKILL_SRC="${DEFAULT_SKILL_SRC}"
  else
    local tmp
    tmp="$(mktemp -t simworks-cli-skill.XXXXXX)"
    echo "==> Fetching SKILL.md from ${RAW_SKILL_URL}"
    if command -v curl >/dev/null 2>&1; then
      curl -fsSL "${RAW_SKILL_URL}" -o "${tmp}"
    elif command -v wget >/dev/null 2>&1; then
      wget -qO "${tmp}" "${RAW_SKILL_URL}"
    else
      echo "error: need local ${DEFAULT_SKILL_SRC}, or curl/wget to download Skill" >&2
      exit 1
    fi
    SKILL_SRC="${tmp}"
    trap 'rm -f "${tmp}"' EXIT
  fi
  if [[ ! -f "${SKILL_SRC}" ]]; then
    echo "error: missing Skill file: ${SKILL_SRC}" >&2
    exit 1
  fi
}

install_to_root() {
  local root="$1"
  local dest="${root}/${NAME}"
  mkdir -p "${dest}"
  cp "${SKILL_SRC}" "${dest}/SKILL.md"
  echo "installed: ${dest}/SKILL.md"
  local legacy
  for legacy in "${LEGACY_NAMES[@]}"; do
    if [[ -d "${root}/${legacy}" && "${root}/${legacy}" != "${dest}" ]]; then
      rm -rf "${root}/${legacy}"
      echo "removed legacy: ${root}/${legacy}"
    fi
  done
}

install_selected() {
  local id entry path label installed=0
  for id in "${SELECTED_IDS[@]}"; do
    entry="$(find_agent_by_id "${id}" || true)"
    if [[ -z "${entry}" ]]; then
      echo "warning: unknown agent id: ${id}" >&2
      continue
    fi
    label="$(agent_field "${entry}" 2)"
    path="$(agent_field "${entry}" 3)"
    echo "==> ${label} (${id})"
    install_to_root "${path}"
    installed=$((installed + 1))
  done
  echo
  echo "Done. Updated ${installed} agent skill location(s)."
}

select_all() {
  local entry id create_missing="$1"
  SELECTED_IDS=()
  for entry in "${AGENT_CATALOG[@]}"; do
    id="$(agent_field "${entry}" 1)"
    path="$(agent_field "${entry}" 3)"
    if [[ "${create_missing}" == "1" || -d "${path}" ]]; then
      SELECTED_IDS+=("${id}")
    fi
  done
}

prompt_interactive() {
  local choice i entry id label path marker n="${#AGENT_CATALOG[@]}"
  # Always talk to the real terminal so `curl | bash` still works.
  local tty="/dev/tty"
  if [[ ! -r "${tty}" || ! -w "${tty}" ]]; then
    echo "warning: no TTY; installing to all existing agent skill dirs" >&2
    select_all 0
    return
  fi

  echo
  echo "Install simworks-cli Agent Skill?"
  echo "Select agents by number (e.g. 1,3,4), id (cursor,codex), 'all', 'existing', or 'none'."
  echo
  i=1
  for entry in "${AGENT_CATALOG[@]}"; do
    id="$(agent_field "${entry}" 1)"
    label="$(agent_field "${entry}" 2)"
    path="$(agent_field "${entry}" 3)"
    if [[ -d "${path}" ]]; then
      marker="exists"
    else
      marker="will create"
    fi
    printf "  %2d) %-22s %-12s %s\n" "${i}" "${label}" "(${id})" "[${marker}]"
    i=$((i + 1))
  done
  echo
  printf "Choice [existing]: " >"${tty}"
  IFS= read -r choice <"${tty}" || choice=""
  choice="${choice:-existing}"
  choice="$(echo "${choice}" | tr '[:upper:]' '[:lower:]' | tr -d ' ')"

  SELECTED_IDS=()
  case "${choice}" in
    none|n|skip )
      echo "Skipped Agent Skill install."
      SELECTED_IDS=()
      ;;
    all|a )
      select_all 1
      ;;
    existing|e )
      select_all 0
      ;;
    * )
      local part idx
      IFS=',' read -r -a parts <<<"${choice}"
      for part in "${parts[@]}"; do
        [[ -n "${part}" ]] || continue
        if [[ "${part}" =~ ^[0-9]+$ ]]; then
          idx=$((part))
          if (( idx >= 1 && idx <= n )); then
            entry="${AGENT_CATALOG[$((idx - 1))]}"
            SELECTED_IDS+=("$(agent_field "${entry}" 1)")
          else
            echo "warning: out of range: ${part}" >&2
          fi
        elif find_agent_by_id "${part}" >/dev/null; then
          SELECTED_IDS+=("${part}")
        else
          echo "warning: unknown selection: ${part}" >&2
        fi
      done
      ;;
  esac

  # Deduplicate while preserving order
  local -a uniq=()
  local seen="|" id
  for id in "${SELECTED_IDS[@]}"; do
    case "${seen}" in
      *"|${id}|"*) ;;
      *)
        uniq+=("${id}")
        seen="${seen}${id}|"
        ;;
    esac
  done
  SELECTED_IDS=("${uniq[@]}")
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -h|--help)
        usage
        exit 0
        ;;
      --list)
        MODE="list"
        shift
        ;;
      --interactive|-i)
        MODE="interactive"
        shift
        ;;
      --all)
        MODE="all"
        shift
        ;;
      --all-existing|--existing)
        MODE="all-existing"
        shift
        ;;
      --agents)
        MODE="agents"
        IFS=',' read -r -a SELECTED_IDS <<<"${2:-}"
        shift 2
        ;;
      --agents=*)
        MODE="agents"
        IFS=',' read -r -a SELECTED_IDS <<<"${1#*=}"
        shift
        ;;
      --skill-src)
        SKILL_SRC="${2:-}"
        shift 2
        ;;
      *)
        echo "error: unknown argument: $1" >&2
        usage >&2
        exit 2
        ;;
    esac
  done
}

main() {
  parse_args "$@"

  if [[ "${MODE}" == "list" ]]; then
    list_agents
    exit 0
  fi

  if [[ -z "${MODE}" ]]; then
    if [[ -n "${SIMWORKS_CLI_SKILL_AGENTS:-}" ]]; then
      MODE="agents"
      IFS=',' read -r -a SELECTED_IDS <<<"${SIMWORKS_CLI_SKILL_AGENTS}"
    elif [[ -t 0 || -r /dev/tty ]]; then
      MODE="interactive"
    else
      MODE="all-existing"
    fi
  fi

  case "${MODE}" in
    interactive) prompt_interactive ;;
    all) select_all 1 ;;
    all-existing) select_all 0 ;;
    agents) ;;
    *)
      echo "error: unknown mode: ${MODE}" >&2
      exit 2
      ;;
  esac

  if [[ ${#SELECTED_IDS[@]} -eq 0 ]]; then
    echo "No agents selected; Skill not installed."
    exit 0
  fi

  resolve_skill_src
  install_selected
}

main "$@"
