from __future__ import annotations

from io import BytesIO

from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.domain.models import PresentationDocument
from app.services.exporters.base import PresentationExporter


class PdfPresentationExporter(PresentationExporter):
    extension = "pdf"
    content_type = "application/pdf"

    def export(self, presentation: PresentationDocument) -> bytes:
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4

        if not presentation.slides:
            pdf.drawString(56, height - 64, "Empty presentation")
            pdf.showPage()
            pdf.save()
            return buffer.getvalue()

        margin_x = 36
        margin_y = 34
        canvas_w = width - margin_x * 2
        canvas_h = height - margin_y * 2

        for slide in presentation.slides:
            pdf.setFillColor(Color(0.95, 0.98, 1.0))
            pdf.roundRect(margin_x, margin_y, canvas_w, canvas_h, 14, fill=1, stroke=0)

            pdf.setFillColor(Color(0.08, 0.2, 0.34))
            title = slide.title or f"Slide {slide.index}"
            pdf.setFont("Helvetica-Bold", 14)
            pdf.drawString(margin_x + 12, height - margin_y - 24, title)

            for element in slide.elements:
                x = margin_x + element.x * canvas_w
                y_top = margin_y + (1.0 - element.y) * canvas_h
                w = max(42, element.width * canvas_w)
                h = max(28, element.height * canvas_h)
                y_bottom = max(margin_y + 4, y_top - h)

                pdf.setFillColor(Color(1, 1, 1))
                pdf.setStrokeColor(Color(0.76, 0.84, 0.94))
                pdf.roundRect(x, y_bottom, w, h, 6, fill=1, stroke=1)

                text_obj = pdf.beginText(x + 6, y_bottom + h - 14)
                text_obj.setLeading(12)
                pdf.setFillColor(Color(0.12, 0.18, 0.28))
                text_obj.setFont("Helvetica", 10)

                if element.kind == "text":
                    lines = (element.text or "").splitlines() or [""]
                else:
                    lines = [f"[{element.kind}] {element.name}"]
                line_limit = max(1, int((h - 10) // 12))
                for line in lines[:line_limit]:
                    text_obj.textLine(line[:120])

                pdf.drawText(text_obj)

            pdf.showPage()

        pdf.save()
        return buffer.getvalue()
