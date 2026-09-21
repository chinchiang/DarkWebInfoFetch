# 2026-09 月度評鑑樣本：預檢結果

> **請先做完盲標再讀本文。** 月度樣本的價值在於人工答案不受規則預測影響；本文的答案與分歧清單同樣會影響你。流程：`label.html` 全部作答並匯出 → 覆蓋 `data/evaluation-sample.json` → 再回來對照本文。

日期：2026-09-21。對象：[`data/evaluation-sample.json`](../../data/evaluation-sample.json) 的 30 則（period 2026-09，抽樣規則版本 2026-08-31.2）。逐則結果：[`evaluation-2026-09-precheck.json`](evaluation-2026-09-precheck.json)。

## 方法

由模型以盲讀方式作答：只看 post_key、來源、日期、原文、URL，**不看** prediction、stratum、tier、score；依樣本內的 `label_instructions` 回答三題；全部答完才與規則預測比對。這相當於一位「第二標註者」，用途是讓人工標註後可以三方對照（人工／預檢／規則），**不是**人工 ground truth，也沒有寫入 `human` 欄位。

## 結果（30 則）

| 題目 | 預檢與規則一致 | 預檢 true | 規則 true |
|---|---|---|---|
| should_show | **30/30** | 25 | 25 |
| should_pin | **24/30** | 1 | 5 |
| should_taiwan_alert | **30/30** | 6 | 6 |

顯示與台灣警示沒有任何分歧：5 則噪音（vxunderground 個人貼文 ×4、TeamT5 研討會行銷 ×1）與 25 則應顯示；6 則台灣警示全部是 TWCERT 台灣廠商產品漏洞公告。

## 唯一的分歧：CRITICAL 置頂的語意

6 筆 `should_pin` 分歧全部來自同一個政策問題——**規模 vs 證實**：

| # | 貼文 | 規則 | 預檢 | 理由 |
|---|---|---|---|---|
| 6 | MonThreat：1.6M 美國貸款商紀錄含 SSN 待售 | pin | 不 pin | 受害者未具名、未證實 |
| 9 | DarkWebInformer：克羅埃西亞退休保險機構 105K | pin | 不 pin | 聲稱未證實 |
| 17 | GossiTheDog：TeamPCP 宣稱竊取 Alation 73GB | pin | 不 pin | 聲稱未證實 |
| 25 | MonThreat：Ele.me 400M 筆 | pin | 不 pin | 暗網聲稱，Alibaba 未回應 |
| 27 | MonThreat：ZoomInfo 185M B2B | pin | 不 pin | 自述由公開索引彙整 |
| 4 | campuscodi：伊朗使英國電廠停擺四天 | 不 pin（1 分） | pin | 已報導的關鍵基礎設施營運中斷 |

規則的 CRITICAL 以文字表面訊號（筆數、金額、關鍵字）計分，因此把五則未證實的大規模聲稱置頂，卻給一則已報導的電廠中斷 1 分。預檢採「未證實聲稱不置頂」——這與階段 0 引入 `unverified_claim` 證據狀態、階段 2 把未證實聲稱分到「今日查證」而非「立即處理」的方向一致，但 `should_pin` 的 rubric 只寫「deserves CRITICAL pinning」，沒有說證實與否算不算。

**這是人工標註者要裁定的事，不是預檢能決定的。**建議在標註時對這六則明確表態，並在 notes 寫下依據的原則；若人工也認為「未證實不置頂」，下一輪規則調整的方向就是把證據狀態納入置頂條件，而不是再調筆數門檻。

## 其他值得人工留意的

- **#8 盛源 DMS+**：官方 CVSS 10（硬編碼 API key 可控制所有設備），已有 5.64 修補版本。預檢仍答「不 pin」（公告→追蹤），但這是 30 則中對台灣企業最可能需要立即處理的一則，人工可考慮 pin。
- **#24 博格管理系統**：9.8 + 7.5，修補方法為「聯繫廠商」，是六則台灣公告中唯一真正未修補的。
- **#29 Settra 列出 zayo.com**：Zayo 是美國骨幹電信商；目前只是勒索站列表，若後續證實影響顯著。
- **台灣 rubric 措辭**：「an *unpatched* flaw in a product built by a Taiwanese vendor」——六則 TWCERT 公告中五則已有修補版本。預檢按精神（台灣產品是事件主體）全部答 true，與規則一致；若人工按字面只給 #24 true，rubric 需要修改，否則往後每月都會在這裡分歧。
- **#2 與 #22** 是同一事件（Moondancer 招募）的兩家轉述，網址與原文都不同，階段 2 的候選規則（同網址／同原文／實體＋團體／共同 CVE）大概不會把它們配成候選對；這正是「只審查候選對量不到 recall」的例子，可當作人工聚類驗收的非候選樣本。

## 標註後怎麼對照

```bash
python3 - <<'EOF'
import json
s={i['post_key']:i for i in json.load(open('data/evaluation-sample.json'))['items']}
p=json.load(open('docs/review-2026-09-20/evaluation-2026-09-precheck.json'))
for it in p['items']:
    h=s[it['post_key']]['human']
    for k in ('should_show','should_pin','should_taiwan_alert'):
        if h.get(k) is not None and h[k]!=it['precheck'][k]:
            print(f"#{it['n']} {k}: human={h[k]} precheck={it['precheck'][k]} rules={it['rules'][k]}")
EOF
```

人工與預檢的分歧若集中在同一題，優先當成 rubric 問題處理；零星分歧則是正常的判讀差異，寫在 notes 即可。
