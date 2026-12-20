#!/usr/bin/env bash
# Hosted runners carry unrelated vendor feeds. A failure there must not
# prevent Xvfb or Tesseract from being installed from Ubuntu.
set -euo pipefail
opts=(-o Acquire::Retries=3)
if [[ -s /etc/apt/sources.list.d/ubuntu.sources ]]; then
    opts+=(-o Dir::Etc::sourcelist=/etc/apt/sources.list.d/ubuntu.sources -o Dir::Etc::sourceparts=-)
fi
sudo apt-get "${opts[@]}" update
sudo apt-get "${opts[@]}" install -y "$@"
