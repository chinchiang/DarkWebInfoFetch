# DARK//WATCH — 暗網威脅情資監控 / Dark Web Threat Intel Feed

每日約 05:00 與 13:00(台北時間,UTC+8)自動從 X(Twitter)上精選的
暗網/資安威脅情資帳號抓取最新貼文,並以中/英雙語互動網站呈現。
Automatically fetches the latest posts from curated dark-web threat-intel
accounts on X twice daily around 05:00 and 13:00 Taipei time (UTC+8), and
presents them on an interactive bilingual (繁中/EN) website.

## 追蹤帳號 / Tracked accounts(12,以暗網為主 dark-web-focused)

| 分類 Category | 帳號 Accounts |
|---|---|
| 高度推薦(暗網專門)Top picks | @DailyDarkWeb, @DarkWebInformer, @ransomwatcher |
| 強力推薦(暗網/地下威脅情報)Strong | @campuscodi, @GossiTheDog, @GroupIB_TI, @CTI_Alerts |
| 補充推薦 Extra | @vxunderground, @Gi7w0rm, @MonThreat |
| 中文情資 Chinese | @twcertcc, @TeamT5_Official |

## 架構 / How it works

```
.github/workflows/fetch.yml   GitHub Actions cron(每日 04:23 / 12:30 UTC+8 觸發,
                              預留 GitHub 排程延遲,約 05:00 / 13:00 完成更新)
scripts/fetch_feed.py         抓取貼文 → data/feed.json(X API v2 或 Nitter RSS)
data/feed.json                情資資料(自動 commit 更新)
data/metrics.jsonl            每次執行的成功率/分級/噪音/警示/覆蓋率趨勢
data/evaluation-sample.json   每月 30 則人工 ground-truth 樣本
feed.xml                      CRITICAL/HIGH RSS 2.0 輸出
index.html                    主頁:最近 7 天的新貼文 + 國別警示列
archive.html                  歷史頁:7 天以前的貼文
metrics.html                  評鑑趨勢、來源健康與人工抽樣進度
assets/style.css, app.js      兩頁共用的樣式與程式
```

- **抓取來源 / Data source**:設定了 `X_BEARER_TOKEN` secret 時使用官方
  X API v2(需 Basic 方案以上);否則退回公開 Nitter RSS 鏡像。
  @GossiTheDog 與 @campuscodi 在 Nitter 全數失敗時,改抓其 Mastodon
  公開 RSS(兩位作者會同步發文)。全部失敗時保留既有資料。
- **資料合併 / Merge**:新舊貼文依「帳號 + ID」去重,每帳號保留最近 40 則;
  自家討論串最多 8 則,避免吃滿帳號額度;超過 120 天、外部討論串回覆、
  空殼短文及 60 天以上置頂貼文會在套用額度前移除。
- **網站 / Site**:中/英切換、分類/主題/帳號過濾、每 10 分鐘自動重新載入。
  主頁(`index.html`)顯示最近 7 天的新貼文,較舊貼文移至歷史頁
  (`archive.html`);**關鍵字搜尋永遠涵蓋全部貼文**(不受 7 天限制)。
- **國別警示 / Country alert**:警示列會掃描所有貼文,發現與警示國別
  (預設台灣,可下拉選擇並記住偏好)相關的內容時高亮示警,可一鍵
  查看相關貼文。十國均支援國旗 emoji;一般來源須 score > 0,
  中文情資來源須 score ≥ 2,且比對前排除網址,避免來源網站網域灌水。
- **雙語內容 / Bilingual content**:抓取時自動將貼文機器翻譯為繁體中文
  並快取於 `feed.json`(`text_zh`,增量翻譯、每次最多 80 則)。介面選
  「中文」顯示譯文(標示「機器翻譯」,每則可切回原文),選「EN」顯示
  英文原文。
- **評分與置頂 / Scoring and pinning**:中、英文威脅詞彙使用同一套三級訊號
  權重;行銷、活動與報名文案的分數最高為 2。CRITICAL 不由高分直接觸發,
  必須命中受害者聲明、資料販售或大量記錄外洩等具體事件句式,且行銷文
  一律排除。例行 Patch Tuesday 可維持可見,但不會被置頂。
- **分析師功能 / Analyst workflow**:CRITICAL/HIGH/一般/噪音四種資料層級;
  主頁 Top 5、CVE/.onion/domain/IP/hash 自動擷取與一鍵複製、收藏、
  目前篩選結果 CSV 匯出、每 60 則分批渲染、亮/暗色模式與 RSS 訂閱。
- **觀測值而非 IOC / Observables, not IOCs**:自動擷取的值一律標示為
  「觀測值 / Observables」而非 IOC,因為它並未經過任何驗證。domain 另外
  排除來源自身網站、資安與主流媒體、廠商研究、政府與 `.gov`/`.gob` 網域
  以及平台短網址,並改為白名單式 TLD 檢查(擋掉 `x.php`、`260818.pdf`
  這類非網域字串)。實測 303 則貼文由 156 筆降為 22 筆,留下的幾乎都是
  受害者網域或攻擊者基礎設施;被排除的連結仍完整保留在 `iocs.urls`
  與貼文原文中。使用前請自行查證,勿直接匯入封鎖清單。
- **安全呈現 / Safe rendering**:所有外部貼文先做 HTML escaping,外部連結僅允許
  HTTP(S),並以 Content Security Policy、`noopener` 與嚴格 referrer policy 限縮瀏覽器風險。
- **來源健康監控 / Source health**:每次抓取後會檢查各帳號連續失敗次數。達到
  WARN(≥5)或 ALERT(≥10)門檻時,自動建立或更新一張固定標題的 GitHub Issue
  (`DARK//WATCH — Source health status`),方便維護者及時處理失效來源。
- **降級可見 / Degradation is visible to the reader**:抓取只要有一個帳號成功,
  `generated_at` 就會更新、「本次新增」也會是正數,網站看起來完全健康 —— 即使
  12 個來源只剩 2 個在供稿。因此 `fetch_feed.py` 會寫入 `accounts_ok`、
  `accounts_total` 與 `source_health`(`ok` / `degraded`(回報數低於半數)/
  `down` / `unknown`),前端據此顯示「來源回報 2/12」計數與紅色降級橫幅。
  門檻(`DEGRADED_BELOW_RATIO`)刻意放在 Python 而非瀏覽器,以便被測試涵蓋、
  不會像評分規則那樣兩邊漂移;`validate_data.py` 也會驗證這三個欄位與
  `account_status` 一致。原有的 26 小時橫幅仍然保留,它擋的是另一種故障:
  排程完全沒跑。

## 評鑑閉環 / Evaluation loop

1. **自動指標**:每次抓取將來源成功率、新增數、CRITICAL/HIGH/噪音率、
   「其他」標籤率、翻譯率、觀測值覆蓋率、十國警示量與清理原因寫入
   `data/metrics.jsonl`;`metrics.html` 顯示趨勢與帳號連續失敗數。
2. **人工 ground truth**:每月 1 日 workflow 以固定 seed 隨機抽 30 則到
   `data/evaluation-sample.json`。人工填入 `should_show`、`should_pin`、
   `should_taiwan_alert` 後執行:

   ```bash
   python scripts/evaluate_sample.py --score
   ```

   系統會將三項 precision/recall 寫到 `data/evaluation-results.json` 並顯示於趨勢頁。
3. **使用者回饋**:每張卡片的「回報誤判」會開啟 GitHub Issue,預填公開貼文鍵、
   現行分級與來源 URL;請勿提交憑證、個資或非公開暗網存取資訊。

## 驗證 / Validation

```bash
python -m unittest discover -s tests -v
python scripts/validate_data.py
node --check assets/app.js
node --check assets/metrics.js
```

Push 與 Pull Request 會由 `Validate DARKWATCH` workflow 自動執行同一組檢查。

## 設定 / Setup

1. **(建議 / Recommended)** 在 repo 的 *Settings → Secrets and variables →
   Actions* 新增 `X_BEARER_TOKEN`(X API v2 Bearer Token),抓取更穩定。
   沒有 token 時會使用 Nitter RSS 鏡像(可用性視鏡像站而定)。
2. **啟用排程 / Enable the schedule**:GitHub 的排程 workflow 只在
   **預設分支(main)** 上執行 —— 將本分支合併到 `main` 後,
   `fetch.yml` 會於每日約 05:00 與 13:00(UTC+8)自動執行
   (也可在 Actions 頁面手動 *Run workflow*)。
3. **啟用網站 / Enable the site**:*Settings → Pages → Deploy from a branch*,
   選 `main` 分支、`/ (root)` 目錄,網站即為
   `https://<user>.github.io/DarkWebInfoFetch/`。

## 本地執行 / Run locally

```bash
python scripts/fetch_feed.py          # 抓取一次(可選:export X_BEARER_TOKEN=...)
python -m http.server 8000            # 然後開啟 http://localhost:8000
```

## 免責聲明 / Disclaimer

本專案僅彙整各帳號的公開貼文供資安預警參考,內容著作權屬原作者;
引用前請自行查證原始來源。
This project aggregates public posts for defensive threat-intelligence
awareness only; content belongs to the original authors.
