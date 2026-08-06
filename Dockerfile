# Single-stage image: Python 3.10 works for BOTH the main bot (telethon 1.34)
# and the isolated TData venv (opentele + telethon 1.24).
FROM python:3.10-slim

WORKDIR /app

# --- build essentials for tgcrypto / pyaes compile ---
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

# --- main bot dependencies (system env) ---
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- copy source ---
COPY config.py database.py account_ops.py converters.py main.py tdata_converter.py ./
COPY docker_entry.sh render_entry.sh .
RUN chmod +x docker_entry.sh render_entry.sh

# Expose the health-check port so Render / Railway can keep the service alive.
EXPOSE 8000

# --- build the isolated TData venv (telethon 1.24 + opentele) ---
RUN python -m venv tdata_env \
    && ./tdata_env/bin/pip install --upgrade pip >/dev/null 2>&1 \
    && ./tdata_env/bin/pip install "opentele==1.15.1" "telethon==1.24.0" "pyaes" \
    && PYLIB=$(./tdata_env/bin/python -c "import opentele,os;print(os.path.dirname(opentele.__file__))") \
    && python3 - "$PYLIB" << 'PYEOF'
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
PYEOF

ENV TDATA_PYTHON=/app/tdata_env/bin/python

CMD ["./docker_entry.sh"]
