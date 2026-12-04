# 歷史與證據索引

[回文件入口](../README.md) · [目前維護順序](../後續工作順序.md)

歷史報告使用固定 Git 版本回查。日期、統計及查證結果以該版為準。需要重現批次時，請在同一 Git 版本開啟報告、校驗清單和原始資料。現行程式、規則及測試使用的原始證據仍可從工作樹取得。

| 要回查什麼 | 固定版本或執行紀錄 |
|---|---|
| 本次移出的批次報告、預檢紀錄、歷史缺漏清單與原始校驗檔 | [整理前的完整文件目錄](https://github.com/0961282056/anime-static-crawler/tree/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs) |
| 更早移出的 16 份報告、舊部署與一次性 ID 遷移 | [整理前的逐份歷史索引](https://github.com/0961282056/anime-static-crawler/blob/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs/archive/README.md) |
| 維基百科固定修訂與三筆採用原文 | [採用證據](../wikipedia-fill-2026-10-19/adopted-evidence.json) · [當批原文報告](https://github.com/0961282056/anime-static-crawler/blob/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs/wikipedia-fill-2026-10-19/README.md) |
| AniList 退役及有證據的明示連結補入 | [退役紀錄](https://github.com/0961282056/anime-static-crawler/blob/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs/anilist-disabled-2026-10-20/README.md) · [bangumi-data 批次查證](https://github.com/0961282056/anime-static-crawler/blob/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs/anilist-links-2026-10-24/README.md) |
| 班長、夢夢貓 Mix、魚先生、錢天堂及特殊播出範圍 | [班長更正](../release-audit-2026-10-15/hanchou-scope-correction.json) · [夢夢貓 Mix](../episode-review-2026-10-15/mewkle-scope-evidence.json) · [魚先生](../business-fish-review-2026-10-16/decision.json) · [錢天堂 NHK 目錄](../remaining-nine-2026-10-15/nhk-complete-episode-catalogue.json) · [PR #66 播出證據](../broadcast-scopes-2026-10-19/evidence.json) |

## 安全與效能複查

- HTTP 回應容量與依賴安全檢查見 [PR #83](https://github.com/0961282056/anime-static-crawler/pull/83)。
- 搜尋取消、分享逾時與畫布限制見 [PR #84](https://github.com/0961282056/anime-static-crawler/pull/84)。
- 跨季搜尋按可見批次下載、舊分頁恢復，以及新版排程分類見 [PR #143](https://github.com/0961282056/anime-static-crawler/pull/143)。

## 事故與過渡操作

- 爬蟲預檢不一致的重現與修正見 [當次紀錄](https://github.com/0961282056/anime-static-crawler/blob/13ab11cabffd5ec4ac8ddab3dddf34048d8f7652/docs/crawler-preflight-fix-2026-10-20/README.md)。
- certifi／Pillow 依賴問題的處理見 [PR #82](https://github.com/0961282056/anime-static-crawler/pull/82)。
- Bangumi 端點暫停後的資料延期分類與補查見 [PR #140](https://github.com/0961282056/anime-static-crawler/pull/140) 與 [PR #141](https://github.com/0961282056/anime-static-crawler/pull/141)。
