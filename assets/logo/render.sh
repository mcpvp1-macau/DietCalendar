#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! command -v qlmanage >/dev/null 2>&1 || ! command -v sips >/dev/null 2>&1; then
  echo '需要 macOS 的 qlmanage 和 sips 才能生成预览。' >&2
  exit 1
fi
tmp_dir=$(mktemp -d "${TMPDIR:-/tmp}/diet-logo.XXXXXX")
trap 'rm -rf "$tmp_dir"' EXIT HUP INT TERM
for name in a-bowl b-calendar-bowl c-ring; do
  qlmanage -t -s 512 -o "$tmp_dir" "$name.svg" >/dev/null
  source_png="$tmp_dir/$name.svg.png"
  if [ ! -f "$source_png" ]; then
    echo "渲染失败：$name.svg" >&2
    exit 1
  fi
  for size in 256 512; do
    sips -z "$size" "$size" "$source_png" --out "preview-$name-$size.png" >/dev/null
  done
done
ls -lh preview-*-256.png preview-*-512.png
