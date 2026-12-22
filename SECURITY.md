# Privacy and security

This alpha is intended for local portfolio review. Keep frontend/API ports on loopback and avoid deploying it as an untrusted multi-user service.

## Data boundaries

- CV uploads are extracted locally and temporary files are cleaned up. Reviewed context requires explicit consent before remote model processing.
- Session content and keys are stored in temporary backend memory; keys are excluded from exports. Environment defaults remain in your ignored local `.env` until you remove them.
- No login, durable database, long-term candidate record or public model dataset is provided.
- Optional camera frames are handled by the local backend. Expression estimates do not affect answer scores.
- Browser speech services can have their own remote processing/retention policies; local Whisper is an optional distinct adapter.
- Provider requests use endpoint validation and pinned public DNS resolution. HTTPS is required remotely, redirects/environment proxies are disabled, and loopback requires explicit opt-in. These controls do not replace a deployment security assessment.

## Before sharing

Never commit `.env`, API keys, CVs, session tokens, interview exports, recordings, private test evidence, model weights or application logs. The root ignore rules exclude these common artifacts. Read screenshots manually before publishing; automated text scans cannot inspect every pixel.

Run `python scripts/security_scan.py` and `python scripts/publication_audit.py`. The latter scans the tracked/eligible source and all available local Git objects for credential patterns without printing matched values. Pattern scans are evidence, not a guarantee of absence.

## Reporting a concern

Do not paste credentials, personal documents or private session data into public issues. Send a redacted description through an existing private contact with the developer where available. Rotate an exposed credential with its issuer rather than relying on history removal alone.
