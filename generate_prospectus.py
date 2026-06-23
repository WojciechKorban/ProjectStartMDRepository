from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path


PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN = 54


class Block:
    def __init__(self, kind: str, **data):
        self.kind = kind
        self.data = data


@dataclass
class ProspectMeta:
    title: str
    subtitle: str
    summary: str
    accent: tuple[float, float, float]
    output_name: str


def clean_inline(text: str) -> str:
    replacements = {
        "**": "",
        "__": "",
        "`": "",
        "[ASSUMPTION:]": "Assumption:",
        "[AMBIGUITY:": "Ambiguity:",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.strip()


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.split("|") if cell.strip()]


def is_table_separator(cells: list[str]) -> bool:
    if not cells:
        return False
    for cell in cells:
        trimmed = cell.replace(":", "").strip()
        if not trimmed or any(char != "-" for char in trimmed):
            return False
    return True


def parse_markdown(text: str) -> list[Block]:
    lines = text.splitlines()
    blocks: list[Block] = []
    paragraph: list[str] = []
    i = 0

    def flush_paragraph() -> None:
        nonlocal paragraph
        value = clean_inline(" ".join(part.strip() for part in paragraph))
        if value:
            blocks.append(Block("paragraph", text=value))
        paragraph = []

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()

        if not line:
            flush_paragraph()
            i += 1
            continue

        if line in {"---", "***"}:
            flush_paragraph()
            blocks.append(Block("rule"))
            i += 1
            continue

        if line.startswith("|"):
            flush_paragraph()
            table_lines: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            rows = [split_table_row(row) for row in table_lines]
            if rows:
                headers = [clean_inline(cell) for cell in rows[0]]
                data = [
                    [clean_inline(cell) for cell in row]
                    for row in rows[1:]
                    if not is_table_separator(row)
                ]
                blocks.append(Block("table", headers=headers, rows=data))
            continue

        if line.startswith("#"):
            flush_paragraph()
            level = len(line) - len(line.lstrip("#"))
            blocks.append(
                Block("heading", level=level, text=clean_inline(line[level:].strip()))
            )
            i += 1
            continue

        if line.startswith(">"):
            flush_paragraph()
            blocks.append(Block("quote", text=clean_inline(line[1:].strip())))
            i += 1
            continue

        if line.startswith("- ") or line.startswith("* "):
            flush_paragraph()
            blocks.append(Block("bullet", text=clean_inline(line[2:])))
            i += 1
            continue

        if re.match(r"^\d+\.\s", line):
            flush_paragraph()
            blocks.append(Block("numbered", text=clean_inline(re.sub(r"^\d+\.\s+", "", line))))
            i += 1
            continue

        paragraph.append(line)
        i += 1

    flush_paragraph()
    return blocks


def meta_for(file_name: str) -> ProspectMeta:
    if file_name == "phase1-output.md":
        return ProspectMeta(
            title="Business Requirements Prospectus",
            subtitle="Property Management System / Discovery and functional baseline",
            summary="This document translates the raw analysis into a client-facing requirements baseline. It clarifies the operating model, user roles, business processes, and the scope that will drive implementation and commercial estimation.",
            accent=(0.00, 0.46, 0.62),
            output_name="phase1-prospectus.pdf",
        )
    if file_name == "phase2-output.md":
        return ProspectMeta(
            title="Domain Architecture Prospectus",
            subtitle="Property Management System / DDD model and operating boundaries",
            summary="This document presents the authoritative domain design for the platform. It packages the bounded contexts, aggregate model, ownership rules, and domain language into a structure suitable for solution approval and engineering governance.",
            accent=(0.03, 0.52, 0.36),
            output_name="phase2-prospectus.pdf",
        )
    return ProspectMeta(
        title="Backend Delivery Prospectus",
        subtitle="Property Management System / Technical architecture and implementation blueprint",
        summary="This document reframes the backend specification as a professional delivery prospectus. It defines the recommended technology stack, modular architecture, integration model, and implementation rules required for a controlled V1 launch.",
        accent=(0.72, 0.39, 0.08),
        output_name="phase3-prospectus.pdf",
    )


def pdf_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("\r", " ")
        .replace("\n", " ")
    )


class Canvas:
    def __init__(self) -> None:
        self.pages: list[str] = []
        self.commands: list[str] = []
        self.page_number = 0
        self.current_y = MARGIN + 24

    def new_page(self, body: bool = True) -> None:
        if self.commands:
            self.pages.append("\n".join(self.commands))
        self.commands = []
        if body:
            self.page_number += 1
            self.current_y = MARGIN + 24
            self.rect(0, PAGE_HEIGHT - 38, PAGE_WIDTH, 38, (0.08, 0.14, 0.24))
            self.text("Client Prospectus", MARGIN, 26, 10, "F2", (1, 1, 1))
            self.text(meta.title, MARGIN, 56, 20, "F2", (0.08, 0.14, 0.24))
            self.text("Prepared on 2026-03-12", PAGE_WIDTH - 170, 58, 9.5, "F1", (0.32, 0.38, 0.47))
            self.line(MARGIN, 28, PAGE_WIDTH - MARGIN, 28, (0.84, 0.87, 0.91), 0.8)
            self.text("Prepared for client review", MARGIN, 819, 8.5, "F1", (0.32, 0.38, 0.47))
            self.text(f"Page {self.page_number}", PAGE_WIDTH - 95, 819, 8.5, "F1", (0.32, 0.38, 0.47))

    def finish(self) -> None:
        if self.commands:
            self.pages.append("\n".join(self.commands))

    def ensure_space(self, required: float) -> None:
        if self.current_y + required > PAGE_HEIGHT - MARGIN - 30:
            self.new_page(body=True)

    def text(self, text: str, x: float, y_top: float, size: float, font: str, color: tuple[float, float, float]) -> None:
        y_pdf = PAGE_HEIGHT - y_top - size
        self.commands.append(
            f"BT /{font} {size:.2f} Tf {color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg 1 0 0 1 {x:.2f} {y_pdf:.2f} Tm ({pdf_escape(text)}) Tj ET"
        )

    def rect(self, x: float, y: float, w: float, h: float, color: tuple[float, float, float], stroke: tuple[float, float, float] | None = None, line_width: float = 1.0) -> None:
        if stroke is None:
            self.commands.append(f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg {x:.2f} {y:.2f} {w:.2f} {h:.2f} re f")
        else:
            self.commands.append(
                f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg {stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG {line_width:.2f} w {x:.2f} {y:.2f} {w:.2f} {h:.2f} re B"
            )

    def line(self, x1: float, y1: float, x2: float, y2: float, color: tuple[float, float, float], width: float) -> None:
        self.commands.append(
            f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} RG {width:.2f} w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S"
        )


def estimate_width(text: str, size: float, font: str) -> float:
    factor = 0.52
    if font == "F2":
        factor = 0.56
    if font == "F3":
        factor = 0.54
    return len(text) * size * factor


def wrap_text(text: str, width: float, size: float, font: str) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if estimate_width(candidate, size, font) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def draw_multiline(canvas: Canvas, text: str, x: float, y_top: float, width: float, size: float, font: str, color: tuple[float, float, float], leading: float = 1.35) -> float:
    lines = wrap_text(text, width, size, font)
    line_height = size * leading
    for idx, line in enumerate(lines):
        canvas.text(line, x, y_top + idx * line_height, size, font, color)
    return len(lines) * line_height


def draw_cover(canvas: Canvas, meta: ProspectMeta) -> None:
    canvas.new_page(body=False)
    canvas.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, (0.96, 0.97, 0.98))
    canvas.rect(0, PAGE_HEIGHT - 220, PAGE_WIDTH, 220, meta.accent)
    canvas.rect(0, 0, PAGE_WIDTH, 56, (0.08, 0.14, 0.24))

    canvas.text("Property Management System", MARGIN, 94, 15, "F2", (1, 1, 1))
    draw_multiline(canvas, meta.title, MARGIN, 142, 420, 28, "F2", (1, 1, 1), 1.15)
    draw_multiline(canvas, meta.subtitle, MARGIN, 192, 420, 13, "F1", (1, 1, 1), 1.2)

    canvas.text("Executive Summary", MARGIN, 292, 14, "F2", (0.08, 0.14, 0.24))
    draw_multiline(canvas, meta.summary, MARGIN, 322, PAGE_WIDTH - 2 * MARGIN, 12.5, "F1", (0.14, 0.16, 0.20))

    panel_y = 108
    canvas.rect(MARGIN, panel_y, PAGE_WIDTH - 2 * MARGIN, 112, (1, 1, 1), stroke=(0.84, 0.87, 0.91), line_width=1)
    canvas.text("Prepared by", MARGIN + 18, 646, 10.5, "F2", (0.32, 0.38, 0.47))
    canvas.text("Corporate IT Delivery Office", MARGIN + 18, 666, 13, "F1", (0.14, 0.16, 0.20))
    canvas.text("Document purpose", MARGIN + 250, 646, 10.5, "F2", (0.32, 0.38, 0.47))
    draw_multiline(canvas, "Client-facing decision and implementation prospectus", MARGIN + 250, 666, 210, 13, "F1", (0.14, 0.16, 0.20))
    canvas.text("Confidential client material", MARGIN, 808, 9.5, "F1", (1, 1, 1))


def draw_heading(canvas: Canvas, text: str, level: int, accent: tuple[float, float, float]) -> None:
    if level == 1:
        size = 22
        color = (0.08, 0.14, 0.24)
        before = 20
    elif level == 2:
        size = 16
        color = accent
        before = 18
    else:
        size = 12.5
        color = (0.08, 0.14, 0.24)
        before = 14
    lines = wrap_text(text, PAGE_WIDTH - 2 * MARGIN, size, "F2")
    required = before + len(lines) * size * 1.2 + 8
    canvas.ensure_space(required)
    canvas.current_y += before
    for idx, line in enumerate(lines):
        canvas.text(line, MARGIN, canvas.current_y + idx * size * 1.2, size, "F2", color)
    canvas.current_y += len(lines) * size * 1.2 + (12 if level == 1 else 8)


def draw_paragraph(canvas: Canvas, text: str) -> None:
    lines = wrap_text(text, PAGE_WIDTH - 2 * MARGIN, 11.5, "F1")
    required = len(lines) * 11.5 * 1.35 + 8
    canvas.ensure_space(required)
    height = draw_multiline(canvas, text, MARGIN, canvas.current_y, PAGE_WIDTH - 2 * MARGIN, 11.5, "F1", (0.14, 0.16, 0.20))
    canvas.current_y += height + 8


def draw_bullet(canvas: Canvas, text: str, glyph: str = "•") -> None:
    width = PAGE_WIDTH - 2 * MARGIN - 18
    lines = wrap_text(text, width, 11.5, "F1")
    required = len(lines) * 11.5 * 1.35 + 6
    canvas.ensure_space(required)
    canvas.text(glyph, MARGIN, canvas.current_y, 12, "F2", meta.accent)
    height = draw_multiline(canvas, text, MARGIN + 18, canvas.current_y, width, 11.5, "F1", (0.14, 0.16, 0.20))
    canvas.current_y += height + 6


def draw_quote(canvas: Canvas, text: str, accent: tuple[float, float, float]) -> None:
    lines = wrap_text(text, PAGE_WIDTH - 2 * MARGIN - 28, 11.2, "F1")
    height = len(lines) * 11.2 * 1.35 + 22
    canvas.ensure_space(height + 8)
    y = PAGE_HEIGHT - canvas.current_y - height
    canvas.rect(MARGIN, y, PAGE_WIDTH - 2 * MARGIN, height, (0.96, 0.97, 0.98))
    canvas.rect(MARGIN, y, 6, height, accent)
    draw_multiline(canvas, text, MARGIN + 16, canvas.current_y + 10, PAGE_WIDTH - 2 * MARGIN - 24, 11.2, "F1", (0.14, 0.16, 0.20))
    canvas.current_y += height + 8


def draw_rule(canvas: Canvas) -> None:
    canvas.ensure_space(18)
    y = PAGE_HEIGHT - canvas.current_y
    canvas.line(MARGIN, y, PAGE_WIDTH - MARGIN, y, (0.84, 0.87, 0.91), 1)
    canvas.current_y += 18


def draw_table(canvas: Canvas, headers: list[str], rows: list[list[str]], accent: tuple[float, float, float]) -> None:
    if len(headers) == 2:
        left_width = 150
        right_width = PAGE_WIDTH - 2 * MARGIN - left_width - 16
        for row in rows:
            left = row[0] if len(row) > 0 else ""
            right = row[1] if len(row) > 1 else ""
            left_lines = wrap_text(left, left_width - 8, 10.6, "F2")
            right_lines = wrap_text(right, right_width, 10.6, "F1")
            row_height = max(len(left_lines), len(right_lines)) * 10.6 * 1.3 + 14
            canvas.ensure_space(row_height + 2)
            y = PAGE_HEIGHT - canvas.current_y - row_height
            canvas.rect(MARGIN, y, PAGE_WIDTH - 2 * MARGIN, row_height, (1, 1, 1), stroke=(0.84, 0.87, 0.91), line_width=0.8)
            draw_multiline(canvas, left, MARGIN + 10, canvas.current_y + 7, left_width - 8, 10.6, "F2", (0.08, 0.14, 0.24))
            draw_multiline(canvas, right, MARGIN + left_width + 8, canvas.current_y + 7, right_width, 10.6, "F1", (0.14, 0.16, 0.20))
            canvas.current_y += row_height + 2
    else:
        draw_paragraph(canvas, " / ".join(headers))
        for row in rows:
            draw_bullet(canvas, " | ".join(row))
    canvas.current_y += 6


class PDFWriter:
    def __init__(self) -> None:
        self.objects: list[bytes] = []

    def add_object(self, content: bytes) -> int:
        self.objects.append(content)
        return len(self.objects)

    def build(self) -> bytes:
        buffer = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = [0]
        for idx, obj in enumerate(self.objects, start=1):
            offsets.append(len(buffer))
            buffer.extend(f"{idx} 0 obj\n".encode("ascii"))
            buffer.extend(obj)
            buffer.extend(b"\nendobj\n")
        xref_pos = len(buffer)
        buffer.extend(f"xref\n0 {len(self.objects) + 1}\n".encode("ascii"))
        buffer.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            buffer.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
        buffer.extend(
            f"trailer\n<< /Size {len(self.objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
                "ascii"
            )
        )
        return bytes(buffer)


def make_pdf(page_contents: list[str]) -> bytes:
    writer = PDFWriter()
    writer.add_object(b"<< /Type /Catalog /Pages 2 0 R >>")

    font1 = writer.add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font2 = writer.add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    font3 = writer.add_object(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Oblique >>")

    page_ids: list[int] = []
    content_ids: list[int] = []
    for content in page_contents:
        encoded = content.encode("latin-1", errors="replace")
        stream = (
            f"<< /Length {len(encoded)} >>\nstream\n".encode("ascii")
            + encoded
            + b"\nendstream"
        )
        content_ids.append(writer.add_object(stream))

    for content_id in content_ids:
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 {font1} 0 R /F2 {font2} 0 R /F3 {font3} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(writer.add_object(page_obj))

    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    writer.objects[1] = f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode("ascii")
    return writer.build()


def create_prospect(input_path: Path) -> Path:
    global meta

    meta = meta_for(input_path.name)
    blocks = parse_markdown(input_path.read_text(encoding="utf-8"))

    canvas = Canvas()
    draw_cover(canvas, meta)
    canvas.new_page(body=True)

    for block in blocks:
        if block.kind == "heading":
            draw_heading(canvas, block.data["text"], block.data["level"], meta.accent)
        elif block.kind == "paragraph":
            draw_paragraph(canvas, block.data["text"])
        elif block.kind == "bullet":
            draw_bullet(canvas, block.data["text"])
        elif block.kind == "numbered":
            draw_bullet(canvas, block.data["text"], glyph="-")
        elif block.kind == "quote":
            draw_quote(canvas, block.data["text"], meta.accent)
        elif block.kind == "rule":
            draw_rule(canvas)
        elif block.kind == "table":
            draw_table(canvas, block.data["headers"], block.data["rows"], meta.accent)

    canvas.finish()
    output_dir = input_path.parent / "pdf"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / meta.output_name
    output_path.write_bytes(make_pdf(canvas.pages))
    return output_path


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        raise SystemExit("Usage: python3 generate_prospectus.py <file.md> [more files]")

    for name in sys.argv[1:]:
        result = create_prospect(Path(name).resolve())
        print(f"Created {result}")
