# 階段 1：證據與來源基礎

日期：2026-09-20。承接同一工作區的階段 0 修補，沒有重置既有變更、提交、推送或部署。維持 Python 標準函式庫、靜態網站與 GitHub Actions。程式及本機整合已完成；人工查核與正式環境啟用列在文末，尚未宣告整階段驗收通過。

## 交付內容

|能力|實作|行為|
|---|---|---|
|來源登錄|`scripts/evidence.py`、`data/source-registry.json`|記錄來源 ID、出版者／管道 URL、類型、地域、授權狀態、停用原因、更新頻率假設、查核日期；另登錄 KEV／EPSS。RSS 可讀不等於授權任意再利用。|
|每來源新鮮度|feed 的 `source_freshness` 與網站來源列|分開最近嘗試、端點成功與最新內容時間。端點成功但內容停更可同時呈現「近期／逾期」。未知資料不補造成功時間；離線重建不推進網路觀測時間。|
|SourceItem／Claim|`schemas/evidence.schema.json`|每項內容有稳定 ID、來源／管道／引用 URL、內容 hash、修訂號、歷史 hash／可用舊文、首次／最近實際觀測、譯文 hash。Claim 僅關聯原始觀測；獨立確認與主體解析保持 unknown／null，不把多篇轉載算多份證據。|
|TWCERT 正文|`scripts/enrich_feed.py`|限定官方公告 URL，擷取 CVE、影響產品、版本敘述、解決方法、CVSS、日期及正文 hash。不同 CVE 的區段保持原文，不用簡化比較符號改寫版本邊界。產品名稱沒有版本資訊時，版本為 null。|
|KEV／EPSS|同上與 `data/enrichment-cache.json`|KEV 官方目錄、EPSS 按實際 CVE 每批最多 50 筆查詢，每日快取。空值不冒充 0，未列於 KEV 不代表安全。超時、格式錯誤與先前資料突然消失時保留旧值並標 stale_cache。|
|網站閱讀|`assets/app.js`|卡片可展開來源版本、影響產品／版本、修補方法與 CVE 補充。新增 CVE 可搜尋；CSV 保留版本與內容 hash。來源列即時依目前時間重算是否逾期。|
|發布與回退|`scripts/build_release.py`、`publish.yml`|先驗證，建立檔案白名單、SHA256 manifest 與不可變發布目錄，核對所有檔案後才原子更新 current 指標。失敗不改舊指標；保存 previous 供回退。正式發布獨立、預設關閉。|
|排程失效檢查|`scripts/check_freshness.py`、`watchdog.yml`|獨立於抓取 workflow 的唯讀探測；可檢查 repo 或指定 HTTPS 公開 feed。資料過期／来源降級以非零碼使工作失敗，適用 GitHub 通知或外部 scheduler。|

## 本次實測資料

- 621 則既有貼文保留，抓取時間仍為 `2026-09-20T04:37:34Z`；此輪僅補充官方資料，未把整個情資 feed 偽裝成重新抓取。
- 28 則 TWCERT 公告成功抽取，47 個 CVE 均取得 EPSS 值；KEV 快取版本 `2026.09.18`，1,716 筆目錄項目。這是本次快照，之後會隨來源更新。
- 8 則公告沒有可辨識的具體影響版本敘述，因此版本為 unknown；仍保留來源提供的產品名稱與原始修補敘述。
- OAKlouds 公告的兩項 CVE、版本邊界、解決方法與 CVSS 區段已在實際瀏覽器展開確認；以 `CVE-2026-93467` 搜尋可命中只有標題的原貼文。EPSS 顯示資料日期；未列入 KEV 的字樣不宣稱漏洞安全。
- 原有人工 corpus items 保持原樣；不以自動規則或新增資料回填人工答案。舊資料的首次觀測與翻譯生成時間缺證據時保持 unknown。

## 抓取限制與故障處理

TWCERT 每輪最多 40 頁，只接受 `www.twcert.org.tw/tw/cp-132-…html` 的 HTTPS 公告；逐跳檢查重新導向，不跟隨內容中的任意連結。CISA 與 FIRST 限定正式端點；標準網路路徑限時 25 秒、單次最多 8 MiB。EPSS 每輪最多補 500 個 CVE，並分批查詢，本次僅 47 個，不下載全量 EPSS。

解析器檢查 TVN 表格結構；若先前存在的重要欄位消失，保留舊快取、舊檢查時間並記錄錯誤。新來源本來缺失的欄位是 null，不推定為已修補、沒有 CVE 或零風險。EPSS 超過 48 小時的資料日期另標為舊資料；快取抓取成功不保證模型資料日期新鮮。

新資料記錄實際譯文生成時間與原文 hash；遷移的舊譯文僅記錄「與該原文關聯，生成時間未知」，不補造翻譯證明。修改原文會增加 SourceItem 修訂並使不相符的快取譯文失效。hash 用於變更追蹤，不代表內容已驗真。

本機 Python 3.13 對 TWCERT 的 TLS 鏈出現嚴格驗證錯誤，因此實測使用 `--transport curl`，由 Windows 的 curl 正常驗證 TLS，沒有使用不安全略過選項。預設 runtime 仍為 urllib，CI 使用 Python 3.12。若正式環境仍無法驗證憑證，流程保留快取並示警，不放寬驗證。

## 操作

一般更新（會抓正式來源）：

```powershell
python scripts/fetch_feed.py
python scripts/enrich_feed.py --refresh
python scripts/validate_data.py
python scripts/build_release.py
```

Windows 本機補充資料可用 `python scripts/enrich_feed.py --refresh --transport curl`。沒有 `--refresh` 時只套用現有快取；`python scripts/fetch_feed.py --rebuild-only` 仍是離線規則重算。改動規則後可再執行 `python scripts/evaluate_sample.py --score`。

發布包位於 `build/releases/<content-id>/`，`build/current.json` 指向本機已驗證候選版本。`python scripts/build_release.py --rollback` 會核對 previous 的 manifest 與每個檔案再切回；這只改本機選定版本，不假裝已還原遠端網站。正式回退須用已知良好程式與資料版本重建／發布。

建立新發布版本時，整體抓取超過 26 小時、來源收集 down/degraded、或有已知逾期端點會阻擋切換。來源內容安靜不直接等同管線失敗。回退到已保存且 hash 正確的舊版本可使用 rollback，但舊資料仍應顯示實際新鮮度。

公開包只含網站、必要 assets、feed/RSS、指標及評分結果；**不含 evaluation-sample、evaluation-corpus、labelling-worksheet、enrichment-cache、docs 或 Git 歷史**。公開 label 頁改為內部使用說明，工作區原有標註頁不變。Ransomware.live 的 publication_hold 延續階段 0；人工標註檔與 Git 歷史的既有內容沒有刪改，公開 repo 本身的資料權限仍需另外處理。

啟用正式 Pages 前，將 GitHub Pages 的 Source 改為 GitHub Actions，檢查來源資料用途及環境權限，再設 repository variable `ENABLE_PAGES_DEPLOYMENT=true`。`publish.yml` 只有明確啟用後才會部署成功抓取後的驗證包；原本「直接部署 main 根目錄」的模式不能繼續並行使用，否則會繞過白名單與驗證。此輪沒有更改遠端設定。

`manifest.prepared_at` 表示候選版本建立時間，`published_at` 仍為 null；真正部署成功由 GitHub Pages deployment 記錄確認，不偽造成功時間。人工樣本與舊 metrics 是歷史紀錄，沒有為了補新 parser_version 而重寫歷史；新輸出帶 schema/parser/rules 版本，RSS 以 generator、CSV 以欄位攜帶。

## 監控與成本

新 watchdog workflow 每日三次，沒有依賴 fetch workflow 的成功與否。可設定 `DARKWATCH_PUBLIC_FEED_URL` 另外探測真正上線的 feed。外部平台可執行：

```text
python scripts/check_freshness.py --url https://YOUR_SITE/data/feed.json
```

GitHub watchdog 與抓取仍共享 GitHub 故障域，**不能偵測 GitHub 本身完全停擺**。要符合不同故障域的獨立監測，須將同一個探測器接到企業既有監控／另一台主機的 scheduler，設定失敗告警。這需要實際監控平台與通知目的地，本輪沒有建立外部帳戶或自動通知收件人。維持既有低成本來源，沒有新增模型呼叫、資料库或付費 API。

端點逾期門檻 26 小時；內容逾期為 TWCERT 168 小時、其他來源 72 小時，均是初始運維假設，不是供應商 SLA。停用來源明確標 held／retired。既有資料沒有逐來源成功時間，因此遷移後先顯示 unknown，下一次實際抓取才建立觀測。

## 驗證與尚待驗收

程式驗證涵蓋全套 Python 測試、資料一致性、JS 語法、三組前端行為測試與發布包 hash 驗證。新增失敗案例包含：跨網域重新導向、未知版本、版型變動、KEV 格式不符、EPSS 非數值與缺列、舊值保留、端點與內容新鮮度分離、重建不變新、觀測與保留內容分離、內容／譯文竄改及發布失敗不切換版本。另以 Codex 瀏覽器實測 CVE 搜尋與公告詳情。

1. **人工查核已簽核（2026-09-24）**：[28 則查核表](twcert-review-worksheet.json)由核對人 Jungle 於 2026-09-24T01:46:20Z 逐則對照官方原頁完成，28 則的 CVE、版本、解決方法三題全部答「正確」，超過原計畫至少 20 則的門檻；與[預檢](twcert-precheck.zh-TW.md)結論無分歧。8 則 `affected_versions = null`（官方只列產品名、無版本）照預檢接受，未加備註。簽核經 PR #66 併入 main。
2. **正式部署待啟用與驗證**：尚未 push、執行遠端 Actions 或調整 Pages 設定；本機發布包與回退測試通過不等於正式部署成功。（2026-10-07 更新：已啟用並每次抓取後部署，實際上線紀錄見 `data/publication.json`。）
3. **跨故障域監測待接入**：已提供可獨立執行的 probe 與獨立 workflow，但外部 scheduler／告警通道未配置。
4. **授權缺口延續**：來源登錄中標 unknown 的授權仍需核定，沒有因完成 parser 就改成可任意再發布。

官方依據：[TWCERT OAKlouds 公告](https://www.twcert.org.tw/tw/cp-132-11210-11cb0-1.html)、[CISA KEV 官方資料](https://github.com/cisagov/kev-data)、[FIRST 資料取用](https://www.first.org/epss/data)、[EPSS API](https://api.first.org/epss/)、[GitHub Pages 部署 Action](https://github.com/actions/deploy-pages)。
