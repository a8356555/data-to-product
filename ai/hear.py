"""在這台電腦上把語音變成文字，聲音不會離開電腦。用開源的 Whisper 模型，只用 CPU。
.venv/bin/python ai/hear.py download        下載模型（約 0.5 GB，只要一次）
.venv/bin/python ai/hear.py eval 資料夾     量聽對多少。資料夾裡放錄音和 lines.json：{"01.wav": "這句話的正確文字"}"""

import io
import json
import re
import sys
import time
from pathlib import Path
from threading import Lock

MODEL = "small"
# 給模型看的例句：讓它輸出繁體字，並認得帳款的用詞
HINT = "以下是查帳款和銷售的句子：哪些發票先別付？列出包裝材料的待查品項。第一筆為什麼要查？幫我寫詢問信。供應商、採購單、收貨、退貨。"


class Ears:
    def __init__(self, name=MODEL):
        from faster_whisper import WhisperModel

        self.lock = Lock()
        self.model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=6, local_files_only=True)

    def hear(self, sound: bytes) -> str:
        """讀不懂的聲音檔丟 ValueError。一次只聽一段，避免同時跑兩份吃光記憶體。"""
        from av.error import FFmpegError

        try:
            with self.lock:
                parts, _ = self.model.transcribe(io.BytesIO(sound), language="zh", initial_prompt=HINT, beam_size=5, vad_filter=True, condition_on_previous_text=False)
                return "".join(p.text for p in parts).strip()
        except (FFmpegError, IndexError) as e:
            raise ValueError("不是能讀的聲音檔") from e


def ears():
    """模型還沒下載或沒裝套件時回傳 None，網頁會改用瀏覽器內建的語音。"""
    try:
        return Ears()
    except (ImportError, FileNotFoundError, ValueError, OSError) as e:
        print("本機語音目前不能用：", type(e).__name__, file=sys.stderr)
        return None


def plain(text):
    """只比字，不比標點、空白和大小寫。"""
    return re.sub(r"[\W_]", "", text).lower()


def distance(a, b):
    """把 a 改成 b 最少要改幾個字。"""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row, old = [i], row
        for j, y in enumerate(b, 1):
            row.append(min(row[-1] + 1, old[j] + 1, old[j - 1] + (x != y)))
    return row[-1]


def evaluate(folder, name=MODEL):
    lines = json.loads((folder / "lines.json").read_text("utf-8"))
    began = time.time()
    e = Ears(name)
    loaded, rows = time.time() - began, []
    for f, want in lines.items():
        began = time.time()
        got = e.hear((folder / f).read_bytes())
        rows.append({"file": f, "want": want, "got": got, "seconds": round(time.time() - began, 2), "wrong": distance(plain(want), plain(got)), "length": len(plain(want))})
    sec = sorted(r["seconds"] for r in rows)
    return {
        "model": name,
        "load_seconds": round(loaded, 1),
        "sentences": len(rows),
        "exact": sum(r["wrong"] == 0 for r in rows),
        "wrong_characters": sum(r["wrong"] for r in rows),
        "characters": sum(r["length"] for r in rows),
        "median_seconds": sec[len(sec) // 2],
        "rows": rows,
    }


if __name__ == "__main__":
    name = sys.argv[3] if len(sys.argv) > 3 else MODEL
    if sys.argv[1:2] == ["download"]:
        from faster_whisper import download_model

        print("模型存在", download_model(sys.argv[2] if len(sys.argv) > 2 else MODEL))
    elif sys.argv[1:2] == ["eval"]:
        print(json.dumps(evaluate(Path(sys.argv[2]), name), ensure_ascii=False, indent=1))
    else:
        sys.exit(__doc__)
