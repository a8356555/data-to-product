# 給 AI 寫程式助理的說明

這個專案把散亂的公開資料整理、核對，再接上儀表板、AI 助理、推薦與語音。客戶會看 README。

- 改完跑 `scripts/check.sh`，全部通過才算完成。改到網頁、規則或助理接頭，commit 後再跑 `.venv/bin/python scripts/verify.py`。
- 用假資料或假模型測過的，回報時寫「只用假的測過」，不要寫「已驗證」。
- 寫法準則與各自的檢查在 `docs/conventions.md`。同一種錯出現第二次，就加一個檢查，不要只加一行說明。新檢查要先看它失敗一次。
- 改了 `pipeline/` 的規則，要重跑產生資料的程式，順序在 `docs/technical.md`。
- `ai/evaluate.py model`、`ai/recommend_llm.py run`、`ai/try_assistant.py` 會花錢或用掉額度，跑之前先問。
- 不加付款、改帳、寄信的功能。
- 給客戶看的文字：先講結論，不誇大；沒量過的數字不寫。
