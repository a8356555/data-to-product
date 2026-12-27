"""每個商品接下來 30 天會賣幾件、要備多少：簡單規則跟機器學習比，看模型值不值得做。資料用網店銷售清理後的結果。
.venv/bin/python pipeline/forecast.py          先跑 pipeline/shop.py；結果存到 data/forecast.json 與 site/forecast-data.js
.venv/bin/python pipeline/forecast.py choose   只用考試以前的資料選做法，不看考試成績，也不存檔

看成績以前就定好的規則：
- 考最後三個 30 天。選規則、調模型、算備貨量，都只用這 90 天以前的紀錄。
- 只預測最近三個 30 天裡，至少兩個有賣出的商品。之後不管準不準都不拿掉。
- 同一位客戶當天下單又全數取消的，當成下錯單，不算需求。隔天以後才退的照算，因為貨已經出去了。
- 最好的簡單規則，由考試以前的 9 個 30 天決定（再早就沒有去年同期可以比）。
- 備貨量看考試以前 12 個 30 天差多少，剛好一整年，每個季節算一次。"""

import json
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import product

import lightgbm as lgb
import numpy as np
from fast import save, save_js
from shop import DB, ROOT

OUT, PAGE = ROOT / "data/forecast.json", ROOT / "site/forecast-data.js"
DAYS, YEAR = 30, 365
TEST = (3, 2, 1)  # 最後三個 30 天只用來算成績
TUNE, MARGIN = 9, 12  # 考試以前的幾個 30 天：選做法、算備貨量
COVER, EXTRA = 0.9, 1.2  # 備貨量希望夠賣的比例；對照用的「多備兩成」
ROUNDS = (50, 100, 200, 400)
SETTINGS = [
    {"objective": o, "num_leaves": leaves, "from_average": b}
    for o, leaves, b in product(({"objective": "poisson"}, {"objective": "tweedie", "tweedie_variance_power": 1.5}), (15, 63), (False, True))
]
FEATURES = [
    "近 30 天件數",
    "前 31 到 60 天件數",
    "前 61 到 90 天件數",
    "近 7 天件數",
    "近 90 天有賣的天數",
    "近 90 天訂單列數",
    "近 90 天賣最多的一天佔幾成",
    "距上次賣出幾天",
    "第一次賣出到現在幾天",
    "平均單價",
    "去年同期件數",
    "去年同期的前 30 天件數",
    "全店近 30 天跟前 30 天的比",
    "全店去年同期跟它前 30 天的比",
]


@dataclass
class Sales:
    """每列一個商品，每欄一天。before(某天) 之後拿到的東西，裡面就沒有那天以後的紀錄。"""

    units: np.ndarray
    lines: np.ndarray
    money: np.ndarray

    def before(self, day):
        return Sales(self.units[:, :day], self.lines[:, :day], self.money[:, :day])

    @property
    def days(self):
        return self.units.shape[1]


def real_orders(sales, cancels):
    """拿掉當天就全數取消的訂單。sales 與 cancels 每列：(時間, 客戶, 商品, 件數, ...)。一張取消只抵一筆。"""
    undone = defaultdict(list)
    for at, who, code, qty, *_ in cancels:
        if who:
            undone[at[:10], who, code, -qty].append(at)
    keep = []
    for r in sorted(sales, reverse=True):  # 從最晚的往前找，取消要在下單之後
        later = undone.get((r[0][:10], r[1], r[2], r[3]), [])
        if hit := next((x for x in later if x >= r[0]), None):
            later.remove(hit)
        else:
            keep.append(r)
    return keep


def load(path=DB):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    ask = "select at, customer, code, qty, price, description from line where kind=? and qty"
    every, cancels = db.execute(ask + ">0", ("sale",)).fetchall(), db.execute(ask + "<0", ("cancel",)).fetchall()
    db.close()
    rows = real_orders(every, cancels)
    first, last = (date.fromisoformat(f(r[0] for r in every)[:10]) for f in (min, max))
    codes = sorted({r[2] for r in rows})
    pos, names = {c: i for i, c in enumerate(codes)}, defaultdict(Counter)
    i = np.array([pos[r[2]] for r in rows])
    d = np.array([(date.fromisoformat(r[0][:10]) - first).days for r in rows])
    qty = np.array([r[3] for r in rows], float)
    s = Sales(*(np.zeros((len(codes), (last - first).days + 1)) for _ in range(3)))
    for table, v in ((s.units, qty), (s.lines, 1), (s.money, qty * [r[4] for r in rows])):
        np.add.at(table, (i, d), v)
    for r in rows:
        names[r[2]][r[5]] += bool(r[5])
    undone = {"lines": len(every) - len(rows), "units": int(sum(r[3] for r in every) - qty.sum())}
    return s, codes, [names[c].most_common(1)[0][0] or c for c in codes], first, undone


def window(past, ago, length=DAYS):
    """從 ago 天前開始的一段，每個商品賣幾件。"""
    a = past.days - ago
    return past.units[:, a : a + length].sum(1)


def eligible(past):
    return np.nonzero(np.sum([window(past, DAYS * k) > 0 for k in (1, 2, 3)], 0) >= 2)[0]


def last_month(past):
    return window(past, DAYS)


def average(past):
    return window(past, DAYS * 3, DAYS * 3) / 3


def last_year(past):
    return window(past, YEAR)


SIMPLE = {"last": last_month, "average": average, "year": last_year}


def features(past):
    """只拿得到 past，所以碰不到以後的紀錄。沒有去年可以看的，留空白。"""
    n, t = len(past.units), past.days
    sold, u90 = past.units > 0, past.units[:, -90:]
    total = np.maximum(u90.sum(1), 1)
    ratio = lambda a, b: np.full(n, a.sum() / max(b.sum(), 1))
    blank = np.full(n, np.nan)
    a30, a60 = window(past, DAYS), window(past, DAYS * 2)
    y0 = window(past, YEAR) if t >= YEAR else blank
    y1 = window(past, YEAR + DAYS) if t >= YEAR + DAYS else blank
    return np.stack(
        [
            a30,
            a60,
            window(past, DAYS * 3),
            window(past, 7, 7),
            sold[:, -90:].sum(1),
            past.lines[:, -90:].sum(1),
            u90.max(1) / total,
            sold[:, ::-1].argmax(1),
            t - sold.argmax(1),
            past.money[:, -90:].sum(1) / total,
            y0,
            y1,
            ratio(a30, a60),
            ratio(y0, y1) if t >= YEAR + DAYS else blank,
        ],
        1,
    )


def training_days(end):
    """每一段都是「站在這一天，猜之後 30 天」，所以最晚只能站在 end 的 30 天前；最早要先有 90 天的紀錄。"""
    return list(range(end - DAYS, DAYS * 3 - 1, -DAYS))


def fit(past, setting, rounds):
    """past 的最後一天以後，完全不碰。"""
    x, y, base = [], [], []
    for cut in training_days(past.days):
        then = past.before(cut)
        who = eligible(then)
        x.append(features(then)[who])
        y.append(past.units[who, cut : cut + DAYS].sum(1))
        base.append(np.log(average(then)[who]))
    param = {
        **setting["objective"],
        "num_leaves": setting["num_leaves"],
        "learning_rate": 0.05,
        "min_data_in_leaf": 50,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "seed": 7,
        "deterministic": True,
        "num_threads": 6,
        "verbose": -1,
    }
    start = np.concatenate(base) if setting["from_average"] else None
    return lgb.train(param, lgb.Dataset(np.concatenate(x), np.concatenate(y), init_score=start, feature_name=[f"f{i}" for i in range(len(FEATURES))]), rounds)


def predict(model, past, setting, rounds):
    """from_average 的模型學的是「比近三個月平均多幾成或少幾成」，所以要乘回去。"""
    out = np.exp(np.asarray(model.predict(features(past), num_iteration=rounds, raw_score=True)))
    return out * average(past) if setting["from_average"] else out


def off(guess, real):
    """每賣出 100 件，預測總共差幾件（多猜少猜都算）。"""
    return float(np.abs(guess - real).sum() / real.sum() * 100)


def bias(guess, real):
    """每賣出 100 件，總數多猜（正）或少猜（負）幾件。"""
    return float((guess - real).sum() / real.sum() * 100)


def choose(past):
    """past 只到考試開始前。回傳最好的簡單規則、模型設定，和每種做法的成績。"""
    cuts = [past.days - DAYS * k for k in range(1, TUNE + 1)]
    then = {c: past.before(c) for c in cuts}
    who = {c: eligible(then[c]) for c in cuts}
    real = np.concatenate([past.units[who[c], c : c + DAYS].sum(1) for c in cuts])
    simple = {k: off(np.concatenate([f(then[c])[who[c]] for c in cuts]), real) for k, f in SIMPLE.items()}
    tried = []
    for i, setting in enumerate(SETTINGS):
        models = {c: fit(then[c], setting, max(ROUNDS)) for c in cuts}
        for n in ROUNDS:
            tried.append((off(np.concatenate([predict(models[c], then[c], setting, n)[who[c]] for c in cuts]), real), i, n))
    score, i, rounds = min(tried)
    rule = min(simple, key=lambda k: simple[k])
    return {
        "simple": rule,
        "setting": SETTINGS[i],
        "rounds": rounds,
        "tried": len(tried),
        "off": {k: round(v, 1) for k, v in {**simple, "model": score}.items()},
        "winner": "model" if score < simple[rule] else rule,
    }


@dataclass
class Margin:
    """備貨量＝預測乘上一個倍數。倍數看以前同樣大小的預測：要乘多少，才有九成的次數夠賣。"""

    edges: np.ndarray
    times: np.ndarray

    def stock(self, guess):
        base = np.maximum(guess, 1)
        return np.ceil(base * self.times[np.searchsorted(self.edges, base, "right")])


def margin(guess, real):
    base = np.maximum(guess, 1)
    edges = np.quantile(base, [0.25, 0.5, 0.75])
    size = np.searchsorted(edges, base, "right")
    return Margin(edges, np.array([np.quantile(real[size == k] / base[size == k], COVER) for k in range(4)]))


def stocked(stock, real):
    """夠賣的比例、每賣出 100 件剩下幾件、少了幾件。每 30 天重新算，不管上個月剩多少。"""
    share = lambda x: round(float(np.maximum(x, 0).sum() / real.sum() * 100), 1)
    return {"enough": round(float((stock >= real).mean() * 100), 1), "left": share(stock - real), "short": share(real - stock)}


def interval(diff, real, group, times=2000):
    """同一個商品會出現在好幾個月，所以整個商品一起重抽，不然誤差會估得太小。"""
    ids, pos = np.unique(group, return_inverse=True)
    d, r = np.bincount(pos, diff), np.bincount(pos, real)
    draw = np.random.default_rng(7).integers(0, len(ids), (times, len(ids)))
    return np.percentile(d[draw].sum(1) / r[draw].sum(1) * 100, [2.5, 97.5]).round(1).tolist()


def main():
    s, codes, names, first, undone = load()
    begin = s.days - DAYS * max(TEST)
    old = s.before(begin)
    began = time.time()
    chosen = choose(old)
    print(json.dumps(chosen, ensure_ascii=False, indent=1))
    if sys.argv[1:] == ["choose"]:
        return
    setting, rounds = chosen["setting"], chosen["rounds"]
    model = fit(old, setting, rounds)
    methods = {**SIMPLE, "model": lambda past: predict(model, past, setting, rounds)}

    def gather(cuts, make):
        """make(某天以前的紀錄) 給預測；答案另外拿，不會混進去。"""
        got = []
        for c in cuts:
            then = s.before(c)
            who = eligible(then)
            got.append((make(then)[who], s.units[who, c : c + DAYS].sum(1), who))
        return got

    margins = {}
    for name in (chosen["simple"], "model"):
        make = methods[name] if name != "model" else lambda past: predict(fit(past, setting, rounds), past, setting, rounds)
        got = gather([begin - DAYS * k for k in range(1, MARGIN + 1)], make)
        margins[name] = margin(*(np.concatenate([g[i] for g in got]) for i in (0, 1)))

    cuts = [s.days - DAYS * k for k in TEST]
    test = {name: gather(cuts, f) for name, f in methods.items()}
    real, who = (np.concatenate([g[i] for g in test["model"]]) for i in (1, 2))
    guess = {name: np.concatenate([g[0] for g in got]) for name, got in test.items()}
    day = lambda n: (first + timedelta(days=int(n))).isoformat()
    everything = [s.units[:, c : c + DAYS].sum() for c in cuts]
    best = chosen["simple"]
    out = {
        "days": DAYS,
        "windows": [[day(c), day(c + DAYS - 1)] for c in cuts],
        "undone": undone,
        "chosen": {**chosen, "features": len(FEATURES)},
        "products": [len(g[2]) for g in test["model"]],
        "n": len(real),
        "units": int(real.sum()),
        "covered": round(float(real.sum() / sum(everything) * 100), 1),
        "covered_by_window": [round(float(g[1].sum() / e * 100), 1) for g, e in zip(test["model"], everything, strict=True)],
        "methods": {
            name: {
                "off": round(off(guess[name], real), 1),
                "bias": round(bias(guess[name], real), 1),
                "off_by_window": [round(off(g, r), 1) for g, r, _ in got],
                "bias_by_window": [round(bias(g, r), 1) for g, r, _ in got],
            }
            for name, got in test.items()
        },
        "vs_simple": round(off(guess["model"], real) - off(guess[best], real), 1),
        "vs_simple_95": interval(np.abs(guess["model"] - real) - np.abs(guess[best] - real), real, who),
    }
    level = {name: m.stock(guess[name]) for name, m in margins.items()} | {"plus20": np.ceil(guess["last"] * EXTRA)}
    split = np.cumsum([len(g[1]) for g in test["model"]])[:-1]
    out["stock"] = {
        k: stocked(v, real) | {"enough_by_window": [stocked(a, b)["enough"] for a, b in zip(np.split(v, split), np.split(real, split), strict=True)]} for k, v in level.items()
    }
    out["times"] = {k: m.times.round(2).tolist() for k, m in margins.items()}
    gain = model.feature_importance("gain")
    out["importance"] = [[FEATURES[i], round(float(gain[i] / gain.sum()), 3)] for i in np.argsort(-gain)]
    out["seconds"] = round(time.time() - began, 1)
    # 看完成績才加的說明，沒有拿來改做法：最後一段開始前 90 天賣最多的 100 個商品，各猜到實際的幾成
    hot = np.argsort(-average(s.before(cuts[-1]))[test["model"][-1][2]])[:100]
    out["hot100"] = {name: round(float(got[-1][0][hot].sum() / got[-1][1][hot].sum() * 100), 1) for name, got in test.items()}
    save(OUT, json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))

    # 網頁：最後一個 30 天的每個商品，過去 12 段賣幾件、兩種做法當時的預測與備貨量、後來真的賣幾件
    c, (_, r, ids) = cuts[-1], test[best][-1]
    past = np.stack([window(s.before(c), DAYS * k) for k in range(12, 0, -1)], 1)[ids].astype(int).tolist()
    rows = [{"code": codes[i], "name": names[i], "past": p, "real": int(z)} for i, p, z in zip(ids, past, r, strict=True)]
    for name in (best, "model"):
        g = test[name][-1][0]
        for row, x, y in zip(rows, g, margins[name].stock(g), strict=True):
            row[name] = [round(float(x)), int(y)]
    rows.sort(key=lambda x: -sum(x["past"][-3:]))
    save_js(PAGE, "FORE", out | {"starts": [day(c - DAYS * k) for k in range(12, 0, -1)], "rows": rows})


if __name__ == "__main__":
    main()
