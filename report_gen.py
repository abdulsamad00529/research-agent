"""Report generation: parse agent output, render Markdown, export PDF."""

import re
from datetime import datetime
from typing import Optional

from fpdf import FPDF
from fpdf.enums import XPos, YPos


# ---------------------------------------------------------------------------
# Section parsing
# ---------------------------------------------------------------------------

def parse_report_sections(raw_answer: str, sources: Optional[list] = None) -> dict:
    """Parse the agent's raw answer into structured report sections.

    Attempts to detect explicit section headers; falls back to intelligent
    splitting when the output is free-form prose.

    Args:
        raw_answer: The final answer string produced by the research agent.
        sources: Optional list of source URLs collected during research.

    Returns:
        A dict with keys: title, summary, key_findings, detailed_analysis, sources.
    """
    sources = sources or []
    lines = raw_answer.strip().splitlines()

    # --- Try to extract a title from the first non-empty line ---
    title = ""
    for line in lines:
        stripped = line.strip().lstrip("#").strip()
        if stripped:
            title = stripped[:120]
            break

    # --- Detect explicit section markers ---
    section_patterns = {
        "summary": re.compile(r"(?i)^#{0,3}\s*(summary|overview|introduction|abstract)\s*:?$"),
        "key_findings": re.compile(r"(?i)^#{0,3}\s*(key findings|main findings|findings|highlights|key points|key takeaways)\s*:?$"),
        "detailed_analysis": re.compile(r"(?i)^#{0,3}\s*(detailed analysis|analysis|discussion|details|in-depth|deep dive)\s*:?$"),
        "sources": re.compile(r"(?i)^#{0,3}\s*(sources|references|citations|bibliography)\s*:?$"),
    }

    sections: dict = {k: [] for k in section_patterns}
    current_section = None

    for line in lines:
        matched = False
        for sec, pat in section_patterns.items():
            if pat.match(line.strip()):
                current_section = sec
                matched = True
                break
        if not matched and current_section:
            sections[current_section].append(line)

    def join(lst):
        return "\n".join(lst).strip()

    # If explicit sections were found, use them
    has_explicit = any(join(v) for v in sections.values())

    if has_explicit:
        summary = join(sections["summary"])
        detailed_analysis = join(sections["detailed_analysis"])
        sources_raw = join(sections["sources"])
        findings_raw = join(sections["key_findings"])
    else:
        # --- Fallback: intelligent splitting of free-form prose ---
        full_text = raw_answer.strip()
        sentences = re.split(r"(?<=[.!?])\s+", full_text)

        # First 2-3 sentences → summary
        summary = " ".join(sentences[:3]) if len(sentences) >= 3 else full_text[:500]

        # Everything after → detailed analysis
        detailed_analysis = " ".join(sentences[3:]) if len(sentences) > 3 else ""

        findings_raw = ""
        sources_raw = ""

    # --- Key findings: prefer existing bullets, else extract from text ---
    key_findings = _extract_bullets(findings_raw)
    if not key_findings:
        key_findings = _derive_findings_from_text(raw_answer)

    # --- Sources: combine extracted URLs + agent-collected sources ---
    url_pattern = re.compile(r"https?://[^\s\)\]\"'>]+")
    in_text_urls = url_pattern.findall(raw_answer)
    all_sources = _deduplicate([*in_text_urls, *sources])

    # Also parse any plain-text source lines
    for line in sources_raw.splitlines():
        urls = url_pattern.findall(line)
        if urls:
            all_sources = _deduplicate([*all_sources, *urls])

    return {
        "title": title or "Research Report",
        "summary": summary or raw_answer[:500],
        "key_findings": key_findings[:7],
        "detailed_analysis": detailed_analysis or raw_answer,
        "sources": all_sources[:20],
    }


def _extract_bullets(text: str) -> list:
    """Extract bullet points or numbered list items from text."""
    bullets = []
    for line in text.splitlines():
        stripped = re.sub(r"^[\s\-\*\•\d\.\)]+", "", line).strip()
        if stripped and len(stripped) > 10:
            bullets.append(stripped)
    return bullets


def _derive_findings_from_text(text: str) -> list:
    """Derive 5-7 key findings by picking informative sentences."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    # Prefer sentences containing numbers, percentages, or key signal words
    signal = re.compile(r"\d+%?|\bfound\b|\bshows?\b|\bincreased?\b|\bdecreased?\b|\breported?\b|\baccording\b", re.I)
    scored = [(s, 1 if signal.search(s) else 0) for s in sentences if 30 < len(s) < 300]
    scored.sort(key=lambda x: x[1], reverse=True)
    return [s for s, _ in scored[:7]] if scored else sentences[:5]


def _deduplicate(lst: list) -> list:
    seen = set()
    out = []
    for item in lst:
        item = item.rstrip(".,;)")
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


# ---------------------------------------------------------------------------
# Markdown formatter
# ---------------------------------------------------------------------------

def format_report_markdown(report_dict: dict) -> str:
    """Format the parsed report as clean Markdown for Streamlit display.

    Args:
        report_dict: Dict produced by parse_report_sections().

    Returns:
        A Markdown string ready for st.markdown().
    """
    md = []
    md.append(f"# {report_dict['title']}\n")
    md.append(f"*Generated on {datetime.now().strftime('%B %d, %Y at %H:%M')}*\n")
    md.append("---\n")

    md.append("## Summary\n")
    md.append(f"{report_dict['summary']}\n")

    md.append("\n## Key Findings\n")
    for i, finding in enumerate(report_dict["key_findings"], 1):
        md.append(f"{i}. {finding}")

    md.append("\n\n## Detailed Analysis\n")
    md.append(f"{report_dict['detailed_analysis']}\n")

    if report_dict["sources"]:
        md.append("\n## Sources\n")
        for i, src in enumerate(report_dict["sources"], 1):
            md.append(f"{i}. [{src}]({src})")

    return "\n".join(md)


# ---------------------------------------------------------------------------
# PDF generator
# ---------------------------------------------------------------------------

def _safe(text: str) -> str:
    """Strip non-latin-1 characters so fpdf2 never raises a UnicodeEncodeError."""
    return text.encode("latin-1", errors="replace").decode("latin-1")


def _pdf_heading(pdf: FPDF, text: str) -> None:
    """Write a bold blue section heading followed by a divider line."""
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_text_color(30, 80, 160)
    pdf.multi_cell(0, 8, _safe(text))
    pdf.set_draw_color(30, 80, 160)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)


def _pdf_body(pdf: FPDF, text: str, size: int = 10) -> None:
    """Write body text with automatic line wrapping."""
    pdf.set_font("Helvetica", "", size)
    pdf.set_text_color(40, 40, 40)
    pdf.multi_cell(0, 6, _safe(text))


def generate_pdf_report(report_dict: dict, topic: str) -> bytes:
    """Generate a professionally formatted PDF report.

    Args:
        report_dict: Dict produced by parse_report_sections().
        topic: The original research topic string.

    Returns:
        PDF file content as bytes. Returns a minimal fallback PDF on error.
    """
    try:
        pdf = FPDF()
        pdf.set_margins(left=15, top=15, right=15)
        pdf.set_auto_page_break(auto=True, margin=20)
        pdf.add_page()

        # ---- Page header bar ----
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(120, 120, 120)
        pdf.set_fill_color(240, 242, 255)
        pdf.cell(0, 8, "  AI Research Report", fill=True,
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(4)

        # ---- Report title ----
        pdf.set_font("Helvetica", "B", 18)
        pdf.set_text_color(20, 20, 20)
        pdf.multi_cell(0, 10, _safe(report_dict["title"]))
        pdf.ln(1)

        # ---- Date ----
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(130, 130, 130)
        pdf.multi_cell(
            0, 6,
            f"Generated: {datetime.now().strftime('%B %d, %Y at %H:%M')}  |  "
            f"Topic: {_safe(topic[:80])}"
        )
        pdf.ln(5)

        # ---- Summary ----
        _pdf_heading(pdf, "Summary")
        _pdf_body(pdf, report_dict["summary"])
        pdf.ln(5)

        # ---- Key Findings ----
        _pdf_heading(pdf, "Key Findings")
        for i, finding in enumerate(report_dict["key_findings"], 1):
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(0, 6, f"  {i}.  {_safe(finding)}")
            pdf.ln(1)
        pdf.ln(3)

        # ---- Detailed Analysis ----
        _pdf_heading(pdf, "Detailed Analysis")
        _pdf_body(pdf, report_dict["detailed_analysis"])
        pdf.ln(5)

        # ---- Sources ----
        if report_dict["sources"]:
            _pdf_heading(pdf, "Sources")
            for i, src in enumerate(report_dict["sources"], 1):
                pdf.set_font("Helvetica", "", 8)
                pdf.set_text_color(0, 70, 180)
                pdf.multi_cell(0, 5, f"  {i}.  {_safe(src)}")
                pdf.ln(0.5)

        # ---- Footer on every page ----
        pdf.set_y(-15)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(160, 160, 160)
        pdf.cell(0, 10, f"Page {pdf.page_no()}  |  AI Research Agent",
                 align="C")

        return bytes(pdf.output())

    except Exception as e:
        try:
            fallback = FPDF()
            fallback.set_margins(left=15, top=15, right=15)
            fallback.add_page()
            fallback.set_font("Helvetica", "B", 14)
            fallback.multi_cell(0, 10, "Research Report")
            fallback.set_font("Helvetica", "", 10)
            fallback.multi_cell(
                0, 8,
                f"PDF error: {_safe(str(e))}\n\n"
                "Please use the TXT download button instead."
            )
            return bytes(fallback.output())
        except Exception:
            return b""
