"""ML inference service.
Loads ml/models/model.pt (a MobileNetV2 state_dict) and labels.json.
If they do not exist, it runs in MOCK mode with random predictions.
"""
import io, json, os, random
from fastapi import FastAPI, File, UploadFile, HTTPException
from PIL import Image

MODEL_PATH = os.getenv("MODEL_PATH", "/app/models/model.pt")
LABELS_PATH = os.getenv("LABELS_PATH", "/app/models/labels.json")
DEFAULT_LABELS = ["dog", "cat", "horse", "spider", "butterfly",
                  "chicken", "sheep", "cow", "squirrel", "elephant"]

app = FastAPI(title="ML service")
model = None
labels = DEFAULT_LABELS
mode = "mock"
transform = None

def load():
    global model, labels, mode, transform
    if os.path.exists(LABELS_PATH):
        labels = json.load(open(LABELS_PATH))
    if os.path.exists(MODEL_PATH):
        import torch, torch.nn as nn
        from torchvision import models, transforms
        net = models.mobilenet_v2(weights=None)
        net.classifier[1] = nn.Linear(net.last_channel, len(labels))
        net.load_state_dict(torch.load(MODEL_PATH, map_location="cpu"))
        net.eval()
        model = net
        transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])
        mode = "real"

load()

@app.get("/health")
def health():
    return {"status": "ok", "mode": mode, "classes": len(labels)}

@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    try:
        img = Image.open(io.BytesIO(await file.read())).convert("RGB")
    except Exception:
        raise HTTPException(400, "Invalid image")
    if mode == "mock":
        scores = [random.random() for _ in labels]
        total = sum(scores)
        probs = [s / total for s in scores]
    else:
        import torch
        with torch.no_grad():
            out = model(transform(img).unsqueeze(0))
            probs = torch.softmax(out, dim=1)[0].tolist()
    top = sorted(zip(labels, probs), key=lambda x: -x[1])[:3]
    return {"mode": mode,
            "predictions": [{"species": s, "confidence": round(p, 4)} for s, p in top]}
