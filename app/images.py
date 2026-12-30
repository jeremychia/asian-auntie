"""Turn an uploaded picture into an upright, shrunk jpeg."""

from io import BytesIO

from PIL import Image, ImageOps


def upright_image(image_bytes: bytes, max_side: int) -> Image.Image:
    """Raise PIL.UnidentifiedImageError when the bytes are not a picture."""
    image = ImageOps.exif_transpose(Image.open(BytesIO(image_bytes)))
    if image.mode != "RGB":
        image = image.convert("RGB")
    image.thumbnail((max_side, max_side), Image.LANCZOS)
    return image


def jpeg_bytes(image: Image.Image, quality: int) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()
