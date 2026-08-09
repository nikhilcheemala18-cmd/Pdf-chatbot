import io

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas


def render_pdf(pages_lines):
    """Build a real, text-native PDF from a list of pages, each a list of
    lines to draw. A page with an empty line list has no extractable text,
    simulating a scanned/image-only page.
    """
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    for lines in pages_lines:
        y = 750
        for line in lines:
            c.drawString(72, y, line)
            y -= 18
        c.showPage()
    c.save()
    return buffer.getvalue()


def wrap_text(text, width=90):
    words = text.split()
    lines, current = [], ""
    for word in words:
        if len(current) + len(word) + 1 > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines
