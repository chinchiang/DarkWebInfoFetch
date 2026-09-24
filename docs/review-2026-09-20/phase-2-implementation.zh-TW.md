# 階段 2：事件與可解釋分流

2026-09-20 實作；定位為公開情資的保守分流輔助。人工品質驗收尚未完成，自動合併維持關閉。

## 已完成

- `scripts/build_events.py` 將每筆 SourceItem 建立為穩定事件 ID；同一來源 ID 重建不增生事件。由 canonical URL、相同原文、明確實體＋攻擊者、共同 CVE 產生候選。限同月份、發布日期差七天內；跨月份不提出合併候選。共同 CVE 僅標示關聯。首頁、分類、群組、訂閱、價格等共用網址排除。
- 事件保留觀測 ID、來源數、發布／首次觀測時間、實體角色、國家角色、CVE、版本與決策摘要。發布時間不冒充事故發生時間。國家預設僅提及，TWCERT 的台灣屬發布者背景，不等於受害地。
- 五維判定：相關性、證據狀態、影響、急迫性、分流優先序。各判定有規則版本、理由碼、來源引用。缺少企業資產脈絡時相關性未知；影響訊號保留原文引用，不宣稱已證實。新鮮 KEV 命中進入資產適用性查證，不直接判定企業遭攻擊。高 CVSS 本身不提升至立即處理。
- CLI 支援人工合併、完整分割、判定覆寫；要求審查者、時間、理由、預期版本。決策 ID 不可修改後重送，重送同一決策不重複套用。合併不增加獨立證據數；交叉佐證必須提供人工審查的互斥來源分組與明確聲明範圍。
- 原文、成員、證據狀態、公告內容或 KEV 狀態改變會撤銷舊覆寫並增加版本。翻譯、抓取時間、EPSS 日常數值變動不視為事故的實質更新。合併／拆分也撤銷舊覆寫，必須重新評估。
- `events.html` 可搜尋名稱、CVE、事件 ID，依分流優先序篩選、分批顯示、查看五維與證據時間線。首頁及歷史頁卡片可連入事件。事件頁以 SHA-256 核對來源檔 UTF-8 內容（換行正規化，支援 Windows／Linux checkout），避免混用不同發布版本。
- 產生流程接入 fetch workflow；事件資料與頁面加入白名單發布、驗證及 CI。發布目錄不包含私人決策檔。

## 分流規則與限制

未證實聲稱、否認／爭議、特定營運或敏感資料訊號、新鮮 KEV → 今日查證；一般官方漏洞公告 → 追蹤；歷史／撤回與其他內容 → 參考。立即處理只接受具有企業適用性且有確認／活動事故依據的人工覆寫。這些是可解釋的初始分流規則，尚未經企業工作量校準，不能代替分析師判定。

明確實體辨識目前涵蓋勒索聚合站 `名稱 By 團體` 格式、官方公告受影響產品欄。其他敘事不猜測法人或供應鏈關係；名稱別名解析與私人企業清單不在本次範圍。角色只是發布者聲稱，並非事實確認。否定詞檢查為保守規則，不能完整理解語意。

目前 621 筆來源觀測產生 621 個初始事件、7 組候選（均未套用人工合併）。7 組來自相同文章網址，仍須確認是同一事故、轉載或多事件摘要。獨立證實數全部為 0。資料保留窗口以現有 feed 為準，過期事件不做永久存檔；私人決策原檔應另行備份。

## 私有人工操作

使用 `.local/`（已加入 `.gitignore`），或工作區之外的私有目錄。請勿將供應商名單、資產、審查者、調查筆記放入公開 data 或網站根目錄。發布應使用既有白名單 release 流程，不能直接公開整個 repo。

```powershell
New-Item -ItemType Directory -Force .local
python scripts/build_events.py --worksheet .local/event-pairs.json
python scripts/build_events.py --decisions .local/event-decisions.json
python scripts/build_events.py --labels .local/reviewed-pairs.json
python scripts/validate_data.py
python scripts/build_release.py
```

worksheet 只提供空白標籤，不是假人工答案，且不覆寫既有檔案。`--labels` 需要每對的 `source_item_ids`、布林 `same_event`、`reviewer`、`reason`、含時區 `at`。只審查候選不能代表全體 recall；另抽非候選及困難反例，結果僅限已審查樣本。下一次不帶 labels 重建會回到未評測，避免錯把舊樣本當成新批次成效。

私人決策檔為 JSON 陣列，依順序套用。以下是格式示意，ID 與版本須取自目前事件資料：

```json
[
  {
    "id": "review-unique-id",
    "action": "merge",
    "event_ids": ["evt-REPLACE_A", "evt-REPLACE_B"],
    "expected_versions": {"evt-REPLACE_A": 1, "evt-REPLACE_B": 1},
    "target_event_id": "evt-REPLACE_A",
    "reviewer": "private analyst identity",
    "reason": "private evidence-based review rationale",
    "at": "2026-09-20T17:00:00+08:00"
  }
]
```

`split` 僅指定一個事件，`partitions` 是來源 ID 陣列的陣列，必須完整、不重複分割所有成員；第一組保留原事件 ID。`assess` 僅指定一個事件，需 `evidence_refs`、`assessment` 及明確 `publish_assessment: true`，表示允許發布這次分流結論；私人判定請留在私有系統。

assessment 可包含 `priority`、`evidence_status`、`relevance`、`impact`、`urgency`、`independent_groups`、`confirmation_scope`。dimension 僅發布允許的 level／布林值，任意筆記不會輸出；確認範圍必須是 `{ "source_item_id": "...", "excerpt": "來源原文的精確節錄" }`。confirmed／corroborated 必須指定範圍，corroborated 需至少兩組人工判定獨立的來源；兩個聚合站轉載同一聲稱必須視為一組。公眾輸出只保留決策雜湊、動作、版本、時間與固定理由碼；完整理由和審查者保留於私有原始決策檔。請保存該檔，雜湊無法還原理由。

## 驗收與待辦

自動化測試涵蓋同 CVE 不合併、跨月份分離、轉載不提高獨立證實、人工版本衝突、完整拆分、決策冪等、改稿使覆寫失效、翻譯不改事件版本、私人字串不外洩、否定／撤回不升級，以及頁面輸出跳脫與不安全 URL。瀏覽器驗證包含 CVE 搜尋與五維詳情。

**人工驗收仍待完成：**候選對 precision／recall、來源獨立性、事件拆分品質。（階段 1 的 TWCERT 人工核對已於 2026-09-24 簽核，見階段 1 紀錄。）計畫要求代表性人工樣本 precision ≥98% 且獨立報告 recall，本批次僅 7 組候選不足以通過。程式無任何自動合併開關；即使樣本 precision 達標，也要完成代表性與樣本量審查後另行實作啟用。部署未在本次執行。

實測結果：272 項 Python 測試通過；metrics、階段 0／1／2 共四組 Node 前端契約通過；JavaScript 語法、621 筆資料驗證及白名單 release 建置通過。已於瀏覽器確認 CVE 搜尋、事件詳情、立即處理零結果狀態及發布版本資料雜湊核對，並檢視桌面版排版。此次 release ID：`35642758ec6792cfdbac63c2`；尚未推送或部署。
