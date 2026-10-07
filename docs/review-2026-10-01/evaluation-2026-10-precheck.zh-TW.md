# 2026-10 月度評鑑樣本：預檢結果

> **請先做完盲標再讀本文。** 月度樣本的價值在於人工答案不受規則預測影響；本文的答案與分歧清單同樣會影響你。流程：`label.html` 全部作答並匯出 → 覆蓋 `data/evaluation-sample.json` → 再回來對照本文。

日期：2026-10-01。對象：[`data/evaluation-sample.json`](../../data/evaluation-sample.json) 的 30 則（period 2026-10，抽樣規則版本 2026-09-25.0，2026-10-01T05:56Z 產生；標註提醒為 issue #77）。逐則結果：[`evaluation-2026-10-precheck.json`](evaluation-2026-10-precheck.json)。

## 方法

與 9 月相同：由模型以盲讀方式作答，只看 post_key、來源、日期、原文、URL，**不看** prediction、stratum、tier、score；依樣本內的 `label_instructions` 回答三題；全部答完才與規則預測比對。這相當於一位「第二標註者」，**不是**人工 ground truth，也沒有寫入 `human` 欄位。

本月另外套用 9 月的維護者裁定：

- 未證實的聲稱（外洩站列表、論壇兜售、傳言）不置頂，不論規模多大；
- 臺灣廠商產品漏洞公告一律給臺灣警示，不以是否已修補區分；
- 廠商行銷與個人閒聊隱藏。

作答前讀過語料庫裡過去的人工標註來校準這三條。其中 #1（NSA）與 #30（TeamPCP 落網）兩則本身已有人工「顯示」標註，這兩題的預檢因此不算完全盲答。

## 結果（30 則）

| 題目 | 預檢與規則一致 | 預檢 true | 規則 true |
|---|---|---|---|
| should_show | **25/30** | 29 | 24 |
| should_pin | **26/30** | 3 | 3 |
| should_taiwan_alert | **30/30** | 7 | 7 |

臺灣警示沒有分歧：7 則全部是 TWCERT 臺灣廠商產品漏洞公告，規則與預檢都給警示，其餘 23 則都不給。

## 分歧一：規則把 5 則有內容的貼文當噪音

| # | 貼文 | 規則 | 預檢 | 理由 |
|---|---|---|---|---|
| 13 | GossiTheDog：PitScaler 遭大規模利用，修補率不到一成 | 噪音（0 分） | 顯示並置頂 | 研究者親眼觀察到的在野利用，是本月最該立即處理的一則 |
| 9 | Group-IB：RedHook Android RAT 升級 | 噪音（0 分） | 顯示 | 9 月人工把同主題推文標為顯示；網誌標題版缺少推文的關鍵字 |
| 21 | DataBreaches：OpenAI 系統干擾美國政府網站 | 噪音（0 分） | 顯示 | 真實事件報導 |
| 23 | The Record：Salt Typhoon 後的電信資安法案 | 噪音（0 分） | 顯示 | 政策新聞，與 9 月同類人工標註一致 |
| 11 | Risky Biz：AI 訴訟評論 | 噪音（0 分） | 顯示 | 9 月人工把同系列「Srsly Risky Biz」標為顯示 |

共同原因：這幾則都是只有標題、或語氣口語的短文，規則的關鍵字計分給 0 分。#21、#23 來自只顯示標題的來源（`headline_link_only`），#9 是 Group-IB 網誌 RSS 的標題，標題本來就短。**#13 最嚴重**：「mass exploitation」「fewer than 10% of boxes are patched」都沒有對應的計分規則，所以一則正在發生的在野利用被當成噪音隱藏。

## 分歧二：置頂（4 則）

| # | 貼文 | 規則 | 預檢 | 理由 |
|---|---|---|---|---|
| 22 | GossiTheDog：Citrix NetScaler 兩個在野零時差的**傳言**，Citrix 不回應 | pin（critical 5 分） | 不 pin | 原文自稱傳言；依 9 月裁定，未證實不置頂 |
| 17 | Infostealers：遭入侵 Reddit 帳號投放廣告的 ClickFix 行動 | pin（critical 3 分） | 不 pin | 攻擊活動研究，不是今日必須處理的單一事件 |
| 13 | GossiTheDog：PitScaler 在野利用 | 不 pin（噪音） | pin | 在野利用中的漏洞，符合標註說明的置頂條件 |
| 2 | The Record：亞利桑那州最高法院證實居民資料遭竊 | 不 pin（1 分） | pin | 受害方自己證實；**見下方政策問題** |

- **#22 的原因**：`evidence_status()` 用 `UNVERIFIED_RX` 辨認未證實聲稱，但其中沒有「rumour/rumor」，所以這則傳言被判為 `needs_verification`，規則照常置頂。
- **#2 是本月的政策問題**：標註說明寫明「an incident disclosed or confirmed by the affected party」可置頂，預檢照字面置頂 #2（#5 懷俄明州法院的同類事件，規則與預檢都置頂）。但 9 月人工沒有置頂同類的 Veikkaus 事件（受害方證實、客戶加密貨幣遭竊）。**請人工裁定：受害方證實的一般資料外洩是否置頂？**若不置頂，標註說明的這半句需要修改，否則每月都會在這裡分歧。

## 規則候選（本 PR 不改規則）

以下等人工標註完成後再決定。依 `tests/test_fetch_feed.py` 的回歸門檻，規則要和標籤一起調整。

1. `UNVERIFIED_RX` 加入 `rumou?rs?|rumou?red`：#22 會從置頂降為 HIGH，仍會顯示。
2. 在野利用的口語說法：現有規則已涵蓋 `actively exploited`、`exploited in the wild`、`under active exploitation`，但沒有 `mass(?:ive)? exploitation`、`under mass exploitation`。補上後 #13 會進入 CRITICAL。
3. 只顯示標題的來源分數偏低：`headline_link_only` 來源（The Record、DataBreaches、Infostealers）的標題目前被當一般推文計分，#21、#23 因此被隱藏。可以考慮讓這些來源的標題不被判為噪音。

## 其他值得人工留意的

- **#14 campuscodi 條列**：包含「Breach at US water sector software provider」與「Moobot source code leaks」，屬彙整，預檢與規則都不置頂。
- **#20 JadeProx**：中國關聯行動，原文沒有說以臺灣為目標，所以預檢不給臺灣警示；人工若讀原文發現有臺灣受害者，再改。
- **#4 NHS 撤換員工**：屬已知事件的後續處分，規則給 high 5 分，預檢顯示但不置頂，兩者一致。

## 標註後怎麼對照

```bash
python3 - <<'EOF'
import json
s={i['post_key']:i for i in json.load(open('data/evaluation-sample.json'))['items']}
p=json.load(open('docs/review-2026-10-01/evaluation-2026-10-precheck.json'))
for it in p['items']:
    h=s[it['post_key']]['human']
    for k in ('should_show','should_pin','should_taiwan_alert'):
        if h.get(k) is not None and h[k]!=it['precheck'][k]:
            print(f"#{it['n']} {k}: human={h[k]} precheck={it['precheck'][k]} rules={it['rules'][k]}")
EOF
```
