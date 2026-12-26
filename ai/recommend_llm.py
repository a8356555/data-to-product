"""讓 Claude 重排推薦名單，跟簡單規則、機器學習比成績。同樣的客戶、同樣的 30 個候選商品。
.venv/bin/python ai/recommend_llm.py estimate [客戶數]                 估多少錢，不連線、不收費
.venv/bin/python ai/recommend_llm.py run [客戶數] [opus|haiku]        會收費；結果存到 data/recommend-llm.json"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import anthropic  # noqa: E402
import numpy as np  # noqa: E402
import recommend as rec  # noqa: E402
from fast import save  # noqa: E402

MODELS = {"opus": ("claude-opus-5-6", 4.0, 20.0), "haiku": ("claude-haiku-5-5", 0.1, 0.5)}  # 美元／百萬 token
POOL, CUSTOMERS = 30, 200
SYSTEM = f"你替一家英國禮品批發網店挑商品。看客戶的購買紀錄，從候選商品裡選出他接下來 {rec.DAYS} 天最可能買的 {rec.TOP} 個，最可能的排前面。只能選候選清單裡的編號，不要重複。"
SCHEMA = {
    "type": "object",
    "properties": {"picks": {"type": "array", "items": {"type": "integer"}, "description": f"{rec.TOP} 個候選編號，最可能的在前"}},
    "required": ["picks"],
    "additionalProperties": False,
}


def line(s, v, cut, u, n, i):
    past = f"他買過 {v.count[u, i]:.0f} 次，上次 {cut - v.last[u, i]} 天前" if v.count[u, i] else "他沒買過"
    return f"{n}. {s.names[i]}｜{s.price[i]:.2f} 英鎊｜近 30 天有 {v.pop30[i]:.0f} 筆購買｜{past}"


def questions(s, count):
    """最後一個 30 天。候選名單由機器學習排出前 30 名，打亂順序，模型看不到原本的名次。"""
    end = int(s.day.max()) + 1
    cut = end - rec.DAYS
    model = rec.fit(s, end - rec.DAYS * max(rec.TEST))
    v = rec.look(s, cut)
    learned, simple = rec.learned(model, s)(v, cut), rec.again(v, cut)
    rng, out = np.random.default_rng(7), []
    for r in rng.choice(len(v.active), min(count, len(v.active)), replace=False):
        u = v.active[r]
        pool = rec.best(learned[r : r + 1], POOL)[0]
        shown = rng.permutation(pool)
        usual = np.argsort(-v.count[u], kind="stable")[:20]
        text = f"客戶來過 {v.visits[u, 0]:.0f} 天，上次是 {cut - v.visits[u, 1]:.0f} 天前。最常買：" + "、".join(s.names[i] for i in usual if v.count[u, i])
        out.append(
            {
                "text": text + "\n\n候選商品：\n" + "\n".join(line(s, v, cut, u, n, i) for n, i in enumerate(shown, 1)),
                "shown": shown,
                "truth": v.truth[u],
                "again": rec.best(simple[r : r + 1])[0],
                "model": pool[: rec.TOP],
            }
        )
    return out


def picked(reply, shown):
    """模型的回答 -> 商品。編號超出範圍或重複的不算，最多取前 10 個。"""
    good = [n for n in dict.fromkeys(reply["picks"]) if 1 <= n <= len(shown)]
    return [int(shown[n - 1]) for n in good[: rec.TOP]]


def ask(client, name, q):
    extra = {"fallbacks": "default", "betas": ["server-side-fallback-2026-07-01"]} if name.startswith("claude-opus") else {}
    r = client.beta.messages.create(
        model=name,
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": q["text"]}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        **extra,
    )
    if r.stop_reason != "end_turn":
        raise ValueError(f"stop_reason={r.stop_reason}")
    return picked(json.loads([b.text for b in r.content if b.type == "text"][-1]), q["shown"]), r.usage.input_tokens, r.usage.output_tokens


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    if kind not in ("estimate", "run"):
        sys.exit(__doc__)
    count = int(sys.argv[2]) if len(sys.argv) > 2 else CUSTOMERS
    qs = questions(rec.load(), count)
    chars = sum(len(q["text"]) + len(SYSTEM) for q in qs)
    if kind == "estimate":
        for name, price, reply in MODELS.values():
            # 粗估：每個字元最多算 1 個 token；思考加回答算 300 到 2,000 個 token。實際以帳單為準
            low, high = (chars * a * price / 1e6 + len(qs) * b * reply / 1e6 for a, b in ((0.4, 300), (1, 2000)))
            print(f"{name}：{len(qs)} 位客戶，約 US${low:.2f} 到 US${high:.2f}")
        return
    name, price, reply = MODELS[sys.argv[3] if len(sys.argv) > 3 else "opus"]
    client = anthropic.Anthropic(timeout=60)
    began = time.time()

    def one(q):
        try:
            return ask(client, name, q)
        except (ValueError, anthropic.AnthropicError) as e:
            print("這位客戶沒有結果：", type(e).__name__, file=sys.stderr)
            return None

    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(one, qs))
    done = [(q, g) for q, g in zip(qs, got, strict=True) if g]
    if not done:
        sys.exit("沒有任何結果")
    hits = lambda items, q: int(q["truth"][list(items)].sum())
    score = {"again": [hits(q["again"], q) for q, _ in done], "model": [hits(q["model"], q) for q, _ in done], "llm": [hits(g[0], q) for q, g in done]}
    diff = np.array(score["llm"]) - np.array(score["model"])
    out = {
        "llm": name,
        "customers": len(done),
        "failed": len(qs) - len(done),
        "hits": {k: round(float(np.mean(v)), 3) for k, v in score.items()},
        "llm_vs_model_95": rec.interval(diff, np.arange(len(diff))),
        "seconds": round(time.time() - began, 1),
        "dollars": round(sum(g[1] * price + g[2] * reply for _, g in done) / 1e6, 3),
        "note": "這份資料公開很久，模型訓練時可能看過。",
    }
    save(ROOT / "data/recommend-llm.json", json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
