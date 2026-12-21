"""PDF and CSV inspection reports."""
import csv
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import CLASS_LABELS, CLASSES

CSV_COLUMNS = (["id", "timestamp_utc", "original_name", "predicted_label", "confidence",
                "severity", "result", "candidate_regions", "model_version", "model_is_demo"]
               + [f"prob_{c}" for c in CLASSES])


def _safe_cell(value):
    """Neutralise spreadsheet formula injection."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def csv_row(row):
    probs = json.loads(row["probabilities"])
    base = [row["id"], row["created_at"], _safe_cell(row["original_name"]),
            row["predicted_label"], round(row["confidence"], 4), row["severity"], row["result"],
            len(json.loads(row["candidates"])), row["model_version"],
            "yes" if row["model_is_demo"] else "no"]
    return base + [round(probs.get(c, 0.0), 4) for c in CLASSES]


def build_csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow(csv_row(r))
    return buf.getvalue().encode("utf-8")


def build_pdf(row, folder: Path, model_info: dict):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                            topMargin=16*mm, bottomMargin=16*mm,
                            title=f"PCB Inspection #{row['id']}")
    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["BodyText"], fontSize=8.5, leading=11, textColor=colors.HexColor("#444444"))
    warn = ParagraphStyle("warn", parent=small, backColor=colors.HexColor("#fff4d6"), borderPadding=5, textColor=colors.HexColor("#6b4b00"))
    navy = colors.HexColor("#0a1b33")
    probs = json.loads(row["probabilities"])
    cands = json.loads(row["candidates"])
    label = CLASS_LABELS.get(row["predicted_label"], row["predicted_label"])
    story = [Paragraph(f"PCB Inspection Report #{row['id']}", ss["Title"]),
             Paragraph(f"Generated from inspection recorded {escape(row['created_at'])} UTC", small), Spacer(1, 5*mm)]
    if row["model_is_demo"]:
        story += [Paragraph("<b>Demo model:</b> this prediction comes from a classifier trained on "
                            "synthetic images. It has not been validated on real PCBs and must not be used "
                            "for real quality decisions.", warn), Spacer(1, 4*mm)]

    def table(data, widths):
        t = Table(data, colWidths=widths)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 9), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c5cddb")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return t

    story += [Paragraph("Inspection summary", ss["Heading2"]), table([
        ["Field", "Value"],
        ["File name", escape(row["original_name"])],
        ["Inspection result", row["result"]],
        ["Predicted category", label],
        ["Model confidence", f"{row['confidence']*100:.1f}% (classifier probability, calibrated on training data only)"],
        ["Severity (rule-based)", row["severity"]],
        ["Model version", f"{row['model_version']} ({'demo/synthetic' if row['model_is_demo'] else 'trained on real data'})"],
        ["Image size (px)", f"{row['image_width']} x {row['image_height']}"],
    ], [50*mm, 120*mm]), Spacer(1, 4*mm)]
    story += [Paragraph("Model prediction - class probabilities", ss["Heading2"]),
              table([["Category", "Probability"]] + [[CLASS_LABELS.get(c, c), f"{p*100:.1f}%"]
                    for c, p in sorted(probs.items(), key=lambda kv: -kv[1])], [90*mm, 40*mm]),
              Spacer(1, 4*mm)]
    m = model_info.get("metrics") or {}
    if m:
        story.append(Paragraph(
            f"Held-out test metrics of this model (dataset: {escape(str(model_info.get('dataset_name')))}): "
            f"accuracy {m.get('accuracy')}, macro precision {m.get('precision_macro')}, "
            f"macro recall {m.get('recall_macro')}, macro F1 {m.get('f1_macro')}.", small))
    story += [Paragraph("Traditional image-processing candidates (unvalidated)", ss["Heading2"])]
    if cands:
        story.append(table([["#", "x", "y", "w", "h", "contrast"]] + [
            [i, c["x"], c["y"], c["w"], c["h"], c["contrast"]] for i, c in enumerate(cands, 1)],
            [12*mm, 24*mm, 24*mm, 24*mm, 24*mm, 28*mm]))
    else:
        story.append(Paragraph("No candidate regions found.", small))
    story.append(Paragraph("Candidate regions are local intensity anomalies from OpenCV. They are not "
                           "machine-learning detections and have not been verified as defects.", small))
    imgs = []
    for name, cap in (("original", "Original"), ("candidates", "Candidate regions")):
        p = folder / f"{name}.png"
        if p.exists():
            imgs.append([Image(str(p), width=80*mm, height=80*mm, kind="proportional"), Paragraph(cap, small)])
    if imgs:
        story += [Spacer(1, 4*mm), Paragraph("Images", ss["Heading2"]),
                  Table([[i[0] for i in imgs], [i[1] for i in imgs]])]
    story += [Spacer(1, 6*mm), Paragraph(
        "Validated detections: none. No detection in this report has been confirmed against labelled "
        "ground truth for this image.", small)]
    doc.build(story)
    return buf.getvalue()
