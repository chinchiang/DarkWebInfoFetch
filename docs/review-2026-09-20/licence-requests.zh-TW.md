# 來源授權請求信（草稿）

日期：2026-09-24（第 3–5 封同日補上）。依據：[`source-terms-precheck.zh-TW.md`](source-terms-precheck.zh-TW.md) 第 2 項。**由維護者寄出**；寄出前請把 `[…]` 換成你的署名與聯絡方式，並確認網站網址。回覆後把結果填回 `scripts/fetch_feed.py` 對應帳號的 `data_license`、`license_url`、`reviewed_at`，以及 [`source-terms-worksheet.json`](source-terms-worksheet.json) 的 `human_review`。

兩封信都只說明本站**實際**存了什麼（2026-09-24 的 `data/feed.json`），不多要、也不少說；對方若只同意一部分，照同意的範圍調整即可。

| 來源 | 收件人 | 本站存的內容 | 目前狀態 |
|---|---|---|---|
| TWCERT/CC | cert_service@cert.org.tw | 30 則公告標題（平均 36 字）＋連結；公告頁逐字擷取的「影響產品」「解決方法」、CVE、CVSS、公開日期；標題機器翻譯成英文 | 使用說明要求引用前洽詢 |
| Risky Business（Catalin Cimpanu） | editorial@risky.biz | 43 則：news.risky.biz 的文章標題＋連結，以及 @campuscodi 在 mastodon.social 的短貼文（平均 219 字）；皆附機器翻譯 | © All rights reserved，無再利用授權 |
| iThome 資安頻道 | service@mail.ithome.com.tw | **尚未加入**；擬存 `/rss/security` 的標題＋連結＋英文機器翻譯 | 「標題」明列需事先同意；robots.txt：再散布需授權 |
| HackManac | 官網聯絡表單（hackmanac.com 對自動化存取有 Cloudflare 驗證，需人工開啟）或 Bluesky 私訊 @hackmanac.com | **尚未加入**；擬存 Bluesky「Cyber Alert」全文＋連結＋中文機器翻譯 | 據稱 CC BY-NC-ND 4.0：可非商業逐字轉載，**不可發布翻譯** |
| infosec.exchange ＋ Gi7w0rm | jerry@infosec.exchange（實例管理者）；Gi7w0rm 本人以 Mastodon 私訊 | **2026-09-24 起暫停發布**；之前存全文＋中文機器翻譯 | 實例條款禁止未經書面同意「incorporate into another website」；帳號 `indexable: false` |

---

## 1. TWCERT/CC（中文）

**主旨：** 詢問 TVN 漏洞公告引用授權：非營利資安情資彙整網站 DARK//WATCH

TWCERT/CC 您好：

我是 [姓名]，維護一個非營利、開源的資安情資彙整網站 DARK//WATCH（https://chinchiang.github.io/DarkWebInfoFetch/ ，原始碼 https://github.com/chinchiang/DarkWebInfoFetch ）。網站每日兩次讀取數個公開資安來源，協助台灣的防禦人員較快注意到與台灣相關的漏洞與事件；不收費、不放廣告、不要求註冊。

貴中心網站使用說明提到「如需引用該等資料，引用人請向本網站洽詢」，因此來信說明我們的使用方式，並請求同意：

1. **讀取方式**：只讀取貴中心公開的 RSS（rss-132-1.xml），以及 RSS 連到的 TVN 公告頁；每日兩次，每則公告頁每 24 小時最多重新讀取一次。
2. **顯示內容**：公告標題、TVN 編號、CVE 編號、CVSS、公開日期，以及公告頁中「影響產品」與「解決方法」兩欄的原文。另附標題的英文機器翻譯，並明確標示為機器翻譯。
3. **出處**：每則都標示「TWCERT/CC」並直接連回貴中心的原公告頁；網站不改寫公告內容，只擷取上述欄位。
4. **保留**：公告在網站上保留 120 天後自動移除。

想請教：

- 上述使用方式是否可以？若只同意部分（例如只顯示標題與連結、不擷取「解決方法」原文），我們會照貴中心的意見調整。
- 是否有希望的出處標示寫法？

若貴中心不同意，我們會立即停止擷取並移除相關內容。謝謝撥冗。

[姓名]
[聯絡 email]
DARK//WATCH 維護者

---

## 2. Risky Business / Catalin Cimpanu（英文）

**Subject:** Permission request: quoting Risky Bulletin headlines and @campuscodi posts on a non-commercial threat-intel aggregator

Hi Catalin, hi Risky Business team,

I maintain DARK//WATCH (https://chinchiang.github.io/DarkWebInfoFetch/, source at https://github.com/chinchiang/DarkWebInfoFetch), a small, non-commercial, open-source aggregator that helps defenders in Taiwan notice security news and vulnerabilities faster. It has no ads, no paywall and no accounts.

Your site says "All rights reserved", so I'd rather ask than assume. Here is exactly what we do with your content today:

1. **What we read:** the public RSS at news.risky.biz/rss/ and the public RSS of @campuscodi on mastodon.social, twice a day.
2. **What we show:** for news.risky.biz, the article headline and a link. For Mastodon, the text of the post (on average about 220 characters) and a link to it. Each item also gets a machine translation into Traditional Chinese, labelled as a machine translation.
3. **Attribution:** every item is credited to Risky Business / @campuscodi and links straight back to the original. We never republish full articles.
4. **Retention:** items drop off the site automatically after 120 days.

Would you be OK with this? If you'd prefer something narrower, for example headlines and links only with no post text or translations, we'll switch to that. If you'd rather we didn't include your content at all, tell me and it will be gone on the next run.

Thanks for the work you put into the newsletter and the posts. They are some of the most useful items on the site.

Best,
[Name]
[Contact email]
Maintainer, DARK//WATCH

---

## 3. iThome 資安頻道（中文）

**主旨：** 詢問 iThome 資安頻道標題引用授權：非營利資安情資彙整網站 DARK//WATCH

iThome 編輯部您好：

我是 [姓名]，維護一個非營利、開源的資安情資彙整網站 DARK//WATCH（https://chinchiang.github.io/DarkWebInfoFetch/ ，原始碼 https://github.com/chinchiang/DarkWebInfoFetch ）。網站協助台灣的防禦人員較快注意到資料外洩、勒索軟體與漏洞事件；不收費、不放廣告、不要求註冊。

貴站「關於我們」提到使用標題、摘要等內容需事先聯絡，robots.txt 也說明再散布需取得授權，因此來信說明我們希望的使用方式並請求同意：

1. **讀取方式**：只讀取資安頻道的公開 RSS（https://www.ithome.com.tw/rss/security），每日兩次。
2. **顯示內容**：**只有文章標題與連回貴站原文的連結**，不擷取摘要、內文或圖片；另附標題的英文機器翻譯，並明確標示為機器翻譯。
3. **出處**：每則標示「iThome」並直接連回原文。
4. **保留**：120 天後自動移除。

想請教：上述方式是否可以？若不希望附機器翻譯，我們只顯示原文標題與連結即可；若貴站不同意，我們就不收錄。也請告知是否有希望的出處標示方式。謝謝。

[姓名]
[聯絡 email]
DARK//WATCH 維護者

---

## 4. HackManac（英文）

**Subject:** Permission request: showing HackManac Cyber Alerts on a non-commercial threat-intel aggregator

Hello HackManac team,

I maintain DARK//WATCH (https://chinchiang.github.io/DarkWebInfoFetch/, source at https://github.com/chinchiang/DarkWebInfoFetch), a small, non-commercial, open-source aggregator that helps defenders in Taiwan notice breaches and ransomware claims faster. It has no ads, no paywall and no accounts.

Your "Cyber Alert" posts on Bluesky are some of the clearest dark-web claim reporting we have found, and we would like to include them. Before doing anything I want to check how you'd like them used. My understanding is that your site content is licensed CC BY-NC-ND 4.0; if that also covers your Bluesky posts, reproducing them verbatim with credit would be fine but a translation would not, so I'm asking:

1. **What we would read:** the public RSS of @hackmanac.com on Bluesky, twice a day.
2. **What we would show:** the text of each post, credited to HackManac with a link to the original post and to your licence. We would like to add a machine translation into Traditional Chinese, clearly labelled as such, because most of our readers are in Taiwan.
3. **Retention:** items drop off the site after 120 days, and anything you ask us to remove comes off on the next run.

Could you tell me which of these you're comfortable with?
- (a) text + link + labelled machine translation;
- (b) text + link only, no translation, with a CC BY-NC-ND credit;
- (c) not at all.

We won't add your content until we hear back. Thank you for the alerts.

Best,
[Name]
[Contact email]
Maintainer, DARK//WATCH

---

## 5. infosec.exchange 與 Gi7w0rm（英文，兩封內容相同，分別寄給實例管理者與作者本人）

**Subject:** Permission request: showing @Gi7w0rm's public posts on a non-commercial threat-intel aggregator

Hello,

I maintain DARK//WATCH (https://chinchiang.github.io/DarkWebInfoFetch/, source at https://github.com/chinchiang/DarkWebInfoFetch), a small, non-commercial, open-source aggregator that helps defenders in Taiwan follow malware and data-leak research. It has no ads, no paywall and no accounts.

Until 2026-09-24 the site read the public RSS feed of @Gi7w0rm on infosec.exchange twice a day and showed the text of each post, with a link to it and a machine translation into Traditional Chinese labelled as such. On review, your instance's terms say content may not be scraped or incorporated into another website without prior written permission, and the account is set not to be indexed. So I have stopped showing those posts, and I'm writing to ask rather than assume.

Would either of these be acceptable?
- (a) as before: post text + link + labelled machine translation, removed after 120 days, or sooner on request;
- (b) narrower: a short excerpt (the first line) + link only, no translation.

If the answer is no, nothing changes: the posts stay off the site. Thank you for your time, and for the research.

Best,
[Name]
[Contact email]
Maintainer, DARK//WATCH

---

## 回覆後怎麼落地

- **同意（全部）**：在 `ACCOUNTS` 對應帳號加上 `data_license`（例如 `permission_granted`）、`license_url`（可放回覆存檔的位置，或對方指定的條款頁）、`reviewed_at`（回覆日期）；worksheet 的 `human_review` 記錄回覆摘要。
- **部分同意**：照範圍改程式。例如「只能標題＋連結」→ 該來源不存內文與翻譯；「不能擷取解決方法」→ `enrich_feed.py` 對 TWCERT 只存事實欄位（CVE、版本、CVSS、日期）。
- **不同意**：該帳號設 `publication_hold: True`，比照 Ransomware.live 與 DarkWebInformer（Gi7w0rm 已是 hold，維持即可）。
- **iThome／HackManac 同意**：新增到 `ACCOUNTS`（iThome 需先補 `parse_feed` 的無時區日期 fallback，設 +08:00；HackManac 若只同意 (b)，需先加逐來源關閉翻譯的設定）。
- **Gi7w0rm 同意**：拿掉 `publication_hold`，`data_license` 改為 `permission_granted`、`license_url` 指向回覆存檔、`reviewed_at` 填回覆日期；若只同意 (b)，需先加只存首行的設定。
- **要求移除特定貼文**（任何來源、任何時候）：加進 `data/takedowns.json`，重建並提交，見 README「下架單則貼文」。信中「應要求提前移除」的承諾靠這個兌現。
- **沒有回覆**：維持現狀並在 worksheet 記錄寄出日期；30 天後再追一次。
