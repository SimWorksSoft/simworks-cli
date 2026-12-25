#!/usr/bin/env bash
# Scan local AI agent skill directories and install skills/simworks-cli/SKILL.md.
#
# Usage:
#   ./scripts/install-skill.sh                  # scan + interactive (TTY) or all scanned dirs
#   ./scripts/install-skill.sh --interactive
#   ./scripts/install-skill.sh --agents cursor,claude,agents
#   ./scripts/install-skill.sh --dir ~/.my-agent/skills
#   ./scripts/install-skill.sh --all            # all scanned dirs + ~/.agents/skills
#   ./scripts/install-skill.sh --all-existing   # only scanned existing dirs
#   ./scripts/install-skill.sh --list           # list scanned dirs
#   SIMWORKS_CLI_SKILL_AGENTS=cursor,agents ./scripts/install-skill.sh
#
# Env:
#   SIMWORKS_CLI_SKILL_SRC     override path/URL to SKILL.md
#   SIMWORKS_CLI_SKILL_AGENTS  comma-separated agent ids (non-interactive)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="simworks-cli"
LEGACY_NAMES=("simworksfd" "simworks")
DEFAULT_SKILL_SRC="${ROOT}/skills/simworks-cli/SKILL.md"
RAW_SKILL_URL="${SIMWORKS_CLI_SKILL_URL:-https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/skills/simworks-cli/SKILL.md}"
GENERIC_SKILLS_DIR="${HOME}/.agents/skills"

# Discovered entries: "id|display_name|path|exists(1/0)"
DISCOVERED=()

MODE="" # interactive | agents | all | all-existing | list | dir
SELECTED_PATHS=()
SELECTED_LABELS=()
REQUESTED_IDS=()
CUSTOM_DIRS=()
SKILL_SRC="${SIMWORKS_CLI_SKILL_SRC:-}"

usage() {
  sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
}

entry_field() {
  local entry="$1" field="$2"
  echo "${entry}" | cut -d'|' -f"${field}"
}

add_discovered() {
  local id="$1" label="$2" path="$3" exists="$4"
  local e existing_path
  for e in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    existing_path="$(entry_field "${e}" 3)"
    if [[ "${existing_path}" == "${path}" ]]; then
      return 0
    fi
  done
  DISCOVERED+=("${id}|${label}|${path}|${exists}")
}

derive_id_and_label() {
  local path="$1"
  local rel="${path#"${HOME}/"}"
  local id label
  case "${rel}" in
    .agents/skills)
      id="agents"
      label="Agents (generic)"
      ;;
    .config/*/skills)
      id="${rel#.config/}"
      id="${id%/skills}"
      label="${id}"
      ;;
    .gemini/*/skills)
      id="gemini-${rel#.gemini/}"
      id="${id%/skills}"
      label="${id}"
      ;;
    .*/skills)
      id="${rel#.}"
      id="${id%/skills}"
      label="${id}"
      ;;
    */skills)
      id="$(echo "${rel%/skills}" | tr '[:upper:]' '[:lower:]')"
      label="${rel%/skills}"
      ;;
    *)
      id="$(basename "$(dirname "${path}")")"
      label="${id}"
      ;;
  esac
  echo "${id}|${label}"
}

scan_agent_dirs() {
  DISCOVERED=()
  local dir parent base meta id label
  shopt -s nullglob

  # 1. Scan ~/.<agent>/skills
  for dir in "${HOME}"/.*/skills; do
    [[ -d "${dir}" ]] || continue
    parent="$(basename "$(dirname "${dir}")")"
    case "${parent}" in
      .|..|.cache|.local|.Trash|.npm|.yarn|.pnpm|.cargo|.rustup|.git) continue ;;
    esac
    meta="$(derive_id_and_label "${dir}")"
    id="$(entry_field "${meta}" 1)"
    label="$(entry_field "${meta}" 2)"
    add_discovered "${id}" "${label}" "${dir}" "1"
  done

  # 2. Scan ~/.config/<agent>/skills
  for dir in "${HOME}"/.config/*/skills; do
    [[ -d "${dir}" ]] || continue
    meta="$(derive_id_and_label "${dir}")"
    id="$(entry_field "${meta}" 1)"
    label="$(entry_field "${meta}" 2)"
    add_discovered "${id}" "${label}" "${dir}" "1"
  done

  # 3. Scan ~/.gemini/<subagent>/skills (e.g. antigravity)
  for dir in "${HOME}"/.gemini/*/skills; do
    [[ -d "${dir}" ]] || continue
    meta="$(derive_id_and_label "${dir}")"
    id="$(entry_field "${meta}" 1)"
    label="$(entry_field "${meta}" 2)"
    add_discovered "${id}" "${label}" "${dir}" "1"
  done

  # 4. Scan ~/DoubaoWork/skills (non-dot workspace dir)
  if [[ -d "${HOME}/DoubaoWork/skills" ]]; then
    add_discovered "doubao" "Doubao" "${HOME}/DoubaoWork/skills" "1"
  fi

  shopt -u nullglob

  # 5. Always include ~/.agents/skills as generic fallback
  if [[ -d "${GENERIC_SKILLS_DIR}" ]]; then
    add_discovered "agents" "Agents (generic)" "${GENERIC_SKILLS_DIR}" "1"
  else
    add_discovered "agents" "Agents (generic)" "${GENERIC_SKILLS_DIR}" "0"
  fi
}

find_discovered_by_id() {
  local want="$1" entry id
  for entry in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    id="$(entry_field "${entry}" 1)"
    if [[ "${id}" == "${want}" ]]; then
      echo "${entry}"
      return 0
    fi
  done
  return 1
}

resolve_id_to_path() {
  local want="$1" entry
  entry="$(find_discovered_by_id "${want}" || true)"
  if [[ -n "${entry}" ]]; then
    echo "$(entry_field "${entry}" 2)|$(entry_field "${entry}" 3)"
    return 0
  fi
  # Fallback convention when user explicitly passes --agents <id>
  case "${want}" in
    agents) echo "Agents (generic)|${GENERIC_SKILLS_DIR}" ;;
    opencode) echo "opencode|${HOME}/.config/opencode/skills" ;;
    doubao) echo "Doubao|${HOME}/DoubaoWork/skills" ;;
    *) echo "${want}|${HOME}/.${want}/skills" ;;
  esac
}

add_target() {
  local label="$1" path="$2"
  local existing
  for existing in "${SELECTED_PATHS[@]+"${SELECTED_PATHS[@]}"}"; do
    if [[ "${existing}" == "${path}" ]]; then
      return 0
    fi
  done
  SELECTED_LABELS+=("${label}")
  SELECTED_PATHS+=("${path}")
}

list_agents() {
  scan_agent_dirs
  local i=1 entry id label path exists marker
  printf "%-4s %-16s %-22s %s\n" "#" "id" "name" "path"
  for entry in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    id="$(entry_field "${entry}" 1)"
    label="$(entry_field "${entry}" 2)"
    path="$(entry_field "${entry}" 3)"
    exists="$(entry_field "${entry}" 4)"
    if [[ "${exists}" == "1" ]]; then
      marker="[detected]"
    else
      marker="[generic/will create]"
    fi
    printf "%-4s %-16s %-22s %s %s\n" "${i})" "${id}" "${label}" "${path}" "${marker}"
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
  local i installed=0
  for ((i = 0; i < ${#SELECTED_PATHS[@]}; i++)); do
    echo "==> ${SELECTED_LABELS[$i]} (${SELECTED_PATHS[$i]})"
    install_to_root "${SELECTED_PATHS[$i]}"
    installed=$((installed + 1))
  done
  echo
  echo "Done. Updated ${installed} agent skill location(s)."
}

select_scanned() {
  local include_missing="$1"
  local entry label path exists
  for entry in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    label="$(entry_field "${entry}" 2)"
    path="$(entry_field "${entry}" 3)"
    exists="$(entry_field "${entry}" 4)"
    if [[ "${include_missing}" == "1" || "${exists}" == "1" ]]; then
      add_target "${label}" "${path}"
    fi
  done
}

prompt_interactive() {
  local choice i entry id label path exists marker n="${#DISCOVERED[@]}"
  local tty="/dev/tty"
  if [[ ! -r "${tty}" || ! -w "${tty}" ]]; then
    echo "warning: no TTY; installing to all detected agent skill dirs" >&2
    select_scanned 0
    return
  fi

  local detected_count=0
  for entry in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    if [[ "$(entry_field "${entry}" 4)" == "1" ]]; then
      detected_count=$((detected_count + 1))
    fi
  done

  echo
  echo "Install simworks-cli Agent Skill?"
  echo "Scanned local agent skill directories (${detected_count} detected):"
  echo "Select by number (e.g. 1,2), id, custom path, 'detected', 'all', or 'none'."
  echo
  i=1
  for entry in "${DISCOVERED[@]+"${DISCOVERED[@]}"}"; do
    id="$(entry_field "${entry}" 1)"
    label="$(entry_field "${entry}" 2)"
    path="$(entry_field "${entry}" 3)"
    exists="$(entry_field "${entry}" 4)"
    if [[ "${exists}" == "1" ]]; then
      marker="detected"
    else
      marker="will create"
    fi
    printf "  %2d) %-20s %-14s %s [%s]\n" "${i}" "${label}" "(${id})" "${path}" "${marker}"
    i=$((i + 1))
  done
  echo

  local default_choice="detected"
  if (( detected_count == 0 )); then
    default_choice="agents"
  fi
  printf "Choice [%s]: " "${default_choice}" >"${tty}"
  IFS= read -r choice <"${tty}" || choice=""
  choice="${choice:-${default_choice}}"
  choice="$(echo "${choice}" | tr -d ' ')"

  local lower_choice
  lower_choice="$(echo "${choice}" | tr '[:upper:]' '[:lower:]')"

  case "${lower_choice}" in
    none|n|skip)
      echo "Skipped Agent Skill install."
      ;;
    all|a)
      select_scanned 1
      ;;
    detected|existing|e)
      select_scanned 0
      ;;
    *)
      local part idx resolved
      IFS=',' read -r -a parts <<<"${choice}"
      for part in "${parts[@]}"; do
        [[ -n "${part}" ]] || continue
        if [[ "${part}" =~ ^[0-9]+$ ]]; then
          idx=$((part))
          if (( idx >= 1 && idx <= n )); then
            entry="${DISCOVERED[$((idx - 1))]}"
            add_target "$(entry_field "${entry}" 2)" "$(entry_field "${entry}" 3)"
          else
            echo "warning: out of range: ${part}" >&2
          fi
        elif [[ "${part}" == /* || "${part}" == ~* ]]; then
          local expanded="${part/#\~/${HOME}}"
          add_target "custom" "${expanded}"
        else
          resolved="$(resolve_id_to_path "${part}")"
          add_target "$(entry_field "${resolved}" 1)" "$(entry_field "${resolved}" 2)"
        fi
      done
      ;;
  esac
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
      --all-existing|--existing|--detected)
        MODE="all-existing"
        shift
        ;;
      --agents)
        MODE="agents"
        IFS=',' read -r -a REQUESTED_IDS <<<"${2:-}"
        shift 2
        ;;
      --agents=*)
        MODE="agents"
        IFS=',' read -r -a REQUESTED_IDS <<<"${1#*=}"
        shift
        ;;
      --dir)
        IFS=',' read -r -a _dirs <<<"${2:-}"
        CUSTOM_DIRS+=("${_dirs[@]}")
        shift 2
        ;;
      --dir=*)
        IFS=',' read -r -a _dirs <<<"${1#*=}"
        CUSTOM_DIRS+=("${_dirs[@]}")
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

  scan_agent_dirs

  if [[ ${#CUSTOM_DIRS[@]} -gt 0 && -z "${MODE}" ]]; then
    MODE="dir"
  fi

  if [[ -z "${MODE}" ]]; then
    if [[ -n "${SIMWORKS_CLI_SKILL_AGENTS:-}" ]]; then
      MODE="agents"
      IFS=',' read -r -a REQUESTED_IDS <<<"${SIMWORKS_CLI_SKILL_AGENTS}"
    elif [[ -t 0 || -r /dev/tty ]]; then
      MODE="interactive"
    else
      MODE="all-existing"
    fi
  fi

  case "${MODE}" in
    interactive) prompt_interactive ;;
    all) select_scanned 1 ;;
    all-existing) select_scanned 0 ;;
    agents)
      local id resolved
      for id in "${REQUESTED_IDS[@]+"${REQUESTED_IDS[@]}"}"; do
        [[ -n "${id}" ]] || continue
        resolved="$(resolve_id_to_path "${id}")"
        add_target "$(entry_field "${resolved}" 1)" "$(entry_field "${resolved}" 2)"
      done
      ;;
    dir) ;;
    *)
      echo "error: unknown mode: ${MODE}" >&2
      exit 2
      ;;
  esac

  local d
  for d in "${CUSTOM_DIRS[@]+"${CUSTOM_DIRS[@]}"}"; do
    [[ -n "${d}" ]] || continue
    add_target "custom" "${d/#\~/${HOME}}"
  done

  if [[ ${#SELECTED_PATHS[@]} -eq 0 ]]; then
    echo "No agent skill directories selected; Skill not installed."
    exit 0
  fi

  resolve_skill_src
  install_selected
}

main "$@"
