#!/usr/bin/env bash
# Simple runner for the Premium Session Bot.
set -e
cd "$(dirname "$0")"

# (optional) create venv
if [ ! -d venv ]; then
    python3 -m venv venv
fi
./venv/bin/pip install -q -r requirements.txt

# ensure TData env exists (needs Python 3.9-3.11)
if [ ! -x tdata_env/bin/python ]; then
    echo ">>> Building TData env..."
    ./setup_tdata_env.sh
fi

exec ./venv/bin/python main.py
