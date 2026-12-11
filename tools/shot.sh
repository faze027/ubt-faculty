#!/bin/sh
# usage: tools/shot.sh name hash   -> out/renders/name.png (headless Chrome, software GL)
"/c/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars \
  --window-size=1600,900 --virtual-time-budget=90000 --user-data-dir="${TMPDIR:-/tmp}/chr_$1" \
  --screenshot="C:/Users/fayez/Downloads/arch/ubt-faculty/out/renders/$1.png" "http://localhost:8765/viewer.html?clean&r=$$#$2" >/dev/null 2>&1
