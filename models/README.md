# Optional local models

No model weights, private datasets, original checkpoints or speech models are included in this portfolio repository. The default demo and text workflow do not require them.

The existing expression adapter expects a specific compatible checkpoint verified by a built-in hash and a restricted loader. Its original private weights are not redistributed and there is no automatic download. Keep `ENABLE_EXPRESSION_MODEL=false` unless you independently hold the correct authorized artifact and have reviewed its provenance, dependency terms and limitations. The original training-data rights and accuracy are not established here.

Local Whisper is a separate optional feature. Install `backend/requirements-speech.txt` and configure `WHISPER_MODEL_PATH` to a complete, already installed compatible CTranslate2 model directory. Check the model's own license. Browser speech recognition can be used when supported, subject to the browser's service/privacy behavior.

For optional expression dependencies see `backend/requirements-vision.txt`; those packages and their licenses are not evidence that a model artifact may be redistributed. No emotion, personality or hiring-validity claim is made.
