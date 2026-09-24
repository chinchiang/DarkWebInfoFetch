# 來源授權請求信（草稿）

日期：2026-09-24。依據：[`source-terms-precheck.zh-TW.md`](source-terms-precheck.zh-TW.md) 第 2 項。**由維護者寄出**；寄出前請把 `[…]` 換成你的署名與聯絡方式，並確認網站網址。回覆後把結果填回 `scripts/fetch_feed.py` 對應帳號的 `data_license`、`license_url`、`reviewed_at`，以及 [`source-terms-worksheet.json`](source-terms-worksheet.json) 的 `human_review`。

兩封信都只說明本站**實際**存了什麼（2026-09-24 的 `data/feed.json`），不多要、也不少說；對方若只同意一部分，照同意的範圍調整即可。

| 來源 | 收件人 | 本站存的內容 | 目前狀態 |
|---|---|---|---|
| TWCERT/CC | cert_service@cert.org.tw | 30 則公告標題（平均 36 字）＋連結；公告頁逐字擷取的「影響產品」「解決方法」、CVE、CVSS、公開日期；標題機器翻譯成英文 | 使用說明要求引用前洽詢 |
| Risky Business（Catalin Cimpanu） | editorial@risky.biz | 43 則：news.risky.biz 的文章標題＋連結，以及 @campuscodi 在 mastodon.social 的短貼文（平均 219 字）；皆附機器翻譯 | © All rights reserved，無再利用授權 |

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

## 回覆後怎麼落地

- **同意（全部）**：在 `ACCOUNTS` 對應帳號加上 `data_license`（例如 `permission_granted`）、`license_url`（可放回覆存檔的位置，或對方指定的條款頁）、`reviewed_at`（回覆日期）；worksheet 的 `human_review` 記錄回覆摘要。
- **部分同意**：照範圍改程式。例如「只能標題＋連結」→ 該來源不存內文與翻譯；「不能擷取解決方法」→ `enrich_feed.py` 對 TWCERT 只存事實欄位（CVE、版本、CVSS、日期）。
- **不同意**：該帳號設 `publication_hold: True`，比照 Ransomware.live 與 DarkWebInformer。
- **沒有回覆**：維持現狀並在 worksheet 記錄寄出日期；30 天後再追一次。
