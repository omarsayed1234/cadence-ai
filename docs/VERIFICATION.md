# Publication verification

Version: **v0.1.0-alpha** · Status: **Work in Progress**.

Publication checks are performed without new live LLM requests. The application source and UI are preserved; only release-version metadata changes in application/package files.

## Checks

Local publication checks passed: **116 backend tests, 9 frontend unit tests, 5 Chrome browser tests, TypeScript and a production build**. No additional live LLM calls were made. The production build ran in an isolated source-identical scratch copy using the existing locked dependencies; the original app supplied the byte-identical UI for browser checks.

Current publication results are recorded in [publication-verification.json](publication-verification.json). The check set is:

```bash
python -m pytest backend/tests -q
cd frontend
npm test
npx tsc --noEmit
npm run build
npm run test:e2e
cd ..
python scripts/security_scan.py
python scripts/publication_audit.py
```

For browser tests, start the backend and built frontend on ports 8000/3000. The default local configuration uses installed Chrome. To use Playwright Chromium, install it with `npx playwright install chromium` and set `PLAYWRIGHT_CHANNEL=chromium`. Linux environments need browser system dependencies and suitable Unicode fonts. CI explicitly installs Chrome to match the successful local browser baseline. Initial Linux Chromium and Chrome runs exposed a race in the test harness: it filled the next answer before the prior submission completed and the editor reset. The test now waits for the question heading to change and the editor to clear, and adds a 100 ms answer-request delay to exercise the race deterministically. All five cases remain required; no application feature or UI was changed.

The existing browser suite uses synthetic demo responses, fake media and mocked browser recognition, and produces ignored exports/screenshots. These tests exercise UI flows, not actual physical hardware or live model quality. The release does not include their generated interview exports or raw machine-specific logs.

## Historical live scope

Earlier explicitly authorized Gemini 3.5 testing validated a real CV profile, controlled English generation, answer-dependent follow-ups, three controlled answer evaluations, two additional role descriptions and an Arabic question. Repeated HTTP 503 responses prevented full completion. This is historical partial verification, not a claim that all model paths or all brief scenarios passed. Private source documents, live interview snapshots and request evidence are excluded from this publication.

## Source and history audit

The publication copy is built from an explicit source/test/config allowlist. Its history begins afresh and does not import local private evidence or original staging objects. The original workspace history and objects are scanned locally before upload; the final publication history is scanned again. Pattern findings report locations/types only, never matched credential values. Included screenshots are individually reviewed for private data.

No new security audit, broad accuracy calibration, fresh container verification or physical-device testing is claimed. See KNOWN_LIMITATIONS.md.
