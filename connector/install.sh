#!/usr/bin/env bash
# Install the connector into connector/.venv
set -euo pipefail
cd "$(dirname "$0")"
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed. On a Mac with Homebrew: brew install python@3.13" >&2
  exit 1
fi
"$PY" -m venv .venv
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -e .
echo "Installed. Next, sign in:"
echo "  \"$PWD/.venv/bin/youtube-connector\" login --client-secret ~/Downloads/client_secret_XXXX.json"
