#!/bin/zsh
set -e
cd "${0:A:h}"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -c 'import tkinter; import psutil; print("AppWatch is ready. Open run.command.")'
read '?Press Enter to close.'
