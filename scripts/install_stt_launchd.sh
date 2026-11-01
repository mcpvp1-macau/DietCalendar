#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
plist="$HOME/Library/LaunchAgents/local.dietcalendar.stt.plist"
mkdir -p "$(dirname "$plist")"
PROJECT_DIR="$project_dir" PLIST_PATH="$plist" /usr/bin/python3 - <<'PY'
import os, plistlib
path = os.environ['PLIST_PATH']
with open(path, 'wb') as f:
    plistlib.dump({'Label':'local.dietcalendar.stt', 'ProgramArguments':[os.path.join(os.environ['PROJECT_DIR'], 'scripts/stt_serve.sh')], 'RunAtLoad':True, 'KeepAlive':True, 'StandardOutPath':'/tmp/dietcalendar-stt.log', 'StandardErrorPath':'/tmp/dietcalendar-stt.log'}, f)
print('已生成（未加载）：' + path)
PY
