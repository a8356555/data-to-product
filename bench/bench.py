"""量速度、記憶體、規模與中斷。python3 bench/bench.py  結果寫到 bench/results.json
記憶體是整組行程的實際用量（PSS）最高值，每 0.1 秒量一次。每次執行都用 systemd 限制在 4 GB，超過只會停掉測試本身。"""

import hashlib
import json
import os
import random
import re
import signal
import sqlite3
import statistics
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "data/work/bench"
AP, SHOP = ROOT / "data/raw/ap/bpic19.zip", ROOT / "data/raw/shop/shop.zip"
CAP = ["systemd-run", "--user", "--scope", "-q", "-p", "MemoryMax=4000M", "-p", "MemorySwapMax=0"]
sys.path.insert(0, str(ROOT / "pipeline"))
import fast  # noqa: E402
import payables  # noqa: E402


def tree(pid):
    out = [pid]
    for p in out:
        try:
            out += map(int, Path(f"/proc/{p}/task/{p}/children").read_text(encoding="utf-8").split())
        except OSError:
            pass
    return out


def run(name, raw):
    t = time.perf_counter()
    p = subprocess.Popen([*CAP, sys.executable, str(ROOT / "bench/one.py"), name, str(raw), str(WORK)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    peak = 0
    while p.poll() is None:
        total = 0
        for pid in tree(p.pid):
            try:
                total += sum(map(int, re.findall(r"^Pss:\s+(\d+)", Path(f"/proc/{pid}/smaps_rollup").read_text(encoding="utf-8"), re.M)))
            except OSError:  # 量到一半行程結束了
                pass
        peak = max(peak, total)
        time.sleep(0.1)
    return {"ok": p.returncode == 0, "seconds": round(time.perf_counter() - t, 1), "mb": peak // 1024}


def repeat(name, raw, times=3):
    r = [run(name, raw) for _ in range(times)]
    res = {"ok": all(x["ok"] for x in r), "seconds": statistics.median(x["seconds"] for x in r), "all": [x["seconds"] for x in r], "mb": max(x["mb"] for x in r)}
    print(name, Path(raw).name, res, flush=True)
    return res


def scaled(k):
    """把採購資料放大 k 倍：品項代號加前綴，所以是真的多出 k 倍的品項，不是重複。"""
    path = WORK / f"ap-{k}x.zip"
    if path.exists():
        return path
    with zipfile.ZipFile(path.with_suffix(".tmp"), "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z, z.open("BPIC19.jsonocel", "w", force_zip64=True) as f:
        f.write(b'{\r\n  "ocel:events": {\r\n')
        parts = list(fast.blocks(payables._open(AP), *payables.MARKS)) if k < 1 else None
        for i in range(max(1, int(k))):
            tag = b'"cID": "' + bytes([65 + i])
            prev = b""
            for b in parts[: int(len(parts) * k)] if parts else fast.blocks(payables._open(AP), *payables.MARKS):
                f.write(prev)
                prev = b.replace(b'"cID": "', tag)
            end = prev.rstrip()  # 最後一塊：去掉結尾，接下一份時補逗號
            if end.count(b"}") > end.count(b"{"):
                end = end[: end.rindex(b"}")].rstrip()
            f.write(end.rstrip(b",") + (b",\r\n" if i + 1 < k else b"\r\n  },\r\n  "))
        f.write(b'"ocel:objects": {}\r\n}')
    os.replace(path.with_suffix(".tmp"), path)
    return path


def content(path):
    h = hashlib.sha256()
    with sqlite3.connect(path) as db:
        for line in db.iterdump():
            h.update(line.encode())
    return h.hexdigest()


WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
from fast import save
from pathlib import Path
p, text = Path(sys.argv[2]), open(sys.argv[3], encoding="utf-8").read()
print("go", flush=True)
while True:
    save(p, text) if sys.argv[4] == "after" else p.write_text(text, encoding="utf-8")
"""


def interrupted(kind, times=100):
    """寫檔途中隨機強制中止，看檔案還能不能用。"""
    src, dst, bad, rnd = ROOT / "site/shop-data.js", WORK / f"cut-{kind}.js", 0, random.Random(1)
    good = hashlib.sha256(src.read_bytes()).hexdigest()
    for _ in range(times):
        p = subprocess.Popen([sys.executable, "-c", WRITER, str(ROOT / "pipeline"), str(dst), str(src), kind], stdout=subprocess.PIPE)
        if not p.stdout or not p.stdout.readline():
            raise RuntimeError("寫檔的行程沒有開始")
        time.sleep(0.05 + rnd.random() * 0.05)
        p.send_signal(signal.SIGKILL)
        p.wait()
        bad += hashlib.sha256(dst.read_bytes()).hexdigest() != good
    print("中斷", kind, bad, "/", times, flush=True)
    return {"broken": bad, "times": times}


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    res = {
        "date": time.strftime("%Y-%m-%d"),
        "python": sys.version.split()[0],
        "cpu": re.findall(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text(encoding="utf-8"))[0],
        "workers": fast.WORKERS,
    }
    res["payables"] = {"before": repeat("before_payables", AP), "after": repeat("payables", AP)}
    res["shop"] = {"before": repeat("before_shop", SHOP), "after": repeat("shop", SHOP)}
    for n in ("payables", "shop"):
        res[n]["same_output"] = (WORK / f"before_{n}.js").read_bytes() == (WORK / f"{n}.js").read_bytes()
        res[n]["same_database"] = content(WORK / f"before_{n}.db") == content(WORK / f"{n}.db")
    res["steps"] = {k: repeat(k, AP) for k in ("unzip", "old_parse", "parse:8192:4", "parse:8192:8", "parse:64:1", "parse:64:2", "parse:64:4", "parse:64:8")}
    res["whole_json"] = repeat("whole_json", AP, 1)
    res["scale"] = {str(k): {"before": repeat("before_payables", scaled(k), 1), "after": repeat("payables", scaled(k))} for k in (0.5, 2, 4)}
    res["interrupted"] = {k: interrupted(k) for k in ("before", "after")}
    fast.save(ROOT / "bench/results.json", json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
