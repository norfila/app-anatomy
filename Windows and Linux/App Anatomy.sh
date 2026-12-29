#!/bin/sh
# Linux: right click, "Run as a program"
cd "$(dirname "$0")/.." || exit 1
nohup python3 app-anatomy.py ui >/dev/null 2>&1 &
