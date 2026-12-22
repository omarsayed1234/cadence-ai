"""Optional on-device inference. No frame is ever passed to an LLM."""

import os, pathlib, hashlib, time, threading

EXPECTED_SHA = "31b756c2bc9292a8b220182257946280d2189969f9134dfd07422e562ccd044a"
LABELS = ["anger", "contempt", "disgust", "fear", "happy", "neutral", "sad", "surprise"]


class Vision:
    def __init__(self):
        self.model = None
        self.lock = threading.Lock()
        self.error = None

    def status(self):
        path = pathlib.Path(
            os.getenv("EXPRESSION_MODEL_PATH", "models/expression-yolo11n.pt")
        )
        return {
            "available": self.model is not None,
            "configured": path.is_file(),
            "enabled": os.getenv("ENABLE_EXPRESSION_MODEL") == "true",
            "message": self.error
            or "Local checkpoint requires explicit enablement after provenance review. No accuracy has been independently verified.",
            "device": os.getenv("VISION_DEVICE", "cpu"),
        }

    def load(self):
        if self.model is not None:
            return
        if os.getenv("ENABLE_EXPRESSION_MODEL") != "true":
            raise ValueError(
                "Expression model disabled. Review provenance and enable it explicitly."
            )
        path = pathlib.Path(
            os.getenv("EXPRESSION_MODEL_PATH", "models/expression-yolo11n.pt")
        )
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != EXPECTED_SHA
        ):
            raise ValueError(
                "Checkpoint missing or SHA-256 does not match the inspected artifact."
            )
        # Restricted weights-only loading with a closed list of reviewed framework types.
        import torch, collections, builtins
        from ultralytics import YOLO
        from ultralytics.nn import tasks, modules
        from ultralytics.nn.modules import block, conv, head
        from torchvision import transforms
        from torchvision.transforms.functional import InterpolationMode

        allowed = [
            collections.OrderedDict,
            builtins.set,
            tasks.ClassificationModel,
            InterpolationMode,
            transforms.Compose,
            transforms.Resize,
            transforms.CenterCrop,
            transforms.ToTensor,
            transforms.Normalize,
        ]
        allowed += [conv.Conv, head.Classify] + [
            getattr(block, n)
            for n in ["C3k2", "C3k", "Bottleneck", "C2PSA", "PSABlock", "Attention"]
        ]
        allowed += [
            getattr(torch.nn, n)
            for n in [
                "Sequential",
                "ModuleList",
                "Conv2d",
                "BatchNorm2d",
                "SiLU",
                "AdaptiveAvgPool2d",
                "Dropout",
                "Linear",
                "Identity",
            ]
        ]
        with torch.serialization.safe_globals(allowed):
            ckpt = torch.load(path, map_location="cpu", weights_only=True)
        network = ckpt["model"].float().eval()
        if [network.names[i] for i in range(8)] != LABELS:
            raise ValueError("Unexpected model label mapping.")
        model = YOLO("yolo11n-cls.yaml", task="classify")
        model.model = network
        model.task = "classify"
        model.overrides = {"task": "classify", "imgsz": 224}
        import cv2

        self.detector = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.model = model

    def predict(self, data, previous=None):
        import cv2, numpy as np

        with self.lock:
            self.load()
            from PIL import Image
            import io

            with Image.open(io.BytesIO(data)) as image:
                if image.width > 1920 or image.height > 1080:
                    raise ValueError("Frame dimensions exceed the limit")
                image.verify()
            frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None or frame.shape[0] > 1080 or frame.shape[1] > 1920:
                raise ValueError("Invalid or oversized image")
            faces = self.detector.detectMultiScale(
                cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                scaleFactor=1.1,
                minNeighbors=5,
                minSize=(60, 60),
            )
            if len(faces) != 1:
                return {
                    "state": "no_face" if len(faces) == 0 else "multiple_faces",
                    "probabilities": None,
                }
            x, y, w, h = faces[0]
            start = time.perf_counter()
            out = self.model.predict(
                frame[y : y + h, x : x + w],
                imgsz=224,
                device=os.getenv("VISION_DEVICE", "cpu"),
                verbose=False,
            )[0]
            probs = out.probs.data.cpu().numpy()
            smoothed = (
                probs if previous is None else 0.4 * probs + 0.6 * np.array(previous)
            )
            i = int(smoothed.argmax())
            confidence = float(smoothed[i])
            return {
                "state": "valid"
                if confidence >= float(os.getenv("VISION_CONFIDENCE", "0.6"))
                else "low_confidence",
                "label": LABELS[i],
                "confidence": confidence,
                "probabilities": smoothed.tolist(),
                "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            }


VISION = Vision()
