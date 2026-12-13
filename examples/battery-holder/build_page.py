"""Build this example's static page from prompts, measured results and PNG previews."""

import base64
from html import escape
import json
from pathlib import Path

ROOT = Path(__file__).parent


def render_prompt(round_number, text, annotation_groups, tooltips):
    paragraphs = text.strip().split("\n\n")
    groups = [group for group in annotation_groups if group["round"] == round_number]
    by_paragraph = {}
    for group in groups:
        anchor = group["paragraph"]
        if paragraphs.count(anchor) != 1:
            raise ValueError(f"Round {round_number}: annotation paragraph must match exactly once: {anchor}")
        if anchor in by_paragraph:
            raise ValueError(f"Round {round_number}: combine notes for the same paragraph into one group")
        for note in group["notes"]:
            if anchor.count(note["quote"]) != 1:
                raise ValueError(f"Annotation phrase must match exactly once in its paragraph: {note['quote']}")
        by_paragraph[anchor] = group["notes"]

    rendered = []
    for paragraph_index, paragraph in enumerate(paragraphs, 1):
        notes = by_paragraph.get(paragraph, [])
        ranges = sorted((paragraph.index(note["quote"]), note) for note in notes)
        cursor = 0
        fragments = []
        for note_index, (start, note) in enumerate(ranges, 1):
            if start < cursor:
                raise ValueError("Annotated phrases must not overlap")
            tooltip_id = f"annotation-r{round_number}-p{paragraph_index}-n{note_index}"
            fragments.append(escape(paragraph[cursor:start]))
            fragments.append(
                f'<button type="button" class="annotation-trigger" data-note-target="{tooltip_id}" '
                f'aria-describedby="{tooltip_id}" aria-expanded="false">{escape(note["quote"])}</button>')
            concept_html = ""
            concept = note.get("concept")
            if concept:
                label = escape(concept["label"])
                if concept.get("href"):
                    concept_html = f'<a class="annotation-concept" href="{escape(concept["href"], quote=True)}">CAD 概念：{label}</a>'
                else:
                    concept_html = f'<span class="annotation-concept">CAD 概念：{label}（概念頁待補）</span>'
            tooltips.append(
                f'<div class="annotation-tooltip" role="tooltip" id="{tooltip_id}" hidden>'
                f'<div class="annotation-label">註解</div><strong>{escape(note["quote"])}</strong>'
                f'<p>{escape(note["text"])}</p>{concept_html}</div>')
            cursor = start + len(note["quote"])
        fragments.append(escape(paragraph[cursor:]))
        rendered.append('<div class="prompt-paragraph"><p class="prompt-text">'
                        + "".join(fragments) + '</p></div>')
    return "\n".join(rendered)


def main():
    prompt = (ROOT / "prompt.md").read_text(encoding="utf-8")
    first, rest = prompt.split("## 第一輪\n\n", 1)[1].split("\n## 第二輪補充\n\n", 1)
    second, rest = rest.split("\n## 第三輪補充\n\n", 1)
    third, fourth = rest.split("\n## 第四輪：開始實作\n\n", 1)
    annotation_groups = json.loads((ROOT / "annotations.json").read_text(encoding="utf-8"))
    if any(group["round"] not in (1, 2, 3, 4) for group in annotation_groups):
        raise ValueError("Annotation round does not exist in this example")
    html = (ROOT / "page.template.html").read_text(encoding="utf-8")
    tooltips = []
    for index, text in enumerate((first, second, third, fourth), 1):
        html = html.replace(f"@@PROMPT{index}@@", render_prompt(index, text, annotation_groups, tooltips))
    html = html.replace("@@ANNOTATION_TOOLTIPS@@", "\n".join(tooltips))
    report = json.loads((ROOT / "output" / "validation.json").read_text(encoding="utf-8"))
    if not report["passed"]:
        raise ValueError("Do not publish a passing preview for a failed validation report")
    html = html.replace("@@CHECKS@@", f"{report['checks_passed']}/{report['checks_total']}")
    parameters = json.loads((ROOT / "output" / "parameters.json").read_text(encoding="utf-8"))
    derived = parameters["derived"]
    html = html.replace("@@DIMENSIONS@@", f"{derived['outer_length']:g} × {derived['outer_width']:g}")
    for key, filename in (("LOADED", "loaded_holder.png"), ("EMPTY", "empty_holder.png"),
                          ("PRINT", "print_layout.png"), ("STACKED", "stacked_holders.png"),
                          ("SECTION", "stack_section.png")):
        encoded = base64.b64encode((ROOT / "preview" / filename).read_bytes()).decode("ascii")
        html = html.replace(f"@@IMAGE_{key}@@", f"data:image/png;base64,{encoded}")
    if "@@" in html:
        raise ValueError("Unresolved page template token")
    (ROOT / "index.html").write_text(html, encoding="utf-8")
    print(f"Built standalone preview with 4 prompts, 5 embedded images and {report['checks_total']} checks")


if __name__ == "__main__":
    main()
