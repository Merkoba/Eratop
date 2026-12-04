#!/usr/bin/env bash

root="$(dirname "$(readlink -f "$0")")"
cd "$root" || exit 1

# Check if virtual environment exists
if [ ! -d "venv" ]; then
  echo "Setting up virtual environment..."
  python -m venv venv
  venv/bin/pip install -r requirements.txt
  echo "Virtual environment setup complete."
else
  echo "Using existing virtual environment."
fi

# Run the main script
echo "Starting eratop..."
exec venv/bin/python -m eratop.main "$@"
