"""推薦下個月會買的商品：簡單規則跟機器學習比，看模型值不值得做。資料用網店銷售清理後的結果。
.venv/bin/python pipeline/recommend.py   先跑 pipeline/shop.py；結果存到 data/recommend.json 與 site/recommend-data.js"""

import json
import sqlite3
import time
from dataclasses import dataclass
from datetime import date

import lightgbm as lgb
import numpy as np
from fast import save, save_js
from shop import DB, ROOT

OUT, PAGE = ROOT / "data/recommend.json", ROOT / "site/recommend-data.js"
DAYS, TOP = 30, 10  # 看未來 30 天，推薦 10 個
TEST = (3, 2, 1)  # 最後三個 30 天只用來算成績
TUNE = 4  # 這一段決定模型要訓練幾輪；更早的才拿來訓練
FEATURES = [
    "買過幾次",
    "距上次幾天",
    "平均隔幾天買一次",
    "近 90 天買幾次",
    "去年同期買過",
    "相似商品分數",
    "近 30 天熱門度",
    "近 90 天熱門度",
    "去年同期熱門度",
    "商品回購率",
    "客戶來過幾天",
    "客戶距上次幾天",
    "客戶買過幾種",
    "單價",
    "單價跟客戶習慣的比",
]


@dataclass
class Sales:
    """每列是某客戶某天買了某商品（同一天買多次只算一次）。"""

    user: np.ndarray
    item: np.ndarray
    day: np.ndarray
    price: np.ndarray  # 每個商品的中位單價
    codes: list
    names: list
    users: int


def load(path=DB):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = db.execute("select customer, code, substr(at,1,10), price, description from line where kind='sale' and customer<>'' and qty>0 order by at").fetchall()
    db.close()
    users, items = sorted({r[0] for r in rows}), sorted({r[1] for r in rows})
    u, i = {x: n for n, x in enumerate(users)}, {x: n for n, x in enumerate(items)}
    first = min(date.fromisoformat(d) for d in {r[2] for r in rows})
    seen = sorted({(u[c], i[k], (date.fromisoformat(d) - first).days) for c, k, d, _, _ in rows})
    prices, names = [[] for _ in items], {}
    for _, k, _, p, name in rows:
        prices[i[k]].append(p)
        names[k] = name or names.get(k, k)
    a = np.array(seen)
    return Sales(a[:, 0], a[:, 1], a[:, 2], np.array([np.median(p) for p in prices], np.float32), items, [names[k] for k in items], len(users))


@dataclass
class View:
    """站在某一天往回看。這裡的每個數字都只用那一天以前的紀錄。"""

    active: np.ndarray
    count: np.ndarray
    last: np.ndarray
    first: np.ndarray
    recent: np.ndarray
    year_ago: np.ndarray
    similar: np.ndarray
    pop30: np.ndarray
    pop90: np.ndarray
    pop_year_ago: np.ndarray
    repeat: np.ndarray
    visits: np.ndarray
    truth: np.ndarray  # 答案：接下來 30 天真的買了什麼


def look(s, cut):
    shape = (s.users, len(s.codes))
    past = s.day < cut
    u, i, d = s.user[past], s.item[past], s.day[past]

    def table(mask):
        t = np.zeros(shape, np.float32)
        np.add.at(t, (u[mask], i[mask]), 1)
        return t

    count = table(np.ones(len(u), bool))
    last, first = np.full(shape, -1, np.int32), np.full(shape, 10**6, np.int32)
    np.maximum.at(last, (u, i), d)
    np.minimum.at(first, (u, i), d)
    year_ago = table((d >= cut - 365) & (d < cut - 365 + DAYS))
    had = (count > 0).astype(np.float32)
    both = had.T @ had
    size = np.sqrt(np.diag(both)) + 1e-9
    near = both / (size[:, None] * size[None]) * (both / (both + 5))  # 只一起出現過一兩次的不可靠，壓低
    np.fill_diagonal(near, 0)
    buyers = had.sum(0)
    visits = np.zeros((s.users, 2), np.float32)
    days = np.unique(np.stack([u, d], 1), axis=0)
    np.add.at(visits[:, 0], days[:, 0], 1)
    np.maximum.at(visits[:, 1], days[:, 0], days[:, 1])
    after = (s.day >= cut) & (s.day < cut + DAYS)
    truth = np.zeros(shape, bool)
    truth[s.user[after], s.item[after]] = True
    active = np.where(had.any(1) & truth.any(1))[0]  # 新客戶沒有紀錄可用；這 30 天沒來的客戶無法評分
    return View(
        active,
        count,
        last,
        first,
        table(d >= cut - 90),
        year_ago,
        had[active] @ near,
        table(d >= cut - 30).sum(0),
        table(d >= cut - 90).sum(0),
        year_ago.sum(0),
        (count >= 2).sum(0) / (buyers + 5),
        visits,
        truth,
    )


def popular(v, _cut):
    return np.tile(v.pop30, (len(v.active), 1))


def again(v, _cut):
    """買過幾次就排多前面，平手看熱門度。沒有任何模型。"""
    return v.count[v.active] + v.pop30 / (v.pop30.max() + 1) * 0.5


def similar(v, _cut):
    return v.similar + v.pop30 * 1e-9


def candidates(v):
    """全部商品都評分太多，先挑：買過的、最像的 100 個、最熱門的 100 個。"""
    keep = v.count[v.active] > 0
    rows = np.arange(len(v.active))[:, None]
    keep[rows, np.argpartition(-v.similar, 100, 1)[:, :100]] = True
    keep[:, np.argpartition(-v.pop30, 100)[:100]] = True
    return np.nonzero(keep)


def features(s, v, cut, row, item):
    user = v.active[row]
    n = v.count[user, item]
    had = n > 0
    since = np.where(had, cut - v.last[user, item], np.nan)
    gap = np.where(n > 1, (v.last[user, item] - v.first[user, item]) / np.maximum(n - 1, 1), np.nan)
    usual = np.array([np.median(s.price[v.count[x] > 0]) for x in v.active], np.float32)[row]
    kinds = (v.count[v.active] > 0).sum(1)[row]
    return np.stack(
        [
            n,
            since,
            gap,
            v.recent[user, item],
            v.year_ago[user, item],
            v.similar[row, item],
            v.pop30[item],
            v.pop90[item],
            v.pop_year_ago[item],
            v.repeat[item],
            v.visits[user, 0],
            cut - v.visits[user, 1],
            kinds,
            s.price[item],
            s.price[item] / (usual + 0.01),
        ],
        1,
    ).astype(np.float32)


def dataset(s, cut):
    v = look(s, cut)
    row, item = candidates(v)
    return features(s, v, cut, row, item), v.truth[v.active[row], item], np.bincount(row, minlength=len(v.active))


def training_days(end):
    """每一段都是「站在這一天，猜之後 30 天」，所以最晚只能站在 end 的 30 天前。"""
    return [end - DAYS * k for k in range(1, 8)]


def fit(s, end):
    """訓練排序模型。end 之後的紀錄完全不碰；最靠近 end 的一段只用來決定訓練幾輪。"""
    param = {
        "objective": "lambdarank",
        "metric": "ndcg",
        "eval_at": [TOP],
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_data_in_leaf": 200,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambdarank_truncation_level": 30,
        "seed": 7,
        "deterministic": True,
        "num_threads": 6,
        "verbose": -1,
    }
    cuts = training_days(end)
    parts = [dataset(s, c) for c in cuts]
    join = lambda p: lgb.Dataset(
        np.concatenate([x[0] for x in p]), np.concatenate([x[1] for x in p]), group=np.concatenate([x[2] for x in p]), feature_name=[f"f{i}" for i in range(len(FEATURES))]
    )
    train = join(parts[1:])
    model = lgb.train(param, train, 600, valid_sets=[lgb.Dataset(parts[0][0], parts[0][1], group=parts[0][2], reference=train)], callbacks=[lgb.early_stopping(40, verbose=False)])
    return lgb.train(param, join(parts), max(model.best_iteration, 20))


def learned(model, s):
    def score(v, cut):
        row, item = candidates(v)
        out = np.full((len(v.active), len(s.codes)), -np.inf)
        out[row, item] = model.predict(features(s, v, cut, row, item))
        return out

    return score


def best(score, k=TOP):
    return np.argsort(-score, 1, kind="stable")[:, :k]


def hits(v, score, new=False):
    """每位客戶：推薦的 10 個裡買了幾個。new 只看以前沒買過的商品。沒有新買的客戶不列入 new。"""
    truth, score = v.truth[v.active], score.copy()
    if new:
        old = v.count[v.active] > 0
        truth, score = truth & ~old, np.where(old, -np.inf, score)
    ok = truth.any(1)
    return np.take_along_axis(truth, best(score), 1).sum(1)[ok], v.active[ok]


def interval(diff, group, times=2000):
    """同一位客戶會出現在好幾個月，所以整位客戶一起重抽，不然誤差會估得太小。"""
    ids, pos = np.unique(group, return_inverse=True)
    total, n = np.bincount(pos, diff), np.bincount(pos)
    draw = np.random.default_rng(7).integers(0, len(ids), (times, len(ids)))
    return np.percentile(total[draw].sum(1) / n[draw].sum(1), [2.5, 97.5]).round(3).tolist()


def examples(s, v, top, count=3):
    """隨機抽幾位客戶（固定種子，不挑好看的），列出推薦了什麼、後來買了哪些。不放客戶編號。"""
    out = []
    for r in np.random.default_rng(7).choice(len(v.active), count, replace=False):
        u = v.active[r]
        out.append({"visits": int(v.visits[u, 0]), "kinds": int((v.count[u] > 0).sum()), "top": [[s.names[i], bool(v.count[u, i]), bool(v.truth[u, i])] for i in top[r]]})
    return out


def main():
    s = load()
    end = int(s.day.max()) + 1
    got = {}
    began = time.time()
    model = fit(s, end - DAYS * max(TEST))
    trained = time.time() - began
    methods = {"popular": popular, "again": again, "similar": similar, "model": learned(model, s)}
    speed, shown = {}, []
    for k in TEST:
        cut = end - DAYS * k
        v = look(s, cut)
        for name, f in methods.items():
            began = time.time()
            score = f(v, cut)
            top = best(score)
            speed[name] = (time.time() - began) / len(top) * 1000
            if name == "model":
                shown = examples(s, v, top)  # 留下最後一個月的
            for new in (False, True):
                got.setdefault((name, new), []).append(hits(v, score, new))
    out = {"days": DAYS, "top": TOP, "customers": s.users, "products": len(s.codes), "train_seconds": round(trained, 1), "rounds": model.num_trees(), "methods": {}}
    for new in (False, True):
        base = np.concatenate([h for h, _ in got[("again" if not new else "popular", new)]])
        for name in methods:
            if new and name == "again":
                continue  # 這個方法只會推買過的
            h, who = (np.concatenate(x) for x in zip(*got[(name, new)], strict=True))
            out["methods"].setdefault(name, {})["new" if new else "all"] = {
                "hits": round(float(h.mean()), 3),
                "any": round(float((h > 0).mean()), 3),
                "n": len(h),
                "by_month": [round(float(x.mean()), 3) for x, _ in got[(name, new)]],
                "vs_simple": round(float((h - base).mean()), 3),
                "vs_simple_95": interval(h - base, who),
            }
    for name in methods:
        out["methods"][name]["ms_per_customer"] = round(speed[name], 3)
    gain = model.feature_importance("gain")
    out["importance"] = [[FEATURES[i], round(float(gain[i] / gain.sum()), 3)] for i in np.argsort(-gain)]
    out["examples"] = shown
    text = json.dumps(out, ensure_ascii=False, indent=1)
    save(OUT, text)
    save_js(PAGE, "REC", out)
    print(text)


if __name__ == "__main__":
    main()
