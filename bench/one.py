"""跑一次管線，寫到暫存位置，不動網頁資料。由 bench.py 呼叫：one.py 模組 輸入檔 輸出資料夾"""

import importlib
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if __name__ == "__main__":
    name, raw, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if name == "whole_json":  # 對照：最直覺的寫法，整份載入
        import json
        import zipfile

        with zipfile.ZipFile(raw).open("BPIC19.jsonocel") as f:
            print(len(json.load(f)["ocel:events"]))
        sys.exit()
    sys.path[:0] = [str(ROOT / "bench"), str(ROOT / "pipeline")]
    if name.startswith("parse:"):  # 只量讀檔與解析：parse:每塊KB:行程數
        import multiprocessing

        import fast
        import payables

        fast.Process = multiprocessing.get_context("fork").Process  # 讓子行程沿用這裡改的設定
        fast.SIZE, fast.WORKERS = int(name.split(":")[1]) << 10, int(name.split(":")[2])
        print(sum(map(len, fast.parallel(payables._open, (raw,), payables.MARKS, payables._parse))))
        sys.exit()
    if name == "unzip":
        import payables

        with payables._open(raw) as f:
            while f.read(1 << 16):
                pass
        sys.exit()
    if name == "old_parse":
        import before_payables

        before_payables.RAW = raw
        print(sum(1 for _ in before_payables.events()))
        sys.exit()
    m: Any = importlib.import_module(name)
    m.RAW, m.DB, m.OUT = raw, out / f"{name}.db", out / f"{name}.js"
    m.main()
