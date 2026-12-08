#!/bin/bash
# Double-click to start the portfolio CMS. Close this window to stop it.
cd "$(dirname "$0")/.."
python3 cms/server.py
