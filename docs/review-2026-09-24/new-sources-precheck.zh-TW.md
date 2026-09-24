# 新來源預檢：X 以外值得信任的暗網情資來源

日期：2026-09-24。逐來源探測結果：[`new-sources-probe.json`](new-sources-probe.json)。**這是預檢，不是法律意見，也不是維護者決定**；本文件不改任何程式，要加哪個來源由維護者決定。

## 怎麼挑、怎麼驗

1. **只收有機器可讀 feed 的來源。** 管線只讀 RSS／Atom（官網、Mastodon、Bluesky；Bluesky 的個人頁原生提供 `https://bsky.app/profile/<handle>/rss`）。Telegram 頻道、暗網論壇本身、只在 X 發文的帳號都不在範圍內。
2. **用 repo 自己的抓取器驗證。** 每個候選都經 `fetch_feed.http_get`（含 SSRF 防護）＋ `parse_feed` 實際抓一次，所以「可用」代表正式環境也能用。
3. **用現行規則評分。** 每則經 `score_post`／`is_critical`／`classify_countries`，看有多少會上站、多少到 HIGH，判斷訊號密度。
4. **讀條款。** 條款頁、robots.txt、feed 的 `<copyright>`、Mastodon／Bluesky 的服務條款與帳號設定；關鍵條文另行獨立複核（見下）。

本站存什麼決定了授權風險：**官網 feed 只存標題＋連結**（平均 35–84 字），**Mastodon／Bluesky 存整則貼文**（平均 235–560 字），兩者都附機器翻譯。

## 結果

| 候選 | 平台 | 最新一則 | 會上站 | HIGH↑ | 條款重點 | 風險 | 建議 |
|---|---|---|---|---|---|---|---|
| **DataBreaches.net** | 官網 RSS | 09-24 | 10/10 | 4 | © All rights reserved；條款頁 403 讀不到；非營利 | 低 | **建議加入** |
| **The Record**（Recorded Future News） | 官網 RSS | 09-24 | 3/5 | 1 | feed `<copyright>`；About 明言希望最廣泛公開；沒有自己的條款頁 | 低 | **建議加入** |
| **Infostealers.com**（Hudson Rock） | 官網 RSS | 09-21 | 10/10 | 3 | About：「Everything published here is free to read, reference and cite.」 | 低 | **建議加入** |
| KrebsOnSecurity | 官網 RSS | 09-16 | 4/10 | 0 | 只有 © 標示；robots 允許 feed | 低 | 可加（量少、多為長篇調查） |
| **iThome 資安頻道** | 官網 RSS（`/rss/security`） | 09-24 | 22/30 | 11，台灣警示 1 | 「嚴禁任何未經事先同意的非法轉載和使用」，明列「標題」需洽詢；robots：「Redistribution … Requires a license agreement」 | 中 | **先去信取得同意**，同意後加入 |
| **HackManac** | Bluesky | 09-24 | 29/30 | 26 | 官網被 Cloudflare 擋、未親讀；搜尋摘要稱 CC BY-NC-ND 4.0（**禁止改作，機器翻譯即改作**） | 中–高 | **先去信**；或加入但不翻譯＋附 CC 標示（需程式支援） |
| BushidoToken（Will Thomas） | Bluesky | 09-15 | 25/29 | 13 | Bluesky ToS：作者擁有內容、平台「不控制他人如何使用」；未查作者本人意向 | 中 | 可去信詢問 |
| SOCRadar 部落格 | 官網 RSS | 09-23 | 7/10 | 5 | 平台條款：「copying, redistribution … of any portion … strictly prohibited」 | 低–中 | 不建議（廠商內容、條款最嚴） |
| Hackread | 官網 RSS | 09-24 | 8/10 | 2 | **robots.txt `Disallow: /*feed*`** | 低–中 | **不加**：對方明確不讓一般機器人抓 feed |
| Jonathan Greig（The Record 記者） | Mastodon（ioc.exchange） | 09-24 | 19/20 | 12 | **帳號 `indexable: false`**（作者選擇不被彙整） | 中 | **不加**；他的報導已由 The Record feed 涵蓋 |
| Brian Krebs | Mastodon（infosec.exchange） | 09-24 | 12/20 | 5 | **infosec.exchange 條款禁止未經書面同意抓取並「incorporate into another website」** | 高 | **不加** |

獨立複核（2026-09-24 本人重抓）：Hackread robots 的 `Disallow: /*feed*`、iThome robots 的授權段落、infosec.exchange 條款（生效日 2025-03-14）的兩段禁止條文、@jgreig 的 `indexable: false`，皆與研究結果一致。DataBreaches.net 與 HackManac 的條款頁本人也無法讀取（403／Cloudflare），上表註明「未親讀」者即此。

### 探測後排除的

- **無法使用**：SuspectFile、Cybernews、RansomFeed（403）；KELA feed 0 則；Cyber Daily（404）；Intel 471（連線被重置）；資安人 feed（連線被重置）。
- **帳號不存在或已停更**：@BushidoToken、@malwrhunterteam、@DataBreaches、@TheRecord（infosec.exchange 404）；@HackManac（infosec.exchange 410）；Brett Callow（Mastodon 最新 2024-07，Bluesky 0 則）；Dominic Alvieri、Hudson Rock、DataBreaches.net、The Record 的 Bluesky（404）；Brian Krebs 的 Bluesky（最新 2025-02）；CyberKnow（最新 2026-03）。
- **政策排除**：Ransomware.live 的 Bluesky 帳號可用，但 Ransomware.live 已是 `publication_hold`，換平台不改變條款。
- **相關性不足**：Dan Goodin、cR0w（非暗網情資）；BleepingComputer（量大、範圍過廣）；Cyble、Halcyon、Flashpoint（廠商行銷比例高，Flashpoint 只有 5/10 上站）。

## ⚠ 現有來源的新發現：Gi7w0rm

Gi7w0rm 目前經 **infosec.exchange** 讀取（`scripts/fetch_feed.py` 的 feeds）。同一份 infosec.exchange 條款：

> You may not, without our prior written permission, scrape the Instance or incorporate into another website or other service any of our material, content or intellectual property …

且他的帳號同樣是 `indexable: false`。2026-09-21 的授權預檢把它評為「低–中」（當時只摘到自動化存取那一段，RSS 是否例外未明）；加上「incorporate into another website」這一段，本站把整則貼文＋翻譯放上公開網站，正是條文字面所禁止的。**建議比照 DarkWebInformer 設 `publication_hold`，或向 infosec.exchange 與作者本人取得書面同意。** 本 PR 不改動它，待維護者決定。

## 決定紀錄

- **2026-09-24：Gi7w0rm 設 `publication_hold`**（維護者決定）。`data_license: permission_required`、`license_url` 為 infosec.exchange 條款；取得實例與作者書面同意後解除。請求信草稿見 [`licence-requests.zh-TW.md`](../review-2026-09-20/licence-requests.zh-TW.md) 第 5 封。
- **2026-09-24：iThome、HackManac 請求信草稿**已加入同一檔案（第 3、4 封），待維護者寄出。
- **2026-09-24：加入 DataBreaches.net（`databreaches`，core）、The Record（`therecord`，strong）、Infostealers.com（`infostealers`，strong）**（維護者決定）。只存標題＋連結；`ACCOUNTS` 記錄 `data_license: headline_link_only`、各自的 `license_url` 與 `reviewed_at`。KrebsOnSecurity 未加入。

## 建議的下一步（待維護者決定）

1. ~~**加入三個低風險官網 feed**~~ 已加入（見上）。
2. **iThome 與 HackManac 先去信**（草稿已備，待寄出），比照 [`licence-requests.zh-TW.md`](../review-2026-09-20/licence-requests.zh-TW.md) 的寫法（iThome：service@mail.ithome.com.tw；HackManac 官網聯絡資訊待確認）。iThome 取得同意後才加入。
3. ~~**Gi7w0rm 決定 hold 或去信**~~ 已 hold，請求信草稿已備（見上）。
4. **Bluesky 開發者準則**要求尊重刪除、公開可聯絡的 email：若加入任何 Bluesky 帳號，需要 (a) 站上有維護者聯絡方式，(b) 已刪除的貼文在下一次抓取時移除，而不是保留到 120 天到期。後者需要程式改動。

## 加入時需要的程式改動（尚未做）

- **iThome 的日期**：`<pubDate>` 是「2026-09-24 18:47」這種沒有時區的格式，現行 `parse_feed` 會留空、再被 `clean_and_cap` 以無效時間丟掉。需要一個逐來源宣告的時區（iThome 為 +08:00；與文章頁日期比對過）。
- **只存標題、不翻譯**（若 HackManac 只同意 CC BY-NC-ND 的逐字轉載）：目前沒有逐來源關閉翻譯的設定。

## 方法與界線

- 2026-09-24 探測；Bluesky／Mastodon 的「會上站／HIGH」只反映最近 20–30 則，官網 feed 只反映最近 5–30 則。
- 「會上站」用現行規則（RULES_VERSION 2026-09-24.0）判定，不是人工標註；新來源加入後應在下一次月度樣本中出現，才有 precision／recall。
- 條款只摘與重製／再散布／RSS／自動化存取／翻譯相關的段落；未逐條閱讀全部條款；未評估各國著作權法的合理使用。
