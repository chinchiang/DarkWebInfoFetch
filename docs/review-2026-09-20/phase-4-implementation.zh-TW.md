# 階段 4：私有協作與通知試行

2026-09-20。依使用者決策：先以本機／內網試行、個別帳號登入，暫不對外部署。本次交付本機可執行版本；後續「推送並部署」涵蓋程式碼推送與公開網站發布，私有工作台仍不對外部署，也不發送真實通知。

## 啟動與帳號

使用現有 Python 環境，新增服務僅依賴標準函式庫。在 repo 根目錄執行：

```powershell
python scripts/team_server.py user coordinator --role admin
python scripts/team_server.py user analyst1 --role analyst
python scripts/team_server.py user analyst2 --role analyst
python scripts/team_server.py user observer --role viewer
python scripts/team_server.py serve --port 8788
```

每個帳號以隱藏提示自行輸入至少 14 字元密碼，沒有預設正式密碼。瀏覽器開啟 `http://127.0.0.1:8788/`。預設 SQLite 位於 `%LOCALAPPDATA%/DarkWatch/team.sqlite3`；可用全域 `--db` 指定 repo 外絕對路徑。資料庫及備份路徑若在 repo 內，服務直接拒絕。

伺服器只監聽 127.0.0.1，並檢查 Host、Origin、CSRF。這是本機試行服務，沒有開放內網 IP 的參數。遠端多人共用需先由維運配置受控通道；一般內網 HTTPS 反向代理、網域白名單、Secure cookie 及正式 WSGI/ASGI 服務尚未實作，不可直接改成 0.0.0.0 上線。SQLite 檔案未加密；正式資料應使用受限 Windows 帳號、檔案 ACL 與磁碟加密。

重跑相同 `user` 命令可重設密碼／角色並撤銷舊 session。`--disable` 停用帳號，目前也會要求輸入新密碼。session 最長 8 小時，登出撤銷；密碼以隨機 salt 與 PBKDF2-HMAC-SHA256 600,000 次保存，參考 [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)。登入失敗依帳號及連線來源限制嘗試次數。

## 操作與權限

| 功能 | viewer | analyst | admin |
|---|---|---|---|
| 讀取團隊監看、筆記、修訂、dry-run 紀錄 | 可 | 可 | 可 |
| 監看／共享狀態修改、指定負責人、產生 dry-run | 否 | 可 | 可 |
| 本人盲標工作表 | 否 | 可 | 可 |
| 凍結樣本、雙標報表、稽核 | 否 | 否 | 可 |
| 裁決 | 否 | 否 | 須不是該事件原標註者 |

此版本是一個團隊共用資料，owner 是分工欄位，不是資料存取隔離。不同企業需獨立資料庫／服務，沒有多租戶功能。

先建立名稱、別名、已核實網域及排除詞，回放公開索引後再勾選納入 dry-run。比對標題與實體名稱，只代表候選提及；不代表供應商確認受害或企業曝險。索引未含的正文細節可能漏報。

共享事件狀態按事件實質版本保存。新版本不沿用舊結案判定；修訂採 expected_revision 檢查，並行編輯回覆 409，保留畫面草稿讓使用者核對。監看及事件的完整修訂在私有 revisions 表；事件頁可查看歷史，API `/api/history?collection=watches&id=...` 可讀監看歷史。

服務在啟動時載入公開快照。更新公開資料並完成 `python scripts/build_events.py`、`python scripts/validate_data.py` 後，重啟私有服務以使用新快照。

## 摘要與品質試行

摘要只納入最近 24 小時發布／更新、符合已啟用監看的事件，保留命中理由、快照、事件版本、監看版本、抓取時間與來源健康資訊。以事件 ID＋實質版本＋監看 ID 唯一鍵去重；翻譯或監看備註修改不重送相同版本。dry-run 紀錄與下載 JSON 都是私有資料。

**未提供 Email／Teams 發送器、通知排程、送達重試及失敗佇列。** 所有紀錄均 `sent: false`。重跑只回傳新紀錄；歷史紀錄另可查閱。兩週經過也不會自動開啟通知。

1. 先固定開發截止時間及監看規則，由 admin 建立試行。抽樣單位為截止時間後的事件組，固定快照、事件版本、來源 ID 與監看版本；不足目標數會如實呈現。
2. 兩名不同分析人員以本人帳號獨立判斷相關性、處理價值及依據。工作表不揭露優先分數／另一人答案；兩份答案到齊後凍結。
3. 第三位 admin 檢視分歧並裁決；裁決不可覆寫。新 rubric 需新試行。帳號不同本身不能證明兩個獨立的人；工作流程仍需人工管理。
4. 報表顯示雙標覆蓋、分歧、裁決數、已裁決樣本的 TP/FP/FN/TN、precision/recall；分母為零顯示 null。這些是監看候選匹配的樣本指標，不是事件真實性或整體風險評分的準確度，也沒有母體加權／信賴區間。
5. 至少兩週每日人工記錄誤報、漏報、重複、每日處理分鐘數、積壓及來源中斷。保留每次樣本對應的公開 release，原始來源內容仍須另行查證；工作表只凍結索引摘要與來源 ID，沒有完整原頁封存。開發截止時間由操作人宣告，不能自動證明沒有資料洩漏。來源正文若另含分數也需人工遮蔽。
6. 團隊核對工作量及品質後，再決定通知管道、收件人、門檻與重試策略。此項人工驗收尚未完成。

## 備份、還原與公開邊界

```powershell
python scripts/team_server.py backup "$env:LOCALAPPDATA/DarkWatch/backup-20260920.sqlite3"
python scripts/team_server.py --db "$env:LOCALAPPDATA/DarkWatch/backup-20260920.sqlite3" serve --port 8788
```

先停止原服務再以備份副本啟動驗證；備份目的檔已存在時拒絕覆寫。SQLite online backup 保證一致快照。備份含帳號 hash、未過期 session、筆記及供應商清單，須限制存取與保存期限，還原後重設帳號可撤銷舊 session。雜湊稽核鏈只可偵測意外修改，不抵抗有資料庫管理權限的人重建整條鏈；需在外部保護定期備份／稽核摘要。

公開 release 使用檔案白名單、結構化私有欄位掃描及 canary 測試。private_app、team_server、SQLite、私有匯出不會被複製到公開站。掃描不能辨認所有藏在自由文字內的機密，仍應只把公開情資交給公開產線。勿以 repo 根目錄的普通靜態伺服器提供私人匯出。

## 本次驗證與剩餘驗收

- 283 項 Python 測試通過，包含跨帳號 RBAC、並行 revision 衝突、dry-run 去重、雙標／裁決、密碼/session、備份還原、稽核破壞偵測、HTTP CSRF／Origin／Host 及公開 canary。
- 公開資料驗證與 release 建置通過；私有 JS 語法檢查及 5 組既有 Node 前端契約檢查通過。
- 瀏覽器以暫存合成帳號及資料驗證登入、保存監看、回放、摘要重跑去重、共享筆記修訂及凍結樣本。合成操作不列為人工評鑑。
- 真實帳號／監看清單導入、兩週人工品質與工作量驗收、受控內網部署及通知管道仍待執行。
- 階段 1 官方頁人工核對已於 2026-09-24 簽核（28／28）；階段 2 聚類 precision 人工驗收、階段 3 真人操作／原生 200% zoom 及正式效能量測仍沿用原待辦，未因本階段測試而結案。
