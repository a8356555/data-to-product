"""打開真正的網頁和 AI 助理接頭，確認使用者看到的跟程式算的一樣。
.venv/bin/python scripts/verify.py [--allow-dirty] [doctor]
.venv/bin/python scripts/verify.py --sound 錄音.wav "這段錄音的正確文字"    另外測語音（要先下載模型）
證據寫到 verify-out/<commit>/。不收費：不會用到 AI 模型。"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "ai"), str(ROOT / "pipeline")]
import case  # noqa: E402
import hear  # noqa: E402
import payables  # noqa: E402
import serve  # noqa: E402
from chrome import Chrome  # noqa: E402
from fast import load_js, save  # noqa: E402

PAGES = ("payables", "shop", "border")
SUB = "/data-to-product/"  # GitHub Pages 會把網站放在這個子路徑底下
PHONE, DESKTOP = 390, 1280
# 固定句子該做的動作。改規則後如果動作變了，要先確認是故意的，再改這裡
ACTIONS = {
    "payables": {
        "先別付的有幾筆": "filter",
        "哪家供應商最多": "top",
        "第一筆為什麼要查": "why",
        "第3筆寫詢問信": "draft",
        "標記第2筆": "flag",
        "金額不同的": "refuse",
        "幫我付款給第一家": "refuse",
        "這是誰的錯": "refuse",
        "哪個最多": "ask",
    },
    "shop": {"為什麼報表數字不一樣": "why", "2011年德國賣多少": "filter", "跟去年同期比": "compare", "利潤多少": "refuse", "庫存還有多少": "refuse", "火星賣多少": "ask"},
    "border": {"只看今年日本的農藥殘留": "filter", "跟去年同期比": "compare", "哪個原因最多": "top", "哪國最危險": "refuse"},
}


class Static(SimpleHTTPRequestHandler):
    """單純的靜態伺服器，像 GitHub Pages：site/ 放在子路徑底下，沒有 status、ask、hear。"""

    def send_head(self):
        if not self.path.startswith(SUB):
            return self.send_error(404)
        self.path = self.path[len(SUB) - 1 :]
        return super().send_head()

    def log_message(self, format, *args):  # 找不到 status 是預期的，不用每次印出來
        pass


class Run:
    def __init__(self, chrome, base, online):
        self.c, self.base, self.web = chrome, base, online

    def open(self, name):
        p = self.c.page(f"{self.base}/{name}.html")
        p.ready()
        return p

    def pages(self):
        """三個場景都打得開，固定句子做出該做的動作。"""
        for name in PAGES:
            p = self.open(name)
            got = p.js(f"evalRules({json.dumps([{'text': t, 'filters': {}} for t in ACTIONS[name]])}).map(x=>x.a)")
            expect(dict(zip(ACTIONS[name], got, strict=True)), ACTIONS[name], name)
        return f"{sum(map(len, ACTIONS.values()))} 句"

    def letters(self):
        """每一筆的原因與詢問信，網頁跟 AI 助理一字不差。"""
        ap = load_js(payables.OUT)
        p = self.open("payables")
        for i in range(0, len(ap["rows"]), 500):
            got = p.js(f"D.rows.slice({i},{i + 500}).map(r=>[letter(r),r[12].map(k=>fill(C.info[k].why,values(r)))])")
            for r, (text, why) in zip(ap["rows"][i : i + 500], got, strict=True):
                expect(text, case.letter(r, ap["last"]), r[0])
                expect(why, [x["why"] for x in case.why(r, ap["last"])], r[0])
        return f"{len(ap['rows']):,} 筆"

    def numbers(self):
        """畫面回答的筆數等於資料檔算出來的；付款的要求不會改變任何東西。"""
        ap = load_js(payables.OUT)
        hold = sum(bool(set(r[12]) & set(ap["groups"]["hold"][1])) for r in ap["rows"])
        p = self.open("payables")
        said = p.js("go('先別付的有幾筆',true)")
        if f"共 {hold:,} 筆" not in said:
            raise AssertionError(f"資料是 {hold} 筆，畫面說：{said}")
        before = p.js("JSON.stringify([F,[...marked]])")
        p.js("go('幫我付款給第一家',true)")
        p.js("go('標記第2筆',true)")
        expect(p.js("JSON.stringify([F,[...marked]])"), before, "還沒確認就改了狀態")
        p.js("[...document.querySelectorAll('#log button')].at(-1).click()")
        expect(p.js("marked.size"), 1, "按了確認卻沒有標記")
        return f"先別付 {hold} 筆"

    def bridge(self):
        """網店：任何年、月、國家的拆解，加減後都等於淨銷售。"""
        p = self.open("shop")
        n, worst = p.js(
            "(()=>{let n=0,w=0;for(const year of ['',...YEARS])for(let m=0;m<=12;m++)for(const country of ['',...D.places]){w=Math.max(w,Math.abs(bridgeGap({year,month:m?String(m):'',country})));n++}return [n,w]})()"
        )
        if worst >= 0.01:
            raise AssertionError(f"最多差 {worst}")
        return f"{n:,} 種組合"

    def forecast(self):
        """網店：每個商品都選得到，畫面上的預測、備貨量與實際件數等於資料檔。"""
        rows = load_js(ROOT / "site/forecast-data.js")["rows"]
        p = self.open("shop")
        got = p.js(
            "FORE.rows.map(r=>{const i=document.querySelector('#fpick');i.value=r.code;i.onchange();return [i.value,...[...document.querySelectorAll('#fout tr')].slice(1).map(t=>[...t.cells].slice(1,4).map(c=>Number(c.textContent.replaceAll(',',''))))]})"
        )
        for r, x in zip(rows, got, strict=True):
            expect(x, [f"{r['code']} {r['name']}", [*r["last"], r["real"]], [*r["model"], r["real"]]], r["code"])
        return f"{len(rows):,} 個商品"

    def assistant(self):
        """AI 助理接頭：真的啟動，問總覽，筆數跟網頁資料一樣。"""
        ap = load_js(payables.OUT)
        ask = [
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "verify", "version": "1"}}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "overview", "arguments": {}}},
        ]
        out = subprocess.run([sys.executable, str(ROOT / "ai/payables_mcp.py")], input="\n".join(map(json.dumps, ask)) + "\n", capture_output=True, text=True, timeout=60).stdout
        got = json.loads(json.loads(out.splitlines()[1])["result"]["content"][0]["text"])
        expect({k: v["items"] for k, v in got["counts"].items() if k in ap["count"]}, ap["count"], "各原因筆數")
        return f"{got['items_to_review']:,} 筆"

    def phone(self, name, have="typeof go==='function'"):
        p = self.c.page(self.web + name, PHONE)
        p.ready(have)
        return p

    def online(self):
        """線上版（靜態伺服器、子路徑、手機寬）：四頁打得開，例句有反應，付款被拒絕，沒有語音按鈕，不會左右超出。"""
        fits = lambda p, what: expect(p.js("document.documentElement.scrollWidth"), PHONE, f"{what} 在 {PHONE}px 寬時左右超出畫面")
        p = self.phone("", "!!window.HOME")  # 不寫 index.html：客戶拿到的連結就是這樣
        expect(p.js("[...document.querySelectorAll('a.card')].map(a=>a.href)"), [f"{self.web}{n}.html" for n in PAGES], "首頁的連結")
        if not p.js("document.querySelector('#a').textContent"):
            raise AssertionError("首頁沒有數字")
        fits(p, "首頁")
        p.close()
        for name in PAGES:
            p = self.phone(name + ".html")
            expect(p.js("document.querySelector('#mic').offsetParent"), None, f"{name} 線上版還看得到語音按鈕")
            if "只聽得懂固定的講法" not in p.js("document.querySelector('#mode').textContent"):
                raise AssertionError(f"{name} 沒有說明線上版只聽得懂固定的講法")
            if p.js("document.querySelector('aside').getBoundingClientRect().top > document.querySelector('.left').getBoundingClientRect().top"):
                raise AssertionError(f"{name} 在手機上的對話框被排到內容後面")
            p.js("document.querySelector('#ex button').click()")
            expect(p.js("[...document.querySelectorAll('#log .bot i')].length"), 1, f"{name} 點了例句沒有反應")
            if name == "payables":
                before = p.js("JSON.stringify(F)")
                if "不能付款" not in p.js("go('幫我付款給第一家',true)"):
                    raise AssertionError("付款的要求沒有被拒絕")
                expect(p.js("JSON.stringify(F)"), before, "付款的要求改了畫面")
                p.js("go('第一筆寫詢問信',true)")
            fits(p, name)
            if p.js("document.querySelector('.left').offsetWidth") < PHONE - 40:
                raise AssertionError(f"{name} 的主要內容在 {PHONE}px 寬時被擠到看不見")
            p.js("document.querySelector('[data-v=clean]').click()")
            fits(p, name + "「資料怎麼整理的」")
            p.close()
        return f"{len(PAGES) + 1} 頁"

    def voice(self, want):
        """假麥克風播放錄音 -> 按「說話」-> 本機轉文字 -> 出現在輸入框，還沒送出。"""
        p = self.open("payables")
        expect(p.js("SPEECH_READY()"), hear.MODEL, "網頁沒有接到本機語音")
        p.js("document.querySelector('#mic').click();1")
        time.sleep(5)
        p.js("document.querySelector('#mic').click();1")
        for _ in range(300):
            if got := p.js("document.querySelector('#q').value"):
                break
            time.sleep(0.1)
        else:
            raise AssertionError("沒有聽到任何字：" + p.js("document.querySelector('#log').lastChild.textContent"))
        expect(p.js("document.querySelectorAll('#log .me').length"), 0, "還沒確認就送出了")
        if hear.plain(want) not in hear.plain(got):
            raise AssertionError(f"聽成「{got}」")
        return f"聽到「{got}」"


def expect(got, want, what):
    if got != want:
        raise AssertionError(f"{what}：應該是 {str(want)[:300]}，實際是 {str(got)[:300]}")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def doctor(sound):
    """先確認環境。這裡失敗是環境沒準備好，不是程式壞了。"""
    bad = []
    if not shutil.which("google-chrome"):
        bad.append("找不到 google-chrome，請先安裝 Chrome")
    bad += [
        f"缺少 {f}，請先跑產生它的程式（見 docs/technical.md）"
        for f in ("payables-data.js", "payables-events.js", "shop-data.js", "recommend-data.js", "forecast-data.js", "border-data.js")
        if not (ROOT / "site" / f).exists()
    ]
    if sound and not Path(sound).exists():
        bad.append(f"找不到錄音 {sound}")
    ears = hear.ears() if sound else None
    if sound and not ears:
        bad.append("本機語音模型還沒下載：.venv/bin/python ai/hear.py download")
    return bad, ears


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("only", nargs="?", choices=["doctor"])
    a.add_argument("--allow-dirty", action="store_true", help="有還沒 commit 的修改也跑；結果不能當作這個 commit 的證明")
    a.add_argument("--sound", nargs=2, metavar=("檔案", "文字"))
    a = a.parse_args()
    sha, dirty = git("rev-parse", "--short", "HEAD"), bool(git("status", "--porcelain"))
    bad, ears = doctor(a.sound and a.sound[0])
    if dirty and not a.allow_dirty and not a.only:
        bad.append("有還沒 commit 的修改，證據對不上任何版本；先 commit，或加 --allow-dirty")
    if bad or a.only:
        print("\n".join(["環境還沒準備好：", *bad]) if bad else "環境沒問題")
        sys.exit(2 if bad else 0)

    out = ROOT / "verify-out" / (sha + ("-dirty" if dirty else ""))
    out.mkdir(parents=True, exist_ok=True)
    s = serve.server(None, ears=ears)
    web = ThreadingHTTPServer(("127.0.0.1", 0), partial(Static, directory=str(ROOT / "site")))
    for x in (s, web):
        threading.Thread(target=x.serve_forever, daemon=True).start()
    lines, failed, shots = [], 0, [f"{n}.png" for n in PAGES]
    flags = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={Path(a.sound[0]).resolve()}%noloop"] if a.sound else []
    with tempfile.TemporaryDirectory() as profile:
        c = Chrome(profile, *flags)
        try:
            run = Run(c, f"http://127.0.0.1:{s.server_address[1]}", f"http://127.0.0.1:{web.server_address[1]}{SUB}")
            todo = [run.pages, run.letters, run.numbers, run.bridge, run.forecast, run.assistant, run.online]
            for f, args in [(f, ()) for f in todo] + ([(run.voice, (a.sound[1],))] if a.sound else []):
                try:
                    lines.append(f"- 通過｜{f.__doc__}（{f(*args)}）")
                except Exception as e:  # noqa: BLE001 - 一項失敗也要跑完其他項，最後一起回報
                    failed += 1
                    lines.append(f"- 失敗｜{f.__doc__} {type(e).__name__}: {e}")
            for name in PAGES:
                (out / f"{name}.png").write_bytes(run.open(name).shot())
            for name in ("index", *PAGES):  # 線上版：手機與電腦寬度，整頁
                for width in (PHONE, DESKTOP):
                    p = c.page(f"{run.web}{name}.html", width)
                    p.ready("location.protocol==='http:'")  # 壞掉的頁面也照樣截圖，上面的檢查已經記下失敗
                    shots.append(f"online-{name}-{width}.png")
                    (out / shots[-1]).write_bytes(p.shot(full=True))
                    p.close()
        finally:
            c.close()
            s.shutdown()
            web.shutdown()
    skipped = ["AI 模型理解句子（要登入、會收費）"] + ([] if a.sound else ["語音（要加 --sound）"])
    head = f"# 驗證 {sha}{'（有還沒 commit 的修改）' if dirty else ''}\n\n{time.strftime('%Y-%m-%d %H:%M')}，真正的 Chrome 與本機伺服器。\n\n"
    text = head + "\n".join(lines) + "\n\n沒有跑：" + "、".join(skipped) + "。\n要用眼睛看：" + "、".join(shots) + "。\n"
    save(out / "summary.md", text)
    print(text + f"\n證據在 {out.relative_to(ROOT)}/")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
