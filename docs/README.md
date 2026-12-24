# 文件入口

| 要做什麼 | 從這裡開始 |
|---|---|
| 第一次接手，想了解網站、資料存放與排程 | [架構與資料流](架構與資料流.md) |
| 安裝、建置、測試或開發前端 | [開發與測試](開發與測試.md) · [前端模組](../frontend/README.md) |
| 設定 GitHub、Cloudflare、Cloudinary 或 Discord | [部署與平台設定](部署與平台設定.md) |
| 比對排程延誤、爬取、PR 與正式站驗收 | [排程清冊與離線診斷](schedule/README.md) |
| 更新依賴或排查工作流程失敗 | [依賴與 Actions 維護](依賴與Actions維護.md) · [錯誤診斷與重試](錯誤診斷與重試.md) |
| 輪替憑證、清理圖片、備份或還原 | [安全維運與災難復原](安全維運與災難復原.md) |
| 補簡介、來源連結、集數或播出方式 | [資料查證與品質](資料查證與品質.md) · [集數與播出狀態](集數與播出狀態.md) |
| 安排下一批維護 | [維護順序](後續工作順序.md) · [CSP 與跨瀏覽器改善計畫](CSP與跨瀏覽器改善計畫.md) |
| 回查舊批次、原始證據與已結案工作 | [歷史與證據索引](archive/README.md) |

## 資料與發布基準

| 想確認什麼 | 查詢方式 |
|---|---|
| 正式站現在是哪版 | 讀取 [release.json](https://anime-static-crawler.pages.dev/release.json) 的 `commit`，對照同一提交的 [正式站驗收](https://github.com/0961282056/anime-static-crawler/actions/workflows/verify-production.yml)。 |
| 最新程式與資料變更 | 查看 [main 提交](https://github.com/0961282056/anime-static-crawler/commits/main/) 與 [Pull Requests](https://github.com/0961282056/anime-static-crawler/pulls)，在本機同步對應提交後再驗證。 |
| 各項缺漏的數量與逐筆清單 | 選擇同一提交的 [Quality Evidence and Trends](https://github.com/0961282056/anime-static-crawler/actions/workflows/quality-evidence.yml) 報告。查 `quality-trend.json` 的 `working_tree.counts` 與 `working_tree.issue_records`。 |
| 每日爬蟲與每週核對結果 | 查 [每日爬蟲](https://github.com/0961282056/anime-static-crawler/actions/workflows/crawler.yml) 與 [每週來源核對](https://github.com/0961282056/anime-static-crawler/actions/workflows/source-audit.yml) 的實際事件、提交與摘要。 |

在本機執行 `python manage.py quality-report` 可重算摘要，執行 `python manage.py quality-evidence` 可重建逐筆清單。資料品質按季度記錄計算，同一作品可能出現在多季。排程待更新清單另外依作品身分去重，包含例行到期與上次查證未成功的情況。請按報告的時間與原因判讀。詳見 [查資料品質](開發與測試.md#查資料品質)。

## 資料補齊入口

從當版的逐筆清單選擇需要查證的作品。有對應季別、版本範圍和來源證據時，依手冊把來源、查證時間與防覆寫規則一併更新。AniList 是可選參考連結，透過已查證的明示對應補入。已知特殊口徑及何時重啟查證集中在 [維護順序](後續工作順序.md#保留查證缺口不反覆重查)。
