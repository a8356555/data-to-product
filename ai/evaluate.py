"""量「聽懂句子」的正確率：動作、篩選、排名對象、第幾筆都要對才算對。
.venv/bin/python ai/evaluate.py rules          固定規則，免費；用無頭 Chrome 跑真正的網頁
.venv/bin/python ai/evaluate.py model [每場景幾句]   AI 模型，會收費；結果逐句存到 data/eval-model.json"""
import json
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import scenes

ROOT = Path(__file__).resolve().parent.parent
PRICE = {"input": 4.0, "output": 20.0}  # Opus 5.6，美元／百萬 token


def right(want, got):
    """want 裡 product 可以列多種可接受的寫法。"""
    if not got or got.get("a") != want["a"]:
        return False
    if want["a"] == "refuse":
        return got.get("topic") == want["topic"]
    if want["a"] in ("ask", "reset"):
        return True
    f, g = want["f"], got.get("f") or {}
    if set(f) != set(g) or set(want["clear"]) != set(got.get("clear") or []):
        return False
    for k, v in f.items():
        ok = [x.upper() for x in (v if isinstance(v, list) else [v])]
        if g[k].upper() not in ok:
            return False
    if want["by"] and got.get("by") != want["by"]:
        return False
    return not want["n"] or (got.get("n") or 1) == want["n"]


def by_rules(items):
    import serve
    s = serve.server(None)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    out = [None] * len(items)
    for scene in scenes.SCENES:
        idx = [i for i, x in enumerate(items) if x["scene"] == scene]
        page = scenes.SITE / f"_eval-{scene}.html"
        script = "<script>document.body.append(Object.assign(document.createElement('pre'),{id:'out',textContent:btoa(unescape(encodeURIComponent(JSON.stringify(evalRules(%s)))))}))</script>"
        page.write_text((scenes.SITE / f"{scene}.html").read_text("utf-8").replace("</body>", script % json.dumps([items[i] for i in idx]) + "</body>"), "utf-8")
        try:
            with tempfile.TemporaryDirectory(dir=ROOT / "data") as prof:
                dom = subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--virtual-time-budget=8000", "--dump-dom",
                                      f"http://127.0.0.1:{s.server_address[1]}/{page.name}"], capture_output=True, text=True, timeout=60).stdout
        finally:
            page.unlink()
        import base64
        got = json.loads(base64.b64decode(dom.split('<pre id="out">')[1].split("</pre>")[0]))
        for i, g in zip(idx, got, strict=True):
            out[i] = g
    s.shutdown()
    return out, None


def by_model(items):
    import anthropic
    import serve
    brain = serve.connect()
    if not brain or not brain.ready():
        sys.exit("還沒登入，沒有送出任何收費請求。")

    def one(x):
        t = time.time()
        try:
            return brain.ask(x["scene"], x["text"], x["filters"]), time.time() - t
        except (serve.Unusable, anthropic.AnthropicError, json.JSONDecodeError) as e:
            return {"a": None, "error": f"{type(e).__name__}: {e}"}, time.time() - t

    with ThreadPoolExecutor(4) as pool:
        res = list(pool.map(one, items))
    sec = sorted(r[1] for r in res)
    cost = sum(brain.usage[k] * PRICE[k] for k in PRICE) / 1e6
    return [r[0] for r in res], f"每句中位數 {sec[len(sec) // 2]:.1f} 秒，最慢 {sec[-1]:.1f} 秒；token {brain.usage}；約 US${cost:.3f}"


def main():
    kind = sys.argv[1]
    items = json.loads((ROOT / "ai" / "sentences.json").read_text("utf-8"))
    if len(sys.argv) > 2:
        seen = Counter()
        items = [x for x in items if (seen.update([x["scene"]]) or seen[x["scene"]]) <= int(sys.argv[2])]
    got, note = {"rules": by_rules, "model": by_model}[kind](items)
    rows = [{**x, "got": g, "ok": right(x["want"], g)} for x, g in zip(items, got, strict=True)]
    (ROOT / "data" / f"eval-{kind}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    for scene in scenes.SCENES:
        r = [x for x in rows if x["scene"] == scene]
        print(scene, f"{sum(x['ok'] for x in r)}/{len(r)}")
    print("合計", f"{sum(x['ok'] for x in rows)}/{len(rows)}")
    # 答錯分兩種：反問或拒絕只是麻煩，做錯動作才危險
    bad = [x for x in rows if not x["ok"]]
    acted = [x for x in bad if x["got"].get("a") not in ("ask", "refuse", None)]
    print(f"沒答對 {len(bad)}：其中做了別的動作 {len(acted)}，反問、拒絕或沒結果 {len(bad) - len(acted)}")
    if note:
        print(note)


if __name__ == "__main__":
    main()
