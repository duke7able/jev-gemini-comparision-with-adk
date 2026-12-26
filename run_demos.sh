#!/usr/bin/env bash
# Jev decision-model demos: one launcher for macOS/Linux.
# Place this next to demo1_basic.py, or next to the extracted jev_decision_demos folder.
set -uo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT=""
for candidate in "$HERE" "$HERE/jev_decision_demos" "$PWD" "$PWD/jev_decision_demos"; do
  if [[ -f "$candidate/demo1_basic.py" && -f "$candidate/run_router.py" && -f "$candidate/pyproject.toml" ]]; then
    PROJECT="$(cd -- "$candidate" && pwd)"
    break
  fi
done
if [[ -z "$PROJECT" ]]; then
  printf 'Could not find the demo project. Put run_demos.sh inside the extracted jev_decision_demos folder.\n' >&2
  exit 1
fi
cd "$PROJECT" || exit 1
VENV="$PROJECT/.venv"
PY="$VENV/bin/python"
MARKER="$VENV/.jev_launcher_dependencies"

say() { printf '%s\n' "$*"; }
die() { printf 'Error: %s\n' "$*" >&2; return 1; }
is_python() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1
}
is_venv() {
  [[ -x "$PY" ]] && "$PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) and sys.prefix != sys.base_prefix else 1)' >/dev/null 2>&1
}
ensure_venv() {
  if is_venv; then return 0; fi
  if [[ -e "$VENV" ]]; then
    backup="$PROJECT/.venv.backup.$(date +%Y%m%d-%H%M%S)"
    if [[ -e "$backup" ]]; then die "A backup already exists: $backup"; return 1; fi
    mv -- "$VENV" "$backup" || return 1
    say "Moved the incompatible virtual environment to $backup"
  fi
  local candidate path
  for candidate in python3.12 python3.13 python3.11 python3.14 python3 python; do
    path="$(command -v "$candidate" 2>/dev/null || true)"
    if [[ -n "$path" ]] && is_python "$path"; then
      say "Creating .venv with $("$path" --version)..."
      if command -v uv >/dev/null 2>&1; then
        uv venv --python "$path" "$VENV" || return 1
      else
        "$path" -m venv "$VENV" || return 1
      fi
      is_venv || { die "Virtual environment creation failed."; return 1; }
      return 0
    fi
  done
  if command -v uv >/dev/null 2>&1; then
    say "Python 3.11+ not found. Letting uv provision Python 3.12..."
    uv venv --python 3.12 "$VENV" || return 1
    is_venv || { die "Virtual environment creation failed."; return 1; }
    return 0
  fi
  die "Python 3.11+ is required. On macOS with Homebrew, run: brew install python@3.12"
}
ensure_env() {
  if [[ ! -f .env ]]; then
    if [[ ! -f .env.example ]]; then die "Missing .env.example"; return 1; fi
    (umask 077; cp .env.example .env) || return 1
    chmod 600 .env || return 1
    say "Created .env from .env.example. Existing defaults are preserved."
  fi
}
imports_ok() {
  "$PY" -c 'from dotenv import load_dotenv; from typesafe_sdk import Choice,Noul,Score,TypeSafeClient; from google.adk.agents import Agent,BaseAgent; from google.adk.runners import InMemoryRunner' >/dev/null 2>&1
}
setup() {
  local force="${1:-}" fingerprint
  ensure_venv || return 1
  ensure_env || return 1
  fingerprint="$("$PY" -c 'import hashlib,pathlib,sys; print(hashlib.sha256(pathlib.Path("pyproject.toml").read_bytes()).hexdigest() + ":" + sys.version.split()[0])')" || return 1
  if [[ "$force" != force && -f "$MARKER" && "$(cat "$MARKER")" == "$fingerprint" ]] && imports_ok; then
    say "Virtual environment and dependencies ready."
    return 0
  fi
  say "Installing the project's dependencies into .venv (first run may take a few minutes)..."
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$PY" -r pyproject.toml || { die "Dependency installation failed. Check your internet connection and package availability."; return 1; }
  else
    "$PY" -m pip --version >/dev/null 2>&1 || "$PY" -m ensurepip --upgrade || return 1
    "$PY" -c 'import pathlib, subprocess, sys, tomllib; deps=tomllib.loads(pathlib.Path("pyproject.toml").read_text())["project"]["dependencies"]; subprocess.check_call([sys.executable,"-m","pip","install",*deps])' || {
      die "Dependency installation failed. Check your internet connection and package availability."
      return 1
    }
  fi
  if ! imports_ok; then
    die "Installed packages did not expose the expected Jev or ADK APIs. Check the installation logs and SDK versions."
    return 1
  fi
  printf '%s\n' "$fingerprint" > "$MARKER" || return 1
  say "Setup complete."
}

# Never put API keys in shell command arguments, logs, or the terminal history.
# The Python prompt preserves existing values and writes only the local .env.
read -r -d '' KEY_CODE <<'PYTHON' || true
import getpass, os, sys
from pathlib import Path
from dotenv import dotenv_values, set_key

env_path = Path(".env")
mode = sys.argv[1]
required = sys.argv[2:]
values = dotenv_values(env_path)
for key in required:
    existing = os.environ.get(key) or values.get(key)
    if existing and mode != "edit":
        continue
    if not sys.stdin.isatty():
        print(f"{key} is missing or requires interactive configuration. Set it in .env and rerun.", file=sys.stderr)
        raise SystemExit(1)
    label = f"{key} (leave blank to keep existing value)" if existing else f"{key} (paste your API key)"
    new_value = getpass.getpass(label + ": ").strip()
    if new_value:
        set_key(str(env_path), key, new_value, quote_mode="always")
        values[key] = new_value
        if os.environ.get(key):
            print(f"Saved {key}; the current shell's exported value still takes precedence.")
        else:
            print(f"Saved {key}.")
    elif mode != "edit" and not existing:
        print(f"{key} is required for this demo.", file=sys.stderr)
        raise SystemExit(1)

if mode == "edit":
    if not sys.stdin.isatty():
        raise SystemExit("Interactive configuration requires a terminal.")
    for key in ("JEV_MODEL", "GEMINI_FAST_MODEL", "GEMINI_STRONG_MODEL"):
        current = values.get(key) or ""
        new_value = input(f"{key} [{current}] (Enter to keep): ").strip()
        if new_value:
            set_key(str(env_path), key, new_value, quote_mode="always")
os.chmod(env_path, 0o600)
PYTHON

keys() {
  local mode="$1"; shift
  "$PY" -c "$KEY_CODE" "$mode" "$@"
}
basic() {
  setup || return 1
  keys required TYPESAFE_API_KEY || return 1
  "$PY" demo1_basic.py "$@"
}
router() {
  setup || return 1
  keys required TYPESAFE_API_KEY GOOGLE_API_KEY || return 1
  "$PY" run_router.py "$@"
}
web() {
  setup || return 1
  keys required TYPESAFE_API_KEY GOOGLE_API_KEY || return 1
  say "Starting the ADK web UI. Open the URL printed below and select jev_router."
  say "Press Ctrl+C to stop the server."
  "$VENV/bin/adk" web .
}
tests() {
  ensure_venv || return 1
  "$PY" -m unittest discover -s tests -v
}
config() {
  setup || return 1
  say "Configure API keys and model IDs. Existing values stay unchanged if you press Enter."
  keys edit TYPESAFE_API_KEY GOOGLE_API_KEY
}
compare() {
  if [[ ! -f demo3_compare.py || ! -f jev_metrics.py ]]; then
    die "Place demo3_compare.py and jev_metrics.py in the demo project root."
    return 1
  fi
  setup || return 1
  keys required TYPESAFE_API_KEY GOOGLE_API_KEY || return 1
  "$PY" demo3_compare.py "$@"
}
usage() {
  cat <<'HELP'
Usage: bash run_demos.sh [command] [message]

  (no command)            Interactive demo menu
  setup                   Create .venv, install deps, create .env
  basic [message]         Demo 1: direct Jev API
  router [message]        Demo 2: Jev + ADK in terminal
  web                     Demo 2: ADK web interface
  config                  Set/update API keys and model IDs
  test                    Run offline routing tests (no API keys/dependencies)
  repair                  Recheck/install dependencies
  compare [--questions 1|5|10|20|all] [--repeats 1-5] [message]
                          Demo 3: live Jev vs structured-output Gemini

Requires Python 3.11+ (uv optional). The first setup needs internet access.
HELP
}
menu() {
  local choice prompt question_count
  while true; do
    printf '\n=======================================\n'
    printf '  JEV DECISION MODEL | LIVE DEMOS\n'
    printf '=======================================\n'
    printf '  1. Demo 1 - Basic Jev API\n'
    printf '  2. Demo 2 - ADK multi-agent (Terminal)\n'
    printf '  3. Demo 2 - ADK multi-agent (Web UI)\n'
    printf '  4. Configure API keys / models\n'
    printf '  5. Run offline tests\n'
    printf '  6. Repair / install dependencies\n'
    printf '  7. Demo 3 - Jev vs Gemini benchmark\n'
    printf '  0. Exit\n\n'
    read -r -p 'Choose an option: ' choice || return 0
    case "$choice" in
      1|2)
        read -r -p 'Enter a customer message (Enter = default example): ' prompt || return 0
        if [[ "$choice" == 1 ]]; then
          if [[ -n "$prompt" ]]; then basic "$prompt" || say "Demo failed. Check the error above."; else basic || say "Demo failed. Check the error above."; fi
        else
          if [[ -n "$prompt" ]]; then router "$prompt" || say "Demo failed. Check the error above."; else router || say "Demo failed. Check the error above."; fi
        fi
        ;;
      3) web || say "Web server stopped or failed. Check the output above." ;;
      4) config || say "Configuration failed." ;;
      5) tests || say "Tests failed." ;;
      6) setup force || say "Setup failed." ;;
      7)
        read -r -p 'Enter a customer message (Enter = default labeled example): ' prompt || return 0
        read -r -p 'How many decisions? 1, 5, 10, 20, all (Enter = 5): ' question_count || return 0
        question_count="${question_count:-5}"
        case "$question_count" in
          1|5|10|20|all)
            if [[ -n "$prompt" ]]; then
              compare --questions "$question_count" -- "$prompt" || say "Comparison did not complete. Check the output above."
            else
              compare --questions "$question_count" || say "Comparison did not complete. Check the output above."
            fi
            ;;
          *) say "Choose 1, 5, 10, 20 or all." ;;
        esac
        ;;
      0|q|Q) return 0 ;;
      *) say "Choose 0–7." ;;
    esac
  done
}
command="${1:-menu}"
if [[ $# -gt 0 ]]; then shift; fi
case "$command" in
  menu) if [[ ! -t 0 ]]; then usage; exit 1; fi; menu ;;
  setup) setup ;;
  basic|1) basic "$@" ;;
  router|2) router "$@" ;;
  web|3) web ;;
  config) config ;;
  test|tests) tests ;;
  repair) setup force ;;
  compare|benchmark|7) compare "$@" ;;
  -h|--help|help) usage ;;
  *) usage; exit 2 ;;
esac
