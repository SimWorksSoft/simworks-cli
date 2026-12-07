#!/usr/bin/env bash
# One-command install of simworks-cli from GitHub (pipx preferred),
# then optionally install the Agent Skill into selected agents.
#
#   curl -fsSL https://raw.githubusercontent.com/SimWorksSoft/simworks-cli/main/scripts/install.sh | bash
#
# Env:
#   SIMWORKS_CLI_REPO_URL          git URL for pipx (default: GitHub HTTPS)
#   SIMWORKS_CLI_RAW_BASE          raw file base URL (default: raw.githubusercontent.com)
#   SIMWORKS_CLI_BRANCH            branch for raw URLs (default: main)
#   SIMWORKS_CLI_SKIP_SKILL=1      skip Skill prompt/install
#   SIMWORKS_CLI_SKILL_AGENTS=cursor,codex,opencode
#   SIMWORKS_CLI_SKILL_ALL=1       install Skill to all known agent dirs
set -euo pipefail

OWNER_REPO="${SIMWORKS_CLI_GITHUB_REPO:-SimWorksSoft/simworks-cli}"
BRANCH="${SIMWORKS_CLI_BRANCH:-main}"

REPO_URL="${SIMWORKS_CLI_REPO_URL:-https://github.com/${OWNER_REPO}.git}"
if [[ "${REPO_URL}" == git+* ]]; then
  PIPX_SPEC="${REPO_URL}"
else
  PIPX_SPEC="git+${REPO_URL}"
fi

RAW_BASE="${SIMWORKS_CLI_RAW_BASE:-https://raw.githubusercontent.com/${OWNER_REPO}/${BRANCH}}"
RAW_INSTALL_SKILL_URL="${SIMWORKS_CLI_INSTALL_SKILL_URL:-${RAW_BASE}/scripts/install-skill.sh}"
RAW_SKILL_MD_URL="${SIMWORKS_CLI_SKILL_URL:-${RAW_BASE}/skills/simworks-cli/SKILL.md}"

echo "==> Installing simworks-cli from ${PIPX_SPEC}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required" >&2
  exit 1
fi

install_with_pipx() {
  if ! command -v pipx >/dev/null 2>&1; then
    echo "==> pipx not found; installing pipx with pip --user"
    python3 -m pip install --user pipx
    python3 -m pipx ensurepath || true
    export PATH="${HOME}/.local/bin:${PATH}"
  fi
  pipx install --force "${PIPX_SPEC}"
}

install_with_venv() {
  PREFIX="${SIMWORKS_CLI_PREFIX:-$HOME/.local}"
  SHARE="${PREFIX}/share/simworks-cli"
  BIN="${PREFIX}/bin"
  VENV="${SHARE}/venv"
  mkdir -p "${SHARE}" "${BIN}"
  python3 -m venv "${VENV}"
  "${VENV}/bin/pip" install --upgrade pip -q
  # Always re-fetch: package version may stay 0.1.x while git tip moves.
  "${VENV}/bin/pip" install --upgrade --force-reinstall --no-cache-dir "${PIPX_SPEC}" -q
  cat > "${BIN}/simworks-cli" <<EOF
#!/usr/bin/env bash
exec "${VENV}/bin/simworks-cli" "\$@"
EOF
  chmod +x "${BIN}/simworks-cli"
  echo "Installed launcher: ${BIN}/simworks-cli"
  case ":${PATH}:" in
    *":${BIN}:"*) ;;
    *)
      echo "Add to PATH: export PATH=\"${BIN}:\$PATH\""
      ;;
  esac
}

if command -v pipx >/dev/null 2>&1 || python3 -m pip --version >/dev/null 2>&1; then
  if install_with_pipx; then
    :
  else
    echo "==> pipx install failed; falling back to user venv"
    install_with_venv
  fi
else
  install_with_venv
fi

# Ensure current shell can see the command in this script run.
export PATH="${HOME}/.local/bin:${PATH}"
# pipx may leave a non-executable shim in some environments; force +x.
if [[ -f "${HOME}/.local/bin/simworks-cli" ]]; then
  chmod +x "${HOME}/.local/bin/simworks-cli" || true
fi

ensure_local_bin_on_path() {
  local bin_dir="${HOME}/.local/bin"
  local line='export PATH="$HOME/.local/bin:$PATH"'
  local marker='# simworks-cli: ensure ~/.local/bin on PATH'
  local rc
  for rc in "${HOME}/.zshrc" "${HOME}/.bashrc" "${HOME}/.zprofile"; do
    [[ -f "${rc}" ]] || continue
    if grep -q '\.local/bin' "${rc}" 2>/dev/null; then
      echo "==> PATH already mentions ~/.local/bin in ${rc}"
      return 0
    fi
  done
  # Prefer zsh rc on macOS.
  rc="${HOME}/.zshrc"
  if [[ ! -f "${rc}" && -f "${HOME}/.bashrc" ]]; then
    rc="${HOME}/.bashrc"
  fi
  touch "${rc}"
  {
    echo ""
    echo "${marker}"
    echo "${line}"
  } >>"${rc}"
  echo "==> Added ${bin_dir} to PATH in ${rc}"
  echo "    Open a new terminal, or run: source ${rc}"
}

ensure_local_bin_on_path

echo
if command -v simworks-cli >/dev/null 2>&1; then
  simworks-cli --version || true
else
  echo "warning: simworks-cli installed at ${HOME}/.local/bin/simworks-cli but not on PATH yet."
  echo "  Run:  export PATH=\"\$HOME/.local/bin:\$PATH\""
  echo "  Then: simworks-cli --version"
fi
echo
echo "Next: configure the product path, e.g."
echo "  simworks-cli config set-home \"/Applications/SimWorks FD Solutions.app\""
echo "  simworks-cli config show"
echo

install_skill_prompt() {
  if [[ "${SIMWORKS_CLI_SKIP_SKILL:-0}" == "1" ]]; then
    echo "==> Skipping Agent Skill install (SIMWORKS_CLI_SKIP_SKILL=1)"
    return 0
  fi

  local tmp_script tmp_skill
  tmp_script="$(mktemp -t simworks-cli-install-skill.XXXXXX)"
  tmp_skill="$(mktemp -t simworks-cli-skill.XXXXXX)"
  # shellcheck disable=SC2064
  trap "rm -f '${tmp_script}' '${tmp_skill}'" RETURN

  echo "==> Fetching Skill installer from ${RAW_BASE}"
  curl -fsSL "${RAW_INSTALL_SKILL_URL}" -o "${tmp_script}"
  curl -fsSL "${RAW_SKILL_MD_URL}" -o "${tmp_skill}"
  chmod +x "${tmp_script}"

  local args=(--skill-src "${tmp_skill}")
  if [[ -n "${SIMWORKS_CLI_SKILL_AGENTS:-}" ]]; then
    args+=(--agents "${SIMWORKS_CLI_SKILL_AGENTS}")
  elif [[ "${SIMWORKS_CLI_SKILL_ALL:-0}" == "1" ]]; then
    args+=(--all)
  else
    # Interactive menu reads from /dev/tty (works with curl | bash).
    args+=(--interactive)
  fi

  bash "${tmp_script}" "${args[@]}"
}

install_skill_prompt
