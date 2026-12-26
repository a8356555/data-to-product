"""舊系統沒有匯出功能時的備案：讓 AI 助理看畫面、點選、打字，把資料抄出來。
只能操作 site/legacy.html 這個模擬系統。按到付款、作廢這類按鈕會被程式擋下，不是靠 AI 自律。
畫面逐張存到 data/work/screen/。需要 Chrome。"""
import atexit
import base64
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "video"))
import mcp_stdio as mcp  # noqa: E402
from mcp_stdio import Refused  # noqa: E402
from record import Chrome  # noqa: E402

W, H = 960, 600
SAFE = re.compile(r"^(查詢|上一頁|下一頁|明細|關閉)$")  # 只有這些按鈕可以按；沒列到的一律擋下
SHOTS = ROOT / "data/work/screen"
page, steps = None, 0


def start():
    global page
    if not page:
        SHOTS.mkdir(parents=True, exist_ok=True)
        for f in SHOTS.glob("*.png"):
            f.unlink()
        c = Chrome(ROOT / "data/work/chrome-screen")
        atexit.register(lambda: (c.call("Browser.close"), c.proc.wait(10)))
        page = c.page((ROOT / "site/legacy.html").as_uri())
        c.call("Emulation.setDeviceMetricsOverride", page.s, width=W, height=H, deviceScaleFactor=1, mobile=False)
        page.js("new Promise(r=>document.readyState==='complete'?r(1):addEventListener('load',()=>r(1)))")
    return page


def look(did="目前畫面"):
    global steps
    png = start().shot()
    steps += 1
    (SHOTS / f"{steps:03d}.png").write_bytes(png)
    return [mcp.text(did), {"type": "image", "data": base64.b64encode(png).decode(), "mimeType": "image/png"}]


def click(x, y):
    p = start()
    if not (0 <= x < W and 0 <= y < H):
        raise Refused(f"座標要在 {W}x{H} 之內")
    name = p.js(f"(document.elementFromPoint({x},{y})?.closest('button')||{{}}).textContent||''")
    if name and not SAFE.match(name):
        raise Refused(f"「{name}」要由人來按，已擋下。")
    for kind in ("mousePressed", "mouseReleased"):
        p.c.call("Input.dispatchMouseEvent", p.s, type=kind, x=x, y=y, button="left", clickCount=1)
    return look(f"按了 ({x}, {y})" + (f"「{name}」" if name else ""))


def search(text):
    p = start()
    if not re.fullmatch(r"[0-9-]{0,20}", text):
        raise Refused("只能輸入採購單號")
    p.js("(()=>{const q=document.querySelector('#q');q.focus();q.select()})()")
    p.c.call("Input.insertText", p.s, text=text) if text else p.js("document.querySelector('#q').value=''")
    for kind in ("rawKeyDown", "keyUp"):
        p.c.call("Input.dispatchKeyEvent", p.s, type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13)
    return look(f"在採購單號輸入「{text}」並按 Enter")


XY = {"x": {"type": "integer", "description": f"左到右 0 到 {W - 1}"}, "y": {"type": "integer", "description": f"上到下 0 到 {H - 1}"}}
TOOLS = {
    "look": ("看目前畫面", {}, [], look, True),
    "click": ("點畫面上的一個位置，回傳點完的畫面", XY, ["x", "y"], click, False),
    "search": ("在採購單號欄位輸入並查詢，回傳查詢後的畫面", {"text": {"type": "string", "description": "採購單號或其中一段；空字串代表全部"}}, ["text"], search, False),
}

if __name__ == "__main__":
    mcp.serve("legacy-screen", "操作一個沒有匯出功能的舊系統。只讀資料；看不清楚就說看不清楚，不要猜。", TOOLS)
