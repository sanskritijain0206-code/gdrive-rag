#!/bin/bash
# Double-click on a Mac: installs everything, starts the API, syncs, and runs the samples.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.homebrew/bin:/usr/local/bin:$PATH"

stop() { echo; echo "STOPPED: $1"; read -r -p "Press Enter to close."; exit 1; }

# 1. Find a supported Python
for name in python3.13 python3.12 python3.11 python3; do
    if "$name" -c 'import sys; sys.exit(not (3, 11) <= sys.version_info[:2] <= (3, 13))' 2>/dev/null; then
        PYTHON=$name; break
    fi
done
[ -n "$PYTHON" ] || stop "Python 3.11 to 3.13 is needed. Install it from python.org, then try again."

# 2. Install the libraries (slow only the first time)
venv/bin/python -m pip --version >/dev/null 2>&1 || "$PYTHON" -m venv venv || stop "Could not create the virtual environment."
echo "Installing libraries. The first time takes a few minutes..."
venv/bin/python -m pip install -q -r requirements.txt || stop "Installing the libraries failed."
if ! command -v tesseract >/dev/null; then
    if command -v brew >/dev/null; then brew install tesseract
    else echo "Note: Tesseract is missing, so the scanned PDF will be skipped."; fi
fi

# 3. Ask for missing settings
venv/bin/python scripts/configure.py || stop "Settings were not saved."

# 4. Start the API and wait until it answers
if curl -s http://127.0.0.1:8000/health >/dev/null; then
    stop "Something is already running on port 8000. Close it first."
fi
venv/bin/python -m uvicorn app.main:app --port 8000 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
for _ in $(seq 60); do
    curl -s http://127.0.0.1:8000/health >/dev/null && break
    kill -0 $SERVER 2>/dev/null || stop "The API did not start. Read the message above."
    sleep 1
done

# 5. Sync the documents, then create the sample outputs
echo "Syncing. The first time also downloads the embedding model..."
curl -sS --fail-with-body -X POST http://127.0.0.1:8000/sync-drive || stop "The sync failed."
echo
if grep -q '^LLM_API_KEY=.' .env; then
    venv/bin/python scripts/run_samples.py docs/sample_outputs.md || echo "The sample questions did not finish."
else
    echo "No LLM key yet, so the sample outputs were not created."
fi

command -v open >/dev/null && open http://127.0.0.1:8000/docs
echo "The API is running at http://127.0.0.1:8000/docs. Press Control+C to stop it."
wait $SERVER
