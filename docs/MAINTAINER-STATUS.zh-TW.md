# 維護者狀態清單

2026-12-30 更新（安全審查與 PR #87–#98 之後）；授權與通報章節沿用 2026-12-19。這一頁只列**還沒做完的事**與**怎麼做**；已完成的工作與理由在各份 `docs/review-*` 文件與 PR 裡。狀態一變就更新這一頁（勾選、刪除或加日期），它才有用。

## 1. 待你決定

- [x] **確認新版 workflow 第一次實跑。** 2026-12-29 20:27 UTC 的排程抓取完成：`fetch.yml` 三個 job 與 `publish.yml` 四個 job 全部成功，8 個輪詢來源都抓到，main 出現 `chore: update threat intel feed` 與 `chore: record publication`。#98 之後的第一次抓取是 2026-12-30 04:37 UTC（當時 KEV／EPSS 快取未滿一天，只新抓 2 則 TWCERT 公告）；20:30 UTC 那次才第一次用新連線路徑重新整理 KEV／EPSS／TWCERT，全部成功。`evaluate.yml` 於 2026-12-29 實跑成功。
- [ ] **開一次網站看字型。** 自架字型（#90）已隨 2026-12-29 的發布上線，但整合服務連不到 Pages 網域，線上的實際樣子沒有人確認過；順便看 Windows 上的中文外觀。
- [ ] **刪除並撤銷 `X_BEARER_TOKEN`。** X API 路徑已移除（#93），這個 secret 不再被任何 workflow 讀取。Settings → Secrets and variables → Actions 刪除，並到 X 開發者後台撤銷。
- [ ] **開啟 Secret scanning 與 Push protection**（Settings → Code security）。2026-12-29 查得兩者皆停用；公開 repo 免費。
- [ ] **分支保護加上必要檢查**：`validate` 與 `Workflow audit (zizmor)`。目前 main 沒有必要檢查。`github-actions[bot]` 直接推 main（抓取、評鑑、發布紀錄），設定時要保留它的推送路徑，否則資料會停止更新。
- [ ] **查看 CodeQL 結果**（Security → Code scanning）。`analysis.yml` 自 #91 起掃描 Python、JavaScript 與 workflow；警示不會讓檢查變紅，整合服務也讀不到，要人看。
- [ ] **加上 LICENSE。** repo 沒有授權檔，程式碼依預設為保留所有權利；`assets/` 內的字型另依 SIL OFL 1.1（授權全文在 `assets/OFL-*.txt`）。
- [ ] **標註 11、12 月樣本（#84、#86）。** 兩份都還沒標；12 月的規則調整因此沒有獨立驗證。
- [ ] **來源集中要不要處理？** 2026-12-30 的 723 則中 ransomlook 佔 387 則（54%）；三個來源暫停、六個停用。解法在第 2 節的授權信，或另找來源。
- [ ] 指定受控私密信箱。目前已設公開下架表單和不含細節的管道請求，兩者都會公開 GitHub 帳號。
- [x] **Moondancer 兩則標註（2026-09 樣本 #2、#22）。** 2026-09-25 裁定兩則都 pin；規則新增「勒索軟體招募 affiliate」的置頂條件，priority 全語料與 active 皆 1.0／1.0。
- [ ] 啟用 Private vulnerability reporting。2026-12-19 查得停用，整合服務寫入遭拒。見[核對步驟](rights-2026-12-19.zh-TW.md)。
- [x] **標註 10 月樣本（#77），之後才看預檢 PR #78。** 2026-10-07 完成（#81、#78 已合併）；10 月樣本 visibility／priority／taiwan_alert 皆 1.0／1.0。 標題型來源的評分、新來源的 precision／recall、#78 列的規則候選（「mass exploitation」、`rumour`）都卡在這裡。
- [x] **合併 Dependabot PR #79（Pages actions v5）後手動跑一次 `publish.yml`**（2026-10-07 完成，發布成功）（Actions → Publish validated public release → Run workflow）。PR 上的檢查不會跑到 deploy，綠勾不代表發布沒問題；審查時沒看到不相容的變更。
- [ ] **要不要設跨故障域的監控？** `watchdog.yml` 也跑在 GitHub Actions 上，2026-10-05 runner 沒接到工作時，抓取失敗、`notify_health` 也沒跑。若要真正獨立，用外部服務（例如 UptimeRobot、Healthchecks.io）每小時探測 `data/feed.json` 的 `fetched_at`；要用哪一家、通知寄到哪裡需要你決定。
- [ ] **repo 成長**：2026-10-07 量得 pack 約 32 MB，每天約 +0.36 MB（一年約 130 MB），主要是每天兩次 commit 的 `data/`。短期不影響；若要處理，選項是把產生的資料移到獨立的 data 分支，或定期壓縮歷史（改寫歷史，需要你同意）。舊的 6 MB `mascot.png` 只存在歷史中。

## 2. 待寄出的信

草稿全在 [`review-2026-09-20/licence-requests.zh-TW.md`](review-2026-09-20/licence-requests.zh-TW.md)。寄出前把 `[…]` 換成署名與聯絡方式；寄出後在「寄出日」填日期，30 天沒回覆再追一次。

| # | 對象 | 收件 | 為了什麼 | 寄出日 | 回覆 |
|---|---|---|---|---|---|
| 1 | TWCERT/CC | cert_service@cert.org.tw | 現有來源，補正式同意（含擷取「解決方法」原文） | | |
| 2 | Risky Business | editorial@risky.biz | 現有來源（campuscodi），補正式同意 | | |
| 3 | iThome 資安頻道 | service@mail.ithome.com.tw | 新來源，**同意後才加入** | | |
| 4 | HackManac | 官網聯絡表單或 Bluesky 私訊 | 新來源，**同意後才加入**；可能不能翻譯 | | |
| 5 | infosec.exchange＋Gi7w0rm | jerry@infosec.exchange；作者以 Mastodon 私訊 | **解除 Gi7w0rm 的暫停** | | |

四個 `pending_review` 來源（campuscodi、GossiTheDog、GroupIB_TI、twcertcc）建議在 **2027-01-19 前複查**（見[查核及下架程序](rights-2026-12-19.zh-TW.md)）；截至 2026-12-29 五封信都還沒寄。

回覆後要改什麼，見該檔最後一節「回覆後怎麼落地」。把回覆轉給 Claude 也可以。

## 3. 已排程（不用做事，出狀況才看）

| 什麼 | 何時（UTC） | 出狀況時 |
|---|---|---|
| 抓取 `fetch.yml` | 每日 04:30、20:23（實際常晚 5–10 分鐘） | 三個 job：`fetch`（唯讀，不持有任何 secret）→ `commit`（只從 artifact 複製指定檔案後推送）→ `notify`。失敗會自動開／更新 health issue（附 run 連結，帶 priority 標籤） |
| 發布 `publish.yml` | 每次抓取成功後 | 四個 job：`build`／`deploy`／`record`（唯讀）／`record-commit`（推送）；紀錄寫進 `data/publication.json` |
| 看門狗 `watchdog.yml` | 每日 01:47、09:47、17:47 | 資料超過 26 小時或 26 小時沒有發布紀錄就失敗 |
| 月度評鑑樣本 `evaluate.yml` | 每月 1 日 00:15；評分相關檔案推到 main 時 | 三個 job：`sample`（唯讀，先跑完整測試）→ `commit` → `remind`（只在排程時開標註提醒 issue） |
| 靜態分析 `analysis.yml` | 每週二 03:41；push 到 main 與每個 PR | CodeQL 的結果在 Security → Code scanning；zizmor 有發現就讓檢查失敗，diff 上會標註 |
| 驗證 `validate.yml` | 每週一 02:17；push 到 main 與每個 PR | 排程那次另外核對 Node.js LTS 版本 |
| Dependabot | 每月 | 只管 GitHub Actions；新版本發布滿 7 天才提 PR。動到 `publish.yml` 的升級合併後要手動發布一次，PR 檢查跑不到 deploy |

## 4. 等資料再做

- **官網標題型來源的評分**（The Record、DataBreaches.net、Infostealers）。只存標題，現行規則為貼文設計；例如「Rydox marketplace operator pleads guilty」被判為 noise。10 月樣本已標註（2026-10-07），但語料庫裡這三個來源合計只有 7 則；11、12 月樣本（#84、#86）標完後，依標註調規則並過回歸閘門，不先猜關鍵字。
- **新來源的 precision／recall**：同上，要有標註才有數字。

## 5. 來源現況（2026-12-19；2026-12-29 複核無變動）

| 狀態 | 來源 | 授權紀錄（`data_license`） |
|---|---|---|
| 公開 | ransomlook | CC-BY-4.0 |
| 公開 | databreaches、therecord、infostealers | headline_link_only（只存標題＋連結） |
| 公開 | campuscodi、GossiTheDog、GroupIB_TI、twcertcc | **pending_review**。四者皆須確認，見[查核及下架程序](rights-2026-12-19.zh-TW.md) |
| 暫停 | ransomwarelive（09-20）、DarkWebInformer（09-21）、Gi7w0rm（09-24） | permission_required：取得書面同意才解除 |
| 已停用 | DailyDarkWeb、vxunderground、MonThreat、TeamT5_Official、ransomwatcher、CTI_Alerts | 貼文不再公開（09-24 起） |

不從 X 讀取任何內容：Nitter 路徑於 2026-08-29 停用，X API 路徑於 2026-12-29 移除（#93）。連到 x.com／twitter.com 的貼文一律不公開（`scraped_from_x`）。

## 6. 常用操作

**下架單則貼文**　核實後依[下架作業](rights-2026-12-19.zh-TW.md)執行 `scripts/apply_takedown.py`，驗證、提交並發布。Git 清單及歷史公開，切勿填入申請者身分。

**暫停整個來源**：在 `scripts/fetch_feed.py` 的 `ACCOUNTS` 該筆加 `publication_hold: True` 與 `data_license`／`license_url`／`reviewed_at`，重建、驗證、提交。解除時反過來，並記錄同意書存檔位置。

**加入新來源**：先照 [`review-2026-09-24/new-sources-precheck.zh-TW.md`](review-2026-09-24/new-sources-precheck.zh-TW.md) 的方法預檢（實抓、評分、讀條款）；加入時 `ACCOUNTS`、`assets/app.js` 的 `ACCOUNT_META` 與離線示範卡、README 來源表要一起改，roster 測試會檢查。

**重建資料**（改規則、暫停、下架之後）：

```bash
python3 scripts/fetch_feed.py --rebuild-only && python3 scripts/enrich_feed.py \
  && python3 scripts/build_events.py && python3 scripts/validate_data.py
```

**提交前的完整檢查**（與 CI 相同）：

```bash
python3 scripts/evaluate_sample.py --score   # 先照合併後的方式重算評鑑（CI 也會做）
scripts/ci_check.sh                          # 單元測試、資料驗證、JS 契約（fetch／publish／validate 共用）
node tests/run_reader_e2e.mjs                # 真瀏覽器 E2E；需要 Chrome/Chromium（CHROME=… 指定）
pipx run zizmor==1.33.1 .                    # 只在改了 .github/ 時需要；CI 的 Workflow audit 跑同一版
python3 scripts/build_release.py && rm -rf build
git checkout -- data/evaluation-results.json data/evaluation-corpus.json   # 若只是檢查
```

## 7. 已知限制（不是待辦，是要知道的事）

- **翻譯**用非官方的 Google 端點，偶爾失敗；每次抓取都會重試未翻譯的貼文，通常幾則空缺會在下一輪補上。
- **SSRF 防護的連線期檢查只在直連時生效**：`connect_checked()` 會在開 socket 時再驗一次位址，擋住 DNS rebinding。設有 HTTP proxy 時由 proxy 解析名稱，只剩第一道檢查（GitHub runner 不設 proxy）；`enrich_feed.py` 也走同一個檢查（主機白名單決定連哪些名稱，這裡決定連哪些位址），唯一例外是維護者在 Windows 本機用的 `--transport curl`。它依賴 `http.client` 的私有掛鉤 `_create_connection`，Python 升版若改掉，`ConnectTimeDestinationTests` 會先失敗。
- **Hackread** 的 robots.txt 不讓一般機器人抓 feed；**Brian Krebs、Jonathan Greig** 的社群帳號因實例條款或帳號設定不收。原因見新來源預檢。
- **會推送到 main 的 workflow 都分兩段**：跑 repo 程式的 job 唯讀，持有 `contents: write` 的 job 只從 artifact 複製指定檔名、不執行任何程式。新增會寫入的 workflow 時照這個形狀做，`WriterWorkflowBoundaryTests` 會檢查。
- **zizmor 版本固定在 1.33.1**（`analysis.yml`）。Dependabot 只會升 action 本身，不會動這個版號；升級 action 時順手調整，並在本機先跑過。
- **字型由本站提供**（Chakra Petch、IBM Plex Mono，`assets/*.woff2`），頁面不再連到 Google。中文字用訪客的系統字型，所以 Windows、macOS、Android 上的中文外觀不同；Windows 上的觀感還沒人實際看過。
- **上游刪文同步只認得「feed 還在、貼文不見」**：貼文比來源本次回應中最舊的一則新、卻不在回應裡，連續 3 次成功抓取且滿 24 小時才移除（`upstream_removals`；進度記在 `feed.json` 的 `upstream_missing`，移除數在評鑑趨勢頁的清理清單）。同一來源視窗內超過一半（且至少 3 則）同時消失時改等 7 天。作者刪除整個帳號、或來源整個下線時 feed 會回空或錯誤，與故障無法區分，這種情況**不會**移除，仍要靠下架清單或暫停來源。Git 歷史與評鑑語料裡的副本也不受影響。
- **Runner 映像固定在 `ubuntu-24.04`**（2026-10-19 起 `ubuntu-latest` 換成 Ubuntu 26）。要升級時開一個只改 `runs-on` 的 PR，讓 CI 先跑過。
- **失敗計數算的是「執行次數」**：WARN 5 次、ALERT 10 次，約 2.5／5 天；手動重跑會讓計數多算。
- **團隊工作台的登入鎖定**：同一帳號 5 分鐘內錯 5 次就鎖 5 分鐘（固定窗，不會因為繼續猜錯而延長）。伺服器只綁 127.0.0.1，同一台機器上的程式仍可能故意觸發鎖定。
- **priority 的標註很薄**：全語料只有 3 則人工 pin（active 2 則），所以 priority 的 1.0／1.0 下限很容易被一次標註改動打破；那時照 README 的慣例量測、寫明理由再調整下限。
