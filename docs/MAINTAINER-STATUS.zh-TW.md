# 維護者狀態清單

更新：2026-09-25（Moondancer 已裁定）。這一頁只列**還沒做完的事**與**怎麼做**；已完成的工作與理由在各份 `docs/review-*` 文件與 PR 裡。狀態一變就更新這一頁（勾選、刪除或加日期），它才有用。

## 1. 待你決定

- [ ] **公開一個下架聯絡信箱。** 放在網站頁尾與 README，讓權利人或作者能要求移除貼文；若日後加入任何 Bluesky 來源，Bluesky 開發者準則也要求這一項。決定信箱後交給 Claude 或自行加上。
- [x] **Moondancer 兩則標註（2026-09 樣本 #2、#22）。** 2026-09-25 裁定兩則都 pin；規則新增「勒索軟體招募 affiliate」的置頂條件，priority 全語料與 active 皆 1.0／1.0。
- [ ] **確認 Private vulnerability reporting 已開啟**（repo Settings → Code security）。`SECURITY.md` 指向它；Claude 無權限查看這個設定。

## 2. 待寄出的信

草稿全在 [`review-2026-09-20/licence-requests.zh-TW.md`](review-2026-09-20/licence-requests.zh-TW.md)。寄出前把 `[…]` 換成署名與聯絡方式；寄出後在「寄出日」填日期，30 天沒回覆再追一次。

| # | 對象 | 收件 | 為了什麼 | 寄出日 | 回覆 |
|---|---|---|---|---|---|
| 1 | TWCERT/CC | cert_service@cert.org.tw | 現有來源，補正式同意（含擷取「解決方法」原文） | | |
| 2 | Risky Business | editorial@risky.biz | 現有來源（campuscodi），補正式同意 | | |
| 3 | iThome 資安頻道 | service@mail.ithome.com.tw | 新來源，**同意後才加入** | | |
| 4 | HackManac | 官網聯絡表單或 Bluesky 私訊 | 新來源，**同意後才加入**；可能不能翻譯 | | |
| 5 | infosec.exchange＋Gi7w0rm | jerry@infosec.exchange；作者以 Mastodon 私訊 | **解除 Gi7w0rm 的暫停** | | |

回覆後要改什麼，見該檔最後一節「回覆後怎麼落地」。把回覆轉給 Claude 也可以。

## 3. 已排程（不用做事，出狀況才看）

| 什麼 | 何時（UTC） | 出狀況時 |
|---|---|---|
| 抓取 `fetch.yml` | 每日 04:30、20:23 | 失敗會自動開／更新 health issue（附 run 連結，帶 priority 標籤） |
| 發布 `publish.yml` | 每次抓取成功後 | build／deploy／record 三個 job；紀錄寫進 `data/publication.json` |
| 看門狗 `watchdog.yml` | 每日 01:47、09:47、17:47 | 資料超過 26 小時或 26 小時沒有發布紀錄就失敗 |
| 月度評鑑樣本 `evaluate.yml` | 每月 1 日 00:15 | 產生 30 則樣本並開標註提醒 issue；標註 commit 後會先跑完整測試才重算 |
| **10 月樣本預檢**（Claude 排程） | 2026-10-01 01:00 | 盲標預檢並開 PR；**請先自己標註再看預檢** |

## 4. 等資料再做

- **官網標題型來源的評分**（The Record、DataBreaches.net、Infostealers）。只存標題，現行規則為貼文設計；例如「Rydox marketplace operator pleads guilty」被判為 noise。等 10 月標註出現這些來源後，依標註調規則並過回歸閘門，不先猜關鍵字。
- **新來源的 precision／recall**：同上，要有標註才有數字。

## 5. 來源現況（2026-09-25）

| 狀態 | 來源 | 授權紀錄（`data_license`） |
|---|---|---|
| 公開 | ransomlook | CC-BY-4.0 |
| 公開 | databreaches、therecord、infostealers | headline_link_only（只存標題＋連結） |
| 公開 | campuscodi、GossiTheDog、GroupIB_TI、twcertcc | **unknown**：預檢評低–中風險，尚未正式簽核（#1、#2 信寄出並回覆後可補上） |
| 暫停 | ransomwarelive（09-20）、DarkWebInformer（09-21）、Gi7w0rm（09-24） | permission_required：取得書面同意才解除 |
| 已停用 | DailyDarkWeb、vxunderground、MonThreat、TeamT5_Official、ransomwatcher、CTI_Alerts | 貼文不再公開（09-24 起） |

經 Nitter 自 X 取得的貼文一律不公開（`scraped_from_x`）。

## 6. 常用操作

**下架單則貼文**：在 `data/takedowns.json` 加一筆（`post_key` 或 `url`、`requested_at`、`requested_by`、`reason`），然後重建、驗證、提交（下方指令）。清單不公開；Git 歷史仍保有舊資料。細節見 README「下架單則貼文」。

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
python3 -m unittest discover -s tests
python3 scripts/validate_data.py
for t in tests/test_*_browser.mjs tests/test_metrics_dashboard.mjs; do node "$t"; done
python3 scripts/build_release.py && rm -rf build
git checkout -- data/evaluation-results.json data/evaluation-corpus.json   # 若只是檢查
```

## 7. 已知限制（不是待辦，是要知道的事）

- **翻譯**用非官方的 Google 端點，偶爾失敗；每次抓取都會重試未翻譯的貼文，通常幾則空缺會在下一輪補上。
- **SSRF 防護**擋不住 DNS rebinding（檢查與連線之間名稱改指向內網），`SECURITY.md` 已註明。
- **Hackread** 的 robots.txt 不讓一般機器人抓 feed；**Brian Krebs、Jonathan Greig** 的社群帳號因實例條款或帳號設定不收。原因見新來源預檢。
- **priority 的標註很薄**：全語料只有 3 則人工 pin（active 2 則），所以 priority 的 1.0／1.0 下限很容易被一次標註改動打破；那時照 README 的慣例量測、寫明理由再調整下限。
