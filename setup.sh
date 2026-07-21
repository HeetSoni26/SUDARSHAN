#!/bin/sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$PROJECT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required."
  exit 1
fi

python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
fi

printf "Optional Gemini API key, leave blank to skip: "
stty -echo 2>/dev/null || true
read GEMINI_KEY || GEMINI_KEY=""
stty echo 2>/dev/null || true
printf "\n"

if [ -n "$GEMINI_KEY" ]; then
  if grep -q '^GEMINI_API_KEY=' .env; then
    tmp_file=$(mktemp)
    sed "s/^GEMINI_API_KEY=.*/GEMINI_API_KEY=$GEMINI_KEY/" .env > "$tmp_file"
    mv "$tmp_file" .env
  else
    printf "GEMINI_API_KEY=%s\n" "$GEMINI_KEY" >> .env
  fi
fi

echo "Setup complete."
echo "Activate the environment with: . .venv/bin/activate"
echo "Start Sudarshan with: streamlit run app.py"
