"""
Attachment intake: whitelist by content (magic bytes, not the filename or the
client's Content-Type), 5 MB limit, active-content check for PDFs, ClamAV
scan, image re-encoding to WebP (max 1600 px, strips metadata and any payload
hidden in the original), AES-256-GCM encryption, per-district quota.
"""
import io
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.db.models import Sum
from PIL import Image, UnidentifiedImageError

from apps.common import crypto, storage

from .models import Attachment

ALLOWED = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}
PDF_ACTIVE_CONTENT = re.compile(rb"/(JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA)(?![A-Za-z])")
Image.MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard


class AttachmentError(ValueError):
    pass


def sniff(data: bytes):
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def clamav_scan(data: bytes):
    """Scan with clamd INSTREAM. Raises AttachmentError if infected or scanner unavailable."""
    if not settings.CLAMAV_ENABLED:
        return
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=30) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 64 * 1024):
                chunk = data[i:i + 64 * 1024]
                s.sendall(struct.pack("!I", len(chunk)) + chunk)
            s.sendall(struct.pack("!I", 0))
            reply = s.recv(4096).decode(errors="replace").strip("\0\n ")
    except OSError as exc:
        # Fail closed: no scan, no upload.
        raise AttachmentError("Virus scanner unavailable; try again later.") from exc
    if not reply.endswith("OK"):
        raise AttachmentError("File rejected by virus scanner.")


def _compress_image(data: bytes) -> bytes:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AttachmentError("Invalid image file.") from exc
    img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
    img.thumbnail((settings.IMAGE_MAX_DIMENSION, settings.IMAGE_MAX_DIMENSION))
    out = io.BytesIO()
    img.save(out, "WEBP", quality=78, method=6)
    return out.getvalue()


def _compress_pdf(data: bytes) -> bytes:
    gs = shutil.which("gs")
    if not gs:
        return data
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.pdf"), Path(tmp, "out.pdf")
        src.write_bytes(data)
        try:
            subprocess.run([gs, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pdfwrite",
                            "-dPDFSETTINGS=/ebook", f"-sOutputFile={dst}", str(src)],
                           check=True, timeout=60, capture_output=True)
        except (subprocess.SubprocessError, OSError):
            return data
        out = dst.read_bytes()
        return out if 0 < len(out) < len(data) else data


def district_usage_bytes(district_id) -> int:
    return Attachment.objects.filter(district_id=district_id).aggregate(s=Sum("size_bytes"))["s"] or 0


def process_upload(upload, district, user):
    """Validate and transform an uploaded file. Returns kwargs for Attachment (without submission)."""
    if upload.size > settings.MAX_UPLOAD_BYTES:
        raise AttachmentError("File exceeds 5 MB.")
    data = upload.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise AttachmentError("File exceeds 5 MB.")
    kind = sniff(data)
    if kind is None:
        raise AttachmentError("Only PDF, JPG and PNG files are allowed.")
    if kind == "pdf" and PDF_ACTIVE_CONTENT.search(data):
        raise AttachmentError("PDF contains active content (scripts/embedded files) and was rejected.")
    clamav_scan(data)

    if kind == "pdf":
        stored, ctype, ext = _compress_pdf(data), "application/pdf", "pdf"
    else:
        stored, ctype, ext = _compress_image(data), "image/webp", "webp"

    quota = district.attachment_quota_mb * 1024 * 1024
    used = district_usage_bytes(district.id)
    if used + len(stored) > quota:
        raise AttachmentError("District attachment quota exceeded. Contact the System Administrator.")

    key = f"d{district.number}/{uuid.uuid4().hex}.{ext}"
    storage.put_encrypted(settings.S3_BUCKET_ATTACHMENTS, key, stored)
    name = Path(upload.name or f"attachment.{ext}").name[:150]
    return {
        "district": district,
        "original_name": name,
        "content_type": ctype,
        "size_bytes": len(stored),
        "original_size_bytes": len(data),
        "storage_key": key,
        "sha256": crypto.sha256_hex(stored),
        "uploaded_by": user,
    }, (used + len(stored)) / quota * 100
