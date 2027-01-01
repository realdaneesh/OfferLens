from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pypdf import PdfReader, PdfWriter

from tests.pdf_fixtures import sample_pdf

OFFER_LINES = (
    "INTERNSHIP OFFER",
    "Company: Cedar Research",
    "Job Title: Research Intern",
    "Employment Type: Internship",
    "Stipend: INR 24,000 per month",
    "Duration: 6 months",
    "Please confirm the joining date.",
)


def offer_image(*, poor: bool = False) -> Image.Image:
    image = Image.new("RGB", (1500, 980), "#f6eee0")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=48)
    for row, line in enumerate(OFFER_LINES):
        draw.text((95, 95 + row * 91), line, fill="#37342c" if poor else "#1b1814", font=font)
    if poor:
        image = image.resize((430, 281), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(1.0))
    return image


def encode_image(image: Image.Image, kind: str = "PNG") -> bytes:
    with BytesIO() as output:
        image.save(output, format=kind)
        return output.getvalue()


def scan_pdf(*, mixed: bool = False) -> bytes:
    with offer_image() as image:
        scan = encode_image(image, "PDF")
    if not mixed:
        return scan

    writer = PdfWriter()
    writer.append(PdfReader(BytesIO(sample_pdf("Company: Cedar Research\nJob Title: Research Intern"))))
    writer.append(PdfReader(BytesIO(scan)))
    with BytesIO() as output:
        writer.write(output)
        return output.getvalue()
