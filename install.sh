#!/usr/bin/env bash
# Install the 3d-anything skill for the coding agents on this machine.
# (With Node, `npx skills add rifff-fin/3d-anything` does the same.)
#
#   curl -fsSL https://raw.githubusercontent.com/rifff-fin/3d-anything/main/install.sh | bash
#   ./install.sh                  every agent found: Claude Code, Codex, Cursor, Gemini CLI, OpenCode
#   ./install.sh --dir PATH       into one skills folder
#   ./install.sh --uninstall      remove what this script installed
#
# Needs bash and git. The skill's scripts need Python 3.9+ with Pillow and NumPy.
set -euo pipefail

REPO_URL="https://github.com/rifff-fin/3d-anything.git"
HOME_CLONE="${THREED_ANYTHING_HOME:-$HOME/.3d-anything}"
NAME="3d-anything"

SELF="${BASH_SOURCE[0]:-}"
SRC=""
if [[ -n $SELF && -f $SELF ]]; then SRC="$(cd "$(dirname "$SELF")" && pwd)"; fi
if [[ -z $SRC || ! -d $SRC/skills/$NAME ]]; then
  command -v git >/dev/null || { echo "git is required" >&2; exit 1; }
  if [[ -d $HOME_CLONE/.git ]]; then git -C "$HOME_CLONE" pull --ff-only --quiet
  else git clone --depth 1 --quiet "$REPO_URL" "$HOME_CLONE"; fi
  SRC="$HOME_CLONE"
fi
SKILL="$SRC/skills/$NAME"

targets=()
uninstall=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dir) targets+=("$2"); shift 2 ;;
    --uninstall) uninstall=1; shift ;;
    *) echo "unknown option $1" >&2; exit 1 ;;
  esac
done
if [[ ${#targets[@]} -eq 0 ]]; then
  [[ -d $HOME/.claude ]] && targets+=("$HOME/.claude/skills")
  [[ -d ${CODEX_HOME:-$HOME/.codex} ]] && targets+=("${CODEX_HOME:-$HOME/.codex}/skills")
  [[ -d $HOME/.cursor ]] && targets+=("$HOME/.cursor/skills")
  [[ -d $HOME/.gemini ]] && targets+=("$HOME/.gemini/skills")
  [[ -d $HOME/.config/opencode && ! -d $HOME/.claude ]] && targets+=("$HOME/.config/opencode/skills")
  [[ ${#targets[@]} -eq 0 ]] && targets+=("$HOME/.claude/skills")
fi

for t in "${targets[@]}"; do
  dest="$t/$NAME"
  if [[ $uninstall -eq 1 ]]; then
    rm -rf "$dest" && echo "removed $dest"
    continue
  fi
  mkdir -p "$t"
  rm -rf "$dest"
  cp -R "$SKILL" "$dest"
  echo "installed $dest"
done

if [[ $uninstall -eq 0 ]]; then
  if ! python3 -c "import PIL, numpy" 2>/dev/null; then
    echo
    echo "One more step: python3 -m pip install pillow numpy"
  fi
  echo "Optional, for renders and checks: python3 -m pip install playwright && python3 -m playwright install chromium"
fi
