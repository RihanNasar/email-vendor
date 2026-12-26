from pathlib import PurePath
from typing import Optional
from urllib.parse import quote

from fastapi import HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import file_url
from app.domain import schemas as s
from app.domain.models import File

# Types a browser may show in place. Everything else, above all HTML and SVG, is download only:
# those can carry scripts, and anyone can email us a file.
INLINE_TYPES = {
    *("application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp", "text/plain"),
    *("audio/ogg", "audio/mpeg", "audio/mp4", "audio/aac", "audio/amr"),
}


def store(db: Session, *, filename: str, data: bytes, content_type: str, source: str, **links) -> File:
    row = File(
        filename=PurePath(filename or "file").name[:500],
        data=data,
        size=len(data),
        content_type=(content_type or "application/octet-stream")[:255],
        source=source,
        **links,
    )
    db.add(row)
    db.flush()
    return row


def store_upload(db: Session, upload: UploadFile, *, source: str, **links) -> File:
    limit = settings.max_upload_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Files can be up to {settings.max_upload_mb} MB")
    if not data:
        raise HTTPException(400, "That file is empty")
    return store(
        db,
        filename=upload.filename or "file",
        data=data,
        content_type=upload.content_type or "",
        source=source,
        **links,
    )


def to_out(db: Session, row: Optional[File]) -> Optional[s.FileOut]:
    if row is None:
        return None
    out = s.FileOut.model_validate(row)
    out.url = file_url(db, row.id)
    return out


def load(db: Session, row: File) -> Optional[bytes]:
    """The bytes. Files from v1 were never stored, so they are fetched from the mailbox once and kept."""
    if row.data is None and row.message_id:
        from app.mail.transport import fetch_attachment

        row.data = fetch_attachment(db, row)
        if row.data is not None:
            row.size = len(row.data)
            db.commit()
    return row.data


def response(db: Session, row: File, *, download: bool = False) -> Response:
    data = load(db, row)
    if data is None:
        raise HTTPException(404, "This file is no longer in the mailbox")
    inline = row.content_type in INLINE_TYPES and not download
    return Response(
        data,
        media_type=row.content_type if inline else "application/octet-stream",
        headers={
            "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{quote(row.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox"
            if row.content_type != "application/pdf"
            else "default-src 'none'; object-src 'self'; plugin-types application/pdf",
            "Cache-Control": "private, max-age=3600",
        },
    )
