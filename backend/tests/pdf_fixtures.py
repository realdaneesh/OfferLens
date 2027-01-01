from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
)


def sample_pdf(text: str = "", *, scanned: bool = False, pages: int = 1, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if scanned:
        image = DecodedStreamObject()
        image.set_data(bytes([220, 205, 170]) * 12)
        image.update({
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(4),
            NameObject("/Height"): NumberObject(3),
            NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Scan"): writer._add_object(image)})
        })
        description = b"q 400 0 0 300 40 40 cm /Scan Do Q"
    else:
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
        })
        lines = []
        for line in text.splitlines():
            escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            lines.append(f"({escaped}) Tj T*")
        description = ("BT /F1 12 Tf 16 TL 40 750 Td " + " ".join(lines) + " ET").encode("ascii")
    contents = DecodedStreamObject()
    contents.set_data(description)
    page[NameObject("/Contents")] = writer._add_object(contents)
    for _ in range(pages - 1):
        writer.add_blank_page(width=612, height=792)
    if encrypted:
        writer.encrypt("fixture-password")

    with BytesIO() as output:
        writer.write(output)
        return output.getvalue()
