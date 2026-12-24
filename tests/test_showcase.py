"""Markdown extraction, published steps, and shared HTTP routes."""

from pathlib import Path
import secrets
import shutil
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from cad_preview import Recorder
from cad_preview.server import request_service, start, stop
from cad_preview.showcase import Showcase
from test_preview import MutableShape

SOURCE = '''# 示範專案

可以 **堆疊** 的簡介。

## 問一：尺寸

**You:**

原文 15 顆[^note]。

---

**Agent:**

![第一張](demo/one.png)

![重複圖片](./demo/one.png)

![第二張](<demo/測試 圖片 (2).png>)

| 尺寸 | 數值 |
| --- | --- |
| 寬度 | 15 mm |

```python
battery_count = 15
# ![不是圖片](fake.png)
```

[模型程式](../examples/demo/model.py)

<script>alert("not executed")</script>

## 問二：更新

保留後續對話。

[^note]: 親自提供的註解。
'''


class ShowcaseTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(__file__).resolve().parents[1] / ".cad-preview" / "showcase-tests"
        self.root = self.scratch / secrets.token_hex(8)
        (self.root / "showcase" / "demo").mkdir(parents=True)
        (self.root / "examples" / "demo").mkdir(parents=True)
        self.source = self.root / "showcase" / "demo.md"
        self.source.write_text(SOURCE, encoding="utf-8")
        for name in ("one.png", "測試 圖片 (2).png"):
            (self.root / "showcase" / "demo" / name).write_bytes(b"image fixture")
        (self.root / "examples" / "demo" / "model.py").write_text("battery_count = 15\n")
        (self.root / "showcase" / "README.md").write_text("# 成果\n\n[示範](demo.md)\n\n![封面](demo/one.png)", encoding="utf-8")
        (self.root / "showcase" / "IMPORTING.md").write_text("# 匯入指引，不是作品", encoding="utf-8")
        self.showcase = Showcase(self.root)
        self.started = []

    def tearDown(self):
        for project in self.started:
            stop(project)
        assert self.root.resolve().is_relative_to(self.scratch.resolve())
        shutil.rmtree(self.root)

    def snapshot(self, path, title="示範步驟"):
        recorder = Recorder(title)
        recorder.save_step("底板", objects={"holder": MutableShape()})
        recorder.write(path)

    def service(self, path=None):
        path = path or self.root
        self.started.append(path)
        return start(path)

    def test_extracts_intro_images_and_preserves_the_original_document(self):
        original = self.source.read_bytes()
        project = self.showcase.load("demo")
        self.assertEqual(project.title, "示範專案")
        self.assertEqual(project.questions, 2)
        self.assertIn("<strong>堆疊</strong>", project.intro)
        self.assertNotIn("問一", project.intro)
        self.assertEqual(len(project.images), 2)
        self.assertEqual(project.images[0]["alt"], "第一張")
        self.assertIn("%E6%B8%AC%E8%A9%A6", project.images[1]["src"])
        self.assertEqual(project.body.count("data-gallery-src="), 3)
        self.assertIn("原文 15 顆", project.body)
        self.assertIsNone(project.replay_url)
        self.assertEqual(self.source.read_bytes(), original)

    def test_formats_tables_code_footnotes_and_escapes_raw_html(self):
        body = self.showcase.load("demo").body
        self.assertIn("<table>", body)
        self.assertIn('class="language-python"', body)
        self.assertIn('id="fn1"', body)
        self.assertIn('href="#fn1"', body)
        self.assertIn("親自提供的註解", body)
        self.assertIn("&lt;script&gt;", body)
        self.assertNotIn("<script>", body)
        self.assertNotIn("fake.png?v=", body)

    def test_does_not_fetch_remote_images_or_expose_outside_paths(self):
        self.source.write_text(SOURCE + '\n![外部](https://example.invalid/a.png)\n![私有](../.cad-preview/private.png)\n', encoding="utf-8")
        project = self.showcase.load("demo")
        self.assertEqual(len(project.images), 2)
        self.assertNotIn('src="https:', project.body)
        with self.assertRaises(FileNotFoundError):
            self.showcase.source("../AGENTS")
        with self.assertRaises(FileNotFoundError):
            self.showcase.asset("../examples/demo/model.py")
        with self.assertRaises(FileNotFoundError):
            self.showcase.download(".cad-preview/server.json")

    def test_changes_in_markdown_are_reflected_without_generating_html_files(self):
        before = self.showcase.page("demo")
        self.source.write_text(SOURCE.replace("示範專案", "改名後的專案"), encoding="utf-8")
        after = self.showcase.page("demo")
        self.assertNotEqual(before, after)
        self.assertIn("改名後的專案".encode(), after)
        self.assertEqual(list(self.root.rglob("*.html")), [])

    def test_recorded_steps_are_displayed_without_a_separate_visibility_setting(self):
        self.assertNotIn(b'href="/replay/demo"', self.showcase.page("demo"))
        archive = self.root / "showcase" / "demo" / "steps.json"
        self.snapshot(archive)
        self.assertEqual(self.showcase.load("demo").replay_url, "/replay/demo")
        self.assertIn(b'href="/replay/demo"', self.showcase.page("demo"))
        # A published recording works without a CAD environment or model script.
        (self.root / "examples" / "demo" / "model.py").unlink()
        self.assertEqual(self.showcase.replay_path("demo"), archive)

    def test_index_uses_existing_curation_and_excludes_instruction_files(self):
        (self.root / "showcase" / "second.md").write_text("# 第二個\n\n簡介。\n\n## 問一\n\n內容。", encoding="utf-8")
        (self.root / "showcase" / "README.md").write_text("# 成果\n\n[第二個](second.md)\n\n[示範](demo.md)\n\n![封面](demo/one.png)", encoding="utf-8")
        page = self.showcase.index().decode()
        self.assertLess(page.index('href="/showcase/second"'), page.index('href="/showcase/demo"'))
        self.assertNotIn("匯入指引，不是作品", page)
        self.assertEqual(len(self.showcase.paths()), 2)

    def test_root_service_serves_md_images_and_only_referenced_downloads(self):
        state = self.service()
        self.assertEqual(request_service(state)["mode"], "showcase")
        with urlopen(state["url"]) as response:
            self.assertIn("示範專案".encode(), response.read())
        with urlopen(state["url"] + "showcase/demo") as response:
            self.assertIn("建模對話與成果紀錄".encode(), response.read())
        asset = self.showcase.load("demo").images[1]["src"]
        with urlopen(state["url"].rstrip("/") + asset) as response:
            self.assertEqual(response.read(), b"image fixture")
            self.assertIn("immutable", response.headers["Cache-Control"])
        with urlopen(state["url"] + "showcase/files/examples/demo/model.py") as response:
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertIn(b"battery_count", response.read())
        for route in ("api/project", "showcase/IMPORTING", "showcase/assets/%2e%2e/examples/demo/model.py",
                      "showcase/files/.cad-preview/server.json"):
            with self.assertRaises(HTTPError) as caught:
                urlopen(state["url"] + route)
            self.assertEqual(caught.exception.code, 404)

    def test_shared_replay_routes_and_existing_project_preview_both_work(self):
        archive = self.root / "showcase" / "demo" / "steps.json"
        self.snapshot(archive)
        state = self.service()
        with urlopen(state["url"] + "replay/demo") as response:
            self.assertIn(b"viewport", response.read())
        with urlopen(state["url"] + "api/replay/demo") as response:
            self.assertIn("示範步驟".encode(), response.read())
        with urlopen(state["url"] + "api/replay/demo/status") as response:
            old = response.read()
        self.snapshot(archive, "更新的步驟")
        with urlopen(state["url"] + "api/replay/demo/status") as response:
            self.assertNotEqual(old, response.read())
        project = self.root / "examples" / "demo"
        self.snapshot(project / ".cad-preview" / "replay.json")
        direct = self.service(project)
        self.assertEqual(request_service(direct)["mode"], "replay")
        with urlopen(direct["url"]) as response:
            self.assertIn(b"viewport", response.read())
        with urlopen(direct["url"] + "showcase/demo") as response:
            self.assertIn("建模對話與成果紀錄".encode(), response.read())


if __name__ == "__main__":
    unittest.main()
