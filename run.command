#!/bin/zsh
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Run setup.command first to install AppWatch.'
  read '?Press Enter to close.'
  exit 1
fi
.venv/bin/python main.py
