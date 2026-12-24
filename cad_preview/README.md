# 建模步驟預覽（試作）

`cad_preview` 是 repo 共用的 Python 快照紀錄器、靜態 Three.js viewer 與輕量 HTTP server。目前以電池盒驗證，不是已定案的 CAD 編輯器或完整操作歷史。

使用者只需請 Agent 開啟預覽、修改模型或更新步驟；以下指令供 Agent 與開發者使用。此工具不要求使用者自行啟動服務，也不需要 npm、CDN、前端建置或 Blender。

## 電池盒

從 repo 根目錄，以裝有電池盒依賴的 Python 執行第一行；server 與測試只使用 Python 標準函式庫：

```powershell
python examples/battery-holder/preview.py
python -m cad_preview start examples/battery-holder
```

`start` 會回傳網址。Agent 應開啟該網址供使用者預覽；若已有該專案的服務，直接沿用。啟動是背景程序，不依賴原終端持續開著。

輸出的 `http://127.0.0.1:<port>/` 與 `http://localhost:<port>/` 都可使用；請保留指令回傳的 port，不沿用其他 worktree 的舊網址。

目前有六步：底板、凹槽承托與外牆、定位框、分開列印、裝配與電池、兩盒堆疊。可按步驟、拖曳時間軸、播放或用上一／下一步切換。模型支援旋轉、縮放、平移、物件選取、隱藏、顯示名稱修改與複製選取資訊。

修改模型後重跑 `preview.py`，再執行 `start`。仍開著的頁面會自動取得新版，不需要重新執行 CAD 運算來開啟既有預覽。新版載入後保留目前 step、視角與此分頁的物件操作，前提是相關 ID 仍存在。

## 在其他模型記錄 step

讓模型建構函式接受選填的 `recorder`；一般建模與驗證仍可不啟用紀錄。repo 根目錄需要在 Python 的模組搜尋路徑上；電池盒的 `preview.py` 示範如何從任意工作目錄找到它。

```python
from cad_preview import Recorder

recorder = Recorder("模型名稱", parameters={"battery_count": 15})

# 在有意義的建構狀態完成時呼叫；底板與完整盒體使用同一個物件 ID。
recorder.save_step("底板完成", objects={"holder": base})
recorder.save_step(
    "外牆完成",
    objects={"holder": holder},
    step_id="walls",
    description="外牆高於放置的電池。",
    labels={"holder": "電池盒"},
    colors={"holder": "#4b806d"},
)
recorder.write(project_directory / ".cad-preview" / "replay.json")
```

- 每一步提供**完整場景**，不提供 CAD 操作差異。`objects` 是穩定物件 ID 到 build123d shape 的對應，不直接傳入整個物件清單；多顆電池應逐一給 ID。
- `save_step` 當下立即三角化，之後改動 CAD 物件不影響先前快照。位置已包含在頂點座標中；目前以 mm 為單位。
- `step_id` 選填，預設依順序產生；希望更新後維持目前步驟時，建議給有意義的固定 ID。重跑模型應建立新的 `Recorder`，不要累積上一次執行的步驟。
- `labels`、`colors`、`visible` 都可選填，依物件 ID 指定。未指定時以 ID 作顯示名稱、綠色且可見。名稱可以改，ID 保持穩定；物件分裂、合併的身分延續尚未處理。
- 輸出是單一、原子替換的 `replay.json`，內含所有場景與三角網格；相同網格在同份資料內共用。它是展示快照，不能代替原始 CAD 程式或精確模型檔。
- 這是建模期間的工作紀錄。模型做到差不多，再依 [成果匯入指引](../showcase/IMPORTING.md) 整理對話、成果與圖片到 `showcase/`；不必每一步都更新成果頁，既有外部成果也不必補做 step。

## 前端與服務生命週期

各專案與 worktree 共用程式碼，各自執行服務、使用自己的 port。前端只透過資料介面載入場景，沒有綁定電池盒的名稱、數量或步驟。未來同一服務提供多個專案或 Markdown，是另外評估的方向。

前端一次取得全部 step 與幾何，並在第一次開啟時載入本機提供的所有 JS；沒有切換 step 時才下載的資源。服務停止後，已開頁面仍可操作與 replay，但重新整理或另開頁面需要服務重新啟動。

預設閒置 30 分鐘後停止，先保留 3 秒讓前端取得即將停止的狀態，再釋放 port；意外斷線時也會顯示停止提示。互動或播放算活動，背景輪詢不延長服務壽命；傳送 replay 資料期間不因閒置中斷。前端沒有關閉服務的按鈕。

```powershell
python -m cad_preview status examples/battery-holder
python -m cad_preview stop examples/battery-holder
# 僅影響新啟動的服務；0 可停用閒置關閉。
python -m cad_preview start examples/battery-holder --idle-seconds 1800
```

任何 Agent 都能查詢或停止目標服務，不限最初啟動者。重新啟動優先沿用原 port；若被其他程序占用，改選可用 port，由 Agent 開啟新網址。不要為了預覽終止其他程序。

狀態、程序資訊、日誌與生成的 replay 全部放在各專案的 `.cad-preview/`，由 Git 忽略。停止服務不刪除快照。服務只監聽 `127.0.0.1`，只提供 viewer 與展示資料，不提供 repo 檔案瀏覽；控制用 token 不提供給網頁。

## 目前範圍與驗證

目前是三角網格快照切換，不做步驟間形狀插值、Python 重跑、面／邊編輯或 CAD 參數編輯。相機切換、面／邊身分、操作持久化、超大型模型及建模期間的忙碌狀態管理仍待後續實作。選取、改名與隱藏只保留在目前分頁；複製的物件 ID 可交回 Agent，但不會自動修改模型原始碼。

```powershell
python -m unittest discover -s tests -v
```

標準函式庫測試涵蓋快照凍結、網格共用、失敗紀錄不污染資料、原子發布、並行啟動、服務隔離、重啟、port 衝突、資料更新、停止控制與閒置關閉。瀏覽器互動與離線 replay 另以電池盒實際操作驗證；原有 CAD 幾何檢查仍由 `examples/battery-holder/validate.py` 負責。

Three.js 固定於 0.188.0，來源與授權見 [vendor/README.md](web/vendor/README.md)。這是本次試作選擇，不代表全 repo 的套件建議值已定案。
