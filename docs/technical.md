# 技術說明

專案介紹見 [README](../README.md)，速度與穩定性見 [performance.md](performance.md)。以下路徑都從專案根目錄算起。

| 場景 | 問題 | 頁面 | 清洗程式 |
|---|---|---|---|
| 應付帳款 | 哪些發票先別付？ | `site/payables.html` | `pipeline/payables.py`、`fake_invoices.py` |
| 網店銷售 | 扣掉退貨取消，實際賣多少？ | `site/shop.html` | `pipeline/shop.py` |
| 檢驗紀錄 | 照片、PDF、表格對得起來嗎？ | `site/border.html` | `pipeline/run.py`、`photos.py`、`reports.py` |

三頁共用 `site/common.js`（畫圖、表格、對話框）；各場景的清洗規則與問句規則各自獨立。

## 用一句話操作

句子先變成「已登記的動作」，再由網頁執行並計算。AI 模型只選動作和篩選，它寫的文字不會顯示，也碰不到數字。

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
.venv/bin/python ai/serve.py                     # 打開 http://127.0.0.1:8010/
.venv/bin/python -m unittest discover -s ai      # 用假回覆測程式接法，免費
.venv/bin/python ai/evaluate.py rules            # 固定規則的正確率，免費
.venv/bin/python ai/evaluate.py model            # AI 模型的正確率，會收費
.venv/bin/python video/record.py                 # 重錄三支影片到 video/out/；登入後會用模型，會收費
```

- 沒登入，或直接打開 `site/index.html` 時，改用固定規則，畫面會寫明是哪一種。
- 送給模型的只有：句子、目前的篩選、動作說明和選項清單（國家、原因、類別等）。不送明細資料。
- 動作清單在 `ai/scenes.py`。伺服器只聽本機，每次啟動最多問 200 句。模型用 `claude-opus-5-6`，資料會在 Anthropic 保留 30 天。
- 測試句 75 句（`ai/sentences.json`），由另一個沒看過規則與提示的 AI 代理出題，不是真實客戶的句子。固定規則答對 14／75；沒答對的 61 句裡，57 句是反問、拒絕或沒結果，4 句做了別的動作（2026-12-25）。其中「寫封信去催廠商補發票」原本的標準答案是拒絕，加了草稿功能後改成寫草稿，所以比之前多對 1 句。AI 模型還沒量。

## 追查原因、詢問信、AI 助理與舊系統畫面

```bash
python3 pipeline/case.py                         # 每筆待查品項的時間順序（先跑 pipeline/payables.py）
claude mcp add payables -- python3 "$PWD/ai/payables_mcp.py"   # 接到 Claude Code；其他支援 MCP 的助理用同一個指令啟動
.venv/bin/python ai/try_assistant.py             # 用真的助理問 5 題、抄 5 筆畫面，由程式對答案；會用到 Claude 額度
```

- 原因說明與信件文字只寫在 `pipeline/case.py`，網頁與 MCP 共用。6,120 筆草稿逐筆比對，兩邊完全相同（2026-12-25）。信是範本填入數字，不是 AI 寫的。
- `ai/payables_mcp.py`：5 個工具，全部只能查詢或產生草稿。只在本機執行，沒有登入與權限控管；給公司用之前要補上，並加查詢紀錄。
- 接上後，助理查到的明細會送到那家 AI 公司。這裡是公開資料；換成公司資料前要先確認能不能送。
- 實測（2026-12-25，Claude Code，`claude-opus-5-6`，最後一版跑 1 次）：5 題都對，每題 3.6 到 6.3 秒，牌價合計約 US$0.14。
- `ai/screen_mcp.py`：操作 `site/legacy.html` 這個模擬舊系統。抄 5 筆、35 欄全對，24 秒、14 個動作，牌價約 US$0.17。畫面是自己做的，字清楚、版面單純，不能當真實系統的正確率。只有「查詢、上一頁、下一頁、明細、關閉」可以按；用在真實系統時，應該另外使用只能查詢的帳號。

## 應付帳款與網店

```bash
python3 pipeline/payables.py                    # 三方核對
.venv/bin/python pipeline/fake_invoices.py      # 60 張模擬發票，量辨識與核對
python3 pipeline/shop.py                        # 從直接加總拆到淨銷售
python3 pipeline/home.py                        # 首頁數字，取自各場景產出
```

資料來源（皆 CC BY 4.0，需註明出處）：
- BPI Challenge 2019，van Dongen，https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1 ，使用 Khayatbashi、Hartig、Jalali 轉換的 OCEL 版。
- Online Retail II，Chen，https://archive.ics.uci.edu/dataset/502/online+retail+ii 。

已量測（2026-12-25）：
- 應付帳款：1,595,923 筆事件、251,734 個品項，與官方說明一致。6,120 個品項要查，其中 566 個已付款但查無收貨。標出來代表要查，不代表帳有錯。
- 只比對收貨與發票各一筆、沒取消的 195,241 個品項；分批或有取消的 15,129 個無法自動比，因為資料說明不足以確定金額是單次還是累計。
- 模擬發票 60 張：單號與金額全讀對，改過金額的 15 張全抓到。版面是自己畫的，比真實發票簡單，不能當真實正確率。
- 網店的差異拆解：2,288 種年、月、國家組合，由上往下加減都等於淨銷售。
- 網店：1,067,371 列，每列只歸一類，各類加總等於直接加總。兩張工作表重複 1,088 張發票，逐列比對內容相同，多算 £377,488。
- 兩頁各跑約 22 句操作測試（網址加 `#test`），抽查的件數與金額都另用 SQL 核對一致。

以下是檢驗紀錄場景。

## 重新執行

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt   # 只有前兩支辨識程式需要；另需系統的 poppler（pdftotext、pdftoppm）
python3 pipeline/run.py --fetch            # 抓最新開放資料、清洗、檢查、產生網頁資料
.venv/bin/python pipeline/photos.py 50     # 隨機抽 50 張照片，辨識結果原樣存起來；重跑只補沒做過的
.venv/bin/python pipeline/reports.py       # 年報 PDF -> 各國檢驗批數、當年公告清單
python3 pipeline/planted_errors.py         # 在副本埋 60 個錯，量抓到幾個
python3 pipeline/run.py                    # 把上面的結果合併進網頁
```

辨識結果存在 `data/raw/ocr.json` 與 `data/raw/pdf/ocr.json`（文字、信心、位置）。改抽取規則不用重新辨識照片。

## 資料來源
- 開放資料 https://data.gov.tw/dataset/6133 （政府資料開放授權條款第 1 版）。
- 年報 https://www.fda.gov.tw/tc/siteList.aspx?sid=3370 的 112、113、114 年度「輸入食品管理暨輸入查驗統計年報」。
- 照片在食藥署網站，網頁只連回原站。縮圖只留在本機 `data/`，不進 git。
- 食藥署網站開放宣告為政府資料開放授權條款第 1 版，需註明出處；個別照片裡的商標與包裝不在內。公開照片前要再確認。

## 已量測（2026-12-24 的開放資料；2026-12-25 執行）
- 開放資料：進 2715 筆、出 2715 筆，42 筆標成待複查。埋 60 個模擬錯誤，抓到 58、漏掉 2、誤報 0。
- 檢出值解析：抽 100 筆，97 筆正確。由 Claude 逐筆核對，尚未由人確認。
- 對帳：年報附表的公告清單與開放資料，依產地＋品名逐筆比對，2023 年 710／710、2024 年 835／835 一致。
- PDF 表格辨識：把 2023、2024 年有文字的表格也當圖片辨識，與原文字比對 414 格。第一次 413 格正確；關掉自動轉向後 414 格正確。修正是看著同樣幾頁做的，不代表其他版面。
- 2025 年報抽不出文字，25 列由辨識讀出，各列與總計的加總驗算都通過。
- 照片：隨機抽 50 張，1 張來源網站回傳網頁而非圖片；49 張中 25 張有檢驗標籤。25 個案號與原圖核對全對（由 Claude 看圖核對，尚未由人確認）。每張辨識約 1.6 秒，只用 CPU。
- 25 張有標籤的照片中，22 張的年份與品名和表格一致，3 張標出來待人看：1 張案號年份不同，1 張品名被拆成兩段，1 張有一個字讀錯。

## 還沒做
- 網頁上的 AI 模型程式接好了，但還沒用真的模型跑過；目前影片裡是固定規則，也還沒有追查原因與詢問信。
- 語音用瀏覽器內建功能，還沒用真人聲音測過；聲音會送到瀏覽器廠商。
- 2715 張照片只讀了 50 張。2025 年報附表的公告清單還沒對帳。
- 年報頁碼是寫死的，新年度要手動加。沒有定時排程，也沒有上線。

## 刻意不做
- 不顯示進口商名稱，也不顯示照片辨識全文（標籤上有公司名、地址、電話）。
- 不合格率只用年報印出的批數；按月、品名、原因的不合格率不回答。不判斷哪個國家比較危險。
