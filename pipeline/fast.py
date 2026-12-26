"""讓一台電腦跑滿：把大檔切成完整的小塊，多個行程平行解析；寫檔一次到位。只用標準函式庫。"""

import json
import marshal
import os
import urllib.request
from multiprocessing import Pipe, Process
from pathlib import Path

WORKERS = min(4, os.cpu_count() or 1)
# 塊要小到放得進 CPU 快取。用 8 MB 時，行程越多反而越慢：大家在搶記憶體頻寬，不是缺 CPU。
SIZE, LIMIT = 64 << 10, 64 << 20


def blocks(f, sep, start, stop):
    """只讀 start 與 stop 之間，切在 sep 後面，所以每一塊都是完整的紀錄。記憶體只放一塊。
    f.read(n) 必須讀滿 n（zip 與一般檔案都是），各行程的切點才會相同。"""
    buf, started = b"", False
    while True:
        new = f.read(SIZE)
        buf += new
        if not started:
            i = buf.find(start)
            if i >= 0:
                buf, started = buf[i + len(start) :], True
        if started:
            end = buf.find(stop)
            if end >= 0:
                yield buf[:end]
                return
            cut = buf.rfind(sep)
            if cut >= 0:
                yield buf[: cut + len(sep)]
                buf = buf[cut + len(sep) :]
        if not new:
            raise ValueError("檔案不完整，找不到結尾")
        if len(buf) > LIMIT:
            raise ValueError("找不到切點，格式可能變了；停止，以免吃光記憶體")


def _work(conn, opener, args, marks, parse, extra, i, n):
    with opener(*args) as f:
        for k, block in enumerate(blocks(f, *marks)):
            if k % n == i:
                conn.send_bytes(marshal.dumps(parse(block, *extra)))
    conn.send_bytes(b"")


def parallel(opener, args, marks, parse, extra=()):
    """每個行程各自解壓整個檔案，只解析輪到自己的塊。解壓很快、解析很慢，這樣主行程不用搬原始資料。
    依檔案原本的順序交回結果；任何一個行程中途死掉就丟錯，不會少資料還繼續。"""
    pipes, procs = [], []
    for i in range(WORKERS):
        r, w = Pipe(duplex=False)
        p = Process(target=_work, args=(w, opener, args, marks, parse, extra, i, WORKERS), daemon=True)
        p.start()
        w.close()
        pipes.append(r)
        procs.append(p)
    try:
        k = 0
        while part := pipes[k % WORKERS].recv_bytes():
            yield marshal.loads(part)
            k += 1
    except EOFError:
        raise RuntimeError("解析的行程中途停止，沒有產生結果") from None
    finally:
        for p in procs:
            p.terminate()


def swap(tmp, path):
    """確定寫進磁碟後才換上，換上的動作不會只做一半。"""
    with open(tmp, "rb+") as f:
        os.fsync(f.fileno())
    os.replace(tmp, path)


def save_js(path, name, data):
    """網頁用的資料檔：window.名稱=JSON。跳脫 </ 以免提早結束 script。"""
    save(path, f"window.{name}=" + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))


def load_js(path):
    text = Path(path).read_text("utf-8")
    return json.loads(text[text.index("=") + 1 :])


def download(url, limit=2_000_000_000):
    with urllib.request.urlopen(url, timeout=600) as r:
        return r.read(limit)


def fetch(url, path, good, again=False):
    """下載原始資料。先存暫存檔，good(暫存檔) 說格式對才換上，錯誤頁不會被當成資料留下來。已經有檔案就不重抓，除非 again。"""
    path = Path(path)
    if path.exists() and not again:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(download(url))
    if not good(tmp):
        raise ValueError(f"下載到的不是預期的檔案：{url}")
    swap(tmp, path)


def save(path, text):
    """先寫暫存檔再換上。寫到一半被中止，原本的檔案還在。"""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    swap(tmp, path)
