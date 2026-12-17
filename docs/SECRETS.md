Place the Firebase service account JSON here as `fcm-service-account.json`.

It is a real credential — anyone holding it can send a notification to every
device registered to the Firebase project. The parent .gitignore excludes
*service-account*.json and *firebase-adminsdk*.json, so the file will not be
committed; this directory exists only because docker-compose bind-mounts it
read-only at /run/secrets.

See docs/NOTIFICATIONS.md for how to generate one.

## `ca/` — extra root certificates (HTTPS inspection)

If antivirus HTTPS scanning (Avast, Kaspersky) or a company proxy re-signs
HTTPS traffic, the containers cannot reach OpenAI or Firebase
(`CERTIFICATE_VERIFY_FAILED`). Export that inspecting root certificate as PEM
and place it in `secrets/ca/` (for example `secrets/ca/avast.pem`). On start the
backend adds it to its trust bundle (`app/core/extra_ca.py`). It only adds
trust for roots you put here; verification stays on.
