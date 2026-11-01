#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "$0")/.." && pwd)"
plist="$HOME/Library/LaunchAgents/local.dietcal.whisper.plist"
mkdir -p "$(dirname "$plist")"
PROJECT_DIR="$project_dir" PLIST_PATH="$plist" /usr/bin/python3 - <<'PY'
import os, plistlib
path = os.environ['PLIST_PATH']
with open(path, 'wb') as f:
    plistlib.dump({'Label': 'local.dietcal.whisper', 'ProgramArguments': [os.path.join(os.environ['PROJECT_DIR'], 'scripts/whisper_serve.sh')], 'RunAtLoad': True, 'KeepAlive': True, 'StandardOutPath': '/tmp/dietcal-whisper.log', 'StandardErrorPath': '/tmp/dietcal-whisper.log'}, f)
print('已生成（未加载）：' + path)
PY
