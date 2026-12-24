# 排程清冊與離線診斷

2026-12-24 台灣時間查核 0961282056/anime-static-crawler。初始 work、遠端預設 main 同為 `2d172f3c87a4c0b2b38e6cc5db3c205b5f43df4f`，未找到 AGENTS.md。以 [.github/workflows](../../.github/workflows) 及 [Dependabot 設定](../../.github/dependabot.yml) 為準。以下均為台灣時間。

## 定時作業

[47 筆 run 與 job 摘要](runs.csv) 來自 Actions 最新 100 筆（截至 #403）及最近 8 筆週檢，依 run ID、attempt 去重。各列含建立及 run 開始時間，首個未跳過 job 開始時間可由建立時間加秒數還原。四支均可手動觸發，沒有相互等待的時間保證。

| workflow | cron 與當地預定時間 | 最新 run 開始 | 成功數 | 建立偏移中位數 | 建立到首 job 範圍 |
|---|---|---|---|---|---|
| crawler | `0 17 * * *` UTC，隔日 01:00 | #403 12/24 05:52:01 | 11/13 | 6:22:20 | 4–6 秒 |
| selector-canary | `15 9 * * *` 台灣每日 09:15 | #163 12/23 15:09:59 | 13/13 | 6:14:20 | 3–6 秒 |
| review-reminders | `0 11 * * *` 台灣每日 11:00 | #68 12/23 17:25:55 | 13/13 | 6:57:07 | 3–4 秒 |
| source-audit | `30 10 * * 1` 台灣週一 10:30 | #12 12/21 17:24:31 | 4/8 | 8:03:07 | 3–4 秒 |

[GitHub schedule 文件](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 說明預設使用 UTC，可指定 IANA 時區，使用預設分支最新提交。高負載尤其整點可能延遲甚至丟棄。此處 offset_s 只量測最近已過預定時點至 created_at 的秒數。跨週期可能低估，無法證明原定槽位、漏派、平台負載或重複派送。run_started_at 也不代表 runner 已就緒，job.started_at 差值含排隊等因素。爬蟲偏移介於 3:09:17 和 20:13:51，連非整點 canary 都偏移數小時。未改 cron，未加補跑。若日後試移分鐘，須先核准並比較同長樣本、失敗率與成功驗收間隔，成本是改變資料可用時刻且可能碰到其他作業，回滾可還原原 cron。

## 並行、失敗與發布

- crawler 在 main 以 CRAWLER_SCHEDULE_ENABLED=true 開啟定時執行，與 retention-execute 共用 anime-cloudinary-mutations，不取消執行中作業。拒絕重疊自動 PR。前置安全檢查、爬取與建置、輸出驗證通過且有變更才發布。交接 artifact 後再核對 main，以短效 token 建 PR，綁定 exact head，每 15 秒查詢，最多 120 次、30 分鐘。三個 job 上限 60/45/10 分鐘，最後獨立通知 Discord。來源暫時性 GET/HEAD 最多重試三次，Cloudinary 上傳與 Discord POST 不自動重送，見[重試手冊](../錯誤診斷與重試.md)。
- selector-canary 即時檢查來源選擇器，source-selector-canary 會取消舊 run，檢查與失敗 Discord 各限 10 分鐘。成功不能證明每日資料已刷新。
- source-audit 在 weekly-source-audit 群組保留執行中作業，對比季度與官方快照，保留部分失敗報告，只通知新增或改變的證據。#5–7、#9 比對步驟失敗，notify-reviews 成功，無法據此判定各來源根因。比對限 30 分鐘，通知限 10 分鐘。通知與 review-reminders 共用 anime-source-review-writes，不取消執行中作業，提醒僅針對已指定日期的待查項目，限 10 分鐘。共享鎖不保證先週檢後提醒，#11 到週二 01:50:47 才開始。以上無整個 workflow 自動補跑。
- Dependabot 每週二台灣 09:00 查 pip、npm、github-actions，PR 上限分別為 3、2、2，Actions minor/patch 分組。12/22 09:04:38–39 有 npm 和 Actions 更新作業（50941141582、50941141434、50941143011），沒有從這些紀錄確認 pip 啟動。不同 PR 分別跑 CI。
- ci 在目標 main 的 PR、main push 或手動執行，ci-ref 同 ref 取消舊 run。Windows 與 Linux 成功後 quality 驗收該版 receipt。查詢 `GET /repos/0961282056/anime-static-crawler/rules/branches/main` 有 PR 與 required_status_checks（quality，integration 15368），單看傳統 branch protection 會漏掉規則。
- main push 或手動另有 quality-evidence（同 ref 取消舊 run，限 10 分鐘，重建品質歷史，不請求來源）和 verify-production（同 SHA 不取消，驗收 20 分鐘、通知 5 分鐘）。後者依預期 SHA 重建、等待 Cloudflare 正式站、逐檔比對（預設 timeout 600 秒），verified 才跑瀏覽器，保存報告並通知。與 push CI 並行，不能拿 push CI 替代 PR 必要檢查或正式站證據。
- retention-plan 僅手動，cloudinary-retention-plan 不取消，20 分鐘產出 dry-run manifest。retention-execute 僅手動，需維護閘門、無開放 PR、新鮮資料及經審核的 manifest，先處理 cache PR 再重驗後刪除，三階段限 25/45/25 分鐘。無排程啟動時間。共用 concurrency 不等於永久 FIFO 或業務去重，避免手動重疊。

## 可查證時間線

[10 組自動發布](releases.csv) 由 PR head ref 的 automation/anime-data-RUNID-ATTEMPT 對應爬蟲，依 PR head SHA 找 pull_request ci.yml，再依 merge_commit_sha 找 push verify-production.yml。ci_start_tw、verify_start_tw 採 run created_at。quality_end_tw 採 quality job completed_at。canonical 與 browser 是各步驟結果/秒數。用 [Actions](https://github.com/0961282056/anime-static-crawler/actions) 的 /runs/ID 回查。未計入人工 #162。十組 quality、逐檔與瀏覽器皆成功。

- [#401](https://github.com/0961282056/anime-static-crawler/actions/runs/50925512160) 12/22 07:29:27 建立，07:29:32 首 job，07:30:17–07:34:01 爬取含驗證建置。發布步驟 07:34:21–07:37:44，內含 [#165](https://github.com/0961282056/anime-static-crawler/pull/165) 的 [PR CI](https://github.com/0961282056/anime-static-crawler/actions/runs/50926402646) 07:34:32 至 quality 07:37:32 完成，07:37:36 合併。不可把等待重複相加。[#90](https://github.com/0961282056/anime-static-crawler/actions/runs/50926946766) 07:37:39 建立，07:39:22 完成等待與逐檔比對，07:39:41 瀏覽器通過，07:40:01 run 結束。無法單獨量出 Cloudflare 建置時間。
- [#402](https://github.com/0961282056/anime-static-crawler/actions/runs/51179012541/job/158068289235) 和 [#403](https://github.com/0961282056/anime-static-crawler/actions/runs/51446677954/job/158977488932) 前置稽核日誌分別在 12/23 05:51:16、12/24 05:52:26 記錄 pillow 13.0.0 CVE-2026-137940。爬取、發布跳過，通知 job 成功。最後可確認的自動發布仍是 #401。先前 filelock 已於 8de384e (#146) 修復。依[依賴維護手冊](../依賴與Actions維護.md) 保留安全門檻。[NHK #110](https://github.com/0961282056/anime-static-crawler/issues/110) 仍開放，須另候有效自然爬取。

## 重建排程摘要

在 repo 根目錄使用已具讀取權限的 gh 和 Python 3.11+。只讀取 run 與 job metadata，不抓日誌或觸發工作。每個唯一 run 額外一次 jobs 查詢，若只需偏移可省略迴圈。歷史窗口變動時請另存報告，確認當時 workflow cron 未變。

```bash
set -e
d=$(mktemp -d)
api=repos/0961282056/anime-static-crawler/actions
gh api "$api/runs?per_page=100" > "$d/runs.json"
gh api "$api/workflows/source-audit.yml/runs?event=schedule&per_page=8" > "$d/runs-week.json"
for id in $(jq -r '.workflow_runs[] | select(.event=="schedule") | .id' "$d"/runs*.json | sort -u); do
  gh api "$api/runs/$id/jobs" > "$d/$id.json"
done
python scripts/schedule_report.py "$d" > "$d/report.csv"
```

只讀 runs*.json 的 main schedule。空白表示缺證或不適用，skipped 表示明確跳過。重跑不以原始建立時間估算 runner 等待。先看 gate 和 crawl_build，再看 publish、PR 與驗收，避免把通知成功當成資料成功。輸入只涵蓋所取頁面，查缺漏須補查其他頁與各次 attempt。

## 逐次重跑與資料新鮮度

只讀已保存的 metadata，以下步驟不呼叫 GitHub。每份 runs*.json 內須有 workflow_runs 陣列。每次重跑需另存對應 run 紀錄及 `RUNID-ATTEMPT.json`（例如 `51446677954-1.json`，內含 jobs 陣列）。僅在該檔不存在時讀 `RUNID.json`。兩種格式都核對 run_id 及 run_attempt。只有最新 attempt 的資料時，無法還原先前的結果。無法識別的 run 不列入，缺少結論且沒有進行中狀態標為 unknown。jobs 或 steps 缺漏不推定成功；明確跳過的 publish-data-pr 即使沒有 steps 仍記 skipped。

審查包的 metadata/ 含去識別化的排程、PR CI 與 main push 驗收紀錄。從 repo 根目錄執行，將 d 指到解壓目錄中的 metadata。使用同一快照已核對的 releases.csv，更新資料時需依上文重新對應 PR 及 SHA。只有排程回應無法證明正式站已更新。

```bash
d=/path/to/metadata
python scripts/schedule_report.py "$d" > /tmp/schedule-runs.csv
python -m scripts.schedule_health "$d" /tmp/schedule-runs.csv docs/schedule/releases.csv \
  --as-of 2026-12-24T09:30:00+08:00 --budget-hours 24
```

as-of 必須帶時區，請使用快照完成時刻或之後的評估時間。此工具不重建過往某一秒的執行狀態。24 小時僅為示例，正整數時限內（含等於）為 fresh，超過為 stale，缺少有效完成時間為 unknown。只描述輸入範圍內最後一次成功的證據，快照之外的站況及內容正確性未知。

- latest_scheduled 依爬蟲 run number、attempt 取最新，result 是整個 workflow 結果。last_failure 只辨識已記錄的失敗階段，無法由 metadata 診斷 CVE。快照中的 #403 為 gate，實際原因見上方日誌查核。null 表示樣本內無紀錄。
- crawl_build 取成功爬取含建置步驟的 completed_at。合併另列 latest_merge。無變更、通知成功及整個 workflow 成功都不會自行刷新正式站時間。
- production 需有通過 quality 的發布對照、同一 merge SHA 的 main push 驗收、成功的 verify job、依序通過逐檔及瀏覽器檢查。以瀏覽器步驟完成時計算。若最新合併仍 unconfirmed，過往驗收僅代表舊版。即使重新驗收舊資料，仍須獨立檢查爬取時間。
- 本快照最後成功爬取為 #401 的 12/22 07:34:01，正式驗收為 07:39:41。按示例時限兩者均已過時。
