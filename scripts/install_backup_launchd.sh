#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.parantoux.dietcal-backup.plist"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/dietcal-backup.log"
UID_VALUE="$(id -u)"

mkdir -p "$(dirname "$PLIST")" "$LOG_DIR"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.parantoux.dietcal-backup</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>3</integer>
    <key>Minute</key>
    <integer>30</integer>
  </dict>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$REPO_DIR/scripts/backup.sh</string>
  </array>
  <key>StandardOutPath</key>
  <string>$LOG_FILE</string>
  <key>StandardErrorPath</key>
  <string>$LOG_FILE</string>
  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
EOF

if launchctl bootout "gui/$UID_VALUE" "$PLIST" >/dev/null 2>&1; then
  echo "已卸载旧的 dietcal-backup 任务。"
fi
launchctl bootstrap "gui/$UID_VALUE" "$PLIST"
echo "已安装：$PLIST"
launchctl print "gui/$UID_VALUE/com.parantoux.dietcal-backup" | head -5
