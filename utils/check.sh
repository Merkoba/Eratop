#!/usr/bin/env bash
cd eratop
clear &&
ruff format && ruff check &&
mypy --strict --strict --strict main.py &&
pyright