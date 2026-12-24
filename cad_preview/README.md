# 建模步驟與成果預覽（試作）

`cad_preview` 提供 repo 共用的 Python 快照紀錄器、Three.js viewer，以及由 Markdown 生成成果頁的輕量 HTTP server。

使用者只需請 Agent 開啟預覽、修改模型或更新步驟；以下指令供 Agent 與開發者使用。此工具不要求使用者自行啟動服務，也不需要 npm、CDN、前端建置或 Blender。

## 成果展示

從 repo 根目錄執行。首次使用成果閱讀頁時，由 Agent 安裝 Markdown parser：

```powershell
python -m pip install -r cad_preview/requirements.txt
python -m cad_preview start .
```

輸出的網址開啟成果目錄，`/showcase/battery-holder` 等路徑開啟各專案。頁面在請求時由 server 解析現有 Markdown，不另外保存專案 HTML，也不需要 front matter、圖片清單或頁面設定檔：

- 一級標題作為專案名稱，標題到第一個二級標題之間的敘述作為簡介。
- Markdown 中所有本機圖片按出現順序彙整、去重，形成頂部圖集，支援縮圖、前後切換與放大。正文原位置的圖片仍保留。
- 下方呈現原有正文，包含 You／Agent、腳註、表格與程式碼。Markdown 原文不被改寫；編輯後重新整理即可取得新版。
- 成果目錄沿用 `showcase/README.md` 的既有排序與封面；新加入的專案 MD 也會被發現。`README.md` 與 `IMPORTING.md` 不當成作品。
- 原始 Markdown 與正文引用、repo 內確實存在的檔案可下載；未提供的引用會保留說明。網頁不執行 MD 中的原始 HTML，也不抓取外部圖片。

由此 repo 建模就記錄 steps，紀錄直接用於展示，不另設是否展示的開關。模型做到差不多、整理成果時，把生成的 `.cad-preview/replay.json` 保存到 `showcase/<專案>/steps.json`，與圖片同為展示素材。成果頁自動提供「檢視建模 steps」入口，`/replay/<專案>` 使用同一份共用 viewer。

電池盒的六個 steps 已隨成果保存，因此取得 repo 後看這份 replay 不需要先安裝 CAD 套件或重建模型。其他環境整理進來的成果不要求補做 steps。

建模期間，若尚未保存到 showcase，同名 `examples/<專案>/preview.py` 生成的暫存紀錄也可供預覽；已保存的成果紀錄優先使用。根目錄服務可同時提供多份成果與 step 紀錄，既有各子專案的直接預覽指令仍可使用。

成果頁會將本頁所有圖片完整載入分頁；完成後即使服務停止，仍可切圖、放大與閱讀正文。開啟其他專案、下載檔案或重新整理仍需要服務。這不代表把整個成果集永久離線保存。

## 電池盒

從 repo 根目錄，以裝有電池盒依賴的 Python 執行第一行。直接 step 預覽本身只使用 Python 標準函式庫；成果閱讀頁使用上節安裝的 Markdown 套件：

```powershell
python examples/battery-holder/preview.py
python -m cad_preview start examples/battery-holder
```

`start` 會回傳網址。Agent 應開啟該網址供使用者預覽；若已有該專案的服務，直接沿用。啟動是背景程序，不依賴原終端持續開著。

輸出的 `http://127.0.0.1:<port>/` 與 `http://localhost:<port>/` 都可使用；請保留指令回傳的 port，不沿用其他 worktree 的舊網址。

目前有六步：底板、凹槽承托與外牆、定位框、分開列印、裝配與電池、兩盒堆疊。可按步驟、拖曳時間軸、播放或用上一／下一步切換。模型支援旋轉、縮放、平移、物件選取、隱藏、顯示名稱修改與複製選取資訊。

修改模型後重跑 `preview.py`，再執行 `start`。仍開著的頁面會自動取得新版，不需要重新執行 CAD 運算來開啟既有預覽。新版載入後保留目前 step、視角與此分頁的物件操作，前提是相關 ID 仍存在。

## 在其他模型記錄 step

模型建構函式可接受 `recorder`，建模展示流程會啟用紀錄；幾何驗證重用建構函式時可省略它。這是程式重用方式，不是是否記錄或展示的選項。repo 根目錄需要在 Python 的模組搜尋路徑上；電池盒的 `preview.py` 示範如何從任意工作目錄找到它。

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
- 紀錄用於展示建構過程。模型做到差不多，再依 [成果整理指引](../showcase/IMPORTING.md) 整理對話、成果與圖片到 `showcase/`，並保存 `steps.json`；不必每一步都更新成果頁，既有外部成果也不必補做 step。

## 前端與服務生命週期

各專案與 worktree 共用程式碼，可各自執行服務、使用自己的 port；也可從 repo 根目錄啟動共用成果服務，提供多份 Markdown 與已記錄的 steps。前端只透過資料介面載入場景，沒有綁定電池盒的名稱、數量或步驟。

前端一次取得全部 step 與幾何，並在第一次開啟時載入本機提供的所有 JS；沒有切換 step 時才下載的資源。服務停止後，已開頁面仍可操作與 replay，但重新整理或另開頁面需要服務重新啟動。

預設閒置 30 分鐘後停止，先保留 3 秒讓前端取得即將停止的狀態，再釋放 port；意外斷線時也會顯示停止提示。互動或播放算活動，背景輪詢不延長服務壽命；傳送 replay 資料期間不因閒置中斷。前端沒有關閉服務的按鈕。

```powershell
python -m cad_preview status examples/battery-holder
python -m cad_preview stop examples/battery-holder
# 僅影響新啟動的服務；0 可停用閒置關閉。
python -m cad_preview start examples/battery-holder --idle-seconds 1800
```

任何 Agent 都能查詢或停止目標服務，不限最初啟動者。重新啟動優先沿用原 port；若被其他程序占用，改選可用 port，由 Agent 開啟新網址。不要為了預覽終止其他程序。

執行狀態、程序資訊、日誌與暫存 replay 放在對應專案或根目錄的 `.cad-preview/`，由 Git 忽略。整理完成、用於成果展示的快照則保存於 `showcase/<專案>/steps.json`，納入版本控制。停止服務不刪除快照。服務只監聽 `127.0.0.1`，提供 viewer、成果頁、圖片與正文確實引用的檔案，不提供任意 repo 檔案瀏覽；控制用 token 不提供給網頁。

## 目前範圍與驗證

目前是三角網格快照切換，不做步驟間形狀插值、Python 重跑、面／邊編輯或 CAD 參數編輯。相機切換、面／邊身分、操作持久化、超大型模型及建模期間的忙碌狀態管理仍待後續實作。選取、改名與隱藏只保留在目前分頁；複製的物件 ID 可交回 Agent，但不會自動修改模型原始碼。

```powershell
python -m unittest discover -s tests -v
```

測試涵蓋快照凍結、網格共用、原子發布、服務生命週期、Markdown 解析、圖片彙整、引用檔案、成果 steps 與共用路由。執行完整測試前先安裝上節的 Markdown 依賴。瀏覽器互動與離線 replay 另以電池盒實際操作驗證；原有 CAD 幾何檢查仍由 `examples/battery-holder/validate.py` 負責。

Three.js 固定於 0.188.0，來源與授權見 [vendor/README.md](web/vendor/README.md)。這是本次試作選擇，不代表全 repo 的套件建議值已定案。
