"""Local, coordinate-aware extraction. Document content is data, never instructions."""

import hashlib
import io
import re
import unicodedata
import zipfile
from ..context_schemas import SourceLine


def clean(text):
    return re.sub(r"[ \t]+", " ", unicodedata.normalize("NFKC", text)).strip()


def source_lines(text, prefix="cv", page=1):
    lines = []
    for raw in text.splitlines():
        line = clean(raw)
        if not line:
            continue
        if prefix == "jd":
            for sentence in re.split(r"(?<=[.!?؛;])\s+", line):
                while len(sentence) > 240:
                    split = sentence.rfind(" ", 0, 221)
                    if split < 40:
                        split = 220
                    lines.append(sentence[:split])
                    sentence = sentence[split:].lstrip()
                if sentence:
                    lines.append(sentence)
        else:
            lines.append(line[:3000])
    return [
        SourceLine(source_id=f"{prefix}:p{page}:l{i + 1}", page=page, text=line)
        for i, line in enumerate(lines)
    ]


def redact(text):
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[contact removed]", text)

    def phone(match):
        value = match.group()
        return (
            value
            if re.fullmatch(r"(?:19|20)\d{2}\s*-\s*(?:19|20)\d{2}", value)
            else "[phone removed]"
        )

    text = re.sub(r"(?<!\w)\+?\d[\d ()-]{8,}\d(?!\w)", phone, text)
    return re.sub(r"https?://\S+", "[link retained locally]", text, flags=re.IGNORECASE)


def safe_sources(sources):
    out = []
    for index, line in enumerate(sources):
        if re.match(
            r"^(?:military service|date of birth|marital status|nationality|gender|الجنسية|الحالة الاجتماعية|تاريخ الميلاد)\s*[:：]",
            line.text,
            re.I,
        ):
            continue
        text = redact(line.text)
        if index < 5 and ("[contact removed]" in text or "[phone removed]" in text):
            continue
        if (
            line.source_id.startswith("cv:")
            and index < 2
            and not re.search(
                r"engineer|developer|analyst|مهندس|مطور|experience|summary|education",
                text,
                re.I,
            )
        ):
            continue
        out.append(line.model_copy(update={"text": text}))
    return out


def extract(data, suffix):
    sources = []
    links = []
    warnings = []
    pages = []
    removed = 0
    if suffix == ".pdf":
        import pymupdf

        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("Encrypted CV. Export an unlocked copy first.")
            if not 1 <= len(doc) <= 30:
                raise ValueError("CV must have 1–30 pages.")
            for page_no, page in enumerate(doc, 1):
                links.extend(
                    {"url": link["uri"], "page": page_no}
                    for link in page.get_links()
                    if link.get("uri", "").startswith(("https://", "http://"))
                )
                entries = []
                for block in page.get_text("rawdict", sort=True)["blocks"]:
                    for line in block.get("lines", []):
                        chars = []
                        seen = []
                        for span in line.get("spans", []):
                            for char in span.get("chars", []):
                                c = char["c"]
                                box = char["bbox"]
                                if any(
                                    c == old[0]
                                    and abs(box[0] - old[1]) < 0.8
                                    and abs(box[1] - old[2]) < 0.8
                                    for old in seen
                                ):
                                    removed += 1
                                    continue
                                seen.append((c, box[0], box[1]))
                                chars.append((box[0], c))
                        text = clean(
                            "".join(
                                c for _, c in sorted(chars, key=lambda item: item[0])
                            )
                        )
                        if not text:
                            continue
                        box = line["bbox"]
                        if any(
                            text == old[2]
                            and abs(box[0] - old[0]) < 1.5
                            and abs(box[1] - old[1]) < 1.5
                            for old in entries
                        ):
                            removed += 1
                            continue
                        entries.append((box[0], box[1], text))
                entries.sort(key=lambda item: (round(item[1] / 3), item[0]))
                text = "\n".join(item[2] for item in entries)
                if len(re.sub(r"\W", "", text)) < 25:
                    raise ValueError(
                        f"Page {page_no} has no reliable readable text. Local OCR is unavailable; upload a searchable PDF or a TXT/DOCX export."
                    )
                lines = source_lines(text, page=page_no)
                sources.extend(lines)
                pages.append(
                    {
                        "page": page_no,
                        "characters": len(text),
                        "lines": len(lines),
                        "quality": "readable",
                    }
                )
        parser = "PyMuPDF raw glyph coordinates + overlap deduplication"
    elif suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(x.file_size for x in archive.infolist()) > 20_000_000:
                raise ValueError("Expanded DOCX exceeds the 20 MB safety limit.")
        from docx import Document
        from docx.oxml.ns import qn
        from docx.table import Table
        from docx.text.paragraph import Paragraph

        document = Document(io.BytesIO(data))
        lines = []
        for element in document.element.body:
            if element.tag == qn("w:p"):
                lines.append(Paragraph(element, document).text)
            elif element.tag == qn("w:tbl"):
                lines.extend(
                    " | ".join(cell.text for cell in row.cells)
                    for row in Table(element, document).rows
                )
        text = "\n".join(lines)
        sources = source_lines(text)
        parser = "python-docx paragraphs and tables"
    elif suffix == ".txt":
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError(
                "TXT must be UTF-8 encoded. Export as UTF-8 and retry."
            ) from None
        sources = source_lines(text)
        parser = "UTF-8 text"
    else:
        raise ValueError("Use a PDF, DOCX or TXT CV.")
    if not sources or len("".join(x.text for x in sources)) < 10:
        raise ValueError(
            "No meaningful readable CV text was found. Upload a searchable document or paste a text export."
        )
    if not pages:
        pages = [
            {
                "page": 1,
                "characters": len(text),
                "lines": len(sources),
                "quality": "readable",
            }
        ]
    links.extend(
        {"url": url.rstrip(".,);]"), "page": line.page}
        for line in sources
        for url in re.findall(r"https?://\S+", line.text)
    )
    links = list({(item["url"], item["page"]): item for item in links}.values())[:100]
    selected = []
    size = 0
    truncated = False
    for line in sources:
        remaining = 18_000 - size
        if len(line.text) > remaining:
            truncated = True
            if remaining > 30:
                selected.append(line.model_copy(update={"text": line.text[:remaining]}))
            break
        selected.append(line)
        size += len(line.text) + 1
    if truncated:
        warnings.append(
            "CV text exceeded 18,000 characters and was truncated. Review the extracted sources before continuing."
        )
    if removed:
        warnings.append(f"Removed {removed} overlapping duplicate glyphs or lines.")
    return {
        "text": "\n".join(x.text for x in selected),
        "sources": [x.model_dump() for x in selected],
        "pages": pages,
        "parser": parser,
        "warnings": warnings,
        "truncated": truncated,
        "retained_file": False,
        "local_metadata": {
            "candidate_heading": selected[0].text
            if selected and len(selected[0].text.split()) <= 6
            else None,
            "heading_requires_confirmation": True,
            "professional_links": links,
            "privacy": "Local review only; not automatically included in model context.",
        },
        "sha256": hashlib.sha256(data).hexdigest(),
    }
