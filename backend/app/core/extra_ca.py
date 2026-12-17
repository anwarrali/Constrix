from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DIRECTORY = "/run/secrets/ca"
BEGIN = "-----BEGIN CERTIFICATE-----"


def trust_extra_certificates(directory: str | None = None) -> str | None:
    folder = Path(directory or os.getenv("EXTRA_CA_CERTS_DIR", DEFAULT_DIRECTORY))
    if not folder.is_dir():
        return None
    extras = []
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() not in {".pem", ".crt"} or not path.is_file():
            continue
        text = path.read_text(encoding="ascii", errors="ignore")
        if BEGIN not in text:
            logger.warning("Ignoring %s: not a PEM certificate", path.name)
            continue
        extras.append(text.strip())
    if not extras:
        return None
    import certifi

    bundle = Path(tempfile.gettempdir()) / "constrix-ca-bundle.pem"
    bundle.write_text(
        Path(certifi.where()).read_text(encoding="ascii") + "\n" + "\n".join(extras) + "\n",
        encoding="ascii",
    )
    os.environ["SSL_CERT_FILE"] = str(bundle)
    os.environ["REQUESTS_CA_BUNDLE"] = str(bundle)
    logger.info("Trusting %d extra root certificate(s) from %s", len(extras), folder)
    return str(bundle)
