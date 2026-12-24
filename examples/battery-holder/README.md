# 電池盒

15 顆 AAA 電池並排平躺，中央支撐有淺圓弧槽，槽間保留水平段。外牆頂部有堆疊定位框；底部定位件連同 0.4 mm 薄片分開列印，再翻面黏合。

完整的四輪對話與五張成果圖片請見 [電池盒成果 Markdown](../../showcase/battery-holder.md)。目前以該頁作為整理後的成果與對話紀錄，本目錄保留模型程式、輸出與重現方式。

先前的 HTML、教學註解與頁面生成工具保留為早期展示檔案。目前的成果閱讀頁由共用 server 解析 Markdown，電池盒另有已保存的六步 replay。

## 模型步驟預覽（試作）

目前另以本例試做共用的 `save_step` 與 Three.js viewer。從 repo 根目錄，以裝有本例依賴的 Python 執行：

```powershell
python examples/battery-holder/preview.py
python -m cad_preview start examples/battery-holder
```

Agent 取得網址後開啟預覽，使用者不需手動管理服務。六個 step 包含底板、凹槽與外牆、定位框、分開列印、裝配與電池、兩盒堆疊；可切換、播放、選取、隱藏及修改顯示名稱。全部載入後，server 停止仍能操作。

`preview.py` 只生成 Git 忽略的 `.cad-preview/replay.json`，不覆寫原有 STEP／STL 或成果 Markdown。模型建構函式的 `recorder` 為選填，不啟用時維持原本建模流程。完整 API、生命週期與限制見 [共用預覽說明](../../cad_preview/README.md)。

## 重現

本次在 Windows、Python 3.13.3 執行。以下指令從這個 example 的目錄執行：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe model.py
.\.venv\Scripts\python.exe validate.py
.\.venv\Scripts\python.exe render.py
```

修改 `model.py` 的 `Parameters` 預設值後重新執行上述三個程式，即可重建模型、驗證報告與 PNG。驗證失敗時請先處理失敗原因，不要將舊預覽當成新模型的驗證結果。

建模採 build123d 0.14.0；預覽採 PyVista 0.49.3／VTK 9.7.2 離屏渲染，STL 檢查採 trimesh 5.2.5。套件透過 pip 安裝，不依賴 Blender。離屏渲染仍使用 VTK 可用的圖形後端；本次已在此環境成功產圖。

## 目前尺寸與假設

全部長度單位為 mm。15 顆與 0.4 mm 薄片是原始指定；其餘未指定值是本輪實作假設，可在 Python 中修改。

| 項目 | 本輪設定 |
| --- | --- |
| `battery_count` | 15 |
| 電池最大外形 | 直徑 10.5、總長 44.5 |
| 電池外形之間的間距 | 2 |
| F 兩端／兩側留白 | 1.75／2 |
| F 的 length × width | 48 × 189.5，依電池尺寸與數量推算 |
| 外輪廓 C1 | 52.8 × 194.3，圓角半徑 2.4 |
| 底厚／外牆厚 | 2／2.4 |
| `h_inner_high`／`h_inner_low` | 4／1.5，相對 F |
| 槽半徑／槽深 | 5.5／2.5 |
| 相鄰槽之間的水平段 | 約 3.2805 |
| 支撐兩端退縮 | 各 7.5，從 F 端邊量起 |
| 電池實際無高起支撐的端段 | 各 5.75 |
| 外牆頂面／定位框頂面高度 | 13.5／15.5，相對 F |
| 定位凸起高度／根部單側間隙 | 1.4／0.25 |
| 定位凸起往尖端的額外單側退縮 | 0.6，選擇漸縮形狀 |
| 薄片厚度 | 0.4 |
| 堆疊時兩盒 F 的垂直距離 | 17.9 |

電池尺寸參考 [Energizer E92 AAA datasheet](https://energizer.com/lat/puerto-rico/wp-content/uploads/sites/15/2024/05/e92-1119_AAA.pdf)。預覽電池是簡化外形：43.5 mm 圓柱本體加 1 mm 長、半徑 1.9 mm 的正極凸點，總長仍為 44.5 mm；不含完整包膜、端子細節或電氣功能。

`F` 定為 z = 0。盒體底面在 z = −2；定位件安裝後薄片在 −2.4 至 −2，凸起向下延伸至 −3.8。上層定位件的薄片下表面接觸下層定位框，凸起進入框內，沒有伸到下層外牆頂面以下。

## 檔案

- `model.py`：參數、幾何生成與 STEP／STL 匯出。
- `validate.py`：CAD 干涉、接觸、參數變動、STL 及 STEP round-trip 檢查。
- `render.py`：直接從 CAD 幾何三角化，生成 5 張 PNG；剖面由同一份幾何切開封口。
- `build_page.py`、`page.template.html`：本例的靜態展示頁生成，將圖片內嵌於 HTML，開頁時不呼叫 API 或 CDN。
- `annotations.json`：依 prompt 段落編排的教學註解。
- `output/holder_body.step`、`.stl`：盒體，底面已放在 z = 0。
- `output/bottom_locator.step`、`.stl`：獨立定位件，薄片朝下、底面放在 z = 0。
- `output/print_layout.step`、`.stl`：兩件並排的列印擺放，不含電池。
- `output/assembly_with_batteries.step`：裝配姿態及參考電池，供檢視。
- `output/parameters.json`、`validation.json`：本次參數及驗證結果。
- `preview/`：空盒、電池、列印擺放、堆疊及剖面 PNG。

## 驗證範圍

本次 22／22 項檢查通過。預設 15 顆及改成 1、3 顆的幾何可生成，錯誤數量與違反槽深／定位高度限制的參數會被拒絕。預設模型的所有參考電池均不與盒體有體積重疊，且接觸槽底；兩盒堆疊時沒有實體重疊，薄片接觸定位框，下層電池與上層定位凸起之間有 2.1 mm 垂直間距。STL 封閉且面方向一致，STEP 再匯入維持單一實體與體積。

尚未實體列印，亦未驗證膠合、承重、列印公差及 0.4 mm 薄片強度。通過幾何檢查不代表已完成這些實物驗證，也不代表任意參數組合都可用。

工具文件：[build123d 匯入匯出](https://build123d.readthedocs.io/en/stable/reference/import_export.html)、[PyVista 離屏截圖](https://docs.pyvista.org/examples/02-plot/screenshot)。
