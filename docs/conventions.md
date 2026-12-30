# 寫法準則

一件事只留一種寫法，並且盡量交給程式檢查，不靠人記得。檢查指令只有一個：`scripts/check.sh`，本機、推送前與 CI 都跑它。

想法來自 Lauren Tan（@poteto）的演講〈All Code Is Slop (Except Mine)〉：重複犯的錯要變成檢查，不要只多寫一行說明；程式碼本身就是 AI 會模仿的範例，所以要乾淨。表格的格式、「每個檢查都要先看它失敗一次」的做法，和下面每一條的選擇，是我自己加的。

Python 3.12，套件版本鎖在 `uv.lock`｜最後檢視：2026-12-27

| 關注點 | 選定寫法 | 理由 | 由什麼強制 |
|---|---|---|---|
| 核對規則與信件文字 | 只寫在 `pipeline/`，網頁與 AI 助理從資料檔讀 | 寫兩份就會有一份忘記改 | `pipeline/test_rules.py::test_fixed_rules_live_in_one_place` |
| 網頁資料檔 | 改規則後重跑，資料要跟程式一致 | 不然畫面是舊的 | `pipeline/test_site_data.py` |
| 網頁跟 AI 助理的答案 | 同一筆，兩邊一字不差 | 兩種語言各算一次，最容易不同 | `scripts/verify.py::letters` |
| README 的數字 | 取自資料檔 | 手打的數字會過期 | `pipeline/test_site_data.py::test_readme_numbers_match_the_data`、`pipeline/test_merge.py::test_readme_numbers_match_the_examples`、`pipeline/test_complete.py::test_readme_numbers_match_the_examples` |
| 金額 | 有另一份單據印證才顯示 | 這份資料的收貨金額常是整張訂單的 | `pipeline/test_rules.py::test_amount_is_shown_only_when_another_document_agrees` |
| 讀不懂的資料 | 停下來並說明原因，用 `raise`，不用 `assert` | `assert` 在加速模式會被略過 | `pyproject.toml`（S101）、`pipeline/test_fast.py` |
| 下載 | `fast.fetch` 或 `fast.download` | 先檢查格式，錯誤頁不會被當成資料 | `pyproject.toml`（TID251）、`pipeline/test_rules.py::test_wrong_file_is_not_kept` |
| 寫檔 | `fast.save` 或 `fast.save_js` | 中斷時舊檔還在 | `pipeline/test_rules.py::test_files_are_written_in_one_way`、`pipeline/test_fast.py::test_failed_save_keeps_old_file` |
| 文字辨識 | `ocr.reader` | 三支程式原本各寫一次 | `pyproject.toml`（TID251） |
| 攔截錯誤 | 寫明種類；要全攔就寫原因 | 全攔會把程式錯誤藏起來 | `pyproject.toml`（BLE001） |
| 文字編碼 | 一律寫明 utf-8 | Windows 預設不同 | `pyproject.toml`（PLW1514） |
| 略過檢查的註解 | 要寫規則代碼，沒用到的要刪 | 避免越積越多 | `pyproject.toml`（PGH004、RUF100、reportUnnecessaryTypeIgnoreComment） |
| AI 模型的權限 | 只能從 `ai/scenes.py` 登記的動作裡選；它寫的字不顯示 | 模型會出錯 | `ai/test_serve.py::test_unusable_replies_are_errors_not_actions` |
| AI 助理的工具 | 只能查詢與寫草稿 | 付款和改帳要由人做 | `ai/test_mcp.py::test_read_only_and_bad_input_is_refused` |
| 操作畫面 | 只能按名單上的按鈕 | 同上 | `ai/test_mcp.py::test_pay_button_is_blocked_by_code` |
| 本機伺服器 | 只接受本機網頁的請求 | 避免別的網站借用 | `ai/test_serve.py::test_rejects_other_sites_and_bad_input`、`ai/test_serve.py::test_other_sites_bad_types_and_long_recordings_are_refused` |
| 錄音 | 只回文字，不存檔、不送出 | 聲音是個人資料 | `ai/test_serve.py::test_recording_becomes_text_only` |
| 推薦的成績 | 訓練與特徵都不碰考試期間 | 偷看答案，成績就不算數 | `pipeline/test_recommend.py` |
| 銷量預測的成績 | 特徵、簡單規則與訓練都不碰考試期間；預測哪些商品，先定好才看成績 | 同上；事後挑好猜的商品，成績會變好看 | `pipeline/test_forecast.py` |
| 線上示範 | 跟本機同一份 `site/`，連結與資料檔用相對路徑；連不到本機伺服器就當線上版，不顯示語音按鈕 | 做兩份就會有一份忘記改；瀏覽器內建語音會把聲音送到瀏覽器廠商 | `scripts/verify.py::online` |
| 原始資料與產出 | 不進 git | 檔案大，也有授權問題 | `scripts/check.sh` |
| 網頁程式的寫法 | 還沒定；現在一行塞太多 | 難讀也難比對差異 | no enforcer yet |
| 網頁讀清單的欄位 | 還在用位置（第 12 欄），應該改用名稱 | 加一欄就可能讀錯 | no enforcer yet |
| 對外文字的語氣 | 先講結論，不誇大，沒量過的不寫 | 給客戶看的 | judgement only |

## 怎麼確定檢查有用

每條檢查都要先故意違反一次，看到它失敗，才算數。2026-12-26 做過一輪，結果在[檢查紀錄](audit.md)。
