"""Generate clean, print-ready A4 PDFs from data/exams.json using local KaTeX + headless Chrome.

Supports:
  --mode years     : Generate per-year blank practice PDFs and reference answer PDFs (default).
  --mode chapters  : Generate per-chapter blank practice PDFs and reference answer PDFs (for future use).
"""
import argparse
import html
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "exams", "transcripts")
KATEX_DIR = os.path.join(ROOT_DIR, "assets", "katex")
PDF_BLANK_DIR = os.path.join(ROOT_DIR, "exams", "blank")
PDF_ANS_DIR = os.path.join(ROOT_DIR, "exams", "answers")
PDF_CHAP_BLANK_DIR = os.path.join(ROOT_DIR, "practice", "blank")
PDF_CHAP_ANS_DIR = os.path.join(ROOT_DIR, "practice", "answers")
HTML_BUILD_DIR = os.path.join(ROOT_DIR, ".html_cache")


def strip_leading_q_prefix(md_text: str) -> str:
    """Remove redundant leading Chinese problem number/score prefix like '一、（15 分）'."""
    if not md_text:
        return ""
    return re.sub(
        r"^\s*[一二三四五六七八九十]+、\s*(?:（\s*\d+\s*分\s*）|\(\s*\d+\s*分\s*\))?\s*",
        "",
        md_text,
    )

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]


def find_browser() -> str:
    import shutil
    for cmd in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        found = shutil.which(cmd)
        if found:
            return found
    for p in CHROME_CANDIDATES:
        if os.path.exists(p):
            return p
    raise RuntimeError("No Chrome/Chromium/Edge executable found for PDF rendering.")


def get_katex_head() -> str:
    local_css = os.path.join(KATEX_DIR, "katex.min.css")
    if os.path.exists(local_css):
        return KATEX_HEAD_TEMPLATE.format(
            katex_css=file_uri(local_css),
            katex_js=file_uri(os.path.join(KATEX_DIR, "katex.min.js")),
            autorender_js=file_uri(os.path.join(KATEX_DIR, "contrib", "auto-render.min.js")),
        )
    cdn = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/"
    return KATEX_HEAD_TEMPLATE.format(
        katex_css=cdn + "katex.min.css",
        katex_js=cdn + "katex.min.js",
        autorender_js=cdn + "contrib/auto-render.min.js",
    )


def file_uri(path: str) -> str:
    return pathlib.Path(os.path.abspath(path)).as_uri()


def md_to_html_preserve_math(md_text: str) -> str:
    """Convert lightweight Markdown to HTML while keeping $...$ and $$...$$ completely intact."""
    if not md_text:
        return ""
    text = md_text.replace("\r\n", "\n").strip()

    # Step 1: Protect math blocks ($$...$$ first, then $...$)
    placeholders: list[str] = []

    def _stash(m: re.Match) -> str:
        idx = len(placeholders)
        # Escape < and > inside math so HTML parser doesn't treat < as tag, but keep raw LaTeX
        raw = m.group(0)
        safe = raw.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        placeholders.append(safe)
        return f"@@MATH{idx}@@"

    text = re.sub(r"\$\$[\s\S]*?\$\$", _stash, text)
    text = re.sub(r"(?<!\\)\$(?!\$)(?:\\.|[^$\\])+\$", _stash, text)

    def _inline_fmt(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return s

    # Step 2: Block-level parsing (tables, blockquotes, lists, headings, paragraphs)
    lines = text.split("\n")
    out_blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue

        # Markdown table detection
        if "|" in line and i + 1 < n and re.match(r"^\s*\|?[\s:\-\|]+\|?\s*$", lines[i + 1]):
            tbl_lines = [line]
            i += 2  # skip separator row
            while i < n and "|" in lines[i] and lines[i].strip():
                tbl_lines.append(lines[i].rstrip())
                i += 1

            def split_row(r: str) -> list[str]:
                r = r.strip()
                if r.startswith("|"):
                    r = r[1:]
                if r.endswith("|"):
                    r = r[:-1]
                return [c.strip() for c in r.split("|")]

            headers = split_row(tbl_lines[0])
            rows = [split_row(r) for r in tbl_lines[1:]]
            ths = "".join(f"<th>{_inline_fmt(h)}</th>" for h in headers)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{_inline_fmt(c)}</td>" for c in r)
                trs.append(f"<tr>{tds}</tr>")
            out_blocks.append(
                f'<table class="math-table"><thead><tr>{ths}</tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table>'
            )
            continue

        # Blockquote (> ...)
        if line.lstrip().startswith(">"):
            bq_lines = []
            while i < n and lines[i].lstrip().startswith(">"):
                bq_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            bq_html = "<br>".join(_inline_fmt(l) for l in bq_lines)
            out_blocks.append(f'<blockquote class="note-box">{bq_html}</blockquote>')
            continue

        # Unordered list (- ... or * ...)
        if re.match(r"^\s*[-*]\s+", line):
            li_items = []
            while i < n and re.match(r"^\s*[-*]\s+", lines[i]):
                item_txt = re.sub(r"^\s*[-*]\s+", "", lines[i])
                li_items.append(f"<li>{_inline_fmt(item_txt)}</li>")
                i += 1
            out_blocks.append(f"<ul>{''.join(li_items)}</ul>")
            continue

        # Headings (### ...)
        hm = re.match(r"^(#{1,4})\s+(.*)$", line)
        if hm:
            lvl = min(len(hm.group(1)) + 2, 6)
            out_blocks.append(f"<h{lvl}>{_inline_fmt(hm.group(2))}</h{lvl}>")
            i += 1
            continue

        # Paragraph (accumulate until blank line or next special block)
        para_lines = [line]
        i += 1
        while i < n:
            nxt = lines[i].rstrip()
            if not nxt.strip():
                break
            if nxt.lstrip().startswith(">") or re.match(r"^\s*[-*]\s+", nxt) or re.match(r"^#{1,4}\s+", nxt):
                break
            if "|" in nxt and i + 1 < n and re.match(r"^\s*\|?[\s:\-\|]+\|?\s*$", lines[i + 1]):
                break
            # Standalone display math on its own line gets its own block for clean spacing
            if re.match(r"^\s*@@MATH\d+@@\s*$", nxt) and placeholders[int(re.search(r"\d+", nxt).group())].startswith("$$"):
                break
            if re.match(r"^\s*@@MATH\d+@@\s*$", para_lines[0]) and placeholders[int(re.search(r"\d+", para_lines[0]).group())].startswith("$$"):
                break
            para_lines.append(nxt)
            i += 1

        joined = "<br>".join(_inline_fmt(l) for l in para_lines)
        if re.match(r"^@@MATH\d+@@$", joined.strip()) and placeholders[int(re.search(r"\d+", joined).group())].startswith("$$"):
            out_blocks.append(f'<div class="display-math">{joined}</div>')
        else:
            out_blocks.append(f"<p>{joined}</p>")

    result = "\n".join(out_blocks)
    # Restore math placeholders
    for idx, raw in enumerate(placeholders):
        result = result.replace(f"@@MATH{idx}@@", raw)
    return result


KATEX_HEAD_TEMPLATE = """
<link rel="stylesheet" href="{katex_css}">
<script src="{katex_js}"></script>
<script src="{autorender_js}"></script>
"""

KATEX_INIT_SCRIPT = """
<script>
document.addEventListener("DOMContentLoaded", function() {
  renderMathInElement(document.body, {
    delimiters: [
      {left: "$$", right: "$$", display: true},
      {left: "$", right: "$", display: false}
    ],
    throwOnError: false,
    strict: false
  });
});
</script>
"""

COMMON_CSS = """
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  color: #1a1d24;
  background: #ffffff;
  font-family: "Noto Serif SC", "STSong", "SimSun", "Times New Roman", serif;
  font-size: 10.5pt;
  line-height: 1.72;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
.katex { font-size: 1.03em; }
.katex-display { margin: 6pt 0; overflow-x: visible; }
.display-math { margin: 5pt 0; text-align: center; }
p { margin: 0 0 5pt 0; text-align: justify; }
ul { margin: 4pt 0 6pt 18pt; padding: 0; }
li { margin-bottom: 3pt; }
strong { font-weight: 700; color: #111827; }
code {
  font-family: Consolas, "Courier New", monospace;
  font-size: 9pt;
  background: #f3f4f6;
  padding: 0.5pt 3pt;
  border-radius: 2pt;
}
.note-box {
  margin: 6pt 0;
  padding: 5pt 9pt;
  border-left: 2.5pt solid #d97706;
  background: #fffbeb;
  color: #78350f;
  font-size: 9.2pt;
  line-height: 1.55;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
}
.math-table {
  width: 100%;
  border-collapse: collapse;
  margin: 6pt 0 8pt 0;
  font-size: 9.4pt;
  break-inside: avoid;
}
.math-table th, .math-table td {
  border: 0.6pt solid #9ca3af;
  padding: 4pt 6pt;
  text-align: center;
  vertical-align: middle;
}
.math-table th {
  background: #f3f4f6;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-weight: 600;
}
"""

BLANK_EXAM_CSS = COMMON_CSS + """
@page {
  size: A4 portrait;
  margin: 14mm 15mm 14mm 15mm;
}
.q-page {
  width: 100%;
  height: 267mm;
  display: flex;
  flex-direction: column;
  page-break-after: always;
  break-after: page;
  position: relative;
}
.q-page:last-child {
  page-break-after: auto;
  break-after: auto;
}
.exam-banner {
  border-bottom: 1.5pt solid #1f2937;
  padding-bottom: 7pt;
  margin-bottom: 10pt;
}
.exam-banner-top {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
}
.exam-school {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.8pt;
  color: #4b5563;
  letter-spacing: 0.5pt;
}
.exam-tag {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.2pt;
  color: #1e3a8a;
  background: #eff6ff;
  border: 0.6pt solid #bfdbfe;
  padding: 1.5pt 7pt;
  border-radius: 99pt;
}
.exam-title {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 15.5pt;
  font-weight: 700;
  color: #111827;
  margin: 3pt 0 6pt 0;
  letter-spacing: 0.6pt;
}
.student-bar {
  display: flex;
  gap: 18pt;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 9pt;
  color: #374151;
}
.student-bar span.line {
  display: inline-block;
  width: 30mm;
  border-bottom: 0.6pt solid #6b7280;
  margin-left: 3pt;
  vertical-align: -2pt;
}
.mini-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 0.6pt solid #d1d5db;
  padding-bottom: 4pt;
  margin-bottom: 9pt;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.5pt;
  color: #6b7280;
}
.q-header-row {
  display: flex;
  align-items: center;
  gap: 7pt;
  margin-bottom: 6pt;
}
.q-num {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 11.5pt;
  font-weight: 700;
  color: #111827;
}
.badge-score {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.3pt;
  font-weight: 600;
  color: #374151;
  background: #f3f4f6;
  border: 0.5pt solid #d1d5db;
  padding: 0.5pt 6pt;
  border-radius: 3pt;
}
.badge-track {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.2pt;
  font-weight: 600;
  color: #7c2d12;
  background: #ffedd5;
  border: 0.5pt solid #fdba74;
  padding: 0.5pt 6pt;
  border-radius: 3pt;
}
.badge-source {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.2pt;
  font-weight: 600;
  color: #1e3a8a;
  background: #eff6ff;
  border: 0.5pt solid #bfdbfe;
  padding: 0.5pt 6.5pt;
  border-radius: 3pt;
}
.related-note {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.2pt;
  color: #4b5563;
  margin-top: 4pt;
  line-height: 1.45;
}
.q-body-grid {
  display: flex;
  gap: 12pt;
  align-items: flex-start;
  padding-bottom: 8pt;
  border-bottom: 0.6pt dashed #cbd5e1;
}
.q-text-col {
  flex: 1 1 58%;
  min-width: 0;
}
.q-fig-col {
  flex: 0 0 40%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-start;
}
.q-fig-col img {
  max-width: 100%;
  max-height: 62mm;
  object-fit: contain;
  display: block;
}
.q-fig-caption {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.2pt;
  color: #4b5563;
  margin-top: 2pt;
}
.answer-area {
  flex: 1 1 auto;
  display: flex;
  flex-direction: column;
  padding-top: 8pt;
}
.answer-lead {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 10pt;
  font-weight: 600;
  color: #374151;
}
.q-footer {
  margin-top: auto;
  padding-top: 5pt;
  border-top: 0.5pt solid #e5e7eb;
  display: flex;
  justify-content: space-between;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8pt;
  color: #6b7280;
}
"""

ANSWER_DOC_CSS = COMMON_CSS + """
@page {
  size: A4 portrait;
  margin: 14mm 15mm 15mm 15mm;
  @bottom-left {
    content: "北京理工大学 · 理论力学期末真题参考答案";
    font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
    font-size: 8pt;
    color: #6b7280;
  }
  @bottom-right {
    content: "第 " counter(page) " 页 / 共 " counter(pages) " 页";
    font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
    font-size: 8pt;
    color: #6b7280;
  }
}
.ans-banner {
  border-bottom: 1.5pt solid #1e3a8a;
  padding-bottom: 7pt;
  margin-bottom: 12pt;
}
.ans-banner .sub {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.8pt;
  color: #1e40af;
}
.ans-banner h1 {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 15.5pt;
  margin: 3pt 0 2pt 0;
  color: #111827;
}
.ans-question {
  margin-bottom: 14pt;
  padding-bottom: 10pt;
  border-bottom: 0.8pt solid #e5e7eb;
}
.ans-question:last-child {
  border-bottom: none;
}
.ans-q-lead {
  break-inside: avoid;
  page-break-inside: avoid;
}
.ans-q-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6pt;
  background: #f8fafc;
  border-left: 3pt solid #1e40af;
  padding: 5pt 8pt;
  margin-bottom: 7pt;
  break-after: avoid;
}
.ans-q-title {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 11pt;
  font-weight: 700;
  color: #111827;
}
.chip {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 7.8pt;
  padding: 1pt 5.5pt;
  border-radius: 3pt;
}
.chip-ch {
  background: #dbeafe;
  color: #1e3a8a;
  font-weight: 600;
}
.chip-topic {
  background: #f1f5f9;
  color: #475569;
}
.chip-score {
  background: #e2e8f0;
  color: #1f2937;
  font-weight: 600;
}
.summary-box {
  background: #f0f9ff;
  border-left: 2.5pt solid #0284c7;
  padding: 6pt 9pt;
  margin: 5pt 0 8pt 0;
  break-inside: avoid;
}
.sec-label {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 9.2pt;
  font-weight: 700;
  color: #0369a1;
  margin-bottom: 3pt;
}
.sol-label {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 9.2pt;
  font-weight: 700;
  color: #1f2937;
  margin: 5pt 0 3pt 0;
  break-after: avoid;
}
.ans-figs {
  display: flex;
  flex-wrap: wrap;
  gap: 10pt;
  margin: 6pt 0 8pt 0;
  align-items: flex-start;
  break-inside: avoid;
}
.ans-fig-card {
  border: 0.5pt solid #e2e8f0;
  border-radius: 3pt;
  padding: 5pt;
  text-align: center;
  background: #ffffff;
  max-width: 48%;
}
.ans-fig-card img {
  max-width: 100%;
  max-height: 55mm;
  object-fit: contain;
  display: block;
  margin: 0 auto;
}
.ans-fig-cap {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 7.8pt;
  color: #64748b;
  margin-top: 3pt;
}
.exam-note {
  margin-top: 6pt;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 8.6pt;
  color: #0f766e;
  background: #f0fdfa;
  border: 0.5pt solid #99f6e4;
  padding: 3.5pt 7pt;
  border-radius: 3pt;
  display: inline-block;
}
"""


def build_blank_exam_html(exam: dict) -> str:
    katex_head = get_katex_head()
    qs = exam["questions"]
    total_pages = len(qs)
    pages_html = []

    for idx, q in enumerate(qs, 1):
        if idx == 1:
            top_block = f"""
            <div class="exam-banner">
              <div class="exam-banner-top">
                <span class="exam-school">北京理工大学 · 理论力学历年期末真题</span>
                <span class="exam-tag">空白答题版 · A4 实际大小打印</span>
              </div>
              <div class="exam-title">{html.escape(exam['title'])}</div>
              <div class="student-bar">
                <span>姓名：<span class="line"></span></span>
                <span>日期：<span class="line"></span></span>
                <span>用时：<span class="line"></span></span>
                <span>自评：<span class="line" style="width:18mm"></span></span>
              </div>
            </div>
            """
        else:
            top_block = f"""
            <div class="mini-header">
              <span>{html.escape(exam['title'])}（空白答题版）</span>
              <span>题目编号：{html.escape(q['id'])}</span>
            </div>
            """

        score_badge = f'<span class="badge-score">{q["score"]} 分</span>' if q.get("score") else ""
        track_badge = (
            f'<span class="badge-track">{html.escape(q["track"])}</span>'
            if q.get("track") and q["track"] != "通用"
            else ""
        )
        stmt_html = md_to_html_preserve_math(strip_leading_q_prefix(q["statement_md"]))

        figs = q.get("figures", [])
        if figs:
            fig_items = []
            for fig in figs:
                img_abs = os.path.join(ROOT_DIR, fig["path"].replace("/", os.sep))
                # Don't duplicate caption if original diagram already contains "题X图"
                fig_items.append(f'<img src="{file_uri(img_abs)}" alt="{html.escape(fig.get("caption", ""))}">')
                # Show clean caption for 2017-2018 & 2018-2019 where original scan didn't print "题X图" under diagram
                if exam["year"] in ("2017-2018", "2018-2019") and fig.get("caption"):
                    fig_items.append(f'<div class="q-fig-caption">{html.escape(fig["caption"])}</div>')
            fig_col = f'<div class="q-fig-col">{"".join(fig_items)}</div>'
        else:
            fig_col = ""

        pages_html.append(f"""
        <section class="q-page">
          {top_block}
          <div class="q-header-row">
            <span class="q-num">{html.escape(q['label'])}、</span>
            {score_badge}
            {track_badge}
          </div>
          <div class="q-body-grid">
            <div class="q-text-col">{stmt_html}</div>
            {fig_col}
          </div>
          <div class="answer-area">
            <div class="answer-lead">解：</div>
          </div>
          <div class="q-footer">
            <span>{html.escape(exam['title'])} · 空白答题版</span>
            <span>第 {idx} 页 / 共 {total_pages} 页</span>
          </div>
        </section>
        """)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(exam['title'])}（空白答题版）</title>
{katex_head}
<style>{BLANK_EXAM_CSS}</style>
</head>
<body>
{"".join(pages_html)}
{KATEX_INIT_SCRIPT}
</body>
</html>
"""


def build_answer_doc_html(exam: dict) -> str:
    katex_head = get_katex_head()
    ans_title = exam["title"].replace("试卷", "试卷参考答案")
    blocks = []
    for q in exam["questions"]:
        score_chip = f'<span class="chip chip-score">{q["score"]} 分</span>' if q.get("score") else ""
        ch_chip = f'<span class="chip chip-ch">{html.escape(q["primary_chapter"])}</span>'
        topic_chips = "".join(
            f'<span class="chip chip-topic">{html.escape(t)}</span>'
            for t in q.get("topics", [])[:4]
        )
        summary_block = ""
        if q.get("answer_summary_md"):
            summary_block = f"""
            <div class="summary-box">
              <div class="sec-label">【正解】</div>
              {md_to_html_preserve_math(q["answer_summary_md"])}
            </div>
            """

        afigs = q.get("answer_figures", [])
        afigs_html = ""
        if afigs:
            cards = []
            for af in afigs:
                img_abs = os.path.join(ROOT_DIR, af["path"].replace("/", os.sep))
                cap = html.escape(af.get("caption", ""))
                cards.append(
                    f'<div class="ans-fig-card"><img src="{file_uri(img_abs)}" alt="{cap}">'
                    f'<div class="ans-fig-cap">{cap}</div></div>'
                )
            afigs_html = f'<div class="ans-figs">{"".join(cards)}</div>'

        sol_html = md_to_html_preserve_math(q.get("solution_md", ""))
        note_html = ""
        if q.get("exam_points_note"):
            note_html = f'<div class="exam-note"><strong>【考点延伸】</strong> {html.escape(q["exam_points_note"])}</div>'

        blocks.append(f"""
        <article class="ans-question">
          <div class="ans-q-head">
            <span class="ans-q-title">{html.escape(q['label'])}、</span>
            {score_chip}
            {ch_chip}
            {topic_chips}
          </div>
          {summary_block}
          {afigs_html}
          <div class="sol-label">【解析】</div>
          <div class="sol-body">{sol_html}</div>
          {note_html}
        </article>
        """)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(ans_title)}</title>
{katex_head}
<style>{ANSWER_DOC_CSS}</style>
</head>
<body>
<div class="ans-banner">
  <div class="sub">北京理工大学 · 理论力学历年期末真题 · 含章节与考点标签</div>
  <h1>{html.escape(ans_title)}</h1>
</div>
{"".join(blocks)}
{KATEX_INIT_SCRIPT}
</body>
</html>
"""


def render_html_to_pdf(browser: str, html_path: str, pdf_path: str) -> None:
    os.makedirs(os.path.dirname(pdf_path), exist_ok=True)
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        "--run-all-compositor-stages-before-draw",
        "--virtual-time-budget=8000",
        f"--print-to-pdf={os.path.abspath(pdf_path)}",
        file_uri(html_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0 or not os.path.exists(pdf_path):
        raise RuntimeError(f"Chrome PDF export failed ({res.returncode}): {res.stderr}")


def build_years(master: dict, browser: str) -> None:
    os.makedirs(HTML_BUILD_DIR, exist_ok=True)
    os.makedirs(PDF_BLANK_DIR, exist_ok=True)
    os.makedirs(PDF_ANS_DIR, exist_ok=True)

    for exam in master["exams"]:
        yr = exam["year"]
        # 1. Blank practice exam PDF
        blank_html = build_blank_exam_html(exam)
        blank_html_path = os.path.join(HTML_BUILD_DIR, f"{yr}_blank.html")
        with open(blank_html_path, "w", encoding="utf-8") as f:
            f.write(blank_html)
        blank_pdf_path = os.path.join(PDF_BLANK_DIR, f"{exam['title']}（空白答题版）.pdf")
        render_html_to_pdf(browser, blank_html_path, blank_pdf_path)
        print(f"[OK] Blank PDF  -> {blank_pdf_path}")

        # 2. Reference answer PDF
        ans_html = build_answer_doc_html(exam)
        ans_html_path = os.path.join(HTML_BUILD_DIR, f"{yr}_answer.html")
        with open(ans_html_path, "w", encoding="utf-8") as f:
            f.write(ans_html)
        ans_pdf_path = os.path.join(PDF_ANS_DIR, f"{yr}学年第一学期期末考试参考答案.pdf")
        render_html_to_pdf(browser, ans_html_path, ans_pdf_path)
        print(f"[OK] Answer PDF -> {ans_pdf_path}")


def build_chapter_blank_html(ch_entry: dict, questions: list[dict], related_questions: list[dict]) -> str:
    katex_head = get_katex_head()
    ch_name = ch_entry["name"]
    part_name = ch_entry["part"]
    total_pages = len(questions)
    pages_html = []

    rel_note = ""
    if related_questions:
        rel_items = [
            f"{rq['year']} 题{rq['label']}（归入{rq['primary_chapter'].split(' ')[0]}）"
            for rq in related_questions
        ]
        rel_note = (
            f'<div class="related-note">注：本册收录本章主考真题 {total_pages} 道；'
            f'另跨章涉及本章知识点的综合题（{len(related_questions)} 道）：{"、".join(rel_items)}。</div>'
        )
    else:
        rel_note = f'<div class="related-note">注：本册收录 2017–2023 近五年期末真题中本章全部主考题，共 {total_pages} 道（按年份由近及远排列）。</div>'

    for idx, q in enumerate(questions, 1):
        if idx == 1:
            top_block = f"""
            <div class="exam-banner">
              <div class="exam-banner-top">
                <span class="exam-school">北京理工大学《理论力学》分章节真题集 · {html.escape(part_name)}</span>
                <span class="exam-tag">空白答题版 · A4 实际大小打印</span>
              </div>
              <div class="exam-title">{html.escape(ch_name)} · 历年期末真题</div>
              {rel_note}
            </div>
            """
        else:
            top_block = f"""
            <div class="mini-header">
              <span>{html.escape(ch_name)} · 历年期末真题（空白答题版）</span>
              <span>来源：{html.escape(q['year'])} 期末 · 原题{html.escape(q['label'])}</span>
            </div>
            """

        src_badge = f'<span class="badge-source">{html.escape(q["year"])} 期末 · 原题{html.escape(q["label"])}</span>'
        score_badge = f'<span class="badge-score">{q["score"]} 分</span>' if q.get("score") else ""
        track_badge = (
            f'<span class="badge-track">{html.escape(q["track"])}</span>'
            if q.get("track") and q["track"] != "通用"
            else ""
        )
        stmt_html = md_to_html_preserve_math(strip_leading_q_prefix(q["statement_md"]))

        figs = q.get("figures", [])
        if figs:
            fig_items = []
            for fig in figs:
                img_abs = os.path.join(ROOT_DIR, fig["path"].replace("/", os.sep))
                fig_items.append(f'<img src="{file_uri(img_abs)}" alt="{html.escape(fig.get("caption", ""))}">')
                if q["year"] in ("2017-2018", "2018-2019") and fig.get("caption"):
                    fig_items.append(f'<div class="q-fig-caption">{html.escape(fig["caption"])}</div>')
            fig_col = f'<div class="q-fig-col">{"".join(fig_items)}</div>'
        else:
            fig_col = ""

        pages_html.append(f"""
        <section class="q-page">
          {top_block}
          <div class="q-header-row">
            <span class="q-num">第 {idx} 题</span>
            {src_badge}
            {score_badge}
            {track_badge}
          </div>
          <div class="q-body-grid">
            <div class="q-text-col">{stmt_html}</div>
            {fig_col}
          </div>
          <div class="answer-area">
            <div class="answer-lead">解：</div>
          </div>
          <div class="q-footer">
            <span>{html.escape(ch_name)} · 历年期末真题（空白答题版）</span>
            <span>第 {idx} 页 / 共 {total_pages} 页</span>
          </div>
        </section>
        """)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(ch_name)}（空白答题版）</title>
{katex_head}
<style>{BLANK_EXAM_CSS}</style>
</head>
<body>
{"".join(pages_html)}
{KATEX_INIT_SCRIPT}
</body>
</html>
"""


def build_chapter_answer_html(ch_entry: dict, questions: list[dict], related_questions: list[dict]) -> str:
    katex_head = get_katex_head()
    ch_name = ch_entry["name"]
    part_name = ch_entry["part"]
    ans_title = f"{ch_name} · 历年期末真题参考答案"

    blocks = []
    for idx, q in enumerate(questions, 1):
        src_chip = f'<span class="chip chip-ch">{html.escape(q["year"])} 期末 · 原题{html.escape(q["label"])}</span>'
        score_chip = f'<span class="chip chip-score">{q["score"]} 分</span>' if q.get("score") else ""
        track_chip = (
            f'<span class="chip" style="background:#ffedd5;color:#7c2d12;font-weight:600;">{html.escape(q["track"])}</span>'
            if q.get("track") and q["track"] != "通用"
            else ""
        )
        topic_chips = "".join(
            f'<span class="chip chip-topic">{html.escape(t)}</span>'
            for t in q.get("topics", [])[:4]
        )

        summary_block = ""
        if q.get("answer_summary_md"):
            summary_block = f"""
            <div class="summary-box">
              <div class="sec-label">【正解】</div>
              {md_to_html_preserve_math(q["answer_summary_md"])}
            </div>
            """

        afigs = q.get("answer_figures", [])
        afigs_html = ""
        if afigs:
            cards = []
            for af in afigs:
                img_abs = os.path.join(ROOT_DIR, af["path"].replace("/", os.sep))
                cap = html.escape(af.get("caption", ""))
                cards.append(
                    f'<div class="ans-fig-card"><img src="{file_uri(img_abs)}" alt="{cap}">'
                    f'<div class="ans-fig-cap">{cap}</div></div>'
                )
            afigs_html = f'<div class="ans-figs">{"".join(cards)}</div>'

        sol_html = md_to_html_preserve_math(q.get("solution_md", ""))
        note_html = ""
        if q.get("exam_points_note"):
            note_html = f'<div class="exam-note"><strong>【考点延伸】</strong> {html.escape(q["exam_points_note"])}</div>'

        blocks.append(f"""
        <article class="ans-question">
          <div class="ans-q-lead">
            <div class="ans-q-head">
              <span class="ans-q-title">第 {idx} 题</span>
              {src_chip}
              {score_chip}
              {track_chip}
              {topic_chips}
            </div>
            {summary_block}
            {afigs_html}
          </div>
          <div class="sol-label">【解析】</div>
          <div class="sol-body">{sol_html}</div>
          {note_html}
        </article>
        """)

    rel_footer = ""
    if related_questions:
        rel_items = [
            f"<li><strong>{html.escape(rq['year'])} 期末 · 原题{html.escape(rq['label'])}</strong>"
            f"（主章节：{html.escape(rq['primary_chapter'])}；知识点：{'、'.join(rq.get('topics', [])[:4])}）</li>"
            for rq in related_questions
        ]
        rel_footer = f"""
        <div style="margin-top:14pt;padding:8pt 10pt;background:#f8fafc;border:0.6pt solid #cbd5e1;border-radius:4pt;break-inside:avoid;">
          <div style="font-family:'Noto Sans SC',sans-serif;font-size:9.2pt;font-weight:700;color:#334155;margin-bottom:4pt;">
            跨章关联真题索引（涉及本章知识点，已归入其主考章节）
          </div>
          <ul style="margin:2pt 0 0 16pt;font-size:9pt;color:#475569;">{"".join(rel_items)}</ul>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{html.escape(ans_title)}</title>
{katex_head}
<style>{ANSWER_DOC_CSS}</style>
</head>
<body>
<div class="ans-banner">
  <div class="sub">北京理工大学《理论力学》分章节真题集 · {html.escape(part_name)} · 共 {len(questions)} 题</div>
  <h1>{html.escape(ans_title)}</h1>
</div>
{"".join(blocks)}
{rel_footer}
{KATEX_INIT_SCRIPT}
</body>
</html>
"""


def build_chapters(master: dict, browser: str) -> None:
    os.makedirs(HTML_BUILD_DIR, exist_ok=True)
    os.makedirs(PDF_CHAP_BLANK_DIR, exist_ok=True)
    os.makedirs(PDF_CHAP_ANS_DIR, exist_ok=True)

    ch_index = json.load(open(os.path.join(DATA_DIR, "chapter_index.json"), encoding="utf-8"))
    q_by_id = {
        q["id"]: q
        for ex in master["exams"]
        for q in ex["questions"]
    }

    for ch in ch_index["chapters"]:
        if ch["primary_count"] == 0:
            continue
        num = ch["number"]
        short_title = ch["name"].split(" ", 1)[1] if " " in ch["name"] else ch["name"]
        fname_prefix = f"第{num:02d}章_{short_title}"
        qs = [q_by_id[qid] for qid in ch["primary_question_ids"]]
        rel_qs = [q_by_id[qid] for qid in ch["related_question_ids"]]

        # 1. Chapter blank practice PDF
        b_html = build_chapter_blank_html(ch, qs, rel_qs)
        b_html_path = os.path.join(HTML_BUILD_DIR, f"ch{num:02d}_blank.html")
        with open(b_html_path, "w", encoding="utf-8") as f:
            f.write(b_html)
        b_pdf_path = os.path.join(PDF_CHAP_BLANK_DIR, f"{fname_prefix}（空白答题版）.pdf")
        render_html_to_pdf(browser, b_html_path, b_pdf_path)
        print(f"[OK] Chapter Blank  -> {b_pdf_path} ({len(qs)} Qs)")

        # 2. Chapter answer PDF
        a_html = build_chapter_answer_html(ch, qs, rel_qs)
        a_html_path = os.path.join(HTML_BUILD_DIR, f"ch{num:02d}_answer.html")
        with open(a_html_path, "w", encoding="utf-8") as f:
            f.write(a_html)
        a_pdf_path = os.path.join(PDF_CHAP_ANS_DIR, f"{fname_prefix}（参考答案）.pdf")
        render_html_to_pdf(browser, a_html_path, a_pdf_path)
        print(f"[OK] Chapter Answer -> {a_pdf_path} ({len(qs)} Qs)")


def main():
    parser = argparse.ArgumentParser(description="Build BIT Theoretical Mechanics PDFs from exams.json")
    parser.add_argument("--mode", choices=["years", "chapters", "all"], default="years")
    args = parser.parse_args()

    master = json.load(open(os.path.join(DATA_DIR, "exams.json"), encoding="utf-8"))
    browser = find_browser()
    print(f"Using browser: {browser}")

    if args.mode in ("years", "all"):
        build_years(master, browser)
    if args.mode in ("chapters", "all"):
        build_chapters(master, browser)
    import shutil
    if os.path.exists(HTML_BUILD_DIR):
        shutil.rmtree(HTML_BUILD_DIR)


if __name__ == "__main__":
    main()
