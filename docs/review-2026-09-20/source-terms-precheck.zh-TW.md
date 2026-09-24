# 來源再發布條款預檢（DW-03）

日期：2026-09-21。逐來源條文、雜湊與建議：[`source-terms-worksheet.json`](source-terms-worksheet.json)。**這是模型讀條款後的判讀，不是法律意見，也不是維護者決定**；每個來源的 `human_review` 空白待簽核。

背景：來源登錄裡 7 個在用來源有 6 個 `data_license: unknown`、`reviewed_at: null`，而站已公開運行並附機器翻譯。Ransomware.live 已示範過代價（247 則下架）。本預檢把六個來源的條款頁抓回來、摘出與再散布直接相關的條文、對照本站實際存了多少內容，給出風險等級與建議動作。

## 本站實際再發布的內容（data/feed.json，2026-09-21）

| 來源 | 則數 | 原文平均字元 | 譯文 | 內容型態 |
|---|---|---|---|---|
| DarkWebInformer | 115 | 402（最長 1,642） | 有 | **全文**（含其行銷句） |
| GossiTheDog | 53 | 252 | 有 | 貼文全文（短） |
| Gi7w0rm | 23 | 257 | 有 | 貼文全文（短） |
| campuscodi | 41 | 227 | 有 | 貼文／新聞摘要 |
| GroupIB_TI | 44 | 177 | 有 | 標題／摘要 |
| twcertcc | 28 | 36 | 有 | 標題；enrichment 逐字擷取官方欄位 |
| ransomlook | 198 | 30 | 有 | 一行受害者列表（CC BY 4.0，已核） |

公開站、`feed.xml`、CSV、events／reader 全部含原文與譯文。

## 結果

| 來源 | 條款 | 關鍵條文 | 風險 | 建議 |
|---|---|---|---|---|
| **DarkWebInformer** | ToS 2026-07-17 | §9「Unauthorized reproduction, redistribution … strictly prohibited」；§10 個人非商業用途，「Redistributing, syndicating … to third parties」列為商業使用；§2 禁止批次爬取；§28 匯出資料不得再發布 | **高** | **與 Ransomware.live 同等：`publication_hold` 直到取得書面授權**（條款寫明可談 licensing）。本站現在做的正是它禁止的事：全文＋譯文公開再散布。 |
| **Group-IB** | Terms of Use（新加坡法） | §3.1 允許「引用」，須附連結並標示作者／權利人；§3.2 禁止其他使用含「making any changes」 | 中 | 保留。標題／摘要級引用在 §3.1 內；卡片與 RSS 明確標「Group-IB」為權利人；不擴充為全文；譯文維持「機器翻譯」標示。 |
| **campuscodi**（Risky Business） | risky.biz「© All rights reserved」；mastodon.social ToS 2026-08-31 | 無再利用授權；Mastodon 站的授權只給站方營運，不及第三方 | 低–中 | 保留短貼文＋連結；去信 editorial@risky.biz 告知用途可降到低。 |
| **GossiTheDog** | cyberplace.social ToS 2026-08-31 | 作者保留權利；站規禁止張貼外洩個資 | 低–中 | 保留；標示作者與原始連結。 |
| **Gi7w0rm** | infosec.exchange ToS 2025-03-14 | 作者保留權利；ToS 限制「automated system … to access the Instance」（RSS 訂閱是否例外未明）；隱私政策承認第三方可經 API 收集公開資訊 | 低–中 | 保留；抓取維持每日兩次、單一 RSS。 |
| **TWCERT/CC** | 使用說明 2019-03-22；RSS `<copyright>TWCERT/CC</copyright>` | 「任何人士不得未經同意…抄襲、更改、出版本網站內的資料」「如需引用該等資料，引用人請向本網站洽詢」；**沒有**開放授權（TWNIC 營運，非政府機關） | 中 | 去信 cert_service@cert.org.tw 取得同意（公告以公開傳播為目的，可能性高）。標題與 CVE／版本是事實不受保護；enrichment 逐字複製的「解決方法」文字是其著作。 |
| ransomlook | CC BY 4.0 | 已核（階段 0） | 低 | 維持。 |
| ransomwarelive | T&C 2026-08-19 | 已 hold（階段 0） | 高 | 維持 hold。 |

補充：
- **FIRST EPSS**：FAQ 明寫「free to use … Attribution is requested」→ 來源登錄的 `unknown` 可改為 `free_with_attribution`。CISA KEV 為 CC0，已記錄。
- **已停止抓取但仍公開的來源**：DailyDarkWeb（40 則、平均 1,317 字元）、MonThreat（40、1,147）、vxunderground、TeamT5 都是經 Nitter 取得的 X 貼文全文＋譯文；X 條款禁止未授權爬取。不再新增，但長貼文在 120 天到期前仍是再散布。可考慮在 `build_release.py` 把 retired 來源直接排除，不等自然到期。

## 決定紀錄

- **2026-09-21：DarkWebInformer 設 `publication_hold`**（維護者決定）。`fetch_feed.ACCOUNTS` 記錄 `data_license: permission_required`、ToS URL 與 `reviewed_at`；feed 排除其 115 則貼文，來源面板顯示暫停原因。取得涵蓋本用途的書面許可後才解除。舊資料仍在 Git 歷史與人工樣本中，沒有改寫。
- **2026-09-21：EPSS 登錄為 `free_with_attribution`**（FAQ 明文）。
- **2026-09-24：經 Nitter 自 X 取得的貼文一律下架**（維護者決定）。活躍來源 Gi7w0rm（22 則）、GroupIB_TI（12 則）在改用 Mastodon／官網 feed 之前經 Nitter 抓的 34 則仍公開；`fetch_feed.scraped_from_x` 判定（`ingest_source` 為 `nitter`，或舊資料沒有標記但連結在 x.com／twitter.com），`prepare_posts` 丟棄、`validate_data.py` 拒絕（發布前會跑 validate）。經官方 X API（`x_api`）取得的不受影響。
- **2026-09-24：retired 來源提前下架**（維護者決定）。`prepare_posts` 不再保留 retired handle 的貼文，公開 feed 移除 146 則（DailyDarkWeb 40、MonThreat 40、vxunderground 40、TeamT5_Official 26），`validate_data.py` 與 `build_release.py` 拒絕任何 retired 來源的貼文。帳號仍在來源登錄與評鑑語料庫；舊資料仍在 Git 歷史。
- `data_license` / `license_url` / `reviewed_at` 已改為 `ACCOUNTS` 逐帳號欄位，`evidence.source_registry` 直接讀；其餘來源待簽核後填入。

## 你要決定的三件事

1. ~~**DarkWebInformer 要不要 hold。**~~ 已決定 hold（見上）。 這是唯一與 Ransomware.live 同級的；它是 115 則、feed 裡最多內容的來源之一。選項：(a) 立即 hold＋去信談授權；(b) 先去信，等回覆再決定；(c) 改成只存標題＋連結、不譯（風險降低但條款字面仍涵蓋）。我建議 (a)，因為條款用字沒有模糊空間。
2. **TWCERT 與 Risky Business 要不要去信。** 草稿已備妥：[`licence-requests.zh-TW.md`](licence-requests.zh-TW.md)（含回覆後如何落地）；待維護者寄出。
3. ~~**retired 來源要不要提前下架。**~~ 已決定下架（見上）。

## 簽核後怎麼落地

`data_license` / `license_url` / `reviewed_at`（以及可選的 `attribution`、`reliability`）現在是 `fetch_feed.ACCOUNTS` 每個帳號的欄位，`evidence.source_registry` 直接讀（2026-09-21 起；之前寫死在 `evidence.py` 以 handle 判斷）。簽核一個來源，就在該帳號加上這三個欄位並把 worksheet 的 `human_review` 填好；`reliability` 目前全部 `not_assessed`，應在同一步評定。

## 方法與界線

- 2026-09-21 以 HTTPS 抓取各條款頁（DarkWebInformer ToS、Group-IB ToU、risky.biz About、三個 Mastodon 站的 `/api/v1/instance/terms_of_service` 與規則、TWCERT 使用說明／TVN／RSS channel、FIRST EPSS FAQ）；worksheet 記錄 URL、生效日、擷取時間與逐字條文。
- 只擷取與重製／再散布／商業使用／自動化存取相關的條文；未逐條閱讀全部條款；未考慮各國著作權法的合理使用／引用例外對本站的實際適用（那是法律問題）。
- 「風險」是對本站現行做法（全文＋譯文公開再散布）的判讀；若改成只存標題＋連結，多數來源會降一級。
