# 階段 0 實作與驗收

日期：2026-09-20。用途：企業資安團隊每日分流、供應鏈監看。維持 Python 標準函式庫與靜態網站，不新增付費服務。規則版本：`2026-09-20.0`，JSON schema 保持 2，新增欄位可向後相容。

## 已實作

|項目|行為與驗證|
|---|---|
|標註提交|main 分支的 evaluation-sample、評分器或規則變更觸發 evaluate workflow，只重算、不重新抽樣；結果與 corpus 由既有重試機制提交。標註 push 不建立月度提醒。|
|跨月標註|generate 在換月或 force 替換前，先將舊樣本的非空人工答案合併進永久 corpus；測試涵蓋部分答案、false 值、備註保留及新樣本評分。|
|盲標與 rubric|台灣問題明確排除報導者所在地、國家清單、地緣背景與行銷。每題提供樣本內共同 rubric 作提示；同一貼文三題全部作答後才揭露預測。既有人工答案不重寫。|
|新鮮度|離線重建不更新 generated_at/fetched_at。網站與健康通知優先使用 last_successful_fetch_at，舊資料回退到 fetched_at/generated_at；不使用 rebuilt_at 代表新鮮度。|
|排序與語言|Top 5 與優先排序共用 tier → score → time → ID 比較器；CSV 沿用目前排序。Top 5 英文模式顯示原文，標題改為近七天，明示不套用下方篩選。|
|逐來源備援|X API 部分成功時，失敗或缺狀態的 X 來源仍各自進 RSS 備援；未失敗來源不重複抓。|
|時間驗證|拒收無日期、格式錯誤、無時區及超過五分鐘容忍值的未來貼文。有效時間轉 UTC 後重新排序，再套保留配額。|
|資料一致性|驗證所有真實貼文的 score、critical、tier、tags、countries、iocs、self_reply、evidence_status 均與現行 Python 推導一致。|
|證據狀態|新增 disputed、historical、unverified_claim、needs_verification。明確否認與歷史線索不升 CRITICAL；網頁、Top 5、CSV、RSS 呈現查證狀態。任何狀態都不代表獨立確認。|
|翻譯快取|相同來源 ID 的原文變更時，不沿用舊譯文；原文相同才保留快取。|
|來源政策|Ransomware.live 設 publication_hold，停止抓取、排除 feed/RSS/網頁/CSV，來源面板顯示暫停原因；失敗累計歸零，避免把政策暫停當成連線故障。RansomLook 加來源與資料授權標示。|

## 時間欄位契約

- `generated_at`：本次網路抓取流程產物時間，保留相容性；不等於發布成功。
- `fetched_at`：抓取流程時間；離線重建沿用旧值，旧檔可由 generated_at 遷移。
- `last_successful_fetch_at`：至少一個來源成功的最近抓取時間。全數失敗不推進；不是每來源 freshness，也不表示有新內容。
- `rebuilt_at`：本次離線重算時間。
- `published_at`：目前為 null。repo 沒有可驗證部署成功的回寫機制，因此不能拿本機重建或 git commit 假冒發布時間。階段 1/後續發布 manifest 才接實際部署回報。

來源端點成功、新內容到達與每來源應有頻率仍屬階段 1；此階段沒有宣称端到端即時監測。

## 來源條款核對與部署限制

2026-09-20 已取得 [Ransomware.live 正式條款](https://ransomware.live/t&c)，頁面標示更新日 2026-08-19。第 4 節限制未經書面許可的 API/feed 再提供與原始資料發布；第 5 節另有商業用途限制。先前計畫中「條款全文未取得」的缺口已補足。這是來源政策決策，並非对過去使用作法律判定。

`publication_hold: True` 為可逆設定；取得涵蓋實際用途的書面許可並記錄範圍後才可解除。當前 feed 排除 247 則該來源貼文，舊資料仍可由 Git 歷史取得。**沒有刪改人工 ground truth，也沒有改寫 Git 歷史。** evaluation-sample、evaluation-corpus、labelling-worksheet 及既有 Git 歷史仍含該來源內容；公開部署前須另行處理其保存／公開範圍，不能宣稱只排除 feed 就已解決所有再發布問題。此輪未部署，也未推送。

[RansomLook 官方說明](https://www.ransomlook.io/about)將網站、API、資料集列為 CC BY 4.0，並說明勒索聲稱未經受害方獨立證實。網站及 RSS 已標示來源、授權及加工性質；應連同原始來源 URL 保留這些資訊。

其餘來源（DarkWebInformer、Risky Business/campuscodi、Group-IB、GossiTheDog、Gi7w0rm、TWCERT/CC）的 RSS 可讀性不代表完整再發布授權。本輪未核定它們的所有內容／翻譯再發布權；原有收錄維持，公開部署前仍須依实际用途完成核對。不得把「免費公開」等同「授權任意再利用」。

## 資料影響與驗證

- 原 feed 871 則，第一次重建依既有封存配額移除 3 則；政策暫停再排除 247 則，保留 621 則。
- generated_at 保持 `2026-09-20T04:37:34Z`；新增 rebuilt_at 並保留舊 fetched_at。
- 556 筆 corpus 的 items 與基準 HEAD 完全相同；僅評分及更新時間重算。30 則當月樣本未填滿，不能聲稱已有新一輪人工準確率驗證。
- 保留貼文中：288 則未確認聲稱、331 則待查證、2 則歷史脈絡；既有保留貼文 tier 未變。新否認／歷史邊界以合成反例測試，不冒充人工評鑑。
- 244 項 Python 單元測試、資料驗證、三份 JS 語法檢查、metrics dashboard 行為測試與新增 phase-0 browser 契約測試均通過。
- 新測試涵蓋換月保留標註與重新評分、X 部分失敗備援、三天舊資料重建仍過期、時區排序／無效與未來時間、否認與歷史內容、翻譯失效、政策暫停，以及 Top 5 語言／排序／新鮮度。
- 通知測試隔離 GitHub 呼叫；本輪不發送通知、不抓正式情資、不部署。Node 測試使用 DOM stub，未聲稱完成真實瀏覽器視覺驗收。GitHub workflow 已修改，但尚未在遠端執行。

## 回退與後續

保留原始 baseline commit `d30c25d9ac29c4c0197d1642dfe82c4cf690459d` 與原有人工樣本。程式與產物應一起回退，避免规则版本及衍生欄位不同步；不要因程式回退而無條件解除來源授權暫停。新欄位為增量，消費者可忽略；恢復舊來源需先處理授權。

證據狀態是可解釋的保守規則，尚非完整語意判讀；複合事件、引述否認、歷史資料的新洩漏等仍需人工查證。後續依原計畫進入來源登錄、每來源 freshness、正文／CVE 補充與事件證據模型，不以擴充關鍵字取代這些工作。
