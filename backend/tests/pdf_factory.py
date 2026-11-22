"""Builds small, valid PDFs for tests (text pages with the standard Helvetica font)."""

import io

from pypdf import PdfWriter


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """
    Build a PDF with one page per entry; each page lists text lines.

    An empty list of lines gives a blank page (like a scanned/image-only PDF).
    """
    objects: list[bytes] = []
    page_ids = [3 + 2 * i for i in range(len(pages))]
    font_id = 3 + 2 * len(pages)
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for index, lines in enumerate(pages):
        content_id = page_ids[index] + 1
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode()
        )
        body = (
            "BT /F1 11 Tf 50 750 Td 14 TL "
            + " ".join(f"({_escape(line)}) Tj T*" for line in lines)
            + " ET"
        )
        stream = body.encode("latin-1")
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def make_encrypted_pdf() -> bytes:
    """A password-protected one-page PDF."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("secret-password")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


CV_LINES = [
    "Alex Example",
    "alex.example@mail.example | +49 151 2345 6789 | linkedin.com/in/alex-example",
    "Musterstrasse 12, 10115 Berlin",
    "Data Engineer at Acme Analytics, 2019 - 2024",
    "Built batch and streaming pipelines with Python, SQL and Airflow on AWS.",
    "Maintained PostgreSQL warehouses and Docker-based deployments on Kubernetes.",
    "Education: BSc Computer Science, Example University, 2018",
    "Languages: English (fluent), German (professional)",
    "Mentored two junior engineers and ran Scrum ceremonies for the data team.",
]


def make_cv_pdf(lines: list[str] | None = None) -> bytes:
    """A realistic synthetic one-page CV."""
    return make_pdf([lines or CV_LINES])
