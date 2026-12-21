#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
src=ugc-h3-local
if [ ! -f "$src/SKILL.md" ]; then src=../skills/ugc-h3-local; fi
test -f "$src/SKILL.md"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else "需要 Python 3.9+")'
dest="$HOME/.agents/skills/ugc-h3-local"
mkdir -p "$HOME/.agents/skills" "$HOME/.local/share/ugc-h3-backups"
tmp=$(mktemp -d "$HOME/.agents/skills/.ugc-h3-XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
cp -R "$src" "$tmp/ugc-h3-local"
if [ -e "$dest" ] || [ -L "$dest" ]; then
  mv "$dest" "$HOME/.local/share/ugc-h3-backups/$(date +%Y%m%d-%H%M%S)-$$"
fi
mv "$tmp/ugc-h3-local" "$dest"
echo "已安装，教程见 $dest/references/start.md"
if [ "${1:-}" = "--offline" ]; then exit 0; fi
s="$dest/scripts/h3.py"
if ! python3 "$s" --doctor; then
  read -r -p '输入工坊完整地址 http://内网IPv4:端口/api/v1 ' base
  python3 "$s" --configure "$base"
  python3 "$s" --doctor
fi
for tool in ffmpeg ffprobe; do command -v "$tool" >/dev/null || echo "拆镜需要安装 $tool"; done
python3 -c 'import PIL' 2>/dev/null || echo "新项目请在当前 Python 环境安装 Pillow"
echo '请新开 Codex 会话，输入 $ugc-h3-local'
