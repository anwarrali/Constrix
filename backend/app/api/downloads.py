from __future__ import annotations

import re
from urllib.parse import quote

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.services.private_storage import private_storage

_HEADER_UNSAFE = re.compile(r'[\\"\r\n]')
DOWNLOAD_CHUNK_BYTES = 64 * 1024


def attachment_headers(filename: str, size: int | None) -> dict[str, str]:
    safe = _HEADER_UNSAFE.sub("_", filename).strip() or "download"
    ascii_name = safe.encode("ascii", "ignore").decode("ascii").strip() or "download"
    quoted = quote(safe, safe="")
    disposition = f'attachment; filename="{ascii_name}"'
    if quoted != ascii_name:
        disposition += f"; filename*=utf-8''{quoted}"
    headers = {"Content-Disposition": disposition}
    if size is not None:
        headers["Content-Length"] = str(size)
    return headers


def stored_file_response(storage_key: str, *, filename: str,
                         media_type: str) -> StreamingResponse:
    try:
        handle = private_storage.open(storage_key)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Stored file is unavailable") from exc

    def stream():
        try:
            while chunk := handle.read(DOWNLOAD_CHUNK_BYTES):
                yield chunk
        finally:
            handle.close()

    return StreamingResponse(
        stream(), media_type=media_type,
        headers=attachment_headers(filename, private_storage.size(storage_key)),
    )
