#!/usr/bin/env bash
# 冒烟检查：健康检查与日历占位接口。
curl -fsS http://127.0.0.1:8000/healthz
curl -sS http://127.0.0.1:8000/api/calendar
