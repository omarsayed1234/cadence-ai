# Cadence v0.1.0-alpha

**Work in Progress · Temporary portfolio release**

Developed by **Omar Sayed Aly**.

This alpha publishes the existing Cadence interview-practice application and UI: reviewed CV/JD context, configurable providers, adaptive follow-ups, evidence-based coaching, optional browser media and PDF/JSON/transcript exports. A synthetic demo runs without an API key.

The repository includes installation instructions, real screenshots, architecture, roadmap, limitations and automated verification. Private documents, interview exports, logs, credentials, generated builds and model weights are excluded.

This is not a production-ready or fully live-verified release. Earlier Gemini 3.5 service failures left live acceptance partial; physical camera/microphone checks remain pending. No additional live model calls were made for publication. Sessions are temporary and the app is intended for local use.

No blanket open-source license is granted; see LICENSING.md for provenance and dependency obligations.

Publication testing note: initial Linux CI runs exposed a race in the automated test between submission and the next question. The harness now waits for question transitions and the editor reset, with a controlled request delay. All five browser cases remain required. No application feature or UI was changed. Physical-device and broader browser verification remain limited.
