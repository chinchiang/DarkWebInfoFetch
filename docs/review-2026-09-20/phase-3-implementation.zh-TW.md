# 階段 3：閱讀與處理工作流

2026-09-20 工程實作與自動化旅程完成；分析人員驗收、原生 200% 縮放及正式效能量測仍待完成。本階段尚未推送或部署。

## 功能與資料邊界

- `events.html` 為單人今日分流工作台，首頁與歷史頁提供入口。預設按台北日期顯示今日發布／更新，亦可切換全部日期或已處理事件的新版本。可依名稱、實體、CVE、優先序、證據狀態、日期、處理狀態與收藏篩選。搜尋涵蓋索引中的原文／譯文標題、實體、CVE、來源與事件 ID；完整原文仍見詳情，這不是全文搜尋引擎。
- 中文與 English 共用篩選及事件 ID，語言不影響成員集合。詳情並列原文與機器譯文；缺譯文明示，不生成替代文字。原文證據、實體角色、判定理由與版本歷史繼續保留。
- 已讀、待查證、追蹤、結案與收藏依 event_id 保存。處理狀態綁定事件版本，新證據不自動沿用舊結案。合併可繼承收藏，不能繼承已讀／結案；拆分的新 ID 必須重新閱讀。開啟詳情不自動標示已讀，需由使用者設定。
- 保存搜尋最多 50 組，包含公開篩選條件；不保存個人狀態篩選，也不發送通知。套用前可回放目前資料。這是保存搜尋，尚未包含階段 4 的供應商法人關係、owner、通知或多人工作流。
- 收藏、狀態、搜尋使用獨立 localStorage key `darkwatch-reader-v1`，不寫回公開資料。舊貼文收藏 `dw-favorites` 保留原樣，不猜測遷移為事件處理狀態。支援私有 JSON 備份／還原；還原取代本機狀態。備份不應提交 Git 或放進網站目錄。
- 分享篩選是明確按鈕操作，URL hash 可包含搜尋詞、日期、證據與優先序，不包含個人處理狀態、收藏或保存搜尋名稱。輸入私人搜尋詞時不要分享連結。複製權限受限時顯示可手動選取的 URL。
- 事件永久連結仍使用 `events.html#event=evt-...`，合併別名可解析；移出資料保留窗口後保留 ID 與明確過期提示，不假裝事故已結案。只保留身份，並非永久全文檔案庫；身份保留從本階段啟用後開始。來源 item 連結仍可指向目前事件。

## 分頁、版本與 RSS

`scripts/build_reader.py` 產生 `data/reader/index.json`、每組最多 25 個事件的詳情 chunk，以及 `latest.xml`。事件頁先取得索引，每次渲染 25 筆，選取事件才載入詳情；記憶體快取最多四組。不同 snapshot 或雜湊不符時拒絕混合顯示，提供詳情重試／索引重載。過期 chunk 僅由產生器清理符合名稱格式的檔案，發布使用驗證後的不可變白名單目錄。

目前 621 事件的初始索引約 448 KB，先前 `feed.json`＋`events.json` 合計約 3.07 MB，減少約 85%（未壓縮檔案大小，不是實測網路流量或 LCP）。25 組詳情約各 82–111 KB。列表分頁不清除本機收藏。

CSV 與下載版 RSS 匯出**全部符合篩選的結果**，不限已展開的第一頁，包含同一 snapshot 與版本資訊。CSV 防止試算表公式注入；RSS 輸出 XML 跳脫。公開 `data/reader/latest.xml` 依更新時間取最新 100 個事件；不是目前個人篩選的訂閱，也不代表獨立證實。原有 `feed.xml` 仍為高優先貼文 RSS，兩者分開標示。RansomLook 授權出處繼續附帶。

更新資料後：

```powershell
python scripts/build_events.py
python scripts/validate_data.py
python scripts/build_release.py
```

`build_events.py` 已接續產生 reader，fetch workflow 會一同提交 `data/reader`。若只重新產生閱讀索引，可用 `python scripts/build_reader.py`。不要直接修改生成的 chunk。`.gitattributes` 保持這些檔案的精確 UTF-8 位元組，避免 Windows／Linux checkout 換行轉換破壞雜湊。

## 失敗與恢復

載入有 15 秒逾時、loading、empty、error、重試及重載；資料錯誤時不顯示樣本或沿用錯誤索引。來源過期／收集不完整會提示來源健康。沒有離線 Service Worker；斷線後的恢復需要重新連線。

儲存被禁、quota 或損壞時繼續用記憶體操作並顯示警示，不聲稱已永久保存。可先匯出備份，再重試儲存。損壞的原始儲存值不會靜默覆寫；需要檢查後明確重設。備份匯入限制 2 MB、最多 10,000 個事件狀態，會檢查格式；無效備份不取代原狀態。清除瀏覽器資料會失去未備份狀態，多人／跨裝置同步不在本階段提供。

本機標註頁另外補上儲存失敗警示、資料 loading／重試，以及回答按鈕重繪後的鍵盤焦點保存。公開發布仍只有標註頁說明，不包含標註資料或 label.js。

## 可重現測試與驗收

```powershell
python -m unittest discover -s tests
node tests/test_metrics_dashboard.mjs
node tests/test_phase0_browser.mjs
node tests/test_phase1_browser.mjs
node tests/test_phase2_browser.mjs
node tests/test_phase3_browser.mjs
python -m http.server 8765 --bind 127.0.0.1
```

開啟 `http://127.0.0.1:8765/tests/reader-e2e.html`，按 Run five journeys。在同一個 browser origin 使用暫時本機狀態，完成後還原原值。請等測試結束後再關閉，測試期間不要同時編輯其他分頁的個人狀態。此測試使用目前資料中的 CVE-2026-93467 fixture；若資料保留窗口淘汰該筆，需更新 fixture，不能把不存在的事件當成測試通過。

五條自動化 E2E 旅程已通過：

1. 中英切換、CVE 搜尋、事件原文與證據詳情。
2. 收藏與處理狀態跨分頁及重新載入保存。
3. 保存搜尋、分享連結、CSV／RSS 成員及 snapshot 一致。
4. 模擬斷線、錯誤資料、quota、損壞 storage 的警示與恢復。
5. 首頁搜尋／事件入口、本機標註重載與鍵盤焦點。

Python 275 項測試、五組 Node 契約與資料驗證通過；針對 storage 讀取被禁亦有 SecurityError 契約測試。實際瀏覽器已檢查 1440×900、768×1024、390×844 CSS px 無水平溢位，並檢視桌面／手機版截圖。鍵盤 Tab → 跳至結果 → Enter 開啟詳情可保留焦點。額外檢查 720×450 CSS px 重排。

**未宣稱完成的驗收：**分析人員親自完成五條旅程、原生瀏覽器 200% 縮放、完整螢幕閱讀器／WCAG 2.2 AA 審查，以及指定裝置／網速的 p75 LCP／INP／CLS。本次內建瀏覽器未套用縮放快捷鍵，720 CSS px 重排不是原生 200% 縮放驗收。以上都不以自動測試代替人工驗收。階段 1／2 的來源與候選人工品質驗收仍待完成，自動合併維持關閉。
