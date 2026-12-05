"""Pictures: a fingerprint to find the same picture from another site, size, thumbnails.

The fingerprint is a difference hash: the picture shrunk to 9x8 grey pixels,
one bit per pair of neighbours. Recompressing or rescaling a picture -- what
every site does to an upload -- changes a few bits at most; a different
picture changes about half of them.
"""
import io
import logging

from PIL import Image, ImageOps

log = logging.getLogger(__name__)
SIMILAR = 5        # bits two fingerprints may differ in and still be one picture


def info(path):
    """(fingerprint, width, height) of a picture; (None, None, None) for anything else."""
    try:
        with Image.open(path) as img:
            width, height = img.size
            img.draft("L", (64, 64))            # JPEG: decode small, much faster
            return _dhash(img), width, height
    except Exception:                          # video, audio, a format Pillow lacks
        return None, None, None


def _dhash(img):
    small = img.convert("L").resize((9, 8), Image.LANCZOS)
    px = list(small.getdata())
    bits = 0
    for row in range(8):
        for col in range(8):
            bits = (bits << 1) | (px[row * 9 + col] > px[row * 9 + col + 1])
    return "%016x" % bits


def distance(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def picture_hash(data):
    """The difference hash of a profile picture (JPEG bytes), or None -- also for a picture that says nothing: one colour or a plain
    gradient hashes to (nearly) all zeros or all ones, and every such picture would look like every other (`sameAvatar` in app.js
    and follows._Twins skip them too)."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            h = _dhash(img)
    except Exception:
        return None
    return h if 6 <= bin(int(h, 16)).count("1") <= 58 else None


def animated(data):
    """Whether an image file has more than one frame (an animated WebP, APNG or GIF)."""
    try:
        with Image.open(io.BytesIO(data)) as img:
            return bool(getattr(img, "is_animated", False))
    except Exception:
        return False


def preview(src, size=480):
    """A downloaded picture made small, in memory, for a card: the card shows the
    downloads themselves, and no second copy of any picture is written anywhere."""
    with Image.open(src) as img:
        img.draft("RGB", (size, size))           # JPEG: decode at a fraction of the size
        img = ImageOps.exif_transpose(img)
        img.thumbnail((size, size))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        out = io.BytesIO()
        img.save(out, "JPEG", quality=85)
        return out.getvalue()


def site_icon(src, size=64):
    """A website's icon (favicon.ico, a PNG), as PNG bytes in memory with its transparency: scaled to fit size, kept square-framed."""
    with Image.open(src) as img:
        img.load()
        img = img.convert("RGBA")
        img.thumbnail((size, size), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()


def avatar(src, size=128):
    """A square profile picture, as JPEG bytes in memory: the middle of the source, scaled to size."""
    with Image.open(src) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img = ImageOps.fit(img, (size, size), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=88)
        return out.getvalue()
