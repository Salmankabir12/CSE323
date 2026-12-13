#!/bin/zsh
cd "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
  echo 'Create the environment using the README setup instructions first.'
  read '?Press Enter to close.'
  exit 1
fi
.venv/bin/python main.py
