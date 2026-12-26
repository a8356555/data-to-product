#!/usr/bin/env bash
# 唯一的檢查指令：本機、推送前、CI 都跑這一支。約 15 秒，不收費，不需要下載原始資料。
set -euo pipefail
cd "$(dirname "$0")/.."
step() { printf '\n== %s\n' "$1"; shift; "$@"; }

step "套件版本跟鎖定的一致" uv sync --locked --quiet
step "寫法" .venv/bin/ruff check .
step "排版" .venv/bin/ruff format --check .
step "型別" .venv/bin/pyright
step "清理與核對的規則" .venv/bin/python -m unittest discover -s pipeline
step "AI、語音與助理接頭" .venv/bin/python -m unittest discover -s ai
step "寫法準則都有對應的檢查" .venv/bin/python scripts/enforcer_table.py --file docs/conventions.md --max-unenforced 2
echo
if git ls-files data verify-out video/out | grep .; then
  echo "上面的檔案不能進 git：原始資料與產出只留在本機。用 git rm --cached 移除"
  exit 1
fi
echo "全部通過"
