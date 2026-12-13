#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v python3 >/dev/null; then
    echo "Install Python 3.9 or newer and open this launcher again."
    exit 1
fi
exec python3 -B setup.py "$@"
