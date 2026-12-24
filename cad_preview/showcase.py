"""Read-only showcase pages derived from Markdown, not a second content format."""

from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote, urlsplit

WEB = Path(__file__).parent / "web"
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg"}
DOWNLOAD_TYPES = IMAGE_TYPES | {".md", ".py", ".json", ".txt", ".pdf", ".step", ".stp", ".stl", ".3mf", ".obj"}


def markdown_parser():
    try:
        from markdown_it import MarkdownIt
        from mdit_py_plugins.footnote import footnote_plugin
    except ImportError as error:
        raise RuntimeError("Install showcase dependencies: python -m pip install -r cad_preview/requirements.txt") from error
    # Markdown is content: embedded HTML is displayed as text, never executed.
    return MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"]).use(footnote_plugin)


def walk(tokens):
    for token in tokens:
        yield token
        if token.children:
            yield from walk(token.children)


def plain(tokens):
    return "".join(token.content for token in walk(tokens)
                   if token.type in {"text", "code_inline"})


def find_showcase(project):
    for candidate in (Path(project).resolve(), *Path(project).resolve().parents):
        if (candidate / "showcase").is_dir():
            return candidate
    return None


@dataclass
class Project:
    slug: str
    title: str
    intro: str
    summary: str
    body: str
    images: list
    questions: int
    source_url: str
    replay_url: str | None


class Showcase:
    def __init__(self, repo):
        self.repo = Path(repo).resolve()
        self.root = self.repo / "showcase"
        self.allowed_downloads = set()

    def paths(self):
        return sorted(path for path in self.root.glob("*.md")
                      if path.name.lower() not in {"readme.md", "importing.md"} and path.is_file())

    def source(self, slug):
        path = (self.root / f"{slug}.md").resolve()
        if path.parent != self.root or path.name.lower() in {"readme.md", "importing.md"} or not path.is_file():
            raise FileNotFoundError("Showcase project not found")
        return path

    def local_target(self, url, source):
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or not parsed.path or parsed.path.startswith(("/", "\\")):
            return None
        path = (source.parent / unquote(parsed.path)).resolve()
        if not path.is_relative_to(self.repo) or any(part.startswith(".") for part in path.relative_to(self.repo).parts):
            return None
        return path if path.is_file() else None

    def asset_url(self, path):
        if not path.is_relative_to(self.root) or path.suffix.lower() not in IMAGE_TYPES:
            return None
        relative = quote(path.relative_to(self.root).as_posix(), safe="/")
        return f"/showcase/assets/{relative}?v={path.stat().st_mtime_ns}"

    def download_url(self, path):
        if path.suffix.lower() not in DOWNLOAD_TYPES:
            return None
        relative = path.relative_to(self.repo).as_posix()
        self.allowed_downloads.add(relative)
        return "/showcase/files/" + quote(relative, safe="/")

    def asset(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or path.suffix.lower() not in IMAGE_TYPES or not path.is_file():
            raise FileNotFoundError("Image not found")
        return path

    def replay_path(self, slug):
        self.source(slug)
        # Published snapshots travel with the showcase; active work may use its
        # current recording until the project is ready to be collected there.
        archived = (self.root / slug / "steps.json").resolve()
        if archived.is_relative_to(self.root) and archived.is_file():
            return archived
        project = (self.repo / "examples" / slug).resolve()
        live = (project / ".cad-preview" / "replay.json").resolve()
        if (live.is_relative_to(self.repo) and (project / "preview.py").is_file()
                and live.is_file()):
            return live
        raise FileNotFoundError("This project has no recorded steps")

    def download(self, relative):
        path = (self.repo / relative).resolve()
        if relative not in self.allowed_downloads:
            for source in self.paths():
                self.load(source.stem)
        if (not path.is_relative_to(self.repo) or relative not in self.allowed_downloads
                or not path.is_file()):
            raise FileNotFoundError("Referenced file not found")
        return path

    def load(self, slug):
        source = self.source(slug)
        md, env = markdown_parser(), {}
        tokens = md.parse(source.read_text(encoding="utf-8-sig"), env)
        title_index = next((i for i, token in enumerate(tokens)
                            if token.type == "heading_open" and token.tag == "h1"), None)
        if title_index is None:
            raise ValueError(f"Project Markdown needs a title: {source.name}")
        title = plain(tokens[title_index + 1].children or []) or source.stem
        intro_start = title_index + 3
        body_start = next((i for i in range(intro_start, len(tokens))
                           if tokens[i].type == "heading_open" and tokens[i].tag == "h2"), len(tokens))
        images, seen, questions = [], set(), 0
        for index, token in enumerate(tokens):
            if token.type == "heading_open" and token.tag != "h1":
                token.attrSet("id", f"section-{index}")
                if token.tag == "h2" and tokens[index + 1].content.startswith("問"):
                    questions += 1
            if (token.type == "paragraph_open" and index + 1 < len(tokens)
                    and tokens[index + 1].content in {"**You:**", "**Agent:**"}):
                token.attrSet("class", "speaker")
        for token in walk(tokens):
            if token.type == "image":
                original = token.attrGet("src") or ""
                target = self.local_target(original, source)
                url = self.asset_url(target) if target else None
                if url:
                    alt = plain(token.children or []) or token.content or target.stem
                    token.attrSet("src", url)
                    token.attrSet("data-gallery-src", url)
                    if url not in seen:
                        images.append({"src": url, "alt": alt})
                        seen.add(url)
                else:
                    # Never fetch remote images or expose files outside showcase.
                    token.type = "text"
                    token.content = f"〔{token.content or '圖片'}：未提供本機圖片〕"
                    token.children = None
            elif token.type == "link_open":
                href = token.attrGet("href") or ""
                target = self.local_target(href, source)
                if target:
                    if target.parent == self.root and target.suffix.lower() == ".md" and target in self.paths():
                        token.attrSet("href", "/showcase/" + quote(target.stem, safe=""))
                    elif url := self.download_url(target):
                        token.attrSet("href", url)
                elif not urlsplit(href).scheme and not href.startswith("#"):
                    # Unavailable relative links remain readable without mapping to arbitrary routes.
                    token.attrSet("href", "#unavailable-file")
                    token.attrSet("title", "原始紀錄引用的檔案尚未提供")
        intro = md.renderer.render(tokens[intro_start:body_start], md.options, env)
        body = md.renderer.render(tokens[body_start:], md.options, env)
        summary = " ".join(plain(token.children or []) for token in tokens[intro_start:body_start]
                           if token.type == "inline")
        try:
            self.replay_path(source.stem)
            replay_url = "/replay/" + quote(source.stem, safe="")
        except FileNotFoundError:
            replay_url = None
        return Project(source.stem, title, intro, summary, body, images, questions,
                       self.download_url(source), replay_url)

    def gallery(self, project):
        if not project.images:
            return '<div class="empty-gallery">此專案尚未收錄圖片</div>'
        first, total = project.images[0], len(project.images)
        thumbnails = "".join(
            f'<button class="thumbnail" type="button" data-index="{i}" data-src="{escape(image["src"], quote=True)}" '
            f'data-alt="{escape(image["alt"], quote=True)}" aria-label="第 {i + 1} 張：{escape(image["alt"], quote=True)}" '
            f'aria-pressed="{str(i == 0).lower()}"><img src="{escape(image["src"], quote=True)}" alt="" decoding="async"></button>'
            for i, image in enumerate(project.images))
        return f'''<div class="gallery" aria-label="專案圖片瀏覽器">
          <button class="hero-image" id="open-image" type="button" aria-label="放大目前圖片">
            <img id="hero-image" src="{escape(first['src'], quote=True)}" alt="{escape(first['alt'], quote=True)}">
            <span class="expand-label">放大檢視 ↗</span>
          </button>
          <div class="gallery-caption"><p id="image-caption">{escape(first['alt'])}</p>
            <div class="image-controls"><button type="button" data-previous aria-label="上一張圖片">←</button>
            <span id="image-position" aria-live="polite">1 / {total}</span>
            <button type="button" data-next aria-label="下一張圖片">→</button></div></div>
          <div class="thumbnails" aria-label="所有圖片">{thumbnails}</div>
          <p id="image-status" class="subtle" role="status">正在載入 {total} 張圖片</p>
        </div>'''

    def page(self, slug):
        project = self.load(slug)
        template = Template((WEB / "showcase.html").read_text(encoding="utf-8"))
        return template.substitute(
            title=escape(project.title), gallery=self.gallery(project), intro=project.intro,
            body=project.body, image_count=len(project.images), questions=project.questions,
            source_url=escape(project.source_url, quote=True),
            replay_link=(f'<a class="replay-link" href="{escape(project.replay_url, quote=True)}">檢視建模 steps ↗</a>'
                         if project.replay_url else ""),
        ).encode("utf-8")

    def index(self):
        projects = [self.load(path.stem) for path in self.paths()]
        # The existing showcase README remains the curated source for card covers/order.
        readme = self.root / "README.md"
        covers, order = {}, []
        if readme.is_file():
            for token in walk(markdown_parser().parse(readme.read_text(encoding="utf-8-sig"))):
                if token.type == "image":
                    target = self.local_target(token.attrGet("src") or "", readme)
                    if target and (url := self.asset_url(target)):
                        covers[target.parent.name] = url
                elif token.type == "link_open":
                    target = self.local_target(token.attrGet("href") or "", readme)
                    if target and target.parent == self.root and target in self.paths():
                        order.append(target.stem)
        projects.sort(key=lambda item: order.index(item.slug) if item.slug in order else len(order))
        cards = []
        for project in projects:
            cover = covers.get(project.slug) or (project.images[0]["src"] if project.images else None)
            visual = (f'<img src="{escape(cover, quote=True)}" alt="{escape(project.title, quote=True)}">'
                      if cover else '<span class="empty-cover">尚無圖片</span>')
            cards.append(f'''<a class="project-card" href="/showcase/{quote(project.slug, safe='')}">
                <div class="card-cover">{visual}</div><div class="card-copy"><h2>{escape(project.title)}</h2>
                <p class="card-description">{escape(project.summary)}</p>
                <span class="card-meta">{len(project.images)} 張圖片 · {project.questions} 輪對話 <span>查看成果 ↗</span></span></div></a>''')
        return f'''<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
          <meta name="viewport" content="width=device-width,initial-scale=1"><title>成果展示 · CAD Notes</title>
          <link rel="icon" href="data:,"><link rel="stylesheet" href="/showcase.css"></head><body>
          <header class="site-header"><a class="wordmark" href="/showcase/">CAD NOTES</a><span>模型成果與建模對話</span></header>
          <main class="catalog"><div class="catalog-heading"><span class="eyebrow">SHOWCASE</span><h1>模型成果展示</h1>
          <p>從成果圖片開始，往下閱讀需求與建模過程。</p></div><div class="project-grid">{''.join(cards)}</div></main>
          <p id="service-notice" class="service-notice" role="status" hidden></p>
          <script src="/showcase.js" defer></script></body></html>'''.encode("utf-8")
