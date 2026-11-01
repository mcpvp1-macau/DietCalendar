#!/usr/bin/env bash
# 生成开机自启配置：一条 launchd 任务，负责等 Docker、起容器、起转写服务。
# 只生成 plist，不加载（加载需要用户自己执行，安全策略不允许代理执行 launchctl bootstrap）。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/local.dietcal.stack.plist"
mkdir -p "$HOME/Library/LaunchAgents"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>local.dietcal.stack</string>
	<key>ProgramArguments</key>
	<array>
		<string>$REPO/scripts/start-dietcalendar.sh</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<dict>
		<key>SuccessfulExit</key>
		<false/>
	</dict>
	<key>ThrottleInterval</key>
	<integer>60</integer>
	<key>StandardOutPath</key>
	<string>/tmp/dietcal-stack.log</string>
	<key>StandardErrorPath</key>
	<string>/tmp/dietcal-stack.log</string>
</dict>
</plist>
EOF
chmod +x "$REPO/scripts/start-dietcalendar.sh" "$REPO/scripts/run-local-whisper.sh"
echo "已生成（未加载）：$PLIST"
echo "加载命令：launchctl bootstrap gui/\$(id -u) \"$PLIST\""
echo "查看状态：launchctl print gui/\$(id -u)/local.dietcal.stack | head -20"
echo "日志：/tmp/dietcal-stack.log"
