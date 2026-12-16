"""
Render a Report snapshot to PDF (WeasyPrint), DOCX (python-docx) or PPTX
(python-pptx). Official A4 government layout: logo + office header,
reference number, Ethiopian & Gregorian dates, SIR/CONFIDENTIAL marking,
title & period, table of contents, executive summary, colour-banded ranking
table, per-district sector tables, bar/trend/radar charts, challenges,
recommendations, signature block, "Page X of Y", downloader watermark and a
QR code to the public authenticity-check page.
"""
import base64
import io
from dataclasses import dataclass
from functools import cached_property

from django.conf import settings
from django.template.loader import render_to_string

from apps.catalog.models import SystemSettings
from apps.common import storage
from apps.common.i18n import t

from . import charts

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def _logo_bytes():
    cfg = SystemSettings.load()
    if cfg.logo_key:
        try:
            return storage.get_decrypted(settings.S3_BUCKET_REPORTS, cfg.logo_key)
        except Exception:  # noqa: BLE001 - a missing logo must never block a report
            return None
    default = settings.BASE_DIR / "templates" / "reports" / "logo-placeholder.png"
    return default.read_bytes() if default.exists() else None


@dataclass
class RenderContext:
    report: object
    downloader: str
    downloaded_at: str
    official: bool = False

    @property
    def data(self):
        return self.report.data

    @property
    def lang(self):
        return self.report.language

    @property
    def verify_url(self):
        return f"{settings.PUBLIC_BASE_URL}/verify/{self.report.verify_token}/"

    @property
    def watermark(self):
        prefix = "OFFICIAL COPY · " if self.official else ""
        return f"{prefix}{t('field.downloaded_by', self.lang)}: {self.downloader} · {self.downloaded_at}"

    @cached_property
    def qr(self):
        return charts.qr_png(self.verify_url)

    @cached_property
    def logo(self):
        return _logo_bytes()

    @cached_property
    def bar(self):
        return charts.composite_bar(self.data["ranking"]) if self.data["ranking"] else None

    @cached_property
    def trend(self):
        return charts.trend_lines(self.data["trend"], self.data["district_names"]) if self.data["trend"] else None

    @cached_property
    def radars(self):
        return {d["district_id"]: charts.radar(d["sectors"], d["name"]) for d in self.data["districts"]}

    def L(self, key):  # noqa: N802
        return t(key, self.lang)


def css_string(value: str) -> str:
    """Escape text for a CSS string literal inside <style> (no markup can break out)."""
    out = []
    for ch in str(value):
        if ch in '\\"<>&\'' or ord(ch) < 32:
            out.append(f"\\{ord(ch):x} ")
        else:
            out.append(ch)
    return "".join(out)


def _b64(png):
    return "data:image/png;base64," + base64.b64encode(png).decode() if png else None


# --- PDF ----------------------------------------------------------------------

def render_pdf(ctx: RenderContext) -> bytes:
    from weasyprint import HTML

    labels = {k.split(".", 1)[1]: ctx.L(k) for k in (
        "sec.toc", "sec.summary", "sec.ranking", "sec.districts", "sec.charts", "sec.challenges",
        "sec.recommendations", "sec.signatures", "col.rank", "col.district", "col.performance", "col.timeliness",
        "col.completeness", "col.composite", "col.band", "col.change", "col.indicator", "col.unit", "col.target",
        "col.actual", "col.achievement", "field.ref", "field.date", "field.period", "field.name",
        "field.signature", "field.page", "field.of", "field.verify", "field.no_challenges", "field.none")}
    html = render_to_string("reports/report.html", {
        "d": ctx.data, "L": labels, "ref": ctx.report.ref_no, "watermark": ctx.watermark, "qr": _b64(ctx.qr),
        "logo": _b64(ctx.logo), "bar": _b64(ctx.bar), "trend": _b64(ctx.trend), "verify_url": ctx.verify_url,
        "radars": {k: _b64(v) for k, v in ctx.radars.items()}, "font": settings.REPORT_FONT_FAMILY,
        "official": ctx.official, "status": ctx.report.status,
        "approved_by": ctx.report.approved_by.get_full_name() if ctx.report.approved_by_id else "",
        "content_hash": ctx.report.content_hash,
        "has_challenges": any(b["challenges"] for b in ctx.data["districts"]),
        "extra_css": ctx.data.get("extra_css", "").replace("<", ""),
        "css": {"classification": css_string(ctx.data["classification"]), "ref": css_string(ctx.report.ref_no),
                "page": css_string(labels["page"]), "of": css_string(labels["of"]),
                "watermark": css_string(ctx.watermark)},
    })
    return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()


# --- DOCX ---------------------------------------------------------------------

def _docx_field(paragraph, instr):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run = paragraph.add_run()
    for tag, text in (("begin", None), (None, instr), ("separate", None), (None, "1"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
            run._r.append(el)
        elif text == instr:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = instr
            run._r.append(el)
        else:
            run._r.append(OxmlElement("w:t"))
            run._r[-1].text = text


def _shade(cell, hex_color):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.lstrip("#"))
    cell._tc.get_or_add_tcPr().append(shd)


def render_docx(ctx: RenderContext) -> bytes:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d, L = ctx.data, ctx.L
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)  # A4
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(2.2), Cm(2.0)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Noto Sans", Pt(10)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "Noto Sans Ethiopic")

    # Ask Word to refresh fields (TOC, page numbers) on open.
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    doc.settings.element.append(upd)

    # Header: classification + office; footer: watermark, page X of Y.
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = hp.add_run(d["classification"])
    r.bold, r.font.color.rgb = True, RGBColor(0xC6, 0x28, 0x28)
    hp2 = sec.header.add_paragraph(f"{d['office']['name']} · {ctx.report.ref_no}")
    hp2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.add_run(f"{L('field.page')} ")
    _docx_field(fp, "PAGE")
    fp.add_run(f" {L('field.of')} ")
    _docx_field(fp, "NUMPAGES")
    wm = sec.footer.add_paragraph(ctx.watermark + (f" · {d['footer_note']}" if d["footer_note"] else ""))
    wm.alignment = WD_ALIGN_PARAGRAPH.CENTER
    wm.runs[0].font.size, wm.runs[0].font.color.rgb = Pt(7), RGBColor(0x88, 0x88, 0x88)
    cp = sec.footer.add_paragraph(d["classification"])
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.runs[0].bold, cp.runs[0].font.color.rgb = True, RGBColor(0xC6, 0x28, 0x28)

    # Letterhead
    head = doc.add_table(rows=1, cols=3)
    head.alignment = WD_TABLE_ALIGNMENT.CENTER
    if ctx.logo:
        head.cell(0, 0).paragraphs[0].add_run().add_picture(io.BytesIO(ctx.logo), width=Cm(2.4))
    mid = head.cell(0, 1).paragraphs[0]
    mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rr = mid.add_run(d["office"]["name"] + "\n")
    rr.bold, rr.font.size = True, Pt(14)
    mid.add_run(d["office"]["sub"] + "".join("\n" + ln for ln in d["office"]["lines"]))
    head.cell(0, 2).paragraphs[0].add_run().add_picture(io.BytesIO(ctx.qr), width=Cm(2.4))
    meta = doc.add_paragraph()
    meta.add_run(f"{L('field.ref')}: {ctx.report.ref_no}\n").bold = True
    meta.add_run(f"{L('field.date')}: {d['issued']['ethiopian']} E.C. / {d['issued']['gregorian']} G.C.\n")
    meta.add_run(f"{L('field.period')}: {d['period']['label']} ({d['period']['start']['gregorian']} – "
                 f"{d['period']['end']['gregorian']}; {d['period']['start']['ethiopian']} – "
                 f"{d['period']['end']['ethiopian']})")
    title = doc.add_heading(d["title"], level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if d.get("district_focus"):
        doc.add_paragraph(d["district_focus"]).alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading(L("sec.toc"), level=1)
    _docx_field(doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')

    doc.add_heading(L("sec.summary"), level=1)
    for line in d["summary"]:
        doc.add_paragraph(line, style="List Bullet")

    doc.add_heading(L("sec.ranking"), level=1)
    cols = ["col.rank", "col.district", "col.performance", "col.timeliness", "col.completeness", "col.composite",
            "col.band", "col.change"]
    tbl = doc.add_table(rows=1, cols=len(cols))
    tbl.style = "Light Grid Accent 1"
    for i, c in enumerate(cols):
        tbl.rows[0].cells[i].text = L(c)
    for r in d["ranking"]:
        cells = tbl.add_row().cells
        chg = "" if r["change"] is None else (f"▲{r['change']}" if r["change"] > 0 else
                                              (f"▼{-r['change']}" if r["change"] < 0 else "="))
        for i, v in enumerate([r["rank"], r["district"], r["performance"], r["timeliness"], r["completeness"],
                               r["composite"], r["band_label"], chg]):
            cells[i].text = str(v)
        _shade(cells[6], r["color"])
        cells[6].paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    doc.add_heading(L("sec.charts"), level=1)
    if ctx.bar:
        doc.add_picture(io.BytesIO(ctx.bar), width=Cm(16))
    if ctx.trend:
        doc.add_picture(io.BytesIO(ctx.trend), width=Cm(16))

    doc.add_heading(L("sec.districts"), level=1)
    for blk in d["districts"]:
        doc.add_heading(f"{blk['rank']}. {blk['name']} – {blk['composite']}% ({blk['band_label']})", level=2)
        doc.add_paragraph(f"{L('col.performance')}: {blk['performance']}% · {L('col.timeliness')}: "
                          f"{blk['timeliness']}% · {L('col.completeness')}: {blk['completeness']}%")
        if ctx.radars.get(blk["district_id"]):
            doc.add_picture(io.BytesIO(ctx.radars[blk["district_id"]]), width=Cm(8))
        for s in blk["sectors"]:
            p = doc.add_paragraph()
            p.add_run(f"{s['name']}" + (f" – {s['achievement']}%" if s["achievement"] else "")).bold = True
            st = doc.add_table(rows=1, cols=5)
            st.style = "Light List Accent 1"
            for i, c in enumerate(["col.indicator", "col.unit", "col.target", "col.actual", "col.achievement"]):
                st.rows[0].cells[i].text = L(c)
            for ind in s["indicators"]:
                cells = st.add_row().cells
                for i, v in enumerate([ind["name"], ind["unit"], ind["target"] or "–", ind["actual"] or "–",
                                       ind["achievement"] or "–"]):
                    cells[i].text = str(v)

    doc.add_heading(L("sec.challenges"), level=1)
    any_ch = False
    for blk in d["districts"]:
        if blk["challenges"]:
            any_ch = True
            doc.add_paragraph().add_run(blk["name"]).bold = True
            for c in blk["challenges"]:
                doc.add_paragraph(f"{c['date']}: {c['text']}", style="List Bullet")
    if not any_ch:
        doc.add_paragraph(L("field.no_challenges"))

    doc.add_heading(L("sec.recommendations"), level=1)
    for rec in d["recommendations"]:
        doc.add_paragraph(rec, style="List Number")

    doc.add_heading(L("sec.signatures"), level=1)
    sig = doc.add_table(rows=4, cols=3)
    sig.style = "Table Grid"
    for i, key in enumerate(["prepared", "checked", "approved"]):
        sig.cell(0, i).text = d["signature_titles"][key]
        sig.cell(1, i).text = f"{L('field.name')}: " + (ctx.report.approved_by.get_full_name()
                                                         if key == "approved" and ctx.report.approved_by_id else "")
        sig.cell(2, i).text = f"{L('field.signature')}:"
        sig.cell(3, i).text = f"{L('field.date')}:"
    doc.add_paragraph(f"{L('field.verify')}: {ctx.verify_url}  ·  SHA-256 {ctx.report.content_hash[:16]}…")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# --- PPTX ---------------------------------------------------------------------

def render_pptx(ctx: RenderContext) -> bytes:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Cm, Pt

    d, L = ctx.data, ctx.L
    prs = Presentation()
    prs.slide_width, prs.slide_height = Cm(33.867), Cm(19.05)  # 16:9
    blank = prs.slide_layouts[6]
    W, H = prs.slide_width, prs.slide_height  # noqa: N806

    def textbox(slide, x, y, w, h, text, size=14, bold=False, color=(0x19, 0x19, 0x19)):
        tb = slide.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        lines = text if isinstance(text, list) else [text]
        for i, line in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = line
            p.font.size, p.font.bold = Pt(size), bold
            p.font.color.rgb = RGBColor(*color)
        return tb

    def frame(title):
        s = prs.slides.add_slide(blank)
        textbox(s, Cm(1), Cm(0.4), W - Cm(2), Cm(0.8), d["classification"], 10, True, (0xC6, 0x28, 0x28))
        textbox(s, Cm(1), Cm(1.1), W - Cm(6), Cm(1.6), title, 24, True)
        textbox(s, Cm(1), H - Cm(1.1), W - Cm(2), Cm(0.8),
                f"{d['office']['name']} · {ctx.report.ref_no} · {ctx.watermark}", 8, False, (0x88, 0x88, 0x88))
        return s

    # 1. Title
    s = prs.slides.add_slide(blank)
    if ctx.logo:
        s.shapes.add_picture(io.BytesIO(ctx.logo), Cm(1.5), Cm(1.5), height=Cm(3))
    s.shapes.add_picture(io.BytesIO(ctx.qr), W - Cm(4.5), Cm(1.5), height=Cm(3))
    textbox(s, Cm(1.5), Cm(5.2), W - Cm(3), Cm(1.5), [d["office"]["name"], d["office"]["sub"]], 20, True)
    textbox(s, Cm(1.5), Cm(8), W - Cm(3), Cm(2), d["title"], 32, True, (0x0E, 0x3D, 0x7E))
    textbox(s, Cm(1.5), Cm(11), W - Cm(3), Cm(3), [
        f"{L('field.period')}: {d['period']['label']}",
        f"{L('field.ref')}: {ctx.report.ref_no}",
        f"{L('field.date')}: {d['issued']['ethiopian']} E.C. / {d['issued']['gregorian']}",
    ], 16)
    textbox(s, Cm(1.5), H - Cm(2), W - Cm(3), Cm(1), d["classification"], 12, True, (0xC6, 0x28, 0x28))

    # 2. KPI summary
    s = frame(L("sec.kpis"))
    if d["ranking"]:
        vals = [float(r["composite"]) for r in d["ranking"]]
        kpis = [(L("col.composite"), f"{sum(vals) / len(vals):.1f}%"),
                (L("col.timeliness"), f"{sum(float(r['timeliness']) for r in d['ranking']) / len(vals):.1f}%"),
                (L("col.completeness"), f"{sum(float(r['completeness']) for r in d['ranking']) / len(vals):.1f}%"),
                ("#1", d["ranking"][0]["district"])]
        for i, (label, value) in enumerate(kpis):
            x = Cm(1 + i * 8)
            box = s.shapes.add_shape(1, x, Cm(3.5), Cm(7.3), Cm(4))
            box.fill.solid()
            box.fill.fore_color.rgb = RGBColor(0xF3, 0xF6, 0xFB)
            box.line.color.rgb = RGBColor(0xDD, 0xE3, 0xEE)
            textbox(s, x + Cm(0.4), Cm(3.8), Cm(6.6), Cm(1), label, 12, False, (0x66, 0x66, 0x66))
            textbox(s, x + Cm(0.4), Cm(4.9), Cm(6.6), Cm(2), value, 26, True)
    textbox(s, Cm(1), Cm(8.5), W - Cm(2), Cm(8), d["summary"], 14)

    # 3. Ranking
    s = frame(L("sec.ranking"))
    cols = ["col.rank", "col.district", "col.performance", "col.timeliness", "col.completeness", "col.composite",
            "col.band"]
    rows = len(d["ranking"]) + 1
    tbl = s.shapes.add_table(rows, len(cols), Cm(1), Cm(3.2), W - Cm(2), Cm(1.1) * rows).table
    for i, c in enumerate(cols):
        tbl.cell(0, i).text = L(c)
    for ri, r in enumerate(d["ranking"], start=1):
        for ci, v in enumerate([r["rank"], r["district"], r["performance"], r["timeliness"], r["completeness"],
                                r["composite"], r["band_label"]]):
            tbl.cell(ri, ci).text = str(v)
        cell = tbl.cell(ri, 6)
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor.from_string(r["color"].lstrip("#").upper())
        cell.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    if ctx.bar:
        s = frame(L("col.composite"))
        s.shapes.add_picture(io.BytesIO(ctx.bar), Cm(3), Cm(3), height=H - Cm(5))

    # 4. One slide per district
    for blk in d["districts"]:
        s = frame(f"{blk['rank']}. {blk['name']} – {blk['composite']}% ({blk['band_label']})")
        lines = [f"{L('col.performance')}: {blk['performance']}%", f"{L('col.timeliness')}: {blk['timeliness']}%",
                 f"{L('col.completeness')}: {blk['completeness']}%", ""]
        lines += [f"{sec['name']}: {sec['achievement'] or '–'}%" for sec in blk["sectors"]]
        low = [f"⚠ {i['name']}: {i['achievement']}%" for sec in blk["sectors"] for i in sec["indicators"]
               if i["achievement"] and float(i["achievement"]) < 60][:5]
        textbox(s, Cm(1), Cm(3.2), Cm(16), Cm(13), lines + ([""] + low if low else []), 14)
        if ctx.radars.get(blk["district_id"]):
            s.shapes.add_picture(io.BytesIO(ctx.radars[blk["district_id"]]), Cm(18), Cm(3), height=Cm(13.5))

    # 5. Trends
    if ctx.trend:
        s = frame(L("sec.trends"))
        s.shapes.add_picture(io.BytesIO(ctx.trend), Cm(2), Cm(3), height=H - Cm(5))

    # 6. Challenges
    s = frame(L("sec.challenges"))
    ch = [f"{blk['name']}: {c['text'][:140]}" for blk in d["districts"] for c in blk["challenges"][-2:]]
    textbox(s, Cm(1), Cm(3.2), W - Cm(2), Cm(14), ch[:14] or [L("field.no_challenges")], 13)

    # 7. Recommendations
    s = frame(L("sec.recommendations"))
    textbox(s, Cm(1), Cm(3.2), W - Cm(2), Cm(14), [f"{i}. {r}" for i, r in enumerate(d["recommendations"][:12], 1)],
            13)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


RENDERERS = {"pdf": render_pdf, "docx": render_docx, "pptx": render_pptx}
