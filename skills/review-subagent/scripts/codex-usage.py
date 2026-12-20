"""Codex の使用量の枠を、会話の記録（~/.codex/sessions）から読んで出す。

出すのは 1 行ずつ「primary 33% 2026-12-21 05:38」の形（枠の名前・使った割合・戻る時刻）。
- 使うのは limit_id が codex の行だけ。上限に達した直後の行は limit_id が premium で、
  primary・secondary が null になる（2026-12-21 に確かめた）。
- 戻る時刻（resets_at）が今より前の枠は、戻ったものとして 0% と出す。記録は codex を
  動かしたときにしか書かれないので、古い値が残っている。
- 新しい順に 30 個の記録を見て、いちばん新しい行を使う。見つからなければ何も出さず、終了コード 1。
"""
import glob
import json
import os
import sys
import time

files = sorted(glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/rollout-*.jsonl")), key=os.path.getmtime, reverse=True)[:30]
best = None
for path in files:
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"rate_limits"' not in line:
                continue
            try:
                d = json.loads(line)
                limits = d["payload"]["rate_limits"]
            except (ValueError, KeyError, TypeError):
                continue
            if not isinstance(limits, dict) or limits.get("limit_id", "codex") != "codex" or not limits.get("primary"):
                continue
            if best is None or d.get("timestamp", "") > best[0]:
                best = (d.get("timestamp", ""), limits)
if best is None:
    sys.exit(1)
now = time.time()
for name in ("primary", "secondary"):
    w = best[1].get(name)
    if not w:
        continue
    resets = w.get("resets_at") or 0
    used = w.get("used_percent", 0) if resets > now else 0
    print(name, f"{used:g}%", time.strftime("%Y-%m-%d %H:%M", time.localtime(resets)))
