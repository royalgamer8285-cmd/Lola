#!/usr/bin/env bash
# Builds the isolated virtualenv used for TData <-> session conversion.
# Requires Python 3.9 - 3.11 (opentele is old and breaks on newer Telethon / 3.13).
set -e
cd "$(dirname "$0")"

echo ">>> Looking for a Python 3.9-3.11 interpreter..."
PY=""
for cand in python3.11 python3.10 python3.9; do
    if command -v "$cand" >/dev/null 2>&1; then
        PY="$cand"; break
    fi
done
if [ -z "$PY" ]; then
    echo "ERROR: No python3.9/3.10/3.11 found. opentele needs one of these."
    echo "Install e.g. python3.10 then re-run this script."
    exit 1
fi
echo ">>> Using $PY"

"$PY" -m venv tdata_env
./tdata_env/bin/pip install --upgrade pip >/dev/null 2>&1 || true
./tdata_env/bin/pip install "opentele==1.15.1" "telethon==1.24.0" "pyaes"

# Patch opentele to tolerate telethon API-version differences
PYLIB=$(./tdata_env/bin/python -c "import opentele,os;print(os.path.dirname(opentele.__file__))")
python3 - "$PYLIB" << 'PYEOF'
import sys, os
p = os.path.join(sys.argv[1], "utils.py")
s = open(p).read()
old = """                        if not override.isOverride(attributeValue):
                            print(
                                f"[{attributeName}] {id(result['value'])} - {id(attributeValue)}"
                            )
                            raise BaseException("err")
"""
new = """                        if not override.isOverride(attributeValue):
                            try:
                                if callable(attributeValue):
                                    crossDelete[attributeName] = attributeValue
                            except Exception:
                                pass
"""
if old in s:
    s = s.replace(old, new)
    open(p, "w").write(s)
    print("Patched opentele/utils.py")
else:
    print("Patch pattern not found (already patched?)")
PYEOF

echo ">>> Done. TData env ready."
