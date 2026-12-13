# 電池盒

15 顆 AAA 電池並排平躺，中央支撐有淺圓弧槽，槽間保留水平段。外牆頂部有堆疊定位框；底部定位件連同 0.4 mm 薄片分開列印，再翻面黏合。

直接開啟 [index.html](index.html) 可閱讀四輪 prompt、理解摘要及切換預覽圖，不需要 dev server。原始需求與過程分別保留於 [prompt.md](prompt.md) 與 [conversation.md](conversation.md)。

Prompt 依段落呈現；有教學註解的片語會高亮，滑鼠停留、鍵盤聚焦或點按時顯示浮動註解。按 Escape 或點按外部可關閉。註解涵蓋設計目的、分階段描述、命名、相對位置、尺寸連動、委託決策、參考物件、裝配與列印狀態，以及預覽和驗證的差別，也穿插擠出與用字元表達圖像等觀念。註解另存於 `annotations.json`；原始 prompt 保留在對話記錄，`prompt.md` 是目前可修改的版本。

「擠出」與「偏移」註解另保留 CAD 概念頁入口，目前標示待補。建立概念頁後，可設定該註解的 `concept.href` 加上連結。

## 重現

本次在 Windows、Python 3.13.3 執行。以下指令從這個 example 的目錄執行：

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe model.py
.\.venv\Scripts\python.exe validate.py
.\.venv\Scripts\python.exe render.py
.\.venv\Scripts\python.exe build_page.py
```

修改 `model.py` 的 `Parameters` 預設值後重新執行上述四個程式，即可重建模型、驗證報告、PNG 及展示頁。驗證失敗時請先處理失敗原因，不要將舊預覽當成新模型的驗證結果。

只修改段落註解時，編輯 `annotations.json` 後執行 `build_page.py` 即可。註解以輪次、完整段落與引用片語對應原文；prompt 修改後若對應失效，生成程式會指出需要更新的註解。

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
