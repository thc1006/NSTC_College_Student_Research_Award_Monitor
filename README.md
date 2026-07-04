# 國科會大專學生研究創作獎 更新監控

盯著國科會「大專學生研究創作獎」查詢頁，當「資料更新日期」或最新獲獎年度一變，就用畫面橫幅、Email 或 Telegram 提醒你。等某年度名單公布時掛著用。

監控頁面：https://wsts.nstc.gov.tw/STSWeb/Award/AwardMultiQuery.aspx

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/thc1006/NSTC_College_Student_Research_Award_Monitor/blob/main/NSTC_Award_Monitor.ipynb)

## 用法

1. 點上面的 Open in Colab。
2. 從上到下 Run all。第 2 格會馬上抓一次現況印出來。
3. 只想知道「現在更新了沒」：看到第 5 格輸出就夠了，不必設定通知。
4. 想收通知：在「3. 監控設定」把 `EMAIL_ENABLE` 或 `TG_ENABLE` 改成 `True`，填自己的信箱或 bot token，其餘照著格子裡的說明做。
5. 想掛著持續盯：跑「6. 持續監控」那格。

## 判斷更新的依據

讀該分頁下方的 `lblDATA_DATE`（例如「資料更新日期：115/06/30」）和年份下拉的最新年度，任一改變就算更新（總筆數只是附帶顯示，不參與判斷）。設定格的 `BASELINE_*` 目前設為 115/06/30、最新 114 年度；你更晚才開始用的話，可改成自己首次看到的值。

## 幾個處理過的坑

- 政府主機 TLS 太舊（只給無前向保密的 AES256-GCM-SHA384、憑證缺 SKI），新版 OpenSSL（Colab 預設）會連不上；notebook 內建相容 adapter 處理，驗證失敗自動退回不驗證（公開唯讀資料可接受，要強制驗證設 `STRICT_TLS=True`）。
- 頁面是 ASP.NET WebForms，要連送兩次 postback 才到得了目標分頁。程式依「連結文字」定位而不是寫死 `ctl` 編號，網站小改版時比較耐得住。
- 狀態存 Google Drive，換 session 不會重複通知（不想掛 Drive 設 `USE_DRIVE=False`，第一次執行會問你要不要授權掛載）。

## 限制與 24 小時方案

Colab 免費版單一 session 最多約 12 小時，分頁閒置約 90 分鐘會斷線，所以那個持續監控迴圈只能在你開著分頁時查幾次。要真的整天不斷，用 `monitor_poll.py`（同一套抓取邏輯的純腳本版，無介面）搭 GitHub Actions 排程或本機 cron 跑。

## 檔案

- `NSTC_Award_Monitor.ipynb`：Colab 主體，含通知與狀態持久化。
- `monitor_poll.py`：無介面純腳本版，給排程器用，偵測到更新會寫出 `UPDATE_DETECTED.json` 並結束。

授權：尚未指定。
