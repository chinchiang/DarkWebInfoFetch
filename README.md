# DARK//WATCH — 暗網威脅情資監控 / Dark Web Threat Intel Feed

**維護者：待辦與待決事項見 [維護者狀態清單](docs/MAINTAINER-STATUS.zh-TW.md)。**

2026-09-20 升級：已加入來源／聲稱版本、每來源新鮮度、TWCERT 正文欄位、CISA KEV／FIRST EPSS 快取，以及驗證後才發布的獨立產物。操作、資料契約與部署限制見 [階段 1 紀錄](docs/review-2026-09-20/phase-1-implementation.zh-TW.md)。下方歷史說明中的 Ransomware.live 現因再發布權限暫停；公開網站應改用白名單發布包，不再直接部署整個 repository。

每日兩次(台北時間 04:23 與 12:30 觸發;GitHub 排程常延遲,2026-10 實測約 04:30–05:30 與 12:40–14:00 完成)自動從精選的暗網/資安威脅情資
來源抓取最新貼文,並以中/英雙語互動網站呈現。
Automatically fetches the latest posts from curated dark-web threat-intel
sources twice daily (cron at 04:23 and 12:30 Taipei time, UTC+8; GitHub scheduling lag usually lands the refresh around 04:30–05:30 and 12:40–14:00, measured 2026-10), and
presents them on an interactive bilingual (繁中/EN) website.

## 追蹤來源 / Tracked sources(8,以暗網為主 dark-web-focused)

抓取對象是**來源自家發布的 RSS/Atom**,不再是 X 帳號的第三方鏡像
(原因見下方「抓取來源」)。`handle` 沿用原本的帳號名以保留歷史資料的
連續性,但每一列的「查證連結」才是讀者應該點過去核對的地方。

| 分類 Category | 來源 Source | Feed |
|---|---|---|
| 高度推薦(暗網專門)Top picks | @DarkWebInformer — **暫停發布**(2026-09-21,其 ToS 禁止再散布,待書面授權) | `darkwebinformer.com/rss/` + `infosec.exchange/@DarkWebInformer.rss` |
| | Ransomware.live(`ransomwarelive`)— **暫停發布**(2026-09-20,條款限制,待書面授權) | `ransomware.live/rss.xml` |
| | RansomLook(`ransomlook`) | `ransomlook.io/rss.xml` |
| | DataBreaches.net(`databreaches`)— 只收標題＋連結(2026-09-24 加入) | `databreaches.net/feed/` |
| 強力推薦 Strong | @campuscodi | `news.risky.biz/rss/` + `mastodon.social/@campuscodi.rss` |
| | @GossiTheDog | `cyberplace.social/@GossiTheDog.rss` |
| | Group-IB(`GroupIB_TI`) | `group-ib.com/blog/rss.xml` |
| | The Record(`therecord`)— 只收標題＋連結(2026-09-24 加入) | `therecord.media/feed/` |
| | Infostealers / Hudson Rock(`infostealers`)— 只收標題＋連結(2026-09-24 加入) | `infostealers.com/feed/` |
| 補充推薦 Extra | @Gi7w0rm — **暫停發布**(2026-09-24,infosec.exchange 條款禁止未經書面同意轉載,待書面授權) | `infosec.exchange/@Gi7w0rm.rss` |
| 中文情資 Chinese | TWCERT/CC(`twcertcc`) | `twcert.org.tw/tw/rss-132-1.xml` |

暫停發布 / Publication hold(`publication_hold`):不抓取、不進 feed/RSS/CSV/網站,
來源面板顯示暫停原因;不列入 `accounts_total`,也不算失敗。各來源的再發布條款核對見
`docs/review-2026-09-20/source-terms-precheck.zh-TW.md`。

### 資料授權、隱私與下架

[公開說明](privacy.html) · [四個來源的查核紀錄與作業程序](docs/rights-2026-12-19.zh-TW.md) · [安全通報](SECURITY.md)

campuscodi、GossiTheDog、Group-IB、TWCERT/CC 暫時保留。`pending_review` 表示轉載權限待確認。
使用[公開下架表單](https://github.com/chinchiang/DarkWebInfoFetch/issues/new?template=takedown.yml)時只提供公開貼文鍵及類別。請勿貼個資或漏洞細節。

核實後由維護者執行 `python3 scripts/apply_takedown.py "$KEY" --reason privacy`，再檢查差異、驗證、提交並執行發布。
阻擋清單排除於 Pages，但會出現在公開 Git。新匯出依最新 feed 產生，既有下載、Git 歷史與評估語料需另行處理。

已停止收錄 / Retired(`RETIRED_ACCOUNTS`):不再抓取,已抓到的貼文也不再公開
(2026-09-24 起;之前會顯示到 120 天自然過期),validate_data 與發布閘門都會拒絕
retired 來源的貼文。不列入 `accounts_total`,以免永久失效的來源長期把
`source_health` 壓在降級狀態、讓橫幅變成裝飾。帳號仍留在來源登錄與評鑑語料庫。

| 來源 Source | 停止原因 Reason |
|---|---|
| @DailyDarkWeb | `dailydarkweb.net/feed/` 仍可解析,但最新一則是 2026-04-27;Nitter 鏡像全滅,X API 未付費 |
| @vxunderground | 只在 X 與 Telegram 發布;infosec.exchange 鏡像 2022 年即停更 |
| @MonThreat | 只在 X 發布,無任何 feed |
| @TeamT5_Official | teamt5.org 未提供 feed |
| @ransomwatcher | 從未產出任何一則貼文,該帳號與相近帳號都查不到 feed |
| @CTI_Alerts | 同上 |

`@ransomwatcher` 承諾的內容(勒索軟體外洩站的受害者公告)由
**Ransomware.live** 與 **RansomLook** 取代 —— 這兩個來源提供同樣的資料,
而且以 RSS 發布。這是一項編輯決定,不只是設定修正。

## 架構 / How it works

資料流(2026-12 起,會推送到 `main` 的 workflow 都分成「跑程式的唯讀 job」與「只複製檔案的寫入 job」):

```
排程(每日兩次)或手動
        │
        ▼
fetch.yml
  fetch   唯讀,不持有任何 secret
          fetch_feed.py → enrich_feed.py → build_events.py(含 build_reader)→ ci_check.sh
          │  artifact:feed.json、feed.xml、events.json、reader/、metrics.jsonl、
          │            source-registry.json、enrichment-cache.json
          ▼
  commit  contents: write;只從 artifact 複製上列檔名,不執行任何程式 → push main
  notify  issues: write;notify_health.py 開/更新/關閉 health issue
        │
        ▼ workflow_run(抓取成功)
publish.yml
  build          ci_check.sh --no-data → build_release.py(白名單 + SHA-256 manifest)
  deploy         GitHub Pages
  record         唯讀;record_publication.py 產生發布紀錄
  record-commit  contents: write;只複製 publication.json → push main

獨立於上述流程:
  watchdog.yml   每 8 小時檢查資料與發布紀錄是否超過 26 小時
  validate.yml   push 到 main 與每個 PR 的完整檢查
  analysis.yml   CodeQL 與 zizmor 靜態分析(push 到 main、每個 PR、每週二)
  evaluate.yml   每月人工評鑑樣本(sample → commit → remind,同樣的兩段式)
```

檔案一覽:

```
.github/workflows/fetch.yml     GitHub Actions cron(每日 04:23 / 12:30 UTC+8 觸發,
                                預留 GitHub 排程延遲,約 05:00 / 13:00 完成更新);
                                三個 job:fetch / commit / notify
.github/workflows/publish.yml   抓取成功後建置白名單發布包並部署 Pages,回寫 publication.json;
                                四個 job:build / deploy / record / record-commit
.github/workflows/validate.yml  push 到 main 與 PR 的檢查(scripts/ci_check.sh + 真瀏覽器 E2E);每週一另核對 Node.js 版本
.github/workflows/watchdog.yml  每 8 小時獨立檢查資料與發布紀錄是否超過 26 小時
.github/workflows/evaluate.yml  每月 1 日抽 30 則人工評鑑樣本;標註 commit 後重算;
                                三個 job:sample / commit / remind
.github/workflows/analysis.yml  CodeQL(Python、JavaScript、workflow)與 zizmor;push 到 main、PR 與每週二
.github/dependabot.yml          每月檢查 GitHub Actions 更新(新版發布滿 7 天才提 PR)
scripts/fetch_feed.py           抓取貼文 → data/feed.json(來源自家 RSS/Atom);評分、分類、保留規則都在這裡
scripts/enrich_feed.py          TWCERT 正文、CISA KEV、FIRST EPSS 快取 → enrichment-cache.json
scripts/evidence.py             來源項目的版本、雜湊與首次/最後觀測時間(source_item)
scripts/build_events.py         保守的事件判定 → data/events.json;結尾呼叫 build_reader
scripts/build_reader.py         事件分流頁的索引與明細 → data/reader/
scripts/build_release.py        驗證後建立白名單發布包(build/,不進 Git)
scripts/record_publication.py   部署成功後產生 data/publication.json 的紀錄
scripts/validate_data.py        資料契約驗證
scripts/ci_check.sh             fetch / publish / validate 三個 workflow 共用的檢查清單
scripts/check_node.py           Node.js 主版本、LTS 與安全下限檢查
scripts/check_freshness.py      watchdog 用:資料與發布紀錄的新鮮度
scripts/notify_health.py        依來源連續失敗次數維護 health issue
scripts/evaluate_sample.py      每月抽樣、產生盲標工作表、依人工標註計分
scripts/apply_takedown.py       把單則貼文加入下架清單(維護者手動執行)
scripts/team_server.py          私有團隊工作台(只綁 127.0.0.1;private_app/ 為其前端;
                                team_store.py 是它的 SQLite 儲存層)
data/feed.json                  情資資料(自動 commit 更新)
data/events.json, data/reader/  事件判定與分流頁資料
data/metrics.jsonl              每次執行的成功率/分級/噪音/警示/覆蓋率趨勢
data/publication.json           實際上線的發布紀錄(最多 30 筆)
data/source-registry.json       來源登錄(授權、狀態)
data/enrichment-cache.json      官方公告與 CVE 快取（公開 Git，排除於 Pages）
data/takedowns.json             單則下架清單（公開 Git，排除於 Pages）
data/evaluation-sample.json     每月 30 則人工 ground-truth 樣本
data/labelling-worksheet.json   盲標工作表(只有貼文,不含任何預測)
data/evaluation-corpus.json     累積語料庫:歷次標註合併後的永久 ground truth
data/evaluation-results.json    依語料庫計算的 precision / recall(評鑑趨勢頁讀取)
feed.xml                        CRITICAL/HIGH RSS 2.0 輸出
index.html                      主頁:最近 7 天的新貼文 + 國別警示列
archive.html                    歷史頁:7 天以前的貼文
events.html                     事件分流(篩選、收藏、匯出 CSV/RSS)
metrics.html                    評鑑趨勢、資料品質、清理原因、來源健康與人工抽樣進度
privacy.html                    資料授權、隱私與下架說明
label.html                      人工標註工作台(只在本機使用;發布包內為說明頁)
assets/style.css, app.js        主頁與歷史頁共用的樣式與程式;events/reader/metrics/label.js 各頁專用
assets/*.woff2, OFL-*.txt       自架字型(Chakra Petch、IBM Plex Mono)與其 SIL OFL 授權全文
```

- **抓取來源 / Data source**:只抓取**來源自家的 RSS/Atom**,不從 X 讀取任何內容。
  (X API v2 路徑已於 2026-12 移除:設定的 token 自 2026-08 起每次都收到
  `HTTP 402 Payment Required`,等於每次抓取都把憑證送給一個什麼都不回的主機。)
  每個來源可以列多個 feed,依序嘗試,第一個有貼文的就採用;
  全部失敗時保留既有資料。
  原本的做法是透過公開 Nitter 鏡像抓 X 帳號,但**Nitter 生態已經死亡** ——
  2026-08-28 實測設定內與已知存活的鏡像站全部回 410 / 403 / 429 / 418 或
  NXDOMAIN。九個來源在 2026 年 8 月中同時斷供、另外三個從頭到尾沒抓到過
  任何東西,並不是暫時中斷。改抓來源自家的 feed 之後不再有中間人,
  代價是只能拿到作者自己有發布 feed 的內容。
  Mastodon feed(`kind="mastodon"`)取 `<description>` 當貼文內容,因為
  Mastodon 會在 `<title>` 放一份被截斷的內文;網站 feed(`kind="site"`)
  取 `<title>`,因為文章的 `<description>` 是為了誘導點擊而寫的摘要,
  分數會像情資、內容卻不是。
- **資料合併 / Merge**:新舊貼文依「帳號 + ID」去重。保留額度分兩層:
  主頁承諾的最近 7 天內,每帳號最多 400 則(安全上限);超出 7 天的封存
  深度,每帳號 40 則。這個分層是必要的——外洩站追蹤來源一名受害者一則,
  `ransomlook` 約每天 79 則,單一的 40 則上限只夠放不到一天,昨天被列名的
  台灣受害者在國別警示看到之前就已經被丟棄。警示只能比對「還留著」的貼文,
  所以 7 天窗是保證,平坦上限只管封存深度。全站總量上限 1200 則。
  自家討論串最多 8 則,避免吃滿帳號額度;超過 120 天、外部討論串回覆、
  空殼短文及 60 天以上置頂貼文會在套用額度前移除。
- **上游刪文 / Removed upstream**(2026-12-29):來源自己刪除或撤回的貼文也會從本站移除。
  判定只用來源自己的 feed:一則貼文比本次回應中最舊的一則新、卻不在回應裡,
  先記在 `feed.json` 的 `upstream_missing`,連續 3 次成功抓取都缺席且滿 24 小時才移除
  (`upstream_removals`,清理原因 `upstream_removed`)。來源抓取失敗、回空或過期時不做任何推論;
  同一來源視窗內超過一半(且至少 3 則)同時消失時改等 7 天。整個帳號或網站消失時 feed 會回空或錯誤,
  與故障無法區分,這種情況不會移除。
- **時間 / Timestamps**(2026-10-07):沒有時區的 RSS `pubDate` 一律拒收(`invalid_timestamp`),
  除非該來源在 `ACCOUNTS` 以 `pubdate_zone` 宣告它的 feed 用哪個時區 —— 目前只有
  `GroupIB_TI`(宣告為 UTC,與先前在 UTC runner 上的解讀相同)。否則同一則貼文在台北
  筆電與 UTC runner 上會差 8 小時。比抓取時間晚 3 小時以內的「未來時間」視為來源時鐘偏差,
  校正成抓取時間並保留(`CLOCK_SKEW_TOLERANCE`);超過才當成 `future_timestamp` 丟棄。
  過去每輪約 15 則被丟的都是 RansomLook,領先 2–116 分鐘,台灣受害者也因此晚一輪才出現。
- **網站 / Site**:中/英切換、分類/主題/帳號過濾、每 10 分鐘自動重新載入。
  主頁(`index.html`)顯示最近 7 天的新貼文,較舊貼文移至歷史頁
  (`archive.html`);**關鍵字搜尋永遠涵蓋全部貼文**(不受 7 天限制)。
- **國別警示 / Country alert**:警示列會掃描所有貼文,發現與警示國別
  (預設台灣,可下拉選擇並記住偏好)相關的內容時高亮示警,可一鍵
  查看相關貼文。十國均支援國旗 emoji;一般來源須 score > 0,
  中文情資來源須 score ≥ 2,且比對前排除網址,避免來源網站網域灌水。
  比對只用**貼文原文**,不用機器翻譯 —— `text_zh` 是從原文翻出來的,不可能
  帶進原文沒有的國別,只可能帶進假訊號。實測全 430 則貼文,加入譯文只多出
  **一個**命中,而那一個是錯的:一則巴拿馬汽車業 CRM 外洩,因為譯文寫了
  「整合到一個通用平**台中**」而被算成台中。同一類陷阱另外用「前一字不能與
  『台』構成詞」擋掉(平台中、舞台南、後台中),中文來源不受影響,因為它們的
  原文本來就是中文。
- **來源即國別 / When the source is the country**:國家級 CERT 的公告 feed
  帶著自己的國別,理由與「來源即主題」相同。TWCERT/CC 的 TVN feed 每一則都是
  一家台灣廠商產品的一個未修補弱點,而廠商名字就是貼文的全部:綠色運算｜NUMail、
  網韻資訊｜NewSiteServer、逐鹿數位｜HCM。這些名字沒有一個在台灣比對清單裡,
  下個月又是另外二十家公司,而公告內文從來不出現「台灣」二字 —— 結果 20 則
  全部拿到 2 分、過了 zhtw 門檻,卻一則台灣警示都產生不出來。國別在文字裡不存在,
  但在 feed 裡是確定的。分數門檻仍然生效,這是它不會讓警示列變成裝飾的原因:
  活動報名文案在 `score_post` 就是 0 分,根本到不了這裡。代價與 `SOURCE_FLOOR`
  相同 —— 這個分類若混進非公告的項目會被算成台灣,所以它只對「每一列都是同一種
  事件」的 feed 成立,而且真的變了要改 roster,不是加文字規則。
  修正後 `taiwan_alerts` 由 1 變成 20,其餘九國完全沒動;原本那唯一的 1 就是
  上面那則巴拿馬誤判,所以實際上是**從 0 則真警示變成 20 則**。
- **雙語內容 / Bilingual content**:抓取時自動將貼文機器翻譯為繁體中文
  並快取於 `feed.json`(`text_zh`,增量翻譯、每次最多 80 則)。介面選
  「中文」顯示譯文(標示「機器翻譯」,每則可切回原文),選「EN」顯示
  英文原文。
- **評分與置頂 / Scoring and pinning**:中、英文威脅詞彙使用同一套三級訊號
  權重;行銷、活動與報名文案的分數最高為 2。CRITICAL 不由高分直接觸發,
  必須命中受害者聲明、資料販售或大量記錄外洩等具體事件句式,且行銷文
  一律排除。例行 Patch Tuesday 可維持可見,但不會被置頂。
  置頂另外受兩個條件約束(規則版本 `2026-08-29.3` 引入,由人工標註量出來的,
  見下方「評鑑閉環」):
  - **事件必須出現在開頭 240 字元**(`CRITICAL_LEAD_CHARS`)。這些來源都把
    事件寫在最前面、背景寫在後面,所以「整篇有沒有出現某個句式」問錯了問題:
    campuscodi 的每日彙整是十一則互不相關的標題用破折號串起來,其中一則在
    第 461 字元寫了 "Gitea bug exploited in the wild";美國懸賞伊朗駭客的公告
    在第 863 字元提到 "31 TB of academic data",講的是一件多年前的案子。
    兩則都被當成「今天要處理的一件事」置頂。窗口長度足以容納一個國旗 emoji、
    一行標題與第一句話。
  - **規模門檻 10,000**(`CRITICAL_COUNT_FLOOR`)。2,589 筆的外洩是真的、
    也該留在 feed 裡,但把它排在 142,653 人個資販售上面,置頂就沒有意義了。
    只有**明確寫出來的**數字會否決置頂 —— 「客戶資料庫外洩」沒寫數字,
    仍然是 CRITICAL,因為沒寫規模不等於規模很小。
    數字從**全文**讀、事件只看開頭:這些貼文會在內文逐項列出偷到什麼,
    而且把否決條件也限縮在開頭會讓結果取決於窗口剛好切在哪裡 —— 240 字元
    改成 280 會降級一則、升級零則,這種門檻沒有人能講出道理。
    逐項清單以**最大那一項**計算規模:「25,150 unique email addresses ＊
    25,101 phone numbers ＊ 2,755 KYC records」只認 `records` 會把一件
    兩萬五千人的外洩算成 2,755 筆。GB/TB 一律視為超過門檻 —— 600GB 被偷走的
    檔案無疑是大量資料,但沒有誠實的方法把它換算成幾筆記錄。
  規模門檻同時修掉一則在正式環境被置頂、分數卻是 0 的貼文:
  `we need to get 1k mastodon users to log in` —— 一句玩笑話命中了
  「數字＋單位＋users」。
- **未證實聲稱不置頂 / A claim is a lead, not a pin**(規則版本 `2026-09-24.0`):
  2026-09 人工標註第一次回答了「規模很大的未證實聲稱該不該置頂」—— 答案是不該:
  規則依筆數置頂的五則(1.6M 貸款記錄、105K 退休金記錄、TeamPCP 73GB、Ele.me 400M、
  ZoomInfo 185M)沒有一則被人工置頂。`is_critical()` 現在會否決證據狀態為
  `unverified_claim` 的貼文(論壇販售、外洩站列名、行為者自稱的入侵),這些貼文
  維持 HIGH、照常顯示,只是不置頂;置頂留給沒有爭議的事件:遭實際利用的漏洞、
  受害方或主管機關揭露的事故。聲稱偵測同時補上 `allegedly`(原本的 `\balleged\b`
  抓不到)、offered、advertised、appears to be、shared on 等措辭。
  現行 feed 置頂由 35 則變成 1 則,顯示/隱藏零變動。`should_pin` rubric 已寫明此政策;
  語料庫中 10 則在舊 rubric 下把聲稱標為置頂的標註改標為 false,原答案保留在
  `superseded_labels`,沒有刪除。priority 精確度回到 1.0(兩個範圍),完整語料庫
  recall 0.5 —— 唯一漏報是已退休來源上的 Moondancer 招募貼文,規則沒有為它放寬。
  正向標註只有 2 則,門檻偏薄,之後的樣本應補進非聲稱類的置頂案例。
- **hashtag 只能加強訊號,不能單獨構成訊號 / A gate, not a strip**
  (規則版本 `2026-08-29.4`):hashtag 是作者為了觸及率貼上的標籤,不是對事件的
  陳述,但它一直被當成內容計分。一則問「自主作戰機器人是國防的未來還是恐怖的
  一步?」的貼文因為結尾掛了 `#DarkWeb` 拿到 2 分,足以留在 feed 裡;人工標註
  正好把這一則標成「應該隱藏」,而它是當時現役來源上僅剩的一個顯示誤判。
  **這個「當時」現在必須加上**:下一個 commit 就把 `@DailyDarkWeb` 退休了,
  而這條規則移動的 4 則貼文(2 則 DailyDarkWeb、1 則 MonThreat、1 則 TeamT5)
  全部落在退休來源裡,所以它今天對現役來源的可量測效果是**零**。它留下來的
  理由不是那 4 則,而是「hashtag 是怎麼運作的」這件事對每一個還在供稿的來源
  都成立;但誠實的讀法是:它修掉的是一整類錯,不是一個現在量得到的錯。
  現在的規則是:**把 hashtag 拿掉後如果一個訊號詞都不剩,分數歸零**。
  「gate 而不是 strip」這個區別就是整個量測結果:直接在計分前刪掉 hashtag
  雖然修好三則不一致,卻同時把一則阿根廷市政府系統存取權販售、一則
  MilleniumRAT 改寫成 C++ 的分析從 HIGH 降下來 —— 這兩則的威脅詞一半寫在
  正文、一半寫在標籤裡。全站 430 則有 4 則因此由 normal 變成 noise,
  沒有一則是情資:兩則 AI 話題釣互動、一則證照公告、一則思想領導文。
  `HashtagGateTests` 的五條斷言都用真實貼文當 fixture,並且做過兩次
  「故意改壞」檢查 —— 拿掉 gate 會壞一條,改成 strip 會壞四條。
- **對產業的意見不是一則事件報導 / Commentary is not an incident**
  (規則版本 `2026-08-30.4`):**第一人稱、沒有指名任何東西、又沒有具體事件句式**
  的貼文分數歸零。`@GossiTheDog` 談自己這一行的貼文占掉 46 個顯示誤判裡的 9 個,
  其中 3 則因為 `ransomware` 是 weight 3 而站在 HIGH。兩個條件都是必要的:
  只看第一人稱會弄壞 14 則真情資(`I wrote some detections for CVE-2026-66804`),
  只看「沒有指名」會弄壞 23 則(受害者列與中文公告);兩個同時成立修 8 則、
  壞 0 則。判斷「有沒有指名」的方法是找一個**不在句首的**大寫字或縮寫,
  而不是比對一份名字清單 —— 名單這條路已經量過並退掉了。
  細節、退掉的意見詞彙表與完整數字見下方「對產業的意見不是一則事件」。
- **只有一套引擎 / One engine, and it lives in Python**:`assets/app.js` 曾經帶著
  第二份評分引擎 —— `SIGNAL_RULES`、`CRITICAL_RULES`、`MARKETING_RX`、`postScore`、
  `tierForScore` 與十國比對正則 —— 以 `p.tier || tierForScore(postScore(p))` 當
  「後備」接在「回報誤判」連結與 CSV 匯出上。**叫它後備正是它腐爛的原因**:實測
  它已經與 `fetch_feed.py` 漂了三個方向 ——
  - 它的 CRITICAL 規則是 `2026-08-29.3` 之前那一套,不知道開頭 240 字元窗口、
    規模門檻 10,000、標題式句型與 `claims access` 的區別 —— 也就是人工標註量到
    置頂 precision 69.2% 的那一套;
  - 它的 `tierForScore()` 把 score ≥ 5 直接升成 CRITICAL,而 Python 的
    `tier_for_score()` 在任何版本都沒有這樣做過;
  - 它的台灣正則沒有 `平台中` 防護,會把已經修掉的那則巴拿馬誤判重新做出來。

  現在 `app.js` 只剩 `p.tier === "critical"` 這種讀欄位的判斷,國別只讀
  `p.countries`,沒有任何正則碰到貼文內容。缺 `tier` 的貼文在報告與 CSV 裡明確
  寫成 `unrated`,而不是被另一套規則偷偷判一次;它也**不會被隱藏** ——
  少一個欄位不該讓一則貼文從讀者眼前消失,這與「降級可見」是同一個原則。
  內建的示範貼文(第一次抓取前顯示的 placeholder)本來就是靠瀏覽器評分的,
  那條 `≥ 5` 規則把七則裡的四則標成 CRITICAL —— 漂移一直就擺在示範資料上給人看。
  現在示範貼文的 `tier`/`score` 直接貼上 `fetch_feed.py` 的答案,
  `BrowserDecidesNothingTests` 逐則重算比對,七條斷言全部做過「故意改壞程式、
  確認測試真的會失敗」的檢查(重新加回 `tierForScore`、給 `isPriority` 補一個
  分數後備、把國別正則放回 `matchCountry` 與 `COUNTRIES`、報告與 CSV 各自改回原樣、
  改掉一則示範貼文的 tier、在下拉選單裡多加一個 Python 不會產出的國別)。
  `COUNTRIES` 現在純粹是標籤表,所以它也被斷言必須與 `COUNTRY_RULES` 完全一致 ——
  多一個是永遠選不到東西的選項,少一個是資料裡有、讀者卻選不到的國別。

  **同一個 bug class 在 Python 這邊也有一份**:`fetch_feed.py` 相隔 60 行宣告了
  兩次 `URL_RX`,Python 不會抗議 —— 後面那個直接生效,所以
  `scoreable_text()`(在計分前把 URL 抹掉)一直用的是**觀測值抽取**那一版正則,
  不是它自己那一版。這兩者的需求正好相反:抹除必須吃到下一個空白為止,
  因為抹一半才是真正的失敗(`.../malware-report` 只留下 `malware` 會讓貼文被
  自己的引用計分);抽取則必須在引號與標籤處停下來,因為它抽到什麼就會原樣
  交給讀者。當時兩者因此分開命名為 `STRIP_URL_RX` 與 `IOC_URL_RX`。
  ——「一則引用一個字都不算」這個前提**後來被量出來是錯的**:引用的路徑正是
  發文者說了什麼,錯的只有網域(發文者的招牌)。計分那一版現在叫 `CITATION_RX`,
  丟掉網域與 query、留下路徑,理由與實測見下方〈一個 `<span>` 造出來的斷字〉。
  實測影響:430 則裡兩版正則只有 2 則抹除結果不同、**0 則分數不同**,
  所以這是潛在而非現行的錯,規則版本不變、feed 也不需要重建
  (重算 430 則的 score/tier/countries/iocs 與網站上的完全一致)。
  正因為沒有症狀才值得補結構性測試:`ShadowedConstantTests` 用 `ast` 掃
  `scripts/` 下每一個檔案,任何 module-level 名字宣告兩次就失敗 —— 斷言寫成
  「掃全部」而不是「檢查 URL_RX」,因為只盯已經咬過人的那一個,永遠抓不到下一個。
  四條斷言都做過故意改壞的檢查(把 shadow 加回去、把兩個正則指成同一個物件、
  讓 `scoreable_text` 改用抽取版、讓 `extract_iocs` 改用抹除版),
  並且在另一個 script 裡也試過重複宣告,確認 subTest 真的逐檔掃。

  **同一份名冊也有兩份 / One roster, two files**:`app.js` 的 `ACCOUNT_META`
  第一行註解就寫著「Mirrors the roster in `scripts/fetch_feed.py`」,而它沒有,
  也沒有任何東西在檢查。它自己那份 `category` 才是分類 chip、卡片顏色與來源清單
  實際使用的值,而 `fetch_feed.py` 每次執行都把 `categories` 寫進 `feed.json`
  **給沒有人讀** —— 這正是這個專案自己列為失敗模式的那件事。具體的漂移:
  `@DailyDarkWeb` 在這裡少了 `retired: true` 整整一週,只因為退休判斷剛好把兩份
  來源 union 起來才看起來沒事;六個退休來源的 `profile` URL 只存在於 `app.js`,
  Python 那邊根本沒有。而**來源清單是走 `Object.entries(ACCOUNT_META)`**,所以
  一個只加進 Python 名冊的來源不只不會出現在清單裡,它的貼文還會被每一個分類
  篩選丟掉 —— 兩者都不會拋錯,所以都不會被發現。

  現在讀者能據以行動的三件事(分類、是否仍在收錄、去哪裡自己查)由
  `roster_payload()` 一次發佈,`accountMeta()` 是唯一的解析點,清單走
  「資料 ∪ 本地」的聯集。中英文名稱與說明留在 `app.js`:那是呈現,
  Python 對它沒有意見。本地那份是離線後備(第一次抓取解析完成前 `index.html`
  就得先畫得出來),所以兩份都必須是真的 —— `DashboardLabelTests` 逐欄位鎖住
  每一個 handle(當時 14 個,現為 17 個)的 `category`/`profile`/`retired` 與雙語說明,另外斷言
  `ACCOUNT_META[` 在整個檔案裡**只能出現一次**。這條 gate 第一次跑就抓到上面那個
  `@DailyDarkWeb`。12 條斷言全部做過故意改壞的檢查,其中一次抓到我自己寫弱了的
  測試:原本只檢查 `data.categories` 這個字串有沒有出現在 resolver 裡,而
  `known:` 那一行也提到它,所以把真正決定分類的那次讀取刪掉,測試照樣過 ——
  改成把每個欄位鎖在它自己的賦值上。

  **第三份名冊,而且它在對讀者說謊 / The third copy, and the one that lied**:
  離線後備 `SEED` 也是一份名冊。它七則裡有三則是 `@DailyDarkWeb`、
  `@vxunderground`、`@MonThreat` —— 全部早已退休 —— 而每一則的文字都寫著
  「首次排程抓取後會顯示於此」,等於在冷啟動第一眼叫讀者等一批永遠不會來的貼文;
  另外兩則把只發在 Mastodon 的來源指去 x.com;四個現役來源完全沒有 placeholder,
  包括扛住整個 feed 的兩個洩密站追蹤器。它爛了不會有任何症狀:`fetch()` 一解析完
  就把它換掉,沒有任何讀者操作走得到這條路徑。
  舊測試確實存在,但第一行是 `assertEqual(len(posts), 7)` —— 它檢查的是
  「literal 裡剛好那七個 handle 的分數對不對」,不是「這是不是名冊」。
  所以 score 與 tier 一直是對的,`tags` 沒人管:五則的 chip 是手挑的,其中一則掛
  `other`(這個 tag 的意思是分類器什麼都沒找到)而 `classify()` 給的是 `darkweb`。
  現在是一則對一個現役來源,handle、profile URL、顯示名稱、score、tier、tags
  全部從 Python 推導,`SeedFallbackTests` 9 條斷言、12 次故意改壞全部抓到,
  並且把舊那條測試刪掉 —— 兩份「後備該滿足什麼」的定義正是這個 repo 一直在抓的
  那個缺陷。唯一不推導的欄位是 `countries`:`classify_countries()` 對 twcertcc 的
  placeholder 會回 `["taiwan"]`(那個來源在 roster 上就綁著國家),貼進去會讓冷啟動
  第一眼顯示「台灣警訊 1」。分數標錯只是 placeholder 上的標籤錯了,警示數字錯是
  一則不存在的警報。

  **同一件事的最小尺度:一個字串裡的兩份定義 / One rule, twice, inside one
  pattern**:`a|ab` 是兩份定義,而 `ab` 永遠不會生效 —— `a` 先比中了。這種東西
  累積了 19 個:`germany?|german`(可選的 y 早就把兩種拼法都吃了)、
  `stealer|…|infostealer`(兩個 pattern 各一份)、
  `compromis|…|indicators? of compromise`、`exploit|…|actively exploited`、
  `釣魚|網路釣魚|簡訊釣魚|語音釣魚`、`阻斷服務|分散式阻斷服務`、`密碼|帳號密碼`、
  `語言模型|大型語言模型` —— 複合詞排在它自己包含的那個詞旁邊;
  以及 weight-1 訊號規則結尾手寫的 `逮捕|起訴|查扣|制裁`,而兩行之上
  `LAW_ENFORCEMENT_SRC` 已經被組進同一個 pattern、四個詞全都帶進來了(共用字串
  是後來才有的那一半,所以留下的是它)。`MARKETING_RX` 那邊是
  `立即報名`/`會議報名`/`報名連結` 對上光禿禿的 `報名`,以及
  `our latest (podcast|blog)` 對上 `our (latest|new) (podcast|episode|report)` ——
  後者只有 `blog` 撐得起自己的位置,所以 `blog` 併進那個 group(順帶也開始收
  「our new blog」)。
  刪掉這 19 個之後**什麼都沒有改變**:430 則 feed 加 469 則 corpus,
  score、gate、`is_critical`、tags、countries 逐則比對,**0 筆不同**;
  被刪掉的每一個詞也逐一探測過仍然被認得(`infostealer` 仍然 score 2、
  `網路釣魚` 仍然掛 phishing、`German`/`Germany` 仍然判德國)。
  「沒有改變」正是重點而不是安慰 —— 死掉的 pattern 文字今天不花任何成本,
  卻永久誤導:它讀起來像是那個規則在抓那些詞,實際上抓到的是別人。
  `DeadAlternativeTests` 不是對 `MARKETING_RX` 斷言,也不對任何一張表點名,
  而是走遍**這個模組裡拿得到的每一個 compiled pattern**(全域變數、規則 tuple
  裡的元素、國別 dict 的值),因為下一個一定長在別的地方。做法是把每個
  alternative 展開成它能比中的字面字串,再問「把它拿掉之後,pattern 還會比中嗎」;
  展不開的(`.{0,30}`、`\w`、字元類)會被跳過並計數 ——
  `indicators? of compromise` 就是在展開學會 `?` 之後才現形的,
  所以測試裡那個「今天有 380 個展得開」的下限就是它實際看得見多少。
  14 次故意改壞全部抓到,其中一次抓到我自己寫壞的測試:
  self-probe 裡「這個構造必須拒絕展開」的案例原本寫成
  `assertEqual(None if expected is None else set(got), expected)` ——
  在 `expected is None` 時兩邊都是 `None`,那幾個案例等於什麼都沒測。
- **主題分類 / Topic tagging**:17 個主題標籤(含 `lawenforcement` 執法行動 ——
  逮捕、起訴、查扣、制裁與 takedown 原本沒有任何分類可以落腳)。分類規則只
  存在 Python(同上);`app.js` 只有顏色與中英文標籤對照表,`validate_data.py` 的
  合法標籤集也是從 `TAG_RULES` 推導,因此不會兩邊漂移。
  詞彙以「來源實際怎麼寫」為準而非教科書用語:TWCERT/CC 的每一則公告都寫成
  「廠商｜產品 - Missing Authentication」,通篇沒有 `vulnerability`、`exploit`
  或「漏洞」,所以具名的弱點類別(SQL Injection、XSS、Arbitrary File Upload、
  IDOR、Improper Access Control…)一律納入且權重為 2 —— 與中文的「漏洞」同級,
  因為寫得出弱點類別代表這是一則公告,而不是在談論漏洞這件事。
- **來源即主題 / When the source is the topic**:機器產生的單一用途 feed 帶著
  `topics` 與 `floor` 兩個欄位。兩個勒索軟體外洩站追蹤器對同一個事件的寫法
  不同 —— `ransomware.live` 寫 "Qilin has just published a new victim : X"
  (命中 `victim`,權重 3,進 HIGH),`ransomlook.io` 寫 "X By qilin"
  (什麼都沒命中,0 分,標成 `other`,以噪音被隱藏)。結果是同一批受害者公告
  一邊 40/40 全部可見、另一邊 36/40 全部看不到。受害者與幫派名稱就是貼文的
  全部內容,下週又是另一組名字,沒有任何詞彙修正救得回來;可知的是那個
  feed 的每一列都是勒索軟體幫派公布受害者。分數下限訂為 3,是因為同一個事件
  寫成散文時本來就是 3 —— 這是讓兩個追蹤器一致,不是新增一套判斷。
  代價是那兩個 feed 若發布網站公告會被當成受害者貼文計分;這僅限於「每一列
  都是同一種事件」的 feed,不是通用機制。同一個機制的第三個欄位 `country`
  見下方「來源即國別」。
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
  字型(Chakra Petch、IBM Plex Mono,SIL OFL 1.1)自 2026-12 起放在 `assets/`
  由本站提供,不再向 Google Fonts 載入,訪客的 IP 因此不會送到 Google;中文字
  使用訪客系統字型(完整的繁體中文網頁字型有數 MB)。CSP 因而收緊為
  `style-src 'self' 'unsafe-inline'; font-src 'self'`,不再列任何外部主機。
  `ContentSecurityPolicyTests` 檢查三件事:四頁的 policy 逐字相同(複製四份的
  東西會漂);**任何縮限 `default-src` 的 fetch directive 都必須把 `'self'` 帶上**
  (`font-src` 曾經漏掉它,而那時看不出任何差別);頁面、樣式與腳本不得再出現
  外部字型主機,且樣式表列出的每個字型檔都必須在發布清單 `PUBLIC_ASSETS` 內。
  「四頁」指測試涵蓋的 `index.html`、`archive.html`、`metrics.html`、`label.html`;
  後來新增的 `events.html` 用同一份 policy,三項檢查中只有「不得出現外部字型主機」
  那一項涵蓋它,另外兩項仍只看這四頁;`privacy.html` 沒有腳本,另用一份更嚴格的
  policy(`default-src 'none'`)。
- **四頁共用的東西只放一份 / One copy of what every page shares**:網站圖示
  (`rel="icon"`)原本是一段 500 字元的 `data:` URI,直接貼在 `index.html` 與
  `archive.html` 裡,而 `metrics.html`、`label.html` 根本沒有這一行 —— 這兩頁
  每次首次載入都去要 `/favicon.ico` 然後吃一個 404。這種缺漏在瀏覽器裡看不出來
  (沒有圖示不會壞,只會安靜地少一個),而它會發生的原因就是那段 payload 是
  「貼」進頁面的:多一頁就要記得再貼一次。現在改成 `assets/favicon.svg` 一個檔案、
  四頁各指一行。`PageResourceTests` 測兩件事,都不是「metrics.html 有沒有 icon」:
  每一頁都要宣告 icon、四頁必須指向同一個,而且那個位址不能是內嵌 payload
  (四份一模一樣的 payload 仍然是四份,正是它會漏掉兩頁的原因);以及頁面引用的
  每一個本地檔案都必須真的存在 —— payload 換成路徑之後,路徑打錯就是同一個 404
  換一條路回來,而且一樣在任何瀏覽器裡都看不出來。
  (2026-12-30:`events.html` 與 `privacy.html` 是後來新增的頁面,`events.html`
  正好又漏了這一行,這次補上;六頁現在都指向同一個檔案。)
- **第三方程式碼 / Third-party code**:抓取端只用 Python 標準函式庫、前端是五個
  手寫的 `.js`,所以這個 repo 的第三方程式碼就是 `.github/workflows/` 裡用到的
  action(目前九個)。它們都釘在 commit SHA 上、後面用註解寫版本
  (`actions/checkout@3d3c42e5... # v7.0.1`)—— 供應鏈上這是對的做法,但單獨
  這一半就是**永遠不會動的 pin**:SHA 不會收到安全修補。
  `.github/dependabot.yml` 是另外一半,它會把 SHA 與那行註解一起改掉
  (那行註解存在的唯一理由就是給它讀)。兩半各自看都像做完了,所以
  `ThirdPartyCodeTests` 兩半都測;而且第二條是對「repo 裡實際存在的每一種
  manifest」測,不是對今天唯一的 `github-actions` 測 —— 哪天多一個
  `requirements.txt` 或 `package.json`,沒有人會記得那也要來這個檔案宣告一次。
  反向也測:宣告了一個 repo 裡沒有對應 manifest 的 ecosystem,是一段永遠不會
  執行的設定。
- **回寫資料 / Writing data back**:有三個 workflow 會把產生出來的資料寫回分支
  (`fetch.yml`、`evaluate.yml`,以及 `publish.yml` 的 `record-commit` 回寫
  `data/publication.json`),而前兩個原本都是一句 `git push`。這句只要在
  checkout 之後有任何 commit 落到分支上就會被拒絕,而被拒絕的代價是**整次執行的
  資料就丟了**:情資流要等下一次排程(每日兩次,間隔約 8 或 16 小時),月抽樣要等下個月 1 號。
  `concurrency: darkwatch-data-writes` 常被當成這件事的解法,它不是 —— 它只讓這個
  repo 自己的 workflow 互相排隊,看不到有人從筆電上 push。實測過去 100 次執行
  **一次都沒發生過**,所以這不是 bug 報告,而是「哪天發生時損失一天資料還是重試一次」
  的差別。現在的做法是 rebase 之後重試,最多三次:`git pull --rebase --autostash`
  (`--autostash` 是為了將來 —— 今天這三個 job 在 push 前沒有未 staged 的變更,但
  有一天會有),任何地方都不用 `--force`(重試的前提就是別人的 commit 已經在那裡,
  `--force` 會把它變成有人的工作消失),rebase 衝突就用 `::error::` 大聲失敗,因為
  那代表對方改的是同一個產生檔、需要人看。這段 shell 不是只讀過就算:
  測試時把 workflow 裡**實際會執行的那段文字**抽出來,在本機用一個 bare repo 當
  origin、兩個 clone 分別當 job 與人,跑了四種情況(沒人搶、無事可 commit、
  有人推了不相干的檔案、有人推了同一個資料檔),並且每一種都確認對方的 commit
  還在。`DataWriteBackTests` 則是把形狀鎖住:**任何**會 push 的 workflow 都必須
  rebase 重試、必須有上限、放棄時必須 `::error::` 且 `exit 1`、不准出現 `--force`、
  而且必須跟其他寫入者拿同一把鎖(比對時會先把註解行拿掉,否則一句
  「no --force anywhere」的註解就能同時騙過兩個方向的檢查)。
- **可讀出來 / Accessibility**:控件叫什麼名字、開關現在是哪一邊,這兩件事在螢幕上
  都看不出少了 —— 所以都爛掉了。最清楚的是亮/暗色切換:同一個控件在四個頁面各寫
  一次,標註工作台那一份的內容整個就是「◐」(沒有名字),而它負責的那個狀態在
  metrics 與 label 兩頁都只存在於頁面顏色裡、沒有任何地方記著。跟這個 repo 其他
  缺陷同一個形狀:一條規則有 N 份定義,其中幾份是謊。這次一起
  修的還有:情資流與指標卡片區原本掛 `aria-live`,於是每次篩選、排序、載入更多、
  切語言、每 10 分鐘自動更新都會把整份清單唸一遍 —— 現在情資流改成一行
  `role="status"` 只講「目前顯示 N 則,共 M 則」,卡片區則是**給它一個名字、不是給它
  一個擴音器**;`#alert-bar` 動態加上的 `role="button"` 被刪掉(它裡面有一個
  `<select>`、一個輸入框和三個按鈕,一個 `role="button"` 祖先會把它們全部壓平,而
  `#alert-view` 本來就是真的按鈕、顯示條件與 handler 完全相同,所以鍵盤使用者一直都
  有這個操作);標註工作台的 Yes/No 只用 CSS class 記答案,現在補上 `aria-pressed`,
  並讓每一組被它要回答的那句問題命名(30 張卡片各三題,否則是 180 個一模一樣的
  按鈕);placeholder 不是
  名字(欄位一有內容它就消失),搜尋框、關鍵字框與 30 個備註欄現在都有 `aria-label`;
  加上 skip link(情資流前面隔著 header、hero、meta、警示條與五組篩選),`載入更多`
  按下後會把焦點移到新按鈕上(原本的按鈕已經被重繪掉了)。給讀屏用的隱藏文字用
  `clip-path:inset(50%)`,不是 `display:none` —— 後者連讀屏也拿不到,而畫面看起來
  完全一樣。
  測的規則同樣不是缺陷本身的名字:`AccessibleNameTests`(11 條)測的是
  **每個控件都要有某一條取得名字的路徑**(標記裡的文字、`aria-label(ledby)`、
  `title`、`data-i18n`、包住它的 `<label>`、或該頁 script 對它寫入名字 —— 別名
  `const btn = $("x")` 也跟著追,不然寫成別名的控件會被誤判成沒名字)、
  **宣告了狀態就要有程式會改它**(寫死的 `aria-pressed="false"` 比沒有更糟)、
  **同一個控件的多份複本必須暴露同一組 `aria-*`**(比屬性名稱、不比值,所以下一個
  控件需要哪個屬性不必寫進測試)、**會自我播報的區塊不能是被整段重寫的清單**、
  **隱藏文字必須有人指名或自己播報**,以及「◐」這種**只有符號等於沒有名字**
  (判準是它是硬寫的字串字面值 —— 在一個雙語頁面上,沒被翻譯就代表它從來不是標籤)。
  另外兩頁的一致性也鎖住:`index.html` 與 `archive.html` 只准差在 `data-mode` 與
  `<title>`,而 `<title>` 又反過來被要求必須不同。
  兩邊各測自己看得到的東西:`tests/test_metrics_dashboard.mjs` 新增 8 項是**繪製當下**
  的行為(卡片區的名字有沒有被翻譯填進去、表頭有沒有 `scope`、圖表的替代文字是不是
  這個語言、切換深色後 `aria-pressed` 有沒有跟著翻面),Python 測的是**檔案結構**。
  這條界線是踩到才畫的:node 那個 harness 不解析 HTML、每個 `getElementById` 都當場
  捏一個元素出來,所以去斷言一個「頁面作者寫在 HTML 裡」的屬性,會變成 null 跟 null
  比對然後通過。目前的缺口:`assets/app.js` 只有抽出個別函式的小型 harness
  (`tests/test_phase0_browser.mjs` 等),沒有整頁的 DOM harness,所以情資流那句
  計數與「載入更多」之後的焦點移動只有結構層的斷言(呼叫點存在),沒有行為層的。
- **來源健康監控 / Source health**:每次抓取後會檢查各帳號連續失敗次數。達到
  WARN(≥5)或 ALERT(≥10)門檻時,自動建立或更新一張固定標題的 GitHub Issue
  (`DARK//WATCH — Source health status`),方便維護者及時處理失效來源。
- **降級可見 / Degradation is visible to the reader**:抓取只要有一個帳號成功,
  `generated_at` 就會更新、「本次新增」也會是正數,網站看起來完全健康 —— 即使
  12 個來源只剩 2 個在供稿(這正是 Nitter 死亡後的實際狀況)。因此
  `fetch_feed.py` 會寫入 `accounts_ok`、`accounts_total` 與 `source_health`
  (`ok` / `degraded`(回報數低於半數)/ `down` / `unknown`),
  前端據此顯示「來源回報 7/8」計數與紅色降級橫幅。
  另外,一個 feed 可以回 200、格式完全正確,而最新一則已經超過 120 天保留
  期限 —— 那些貼文全部會被清理掉,來源實際貢獻為零,卻仍算「成功」。
  這種情況記為 `stale_feed` 而不是 `ok`(門檻直接沿用保留期限,不是另訂一個
  判斷)。`@DailyDarkWeb` 就是這樣被抓出來的:`dailydarkweb.net/feed/` 一直
  回 200、格式也沒問題,但最新一則是 2026-04-27,已經比保留期限舊了四個月。
  它現在已經退休(見上方「已停止收錄」)—— 值得記下來的其實是另一半:
  `account_failures` 累到 **19 次**才有人動手,那是 `ALERT_THRESHOLD` 的
  將近兩倍。機制正確地講了一個多星期,沒有人在聽,所以這一段量到的不只是
  一個死掉的 feed,還有「通知有沒有被讀」這件事本身沒有被量。
  門檻(`DEGRADED_BELOW_RATIO`)刻意放在 Python 而非瀏覽器,以便被測試涵蓋、
  不會像評分規則那樣兩邊漂移;`validate_data.py` 也會驗證這三個欄位與
  `account_status` 一致。原有的 26 小時橫幅仍然保留,它擋的是另一種故障:
  排程完全沒跑。
- **來源健康有了歷史 / Which sources, not just how many**:上面那套只回答
  「幾個來源在供稿」。**「哪幾個」在 52 份快照裡一個字都沒有** —— 而其中
  **38 份是降級狀態**,包含 8/20 到 8/28 整整九天只剩 12 個來源中的 2 個活著,
  而那九天的紀錄沒辦法指出任何一個死掉的名字。更貴的是另一種:連續幾次執行
  記著 9/12、10/12、9/12、10/12,那可能是一個來源在閃爍,也可能是兩個輪流壞,
  單看數量分不出來 —— 而這兩件事的處理方式完全不同。
  現在每份快照多帶一個 `failing`(`{handle: 狀態}`,例如
  `{"twcertcc": "stale_feed"}`),健康時就是 `{}`。`validate_data.py` 對**每一行**
  驗證 `len(failing) == accounts_total - accounts_ok`,並拒絕把狀態是 `ok` 的來源
  列進去 —— 否則「哪些來源壞了」又會變成兩個各自為政的答案。
  **舊的 52 行沒有回填**:`data/feed.json` 的 git 歷史其實還留著每次的
  `account_status`,技術上補得出來,但 metrics 的價值在於每一行都是那次執行
  自己看到的東西;拿別處重建的數字填進去,代價高過那九天值得的。
  `metrics.html` 的來源面板因此多了一條逐次紀錄:一個方塊一次排程抓取,
  左舊右新,滑過去看得到當時的失敗原因。**只畫有記錄的執行** —— 沒記的舊快照
  就不畫,補成綠色等於替那九天編一段這個檔案從來沒說過的歷史;**重建也不算**,
  它沒有連線,狀態是沿用上一次抓取的,算進去會把一次故障報成好幾次。
  順手修掉同一個面板上的一個假警報:它列的是 `categories` 的 14 個 handle,
  而 6 個退休來源沒有 `account_status`,於是被畫成紅色的 `Failed · unknown`
  —— 情資流那一頁同時寫著「8/8 正常」。又是一個問題兩個答案,而大聲的那個是錯的。
- **通知有沒有被送出去 / The alert that was built and dropped**:上面說
  「機制正確地講了一個多星期,沒有人在聽」。26 小時那條**連講都沒講**:
  `build_report()` 正確地把 stale 判成 ALERT、正確地寫好內文,而
  `main()` 用「有沒有帳號超過 WARN」決定要不要發出去 —— 而那份清單在這條警報
  唯一存在的意義發生時**必然是空的**:一個三天沒被寫過的檔案,裡面每個帳號
  都是健康的,因為它被寫下來的那一刻它們確實健康。內文每次都被組好,然後丟掉。
  `build_report()` 一直有單元測試,而且一直是綠的;**沒有任何測試碰過那一行
  決定有沒有人會看到它的程式**。現在 `main()` 看的是 `has_alert`,並且有一個
  mock 掉 `create_or_update_issue` 的測試在檢查「真的送出去了」而不是「內文對」。
  同時把健康報告依**處理方式**分成兩節:抓不到的(`error`、`http_*`)去查 URL,
  回得來但送不出東西的(`stale_feed`、`empty`)重試沒有意義,該做的是退休。
  原本兩種混在同一張表、共用同一句「檢查 URL 然後等下次重試」,對
  `stale_feed` 而言前後兩半都是錯的。

## 評鑑閉環 / Evaluation loop

1. **自動指標**:每次抓取將來源成功率、新增數、CRITICAL/HIGH/噪音率、
   「其他」標籤率、翻譯率、觀測值覆蓋率、十國警示量與清理原因寫入
   `data/metrics.jsonl`,並**全部顯示在 `metrics.html`** 上:八張比例卡、
   六條趨勢線(點圖例可隱藏單條,六條同時顯示會太擠)、十國警示量、
   本次清理原因(哪一條規則丟掉了多少則)、帳號連續失敗數與逐次的成敗紀錄
   (`failing`,見上方「來源健康有了歷史」),以及每次執行的原始數字。收集了卻沒人看得到的指標,跟沒有收集是一樣的 —— 這是與
   「降級可見」相同的問題,只是對象從讀者換成維護者。
   這面板上線後立刻指出兩個問題:其他標籤率 45%、噪音率 37%。追下去發現
   45% 不是一個問題,而且底下藏著更嚴重的一個:195 則未分類的貼文裡有 **131 則
   分數為 0**,也就是被當成噪音、預設不顯示給讀者 —— 其中包括 TWCERT/CC 全部
   20 則針對台灣廠商的弱點公告、DarkWebInformer 關於數十萬人個資在論壇流通的
   標題,以及 RansomLook 的受害者公告。**「其他標籤率」只是症狀,真正的病是
   真情資被藏起來。**修正後(規則版本 `2026-08-29.1`):

   | 指標 | 修正前 | 修正後(當時) | `2026-08-31.2` 時 |
   |---|---|---|---|
   | 其他標籤率 | 45.4% | 19.3% | **25.1%** |
   | 噪音率(預設隱藏) | 37.4% | 21.9% | **24.0%** |
   | CRITICAL | 45 | 45(未動) | 47 |
   | HIGH | 127 | 176 | 174 |

   CRITICAL 規則刻意沒有改動,而且沒有任何一則貼文被降級。
   **其他標籤率為什麼從 19.3% 回升到 23.0%**:`classify()` 過去連貼文自己的
   連結一起讀,430 則裡有 20 則的 tag 只存在於網址或 @ 提及裡,其中 17 則是
   `darkwebinformer.com` 這串字被當成「darkweb」這個主題。修好之後有 17 則
   失去最後一個 tag,而其中 16 則是普查標記為「應隱藏」的貼文。**一個覆蓋率
   因為謊言停止計分而上升,方向是對的**,把它壓回去只能靠把假的 tag 加回來。
   剩下的部分是**應該**留在「其他」的:GTA 5 通關心得、Anno 1503 遊戲配樂、
   Mastodon 玩笑、Group-IB 的行銷系列標題、只有一條連結的自我回覆。把這些也
   標起來只會讓指標變成謊言、讓網站變差,所以 `tests/test_fetch_feed.py` 用
   真實貼文明確斷言它們必須維持 `other` 且維持噪音。這個比率該讀成「約五分之
   一」,不是「還有 25% 沒修好」。
   **後來這兩個比率又各往上走了一段,而那是刻意的**:`2026-08-30.3` 與
   `2026-08-30.4` 兩道 precision gate(廠商文案形狀、第一人稱評論)一共把 12 則
   貼文送進噪音(90 → 102;表格那格的 91 則是 `campaigns?` 把一則升出噪音之前的
   數字,所以整段看是 21.2% → 23.7%),其中 8 則同時失去主題標籤
   (99 → 107,23.0% → 24.9%)—— 因為 `classify()` 與 `score_post()` 共用同一個
   gate。**這兩個比率量的是「有多少貼文沒有被當成情報」,不是「有多少貼文壞掉」;
   普查說這 12 則全部都該隱藏。**同一段時間 fp 從 50 掉到 38,recall 一位不差。
   要壓低噪音率隨時可以 —— 把這 12 則放回讀者的首頁就行。
   `metrics.js` 的渲染由 `tests/test_metrics_dashboard.mjs` 用 DOM stub 實測
   (不裝任何套件),`tests/test_fetch_feed.py` 另外驗證 Python 產生的每個
   清理原因、國別與主題標籤在前端都有中英文標籤 —— 這類漂移不會讓程式壞掉,
   只會把 `stale_pinned`、`hongkong` 這種原始鍵值直接印給讀者看,或讓一個
   新標籤在篩選列裡靜靜地不存在。
   分類規則本身由 `ClassificationCoverageTests` 涵蓋:每一條斷言用的都是
   `data/feed.json` 裡的真實貼文,兩個方向都測 —— 該分類的必須分類、
   該留在「其他」的必須留下。
2. **人工 ground truth**:每月 1 日 workflow 以固定 seed 分層抽 30 則到
   `data/evaluation-sample.json`。抽樣前會核對啟用來源、26 小時新鮮度及上次抽樣快照。
   只取抓取時間往前 30 天內發布的文章，以來源加貼文 ID、正規化原文兩種方式去重。
   歷次抽過但未作答的文章也會排除。共用一個群組網址的不同文章仍可入選。
   若來源過期、沒有更新快照或未滿 30 筆，工作會失敗並保留既有樣本，不發新提醒。
   待下一次成功抓取後，在 Actions 手動重跑 Prepare monthly human evaluation；
   同月已有樣本時不會重抽。`--force` 仍須通過新鮮度和去重檢查。
   既有樣本可單獨執行 `--score`，無須重抽。

   在本機 `label.html` 核對批次時間，或用以下指令產生同一批次的盲標工作表。
   已作答的工作表不會被覆寫。舊批次匯出檔不能套用至新樣本。
   工作表和樣本都只供本機標註，公開儀表板顯示彙總資訊。

   ```bash
   mkdir -p .local
   python scripts/evaluate_sample.py --worksheet --worksheet-file .local/monthly.json
   # 填寫 labels，再執行下一行
   python scripts/evaluate_sample.py --apply-labels --worksheet-file .local/monthly.json --score
   ```

   也可直接在本機當期樣本的 human 欄位人工填入 `should_show`、`should_pin`、
   `should_taiwan_alert` 後執行:

   ```bash
   python scripts/evaluate_sample.py --score
   ```

   系統會將三項 precision/recall 寫到 `data/evaluation-results.json` 並顯示於趨勢頁。
   **稀有類別抽不到就等於沒量**:台灣警示這一項,`precision`/`recall` 整整一個月
   都是 `null` —— 30 則樣本全部是真陰性。原因是抽樣而不是規則:台灣只佔 78 則
   帶國別貼文裡的 20 則,六個名額從共用的 `country_alert` 分層抽,期望值是 1.5 則,
   抽到 0 則是常態。因此 `taiwan_alert` 獨立成一個分層,而且排在 `critical` 前面
   (排後面的話,同時是 CRITICAL 的台灣警示會被歸走,分層又空了)。
   `precision` 修好了,`recall` 沒有 —— 30 則樣本估不出稀有類別的召回率。
   但整個 feed 只有 430 則、共 176k 字元,所以台灣這一題**直接普查**,不估計:

   ```bash
   python scripts/evaluate_sample.py --worksheet --all --worksheet-file .local/census.json
   python scripts/evaluate_sample.py --apply-labels --worksheet-file .local/census.json --labelled-by "..." --score
   ```

   **標註要盲**,因為到目前為止標註的人就是寫規則的人 —— 工作表刻意只放
   handle、日期與貼文原文,`tier`/`score`/`countries`/`prediction` 一個都不給
   (`tests/…LabellingLoopTests` 明確斷言這些欄位不存在),判準
   (`LABEL_RUBRIC`)在動手之前先寫死,而且樣本與工作表共用同一份 ——
   兩份判準就是兩套標準。`--apply-labels` 只搬「真的答了」的欄位,所以普查
   一題不會抹掉樣本三題的既有標註;`merge_corpus()` 同樣改成逐欄合併,
   它原本是整份指派,會在普查後緊接著評分時把那 30 則的普查答案清成 `null`。
   `label.html` 標註工作台原本把 `tier`、`score`、抽樣層與「系統判定:是」直接
   印在作答按鈕旁邊 —— 這是每月排程的提醒信實際指過去的那個工具,也就是說
   整套流程最容易被定錨的地方就在這裡。現在這些欄位一律等該題作答後才揭露
   (未作答時標頭只顯示日期,與 CLI 工作表一致),答完再看仍然有用:
   一致/不一致的回饋不可能再改變已經記下的答案。

   結果(556 則語料庫;台灣警示與顯示/隱藏兩題都是 430 則全站普查,
   置頂仍只有 60 則):

   | 任務 | labeled | precision | recall |
   |---|---|---|---|
   | 台灣警示 | **539** | **100%**(tp 20 / fp 0) | **100%**(fn 0) |
   | 顯示/隱藏 | **540** | 93.6%(60 則時)→ **91.4%**(fp 37) | 95.0% → **98.5%**(fn 6) |
   | CRITICAL 置頂 | 60 | 69.2% → **100%** | 81.8% → **100%** |

   顯示/隱藏的 precision 往下走,是因為分母從 60 變成 453,不是因為規則變差 ——
   詳見下方「把隱藏的那 99 則也標了」。recall 那一格則是普查之後真的動了規則:
   16 個 fn 先修掉 8 個、再修掉 1 個(`campaigns?`),precision 同時從 85.8%
   微升到 86.11%,見「作者自己標的警示格式」與「量測全部過關、還是退掉的
   一份清單」。precision 那一格接著也真的動了三次:兩個「文案形狀」讓 fp 從 50
   掉到 46(現役來源 19 → 15),再由「第一人稱評論」的 gate 掉到 38
   (現役 15 → 12),最後由「一則引用要怎麼讀」掉到 37(現役 12 → 11);
   見「廠商部落格不需要提到研討會」、「對產業的意見不是一則事件」與
   「一個 `<span>` 造出來的斷字」。最後一個 fn 是 `cease and desist`(7 → 6),
   見「一則貼文要多罕見才不值得寫一條規則」。表格裡的百分比後來又往上走了一次,
   而那一次**沒有動任何規則、也沒有修掉任何一個 fp 或 fn** —— 見下方
   「分母不是進步」。

   台灣那 20 則真警示全部來自 TWCERT/CC 的弱點公告,而 430 則裡沒有任何一則
   非 twcertcc 貼文是真的台灣事件 —— 所以這個 100% 主要驗到的是**來源即國別**
   那個 roster 判斷是對的,文字規則在這份語料上一則都沒貢獻,也一則都沒誤判
   (`平台中` 那個修正守住了)。TeamT5 的 TAS/SEMICON/InfoSec Taiwan 文案是
   刻意判成 FALSE 的那一類:台灣公司是**報導方**,不是受害者。
   代價要講清楚:標註者與規則作者是同一人,盲標與事先寫死判準只降低這個偏差,
   不能消除它。
   同一次評分立刻抓到 CRITICAL 規則兩個缺陷:
   `MyNewTerm Applicant Data on 142,653 Users Offered as a One Time Sale`
   這種 DarkWebInformer 的簡短標題只判到 HIGH,而 DailyDarkWeb 的
   `🚨 ZSTORE: … 2,589 Records Leaked`、`美國懸賞伊朗駭客` 與 campuscodi 的
   每日彙整標題卻被置頂 —— 置頂規則是照散文式寫法調的,對標題式來源失效,
   而且不看規模。這與 `ransomlook`／`twcertcc` 完全同一類問題。

   **這正是花錢標 469 則的用途**:規則改完當場拿語料庫評分,不必等下個月。
   修正後(規則版本 `2026-08-29.3`,規則本身見上方「評分與置頂」):

   | | 修正前 | 修正後 |
   |---|---|---|
   | 置頂 precision | 69.2%(fp 4) | **100%**(fp 0) |
   | 置頂 recall | 81.8%(fn 2) | **100%**(fn 0) |
   | CRITICAL 則數 | 45 | 47 |

   60 則標註過的貼文現在**沒有任何一則不一致**。組成換掉了 19 則:新增 10 則
   真實的受害者資料販售／外洩(標題式寫法原本一律漏掉),移除 9 則 ——
   每日彙整與美國懸賞公告(開頭窗口)、兩則 UAE `claims access to`(見下)、
   四則規模在門檻以下(1,292／2,589／4,000／1,000 筆),以及那句 mastodon 玩笑話。
   `claims access to` 這個詞組刻意移除:賣家「出售存取權」是活的入侵,記者寫
   某個帳號「聲稱擁有某份 PII 的存取權」是關於資料的說法 —— 這一個詞把兩則
   UAE 查詢服務貼文都置頂了,而它們沒有任何其他事件句式。但加上修飾語之後
   `claims` 就允許:`Claims Persistent Administrative Access to <政府體系>`
   是活的立足點,全站測過這個限定寫法不會多命中任何貼文。
   `Breach of <大寫的具名對象>` 是唯一一條**刻意不加 `re.I`** 的規則 ——
   大寫字母就是這條規則的全部依據(具名受害者是事件,`breach of contract`
   不是),開了 `re.I` 之後 `[A-Z]` 什麼都吃,規則就對任何一句提到 breach 的話
   生效。
   代價要講清楚:置頂 recall 那兩個 fn 是靠這兩條新規則修掉的,每條背後只有
   **一個**標註例子(IMCO、沙烏地),所以這個 100% 已經有一部分是擬合出來的,
   誠實的數字是下個月新抽樣本那一組。另外一則真實的 500 GB 土耳其 HR 服務商
   外洩(`Baltas`)仍然只有 HIGH:它是一則「兩起先前指控可能有關聯」的追蹤更新,
   規模數字落在第 313 字元,開頭沒有任何事件句式 —— 這是開頭窗口的已知代價。
   這次也修掉一個讓上面這張表根本量不出來的問題:趨勢頁「30 則樣本」那一組
   數字是拿**抽樣當時凍結在檔案裡的 `prediction`** 算的,不是現在的規則。
   樣本那一組因此永遠反映抽樣那個月的規則,改規則不會動它 —— 語料庫 60 則
   已經一則不一致都沒有,樣本那 30 則卻還在報 33.3%,同一套規則在趨勢頁上
   並排顯示兩個數字。現在兩個 scope 都走 `predict_now()`;檔案裡的 `prediction`
   保留下來,但它記的是「那個月讀者實際看到什麼」,是出處,不是 ground truth。
   `LabellingLoopTests.test_the_corpus_is_used_as_a_regression_gate` 把語料庫
   接成迴歸閘門:斷言寫成「不得比已出貨的數字更差」而不是「等於 1.0」,
   因為未來的修改**可以**用一點置頂 precision 換 recall,只是必須是刻意的。
   `CriticalPinningTests` 每一則測資都是真實貼文,而且每一條斷言都做過
   「故意改壞程式、確認測試真的會失敗」的檢查(14 條全數通過,其中一條
   原本只斷言 `score <= 2`,兩個分支都成立,等於什麼都沒測)。
   趨勢頁原本只畫 30 則樣本那一組數字,`corpus` 區塊寫進檔案卻沒有任何地方顯示 ——
   也就是普查唯一有意義的那組數字讀不到。現在兩組並列(各自標明 labeled 筆數),
   `tests/test_metrics_dashboard.mjs` 的 DOM stub 也改成真的載入
   `data/evaluation-results.json`(它原本對每個 JSON 請求都回 `{}`,所以人工
   評鑑面板從來沒有被任何測試渲染過)。
   `predict_now()` 每次都用「現在的規則」重算,所以規則一改就立刻被評分,不必
   等下個月的抽樣。它必須把 `handle` 傳進**每一個**規則函式,而這裡已經錯過兩次
   (先是 `classify_countries`,後是 `score_post`)—— 少傳一次的後果是評鑑器
   在評一套網站沒有在跑的規則:漏掉 `score_post` 的 `handle` 就會把兩個外洩站
   追蹤器判成 0 分、應隱藏,而網站上它們是 HIGH。`tests/test_fetch_feed.py`
   的 `EvaluationPredictionTests` 現在對每一個經由 handle 生效的規則都有一條斷言。

   **退休來源分開算 / A second scope, for the sources that still exist**
   (規則版本 `2026-08-29.4`):三項裡只有「顯示/隱藏」沒到 100%,而先量了一件事
   再動規則 —— 469 則語料庫有 **155 則(34%)**來自四個已停止收錄的帳號
   (MonThreat 44、vxunderground 43、DailyDarkWeb 42、TeamT5_Official 26),而當時
   5 個不一致有 **4 個**出自它們。**大部分的誤差來自三分之一、而且正在離開的語料**:
   這些帳號沒有 feed 可抓,不會再有新貼文,照這個數字調門檻就是對死掉的來源過擬合。
   所以 `score_corpus()` 改成報**兩個 scope**,而不是拿一個換掉另一個 ——
   與「樣本 / 語料庫」並列是同一個做法,理由也一樣:讓一個 scope 悄悄代表
   另一個,是指標失去意義的標準路徑。全語料庫是**讀者今天實際看到的**
   (退休來源的貼文仍會顯示到 120 天視窗過期,所以它的誤判是還看得到的誤判);
   現役 scope 是**下個月規則還會被評到的**。

   分完 scope 之後,現役來源上只剩 1 個 fp、1 個 fn(當時的 36 則標註;普查之後
   這兩個數字變成 19 與 16,再修掉一輪之後是 19 與 8,都見下)。fp 不是靠調門檻修的,
   是追到一個可以一般化的機制(hashtag 被當成內容計分,見上方「hashtag 只能
   加強訊號」);fn 量過之後刻意不修 —— 那是 GossiTheDog 講 Xcancel/Nitter 收到
   `cease and desist` 的貼文,而 430 則裡只有這一則提到這個詞,任何規則都只會
   是對單一例子的擬合。

   | 顯示/隱藏(普查之前) | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 60 | 91.7%(fp 4) → **93.6%**(fp 3) | 95.7%(fn 2) |
   | 僅現役來源(下個月會被評的) | 36 | 97.3%(fp 1) → **100%**(fp 0) | 96.7%(fn 1) |

   **退休一個來源不會讓數字變好看,這一點要講清楚**:退掉 `@DailyDarkWeb` 之後
   現役 scope 的 recall 從 97.3% 掉到 96.7%,而不是升上去 —— 它那 8 則標註過的
   顯示/隱藏貼文全部判對(7 tp + 1 tn),所以移走它只是把 tp 從 36 減到 29,
   那唯一的 fn 留在原地。分母變小是量測變弱,不是成績變好;
   `LabellingLoopTests` 的現役 recall 下限也因此**刻意從 0.97 調到 0.96**,
   並在程式碼裡寫下原因 —— 迴歸閘門的下限往下走而沒有理由,它就不再是閘門了。

   當時剩下的 3 個 fp 全部來自退休來源:一則 TeamT5 掛 `#Cybercrime` 但正文自己
   就寫了 `underground forums, dark web marketplaces`(所以 hashtag gate 碰不到它),
   以及兩則 vx-underground 的閒聊。迴歸閘門**兩個 scope 都鎖**:只鎖全語料庫,
   會讓傷害現役來源的修改躲在 155 則退休貼文後面;只鎖現役 scope,就不再看著
   讀者接下來四個月還看得到的那些貼文。
   趨勢頁的人工評鑑面板因此變成三個 scope 並列,每一組都標明 labeled 筆數與
   排除筆數;`tests/test_metrics_dashboard.mjs` 斷言第三組真的少了貼文、
   並且把少掉的則數印在頁面上(則數從 `evaluation-results.json` 讀,不寫死)。

   **把隱藏的那 99 則也標了 / Censusing the layer nobody grades**
   (未動規則,`RULES_VERSION` 不變):上面每一個顯示/隱藏數字都是在
   **60 則**標註上算的,而那 60 則絕大多數是規則**已經決定要顯示**的貼文。
   被隱藏的 noise 層從來沒有人標過,所以「規則把真情資藏起來」這件事在任何
   指標上都不會出現 —— 上一次發現 131 則 0 分真情資,就是這樣漏掉的。
   這次把整個 feed 的 430 則全部盲標一次 `should_show`。

   為什麼不是只標那 99 則:**只放 99 則的工作表不是盲的**。挑選本身就是預測
   (「這個檔案裡每一則都是規則判要隱藏的」),標註者一打開就已經被推向
   「隱藏」。要問「規則在它藏起來的 99 則裡召回率多少」,唯一盲的作法就是
   把 430 則全部標完 —— 這也順便把另外半個問題(規則**顯示**了但讀者不想看的)
   量出來,不需要多付任何盲性代價。

   | 顯示/隱藏(430 則普查) | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 453 | **85.8%**(fp 50) | **95.0%**(fn 16) |
   | 僅現役來源(下個月會被評的) | 298 | **92.1%**(fp 19) | **93.3%**(fn 16) |

   讀法:**沒有任何規則變差,是數字第一次被完整地量出來**。原本的 0.93/1.0
   是在 **60 則**標註上量的(其中只有 37 則是現在 feed 裡的貼文),新的是在
   430 則普查加上 23 則舊語料上量的;那 50 則「顯示了但是雜訊」(feed 內 48 則)
   與 16 則「藏起來但是真情資」以前根本不在分母裡。`LabellingLoopTests` 的下限
   因此**刻意大幅下調**(全語料庫 precision 0.93 → 0.85、現役 precision
   1.0 → 0.92、現役 recall 0.96 → 0.93),原因寫在測試裡 —— 閘門的下限往下走
   而沒有理由,它就不再是閘門。

   三個具體發現:

   - **問題翻面了。**precision 現在才是弱的那一半(85.8%),不是 recall。
     這推翻了這個 repo 一直講的故事(「這個 feed 的毛病是把情資埋起來」)。
     而且 50 個 fp 有 **31 個**出自退休帳號、16 個 fn **一個都不是** ——
     網站上的雜訊多半是已經不會再發文的來源貼的,規則現在還在埋的情資
     全部屬於現役 roster。前者會自己隨 120 天視窗過期,後者不會。
   - **那 99 則的分數全部是 0,一則不差。**16 個 fn 也全是 0 分。
     也就是 tier 邊界(0 分 vs ≥1 分)裡**沒有任何可調的解析度**了 ——
     想修 recall 只能動 lexicon/計分,調門檻沒有東西可調。
   - **「有實質 tag 就顯示」這條看起來很合理的修法,量過之後是壞的**:
     99 則 noise 裡有 33 則帶著 `breach`/`malware`/`fraud`/`darkweb` 這類 tag,
     其中只有 8 則是真的 fn,另外 25 則是 TeamT5 的活動文案、vx-underground
     的閒聊和 GroupIB 的業配標題。用 8 個 fn 換 25 個 fp。記在這裡是因為
     它同時暴露一件事:**貼文可以帶著 `malware` tag 而分數是 0** ——
     tagging 與 scoring 是兩條各自為政的路徑,又是一次「同一條規則兩份定義」。

   代價與誠實度:這 430 則是規則作者自己標的(這一點沒有變),而且其中有幾則
   在更早的工作階段裡曾經連同 tier/score 一起看過。可以量的那一項是
   **標註者自身的一致性**:430 則裡有 37 則早先另一次盲標就有 `should_show`,
   兩次答案 **36/37 相同(97%)**。翻掉的那一則是 TeamT5 的觀點文加產品連結 ——
   正好落在判準那句「屬於分析師 feed」不再能決定任何事情的地方。
   所以上面的 precision 要對著「大約每 30 則就有 1 則是標註雜訊」來讀。
   判準文字**刻意沒有改**:現在把它寫精確,等於默默把 430 則重新評一次分。

   **作者自己標的警示格式,與 tag/score 的兩份定義 / What the publisher already
   told us, and one rule with two definitions**(規則版本 `2026-08-29.5`):
   普查給出的 16 個 fn 全部 0 分,所以 recall 只能往 lexicon 裡買。這一輪買了
   兩樣東西,兩樣都先量過。

   第一件是**來源自己的警示格式**。有兩個來源用關鍵字規則看不見的方式標記自己
   的警示:`campuscodi` 的 `Risky Bulletin:` 開頭(feed 內 5 則)、
   `DarkWebInformer` 的 `‼️`(U+203C,6 則)。普查說這 11 則全部該顯示,而規則
   藏了其中 5 則 —— 「Risky Bulletin: Russia starts blocking DoH and DoT」整句
   沒有一個資安關鍵字,「Argentine Hardware Wallet Retailer Allegedly Exposed」
   也沒有。這不是猜測文字的意思,是**發布者直接說了這是一則警示**。
   所以 roster 多一個 `alert` 欄位(與 `topics`/`floor`/`country` 同一類:
   關於來源的事實,不是對文字的解讀),`SOURCE_ALERT` 給 floor **1 而不是 3**
   —— 剛好離開 noise,不會壓過一則 CVE 公告;而且套在 `scoring_gate()`
   **之後**,所以哪天這個來源拿 `‼️` 標自己的產品公告,它照樣被判 0 分隱藏。
   格式慣例是證據,不是覆寫。

   第二件是**把 tagging 與 scoring 的兩份定義合成一份**,也就是普查第三個發現
   指出的那件事。`classify()` 與 `score_post()` 過去是各自跑一遍原文,而歧異
   往兩個方向都有:
   - `classify()` 連 URL 與 @ 提及一起讀,430 則裡 **20 則**的 tag 只存在於連結
     裡,其中 17 則是 `darkwebinformer.com` 被當成主題「darkweb」;
   - `classify()` 不看 `scoring_gate()`,所以 **12 則**被隱藏的貼文帶著一個
     它自己的分數早就否決掉的主題 tag(10 則業配、2 則只有 hashtag 有訊號)—— 而
     這 12 則普查全部同意該隱藏,**tag 才是說謊的那一個**。
   兩邊現在共用 `scoreable_text()` 與 `scoring_gate()`。`SOURCE_TOPICS` 刻意
   穿過 gate:那是關於來源的事實,不是對文字的解讀,不是 gate 能反駁的主張。
   全部 899 段文字重跑:**score 變動 0、tier 變動 0、國別變動 0、tag 變動 65**
   —— 這是一次行為保持的重構,唯一改變的就是它該改變的東西。

   修完之後暴露出兩個 tag lexicon 的真洞(是**修正揭露**的,不是修正造成的):
   7 則 DarkWebInformer 的上架標題以 `on a cybercrime forum` 結尾,而
   `market` 規則沒有這個片語 —— 它們原本靠自己網域的那個「darkweb」蒙對;
   還有 1 則 `‼️ A forum actor advertises the sale of RDP and VPN access` 是
   tier HIGH 卻**一個 tag 都沒有**,`selling access` 這種寫法碰不到它,因為
   動詞和名詞被協定名隔開了。兩條都補上(`(cybercrime|criminal|hacking) forum`、
   `(rdp|vpn|ssh|citrix) access`)。

   signal lexicon 這邊做了一次可以重複的檢查:**TAG_RULES 認得而 SIGNAL_RULES
   不認得的字有哪些?**一則貼文被標成 `malware` 而分數 0,就是
   `LAW_ENFORCEMENT_SRC` 當初被寫出來要終結的那個缺陷,而它還在發生。
   收了兩個字,`\brat\b`(weight 1)與去掉 `data ` 前綴的 `\bdump\b`(weight 2)
   —— 兩個字本來就在同一個檔案裡、只差一行,決定的是同一個問題的另一半。
   **這個檢查產生候選,不等於發照**:同一次比對找出的第三個字
   `scam|fraud|carding` 量過之後**退掉**了 —— 它修 2 個 fn、付 3 個新 fp,
   全語料庫 precision 從 0.8575 掉到 0.8487。廠商部落格談 fraud 的次數遠多於
   報導一件 fraud。

   | 顯示/隱藏 | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 453 | 85.8% → **86.1%**(fp 50) | 95.0% → **97.5%**(fn 16 → 8) |
   | 僅現役來源(下個月會被評的) | 298 | 92.1% → **92.4%**(fp 19) | 93.3% → **96.6%**(fn 16 → 8) |

   **precision 是往上的**:修掉的 8 則全部是普查說該顯示的貼文,所以它們進的是
   tp,旁邊沒有帶新的 fp 進來。feed 內噪音率 23.0% → 21.2%(99 則 → 91 則)。
   `LabellingLoopTests` 的下限跟著調上去(全語料庫 0.85/0.94 → 0.86/0.97、
   現役 0.92/0.93 → 0.92/0.96),而且是鎖在量到的值上、不是往下留一個整數 ——
   剩下的 8 個 fn 全是完全沒有資安詞彙的廠商報告標題與討論串回覆
   (`Tortoiseshell: New Toolset and Operational Infrastructure Exposed`、
   `RedHook Returns with a Dangerous Upgrade`、GossiTheDog 的 `cease and desist`),
   下一個誠實的進展不會再是加一個字。
   其他標籤率因此從 19.3% 升到 23.0%,原因與讀法見上方「其他標籤率為什麼回升」。

   **紅色 CRITICAL 徽章旁邊寫著 0 分 / The badge and the number disagreed**
   (規則版本 `2026-08-30.1`):有 3 則貼文被置頂在網站最上方、標成紅色
   CRITICAL,而它們自己的分數說那是雜訊 —— 最糟的一則是 GossiTheDog 的
   「TeamPCP lists what appears to be Alation on their portal, saying they've
   stole 73gb of data」:紅徽章、第一列、**0 分**,而普查說這則該顯示。
   原因與前面幾個缺陷是同一個形狀:`is_critical()` 與 `SIGNAL_RULES`
   是同一個問題的兩份各自獨立的讀法,而網站把兩個答案並排印出來。
   這是這個 repo 裡這一類缺陷的**第四個、也是最後一個**
   (瀏覽器裡的第二套計分引擎、被遮蔽的 `URL_RX`、`classify()` 的第二套 gate、
   然後是這個)。

   修在 score 那一側,因為 `is_critical()` 是兩者中較嚴的一條 —— 它要求開頭
   240 字裡有具體事件片語、直接拒絕行銷文案、並否決規模低於門檻的貼文 ——
   所以兩者不一致時,是詞彙少了一個字,不是置頂判斷錯了。
   (現行程式中這三個條件在 `is_critical_incident()`,floor 用的也是它;
   `is_critical()` 另外否決 `unverified_claim`。)做成 floor
   (與 `SOURCE_FLOOR`/`SOURCE_ALERT` 並列)而不是去改 `SIGNAL_RULES`:
   讓這種矛盾**無法被表示**,而不是去補今天剛好露出來的那 3 則。

   **這次沒有買到任何準確度,而那正是預期結果**:430 則 feed 標註與兩個語料庫
   scope 全部重量,3 個分數變動(0→3、2→3、2→3)、**tier 變動 0、顯示/隱藏
   變動 0、國別變動 0、六個 precision/recall 數字到小數第四位完全相同**。
   `tier_for_score()` 早就對這 3 則回答 critical 了,所以能變的只有印出來的
   數字、同一級內的排序,以及 `classify_countries()` 的分數門檻 —— 後者現在
   那則 GossiTheDog 過得去了,但它沒提到任何國家,所以還是什麼都沒拿到。
   一個一致性修正如果讓指標動了,那它其實是一次披著一致性外衣的門檻調整。

   順帶退掉第四個字:`stol(e|en)\b`。`breach` tag 規則本來就有這個字、
   註解裡還點名了上面那則 GossiTheDog 貼文,所以 parity 檢查會指到它;
   量過之後 **0 個 fn、4 個新 fp**(全語料庫 precision 0.8607 → 0.8512),
   四則全是 vxunderground 在講自己的生活(「just stole my credit card」)。
   偷竊在日常英文裡是普通字,`dumped` 不是 —— 而且**tag 錯只花讀者一眼,
   signal 錯會把貼文放上頁面**。同一個字可以在 `TAG_RULES` 裡是對的、
   在 `SIGNAL_RULES` 裡是錯的,靠的就是這個不對稱。

   **量測全部過關、還是退掉的一份清單 / The list that measured well and was
   still wrong**(規則版本 `2026-08-30.2`):上面那 8 個剩下的 fn 裡有 3 則
   是具名威脅者的標題(`Tortoiseshell: New Toolset...`、`RedHook Returns...`、
   Gi7w0rm 講 MageCart),所以下一步顯然是一份威脅者與惡意程式家族的名字清單。
   用一般知識(不是從語料庫抄的)寫了 79 個名字,量出來**全部達標**:3 個 fn
   全修、**0 個新 fp**、全語料庫 precision 0.8607 → 0.8619、recall
   0.9748 → 0.9842。按這個 repo 一路以來的收字標準,它該被收下來。

   **殺掉它的是 hold-out。**把賺到那 3 則的 3 個名字刪掉,上面每一個數字
   **一位不差地退回基準線**。原因是 79 個名字裡只有 20 個在 469 則語料庫上
   命中過,而另外 17 個命中的名字全部落在 ransomlook / ransomwarelive 的受害者
   列上 —— 那些貼文本來就有 3 分,沒有人需要知道 Qilin 是誰。所以這份清單
   **可量測的價值就是 3 則貼文、由 3 個名字命中**,要付的是 79 個名字、以一個
   沒人控制的節奏過期。這是「三個寫死的例外,外加七十六行維護」,也正是
   `SOURCE_COUNTRY` 當初被打回的同一句話。

   替代假設一起量了:給 `GroupIB_TI` 一個 `SOURCE_FLOOR` 為 1(3 則裡有 2 則
   是它的,而它沒有 floor)。修 3 個 fn、付 **7 個新 fp**,全語料庫 precision
   掉到 0.8455、現役從 0.9237 掉到 0.8996;那 7 則是
   `8 Questions to Ask Before Choosing an Incident Response Retainer`
   與一個叫 `One Adversary` 的系列共 4 集 —— 廠商部落格在兩篇研究之間發的東西。
   **floor 認的是來源,所以它分不出研究文與業務文。**
   `toolset`、`operational infrastructure`、`dwell time`、`web skimming`、
   `carddata` 也各量了一次,每一個都**只命中 469 則裡的 1 則**;
   一條只中一則的規則,是那一則的名字用更長的寫法拼出來的。

   收下來的只有一個字:`\bcampaigns?\b`,weight 1。它命中 28 則、其中 26 則
   是普查說該顯示的,是這 8 個候選裡唯一表現得像規則而不像例外的一個。
   weight 1 而不是 2 —— campaign 說的是「觀察到有協同活動」,跟旁邊的
   `attack`、`phishing` 同一級,而 weight 2 那些字指的是一件具名的產物
   或一件已確認的事件。

   | 顯示/隱藏 | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 453 | 86.07% → **86.11%**(fp 50 不變) | 97.48% → **97.79%**(fn 8 → 7) |
   | 僅現役來源(下個月會被評的) | 298 | 92.37% → **92.40%**(fp 19 不變) | 96.64% → **97.06%**(fn 8 → 7) |

   feed 內 4 則升級(0→1、2→3 ×3),高風險 174 → 177、噪音 91 → 90。
   **讓一個這麼常見的字可以安全加進來的不是字本身,是 gate**:第 28 則是
   MonThreat 寫「In our latest blog... we break down the campaign」,
   `scoring_gate()` 在任何權重相加之前就判它是「marketing without an
   incident」,所以它維持 0 分 —— 普查也說這則不該顯示。
   `CampaignSignalTests` 裡那一則就是為此而測的。

   順帶量到、但**沒有收**的一個字:英文 `trojan`。`SIGNAL_RULES` 的 weight 2
   有中文 `木馬` 而沒有英文的 trojan,parity 檢查會指到它(我自己第一版測試就
   寫了 `banking trojan`,結果拿到 0 分);但語料庫裡兩則含這個字的貼文本來就
   有 3 分與 6 分,**修 0 付 0、六個數字全不動**,而且英文的 Trojan 有中文
   `木馬` 沒有的意思(某大學校隊、某個保險套牌子)。**parity 是去看的理由,
   不是收下的理由** —— 這一句在這個檔案裡現在用過三次了。

   刻意留著壞的:`RedHook Returns with a Dangerous Upgrade` 整句話裡沒有任何
   資安詞彙,只有一個專有名詞加一個形容詞。除了認得那個名字之外沒有東西碰得到
   它,而認名字就是上面剛被退掉的那件事,469 則裡的 1 則是代價。
   `ThreatActorNameTests` 把這個決定釘住(包含一條「任何計分規則裡都不准出現
   威脅者名字」的斷言),所以下一個想加清單的人會先讀到這段,而不是重新發現它。
   也順手修正上面那句預測:「下一個誠實的進展不會再是加一個字」—— 結果**還是
   一個字**,只是那個字不是從 fn 清單裡挑的,是從「這些來源到底用什麼字報導」
   來的。

   **廠商部落格不需要提到研討會 / A vendor blog does not have to mention a
   webinar**(規則版本 `2026-08-30.3`):recall 動完之後,precision 那一格也
   第一次真的動了。剩下的 fp 裡最大的一叢是 `@GroupIB_TI` 的 5 則,而
   `MARKETING_RX` 從第一行到最後一行**只認活動文案** —— webinar、報名、攤位、
   `call for papers`,賣的全是「來現場」。內容行銷一則都不提這些,所以整叢直接
   走過去:`10 Cybersecurity Priorities for E-Commerce Teams This Year` 與
   `Brace Before The Impact: 7 Signals Your Organization Needs A Cybersecurity
   Services Retainer` 靠 `cybersecurity` 拿分,另外兩則
   `How <某個產品> <現在式動詞> …` 靠 `compromise`/`compromised` 拿分。
   替代方案 `SOURCE_FLOOR` 上一段就量過並退掉了 ——
   **floor 認的是來源,所以它分不出同一個帳號的研究文與業務文。**

   收下來的是**兩個形狀,不是兩個字**。清單體:一個數字、最多兩個形容詞、
   一個可列舉的名詞(`signals`/`priorities`/`ways`/`reasons`/`steps`/`tips`/
   `lessons`/`trends`/`predictions`/`takeaways`/`myths`/`questions`/
   `mistakes`/`best practices`)—— 沒有任何一則事件報導的標題長成
   `8 Questions to Ask Before Choosing an Incident Response Retainer`。
   能力宣稱:一個產品名詞當主詞、後面緊跟現在式動詞,那是廠商在寫自己的東西
   會做什麼;事件報導把攻擊者放在那個位置、動詞用過去式
   (`How attackers abused the payments platform to reach cardholder data`),
   所以碰不到。**分辨這兩者的是語序,不是詞彙。**

   | 顯示/隱藏 | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 453 | 86.11% → **87.08%**(fp 50 → 46) | **97.79% 不變**(fn 7) |
   | 僅現役來源(下個月會被評的) | 298 | 92.40% → **93.90%**(fp 19 → 15) | **97.06% 不變**(fn 7) |

   469 則語料庫裡命中 5 則,**5 則普查都說該隱藏**;置頂與台灣警示兩題維持
   100%,一則都沒動。feed 內 4 則 normal → noise(噪音 90 → 94),其中 3 則的
   `tags` 同時從主題退回 `other`(99 → 102)—— 那不是副作用,是
   `classify()` 與 `score_post()` 共用同一個 gate 的結果:分數已經判定這是
   文案,主題標籤就沒有資格再說它是 malware。

   量了、**沒收**的五個(寫進 `MARKETING_RX` 上方,讓下一個人重新論證而不是
   重新加上):`\bretainer\b` —— 命中 2 則,兩則清單體都已經抓到,
   救不到東西的字只剩維護成本;`your (SOC|organi[sz]ation|business|team)` ——
   只 1 則獨有,而且**把語氣讀反了**:直接對讀者說話正是**公告**在做的事
   (「如果你的組織有跑 X,今天就修」),而寫這種句子的來源正是 fn 最多的那個;
   `is (quietly )?becoming` —— 2 則、1 則獨有,記者拿它寫威脅者,又是一則貼文
   的長寫法;**沒有產品名詞的裸 `how … <現在式動詞>`** —— 八個動詞裡五個在
   469 則上一則都沒命中,能命中的兩個各中一則,而且它會把
   `How LummaStealer detects sandboxes before it runs` 這種研究判成 0 分;
   `^\d{1,2}\s+[A-Z]`「標題以數字開頭」—— 它命中
   `77 Diamonds Customer File Offered With Home Addresses and Appointment
   Budgets`,一間名字以數字開頭的公司的真實外洩貼文,而且因為 marketing
   同時否決 `is_critical()`,它不是把那則降級,是把它從置頂名單裡拿掉。

   要付的尾巴也講清楚:`3 ways ransomware crews got in this month: exposed
   RDP and stolen VPN creds` 這種**真的寫成清單體的真報導**會命中形狀,但
   `scoring_gate()` 對 weight-3 的字有豁免,所以它維持可見、只是被壓到 2 分
   (normal)。同一句話**沒有** weight-3 的字(把 `ransomware` 換成
   `attackers`)就是 0 分、會被隱藏 —— 這是量到、寫下來並且接受的代價,
   `VendorContentMarketingTests` 兩則都測了,連「77 Diamonds 不是清單體」
   與「對平台的攻擊不是對平台的宣稱」也各有一條。

   **對產業的意見不是一則事件 / An opinion about the industry is not an
   incident**(規則版本 `2026-08-30.4`):剩下的 46 個 fp 裡有 9 則是
   `@GossiTheDog` 在談他自己這一行,其中 3 則還是 **HIGH** —— 因為
   `ransomware` 是 weight 3 的字。「過去五年我在對抗勒索軟體上遇到最大的問題,
   是拿錢的資安公司在遊說一切都不要改變」是一則 3 分貼文,裡面沒有受害者、
   沒有漏洞、沒有任何要今天處理的事。一則「十月我就做資安 27 年了」的職涯感想
   與一則拿釣魚演練開的玩笑,也各拿 1 分。

   分開這些貼文與他的情報的,不是詞彙、也不是來源,而是**一則事件報導會指名
   一個東西**:Alation、Netscaler、TeamPCP、CVE-2026-8452。談產業的評論裡
   只有普通名詞 —— 公司、勒索集團、銀行。所以規則問的是「這則貼文有沒有指名
   任何東西」,這正是這個檔案裡被退掉的那份 79 個威脅者名字清單的**反面**:
   不用維護一份名單,也沒有東西會過期。

   兩半都是必要的,而且是量出來的:

   | 只用一半 | 修好 | 弄壞 |
   |---|---|---|
   | 只看第一人稱 | 21 | **14** —— 每個來源都會用「我」寫自己的發現(`I wrote some detections for CVE-2026-66804 exploitation`、`somebody popped my honeypot with it today`) |
   | 只看「沒有指名」 | 12 | **23** —— ransomlook 的受害者列(`Dotlines By qilin`)與 TWCERT 的中文公告,全是名字、沒有散文 |
   | 兩個同時成立 | **8** | **0** |

   | 顯示/隱藏 | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫(讀者今天看到的) | 453 | 87.08% → **89.08%**(fp 46 → 38) | **97.79% 不變**(fn 7) |
   | 僅現役來源(下個月會被評的) | 298 | 93.90% → **95.06%**(fp 15 → 12) | **97.06% 不變**(fn 7) |

   feed 內 8 則轉為 noise(其中 **4 則是從 HIGH 掉下來的**),高風險
   177 → 173、噪音 94 → 102,5 則的 `tags` 同時退回 `other`(102 → 107)。
   置頂與台灣警示兩題都還是 100%。**那 8 則要老實讀**:5 則是已退休的
   `@vxunderground`,所以真正還會發生的收益是**一個來源上的 3 則**;
   它是以「形狀」的身分收下的,不是為了那 3 則,因為名冊上每一個來源都會用
   第一人稱寫東西 —— 而 `@GossiTheDog` 同時也是剩下 7 個 fn 裡佔 3 則的那一個,
   這條規則刻意不去碰他那 3 則(它們都沒有安全詞彙可碰)。

   三個細節各自量過:**句首的大寫字不是名字**(「**The** biggest problem I've
   had…」),豁免句首值半條規則 —— 拿掉它 8 則只剩 4 則;**日期不是受害者的名字**,
   `CALENDAR_WORDS` 那份清單今天只賺到一則貼文(「In **October** I've been…」),
   它能收下而 79 個威脅者名字不能,差別是**十二個月份加七個星期名就是這份清單的
   全部,永遠不會長大**;而 `\d{3,}`(「400M records 也是主詞」)量出來是 0,
   因為帶那麼大數字的貼文旁邊一定寫著受害者的名字,退掉。

   `not has_incident_phrase(text)` 這個條件在語料庫上也是 **0**,但**留下來**了,
   而這跟上面退掉 `\bretainer\b` 是同一把尺的兩面:retainer 是多一條**開火**的
   路而賺不到東西,這一條是**收手**。「I can confirm this is being exploited in
   the wild against my honeypot」是第一人稱、沒有指名任何東西,而它是
   @GossiTheDog 會寫出來最有用的一句話。它同時讓這條 gate **可以證明不會把置頂
   拿掉**:`is_critical()` 認的就是 `has_incident_phrase()` 那組片語,所以被這條
   gate 判掉的貼文本來就不可能是 CRITICAL。

   也量了、退掉的一份意見詞彙表(`seems`、`I think`、`in my opinion`、
   `clueless`、`irresponsible`、`problematic`、`optimistic`):整份清單只賺到
   **1 則**,而且是靠單一個字 `clueless`;逐字 hold-out,其他每一個字拿掉都
   一位不差。又是「一則貼文的名字用更長的寫法拼出來」。

   兩半都是英文,所以**中文貼文既不會被這條 gate 抓到、也不會被它保護**——
   `IndustryCommentaryTests` 用一句中文評論把這個界線釘住,並記下為什麼不能
   只加一個「我」了事:`names_something()` 沒有中文的答案,加了「我」會把每一則
   用中文寫出受害者名字的公告一起關掉。
   ### 一則貼文要多罕見才不值得寫一條規則 / How rare is too rare

   剩下的 7 個 fn 裡,有一則被**刻意留著不修**兩次:「Both Xcancel and Nitter
   have had cease and desist letter from Twitter」—— 人工標記說要顯示(「不是情資,
   但對 OSINT 分析師來說是真的『收集管道』新聞」),規則給 0 分。這一次修好了,
   加的是 `cease and desist` 一個字、weight 1:

   | 顯示/隱藏 | precision | recall |
   |---|---|---|
   | 全語料庫 | 89.08% → **89.11%** | 97.79% → **98.11%**(fn 7 → 6) |
   | 僅現役來源 | 95.06% → **95.08%** | 97.06% → **97.48%**(fn 7 → 6) |

   899 列裡它**只讓一則貼文從隱藏變顯示**,而那一則正是人工要的那一則。

   會拖到現在,是因為每個「一般化」的寫法都更貴,而且都量過了:把這個 feed
   讀取的每個平台名字都算分(`SOURCE_DOMAINS` 加 nitter/mastodon/twitter),
   現役 precision 掉到 **93.17%**,多冒出 9 則人工說要隱藏的 Mastodon 閒聊;
   只算鏡像站的名字(`nitter|xcancel|lightbrd|bird.makeup`)掉到 **94.69%**、
   多冒 2 則 —— 因為**一則貼文提到某個來源,只代表它提到那個來源,不代表那個
   來源出事了**。`\bdmca\b`、court order、injunction、legal notice 則是一位
   都不動:它們在 899 列裡什麼都沒配到,收下就是沒有東西撐著的維護成本。

   真正卡住這件事的,是這個檔案自己寫下的一條標準:**「一條只配到一則貼文的
   規則,就是那則貼文的名字用更長的寫法拼出來」**——當年就是用它退掉 `toolset`
   與 `web skimming` 的。`cease and desist` 在 556 則不重複貼文裡也只配到一則,
   所以先去量了那條標準本身:同一個 weight-1 pattern 裡的 58 個選項,`europol`、
   `interpol`、`\bdoj\b`、`indict`、`justice department`、`charge[sd]?` 也都
   各只配到**一則**,而**其中 25 個配到零則** —— 整個中文那一半、大半的查緝詞彙,
   全都是零。所以**次數從來就不是這個檔案實際在用的標準**:那些字在這裡是為了
   feed **將來會遇到**的東西,不是它已經遇到的東西。

   真正把 `cease and desist` 和 `toolset` 分開的是**語域**:廠商會寫「our
   toolset」講自己,但沒有人會用「cease and desist」講法律要求以外的事;而它
   也不像威脅者名字會過期。它放在 weight 1 而不是併進 `LAW_ENFORCEMENT_SRC`,
   是因為那個常數同時決定 `lawenforcement` 標籤,而**一家公司的律師函不是執法**。

   `LabelledSampleRegressions` 把這條規則連同它的邊界一起釘住:法律要求要顯示,
   而只是提到鏡像站的兩句話(「Nitter is back up again…」)還是 0 分 —— 被退掉的
   那個寫法一旦有人再加回來,這個測試就會紅。

   順手也把「標籤與分數的落差」量掉了:讓每個賺到標籤的字也拿 1 分聽起來像
   對稱性,但語料庫的答案很清楚 —— 12 則「有真標籤卻被隱藏」的貼文裡,人工要
   **隱藏 11 則、只要顯示 1 則**。那個落差不是 bug,是「標籤錯了讀者只多看一眼、
   訊號錯了貼文就上架」這個不對稱在做它該做的事,做了十二次。

   ### 一個 `<span>` 造出來的斷字 / The word breaks nobody typed

   前面每一條規則都是在**讀錯的字**上量出來的。`strip_html()` 把每一個 HTML
   標籤換成一個空白 —— 對 `<p>a</p><p>b</p>` 是對的,對 Mastodon 是錯的,
   因為 Mastodon 的 `<span>` 是**長在一個詞裡面**的。它把一條連結拆成三段
   好讓瀏覽器縮短顯示:

   ```html
   <a href="https://infosec.exchange/@BleepingComputer/117121120169040130"
     ><span class="invisible">https://</span
     ><span class="ellipsis">infosec.exchange/@BleepingComp</span
     ><span class="invisible">uter/117121120169040130</span></a>
   ```

   hashtag 寫成 `#<span>threatintel</span>`,提及寫成 `@<span>name</span>`。
   把這些邊界換成空白,等於**發明了作者沒有打的斷字**,而下游每一條讀 token
   的規則讀到的都是被切開的那一半:

   - `https:// infosec.exchange/@BleepingComp uter/117121...` —— `://` 後面
     有一個空白,所以當時的 `STRIP_URL_RX = https?://\S+`(現為 `CITATION_RX`)**一次都配不到**,發文者的
     網域與一段從第 30 個字元切下來的 slug 全部被當成散文計分。上面那 20 則
     「tag 只存在於連結裡」就是這樣來的,ReliaQuest 那則的 `breach` 標籤來自
     它的引用是 `databreaches.net`。
   - `# threatintel` —— `HASHTAG_RX` 是 `#\w+`,所以它配到零個,
     「訊號只在 hashtag 裡」那道 gate 在 Mastodon 來源上**從來沒有機會生效**。
   - `@ wdormann` —— `MENTION_RX` 同理,一句致謝被當成散文計分。

   feed 裡 104 則 Mastodon 貼文中,**24 則帶著被切開的連結、4 則 hashtag、
   2 則提及**。讀者寫不出 raw `<span>`(Mastodon 會清洗貼文 HTML),所以**跨一個
   `<span>` 接回去,永遠不會把兩個真的詞黏成一個**。修法是一行:先移除
   `<span>` 標籤,再把其餘標籤換成空白。

   已經存的貼文要一次性修回來,而 30 這個字數是有歧義的:**顯示長度剛好 30 的
   連結不會被截斷,也就沒有第三段**。存下來的資料裡就有 8 個這種的
   (`teamt5.kktix.cc/events/tas2026 #TAS2026`、
   `github.com/qm4rs/cve-2026-0075 CVE-2026-0075`),硬接就會把 hashtag 和
   CVE 編號吃進 URL 裡。加上「下一個 token 要長得像路徑」這個限制就分得開 ——
   那 8 個全部以 `#` 或大寫開頭。

   **修好原因,才問得出被它蓋住的問題:一則引用的 slug 算不算貼文的話?**
   答案是**算路徑、不算網域、不算 query**:

   - **網域是發文者的招牌,不是事件**。上面那 20 則錯標籤裡有 17 則是
     `darkwebinformer.com` 配到 `darkweb` —— 一家媒體的名字,不是這則貼文
     在說暗網。
   - **路徑是發文者說了什麼**。另外 3 則正是這樣:Europol 的新聞稿 slug、
     Computer Weekly 的 `...used-malware-from-GitHub-to-hack-EncroChat...`。
   - **query 丟掉**,而且是有名字的失敗撐著這個決定:`?utm_campaign=` 會配到
     `\bcampaigns?\b`。
   - **連字號留著**,因為 `zero.?day` 與 `\bcve-\d{4}-\d+` 本來就是用連字號拼的,
     而 `-` 仍然是 word boundary,所以 `patch(es|ed)?\b` 照樣讀得到 `patch-for`。

   | 顯示/隱藏 | precision | recall |
   |---|---|---|
   | 全語料庫 | 89.11% → **89.37%**(fp 38 → 37) | **98.11% 不變**(fn 6) |
   | 僅現役來源 | 95.08% → **95.47%**(fp 12 → 11) | **97.48% 不變**(fn 6) |

   置頂與台灣警示兩邊都還是 **100%/100%**。430 則裡**只有 2 則換層級**,兩則都是
   人工標記要的方向(BleepingComputer 那則轉貼評論 `normal` → `noise`;EncroChat
   那則 `normal` → `high`);**3 則換標籤**、**1 則換國別**,全部正確。

   **國別是唯一一個拒絕讀引用的輸出**(`scoreable_text(text, citations=False)`),
   而且這是這次唯一一個「量出來 1:1 打平」的決定:430 則裡國別規則在引用路徑裡
   配到 8 次,6 次不影響結果(貼文自己已經寫了 Australia / Britain / UK / China)。
   剩下兩次剛好一贏一輸:

   - **贏**:一則 DOJ 引文只在散文裡點名美國受害者,它的引用寫著
     `.../seize-platforms-operated-and-used-china-state-sponsored-hackers`。
   - **輸**:`\bUSA?\b` 會讀到 `.../about-us/corporate/privacy` 的 `us`,
     把一則澳洲政府外洩也歸到美國。

   **打平的時候讓給限制**,因為這兩邊的**再現率不一樣**:`/about-us/`、`/en-us/`、
   `/us-news/`、`x.com/RFJ_USA/status/...` 是每家發文者都會出貨的家具,而 slug
   剛好比散文更早點名一個國家是偶發的。國別也是唯一一個**錯的比少的貴**的輸出 ——
   它就是台灣警示的觸發條件,而這份語料庫給那條警示的 precision 是 1.0。
   `classify_countries()` 因此也不再自己讀一次貼文:它以前是全檔案裡唯一一個
   「把整條 URL 抹掉、卻把 `@handle` 留著」的地方,也就是唯一一個提及可以決定
   國別的地方。

   `\brce\b`(weight 2)、`\bvulns?\b`、`hacks\b`(weight 1)在**只修斷字、還沒有
   計分 slug** 的那個版本裡各救回一則,所以差一點被收下來;把 slug 也算進去之後
   逐一 hold-out 量過,三個**一則都不多救**。按這個檔案自己的 `\bretainer\b`
   標準 ——「一條只是換個方式命中、什麼都救不回來的規則就是維護成本」—— 三個
   全部退掉。

   順帶一個讀者看得到的東西:`urls` 這一桶**之前把 `https://www` 當成可複製的
   observable 送出去 15 次**。連結接回來之後那 15 則消失、另外 36 則第一次拿到
   完整的引用連結,所以 `ioc_rate` 從 28.6% 跳到 32.6% —— 這 4 個百分點跟
   「feed 裡的指標變多了」毫無關係,純粹是那一桶本來是壞的。`domains` 那一桶的
   發文者網域過濾(`is_indicator_domain`)不受影響。

   `SplitTokenTests` 用 Mastodon 真正的標記把三種斷字各釘一條(連結要接回完整
   URL、hashtag 要配得到 `HASHTAG_RX`、提及要回到 `@name`),外加一條相反方向的
   ——`<p>first</p><p>second</p>` 與 `one<br>two` **仍然**必須是兩個詞,因為
   「移除 `<span>`」如果寫成「移除所有標籤」,這一條就會紅。

   ### 分母不是進步 / A bigger denominator is not a better measurement

   規則版本已經比樣本的 `sampled_under_rules_version` 領先兩版,所以下一步看起來
   應該是重抽 2026-08 的樣本。**量過之後這是錯的**:

   - `sampled_under_rules_version` 是**出處記錄,不是過期的量測**。
     `predict_now()` 一直都是拿今天的規則重評,所以兩個版本並列在結果檔裡正是
     設計本意 —— 樣本裡凍結的 `prediction` 記的是「那個月讀者實際看到什麼」。
     `--force` 重抽會把那份記錄蓋掉。
   - 而且**重抽只會把 5 則沒人標過的貼文送到人眼前**(30 則裡其餘 25 則語料庫
     已經有答案)。真正過期的不是版本號,是**覆蓋率**。

   實際過期的數字是這個:430 則 feed 裡有 **87 則(20%)完全沒有人工標記**,
   而且 **82 則是 `high`** —— 正在被當成優先情資推給讀者、卻從來沒有人檢查過。
   它們全部是 8/29–8/31 進來的,而且**一則都不屬於退休來源**(ransomlook 40、
   ransomwarelive 40、GossiTheDog 7),也就是全部落在「下個月會被評的」那個 scope。
   兩個外洩站追蹤來源各自撞到 40 則的帳號上限,所以是整批換過一輪。

   所以做的是**把普查補到 87 則**,而不是重抽 30 則。結果:

   | 顯示/隱藏 | labeled | precision | recall |
   |---|---|---|---|
   | 全語料庫 | 453 → **540** | 89.37% → **91.42%** | 98.11% → **98.50%** |
   | 僅現役來源 | 298 → **385** | 95.47% → **96.63%** | 97.48% → **98.13%** |

   **fp 與 fn 一個都沒有動**(全語料庫 37/6、現役 11/6)。87 則新標記與規則
   **零分歧**,precision 漲的 2 個百分點百分之百來自分母:87 則裡有 80 則是
   `<受害者> By <組織>` 這種外洩站列,而普查對這兩個來源先前的 81 列**全部答
   「顯示」、一則例外都沒有**。所以

   > 一個更大的、由簡單題組成的分母會讓分數變好,但不會讓量測變好。

   這正是 `score_corpus()` 早就寫下的那句話反過來讀 —— 那裡記的是
   「退休 DailyDarkWeb 讓現役 recall 從 0.9730 掉到 0.9667:**更小的分母是更弱的
   量測,不是更好的分數**」。`LabellingLoopTests` 的 floor 因此**刻意
   不跟著調上去**:設在這種數字上的 floor,只要多標一些簡單題就過得了,而那是
   唯一一種「讓測試變綠卻什麼都沒改善」的作法。語料庫在長大的期間,該看的是
   **fp/fn 的絕對值**,比率要等語料庫停下來才有可比性。

   有價值的 7 則是 GossiTheDog 的(這個來源普查答 19 顯示 / 26 隱藏,是分歧最多的
   一個):3 則顯示(ClickFix 進入點的 RaaS 分析、Xploitrs 拿 Trivvy 與 LiteLLM
   外洩憑證勒索、勒索組織對 TeamPCP 逮捕行動的聲明)、4 則隱藏(Mastodon 註冊
   體驗、對 AI 恐慌的意見、遊戲心得、「有人想我發文嗎」)。

   **順手抓到一個出處被蓋掉的 bug**:`apply_labels()` 只要樣本檔裡有貼文就會
   改寫它的 `labeled_by`,**即使這一輪一則都沒有碰到樣本**。補普查那 87 則碰到
   樣本 0 則,卻把「是誰標了那 30 則」換成了一輪根本沒讀過它們的標註者名字。
   樣本檔唯一的工作就是出處 —— 它是「那個月讀者看到什麼」的唯一紀錄 ——
   所以現在只有真的讀到裡面東西的那一輪才蓋章。
   `test_a_pass_that_missed_the_sample_does_not_sign_it` 釘住這件事,並且斷言
   語料庫**還是**要記到這一輪的名字:這條是在講哪個檔案有資格認領功勞。

   **一個記下來的限制**:那 80 則外洩站列裡有幾個受害者名字讀起來像台灣公司
   (`Arich Enterprise Co., Ltd.`、`Bai-chi CPA Firm`、`Probe Test System`),
   而貼文本身沒有任何台灣字樣。**光憑公司名字無法確定國籍**,猜錯的成本是把
   ground truth 弄髒,所以照普查對同樣 80 列的先例答 `false`,並把「國籍不在貼文
   裡」寫進那 80 則的 notes。這是在說:**台灣警示那個 100% 只是「在文字有點名
   國家的貼文上」的 100%**。要把它變成對世界的宣稱,需要的是受害者國籍的外部
   資料,不是再多一條規則。

3. **使用者回饋**:每張卡片的「回報誤判」會開啟 GitHub Issue,預填公開貼文鍵、
   現行分級與來源 URL;請勿提交憑證、個資或非公開暗網存取資訊。

## 驗證 / Validation

使用 Node.js 24 LTS。安全下限為 v24.24.0，升級時請選擇[官方最新 24.x LTS](https://nodejs.org/dist/latest-v24.x/)。
抓取、發布與驗證都讀取 `.node-version`，透過 `check-latest` 每次解析最新修補版。
`scripts/ci_check.sh` 會離線檢查主版本、LTS 狀態及安全下限。
每週一臺北時間 10:17，驗證流程另比對官方版本索引。若版本落後或無法取得索引，該次驗證會失敗。
可執行 `python3 scripts/check_node.py --latest` 手動比對。新安全公告發布後，請同步調高
`scripts/check_node.py` 的 `MINIMUM`、對應測試及 Cloud 安裝設定的下限。

```bash
scripts/ci_check.sh                 # 單元測試、資料驗證、所有 JS 語法與介面契約
node tests/run_reader_e2e.mjs       # 真瀏覽器(headless Chrome)五條使用流程;CHROME=… 可指定路徑
python scripts/build_release.py
```

`scripts/ci_check.sh` 是唯一的檢查清單,`fetch.yml`、`publish.yml` 與 `validate.yml` 都呼叫它,不再各自抄一份。
Push 與 Pull Request 會由 `Validate DARKWATCH` workflow 自動執行同一組檢查(含真瀏覽器 E2E);
`fetch.yml` 的 `fetch` job 在交出 artifact 前、`publish.yml` 在部署前也會再跑一次。注意 GitHub 不會為
`github-actions[bot]` 的 push 觸發 `validate.yml`,所以排程抓取的結果只由後兩者把關。
`validate.yml` 以 `--skip-freshness` 建置,只檢查程式與資料格式;資料是否新鮮由
`publish.yml` 與 `watchdog.yml` 把關,避免 fetch 尚未完成時讓無關的 PR 轉紅。

## 設定 / Setup

1. **不需要任何 secret**。抓取只讀各來源自家的 RSS/Atom(見上方「抓取來源」)。
   若 repo 仍留有舊的 `X_BEARER_TOKEN` secret,它已不被任何 workflow 使用,
   請在 *Settings → Secrets and variables → Actions* 刪除,並到 X 開發者後台撤銷。
2. **啟用排程 / Enable the schedule**:GitHub 的排程 workflow 只在
   **預設分支(main)** 上執行 —— 將本分支合併到 `main` 後,
   `fetch.yml` 會於每日約 05:00 與 13:00(UTC+8)自動執行
   (也可在 Actions 頁面手動 *Run workflow*)。
3. **啟用網站 / Enable the site**:*Settings → Pages → Source* 必須選
   **GitHub Actions**,再到 *Settings → Secrets and variables → Actions → Variables*
   新增 `ENABLE_PAGES_DEPLOYMENT=true`。之後每次抓取成功,`publish.yml` 會先跑測試、
   用 `scripts/build_release.py` 建立白名單發布包並驗證雜湊,才部署到
   `https://<user>.github.io/DarkWebInfoFetch/`。
   **不要**使用 *Deploy from a branch*:那會直接公開 repo 根目錄,把
   `data/evaluation-sample.json`、`evaluation-corpus.json`、`labelling-worksheet.json`、
   `enrichment-cache.json`、`docs/` 與完整的標註工作台一起發布,繞過白名單與
   來源再發布政策(見 `docs/review-2026-09-20/phase-1-implementation.zh-TW.md`)。
   可另設 `DARKWATCH_PUBLIC_FEED_URL=https://<user>.github.io/DarkWebInfoFetch/data/feed.json`,
   讓 `watchdog.yml` 同時探測真正上線的 feed,而不只是 repo 內的檔案。
   每次部署成功後,`publish.yml` 的 `record` job 會把 release ID、該版 feed 的
   `fetched_at`、部署時間與 run 連結回寫到 `data/publication.json`(最多保留 30 筆)。
   發布包裡的 `feed.json` / `manifest.json` 在建置時尚不知道部署會不會成功,所以
   `published_at` 維持 `null`;離線重建(`--rebuild-only`)只有在紀錄指名同一次抓取時
   才會填入。`watchdog.yml` 在 repo 模式下若 26 小時內沒有任何成功發布紀錄會失敗——
   這正是 2026-09-20 publish 連續失敗一天卻沒人發現時缺少的訊號。

## 本地執行 / Run locally

```bash
python scripts/fetch_feed.py          # 抓取一次
python scripts/enrich_feed.py --refresh   # TWCERT 正文、KEV、EPSS 補充
python scripts/build_events.py        # 事件、五維判定與閱讀索引(data/reader)
python scripts/validate_data.py
python -m http.server 8000            # 然後開啟 http://localhost:8000
```

標註工作台 `label.html` 只在本機 checkout 可用;公開發布包只放一頁說明。

## 免責聲明 / Disclaimer

本專案僅彙整各帳號的公開貼文供資安預警參考,內容著作權屬原作者;
引用前請自行查證原始來源。
This project aggregates public posts for defensive threat-intelligence
awareness only; content belongs to the original authors.

### 階段 2：事件分流

新增 [事件分流頁](events.html) 與[人工決策／驗收說明](docs/review-2026-09-20/phase-2-implementation.zh-TW.md)。更新來源或補充資料後執行 `python scripts/build_events.py`，再執行 `python scripts/validate_data.py`。目前僅產生候選關聯，自動合併關閉；人工審查資料請保存在 `.local/`。

### 階段 3：單人閱讀工作台

[今日事件分流](events.html) 提供雙語篩選、收藏、版本化處理狀態、保存搜尋及同版本 CSV／RSS 匯出。個人狀態只保存在瀏覽器，可自行備份。[操作、測試與待驗收事項](docs/review-2026-09-20/phase-3-implementation.zh-TW.md)。

### 階段 4：本機私有團隊試行

新增個別帳號、角色權限、共享筆記／負責人／修訂歷史、通知 dry-run 及雙人標註裁決。私有 SQLite 必須位於 repo 外；服務僅監聽本機，沒有實際通知發送。[啟動、備份與兩週驗收說明](docs/review-2026-09-20/phase-4-implementation.zh-TW.md)。
