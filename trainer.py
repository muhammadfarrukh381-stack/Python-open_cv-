# trainer.py (standalone) - trains LBPH from dataset/
import os, cv2, numpy as np
from PIL import Image
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATASET_DIR = os.path.join(BASE_DIR, "dataset")
TRAINER_DIR = os.path.join(BASE_DIR, "trainer")
TRAINER_FILE = os.path.join(TRAINER_DIR, "trainer.yml")
os.makedirs(TRAINER_DIR, exist_ok=True)
detector = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
faces = []
ids = []
for root, _, files in os.walk(DATASET_DIR):
    for f in files:
        if f.lower().endswith(('.png','.jpg','.jpeg')):
            path = os.path.join(root, f)
            pil = Image.open(path).convert('L')
            img_np = np.array(pil, 'uint8')
            id_str = os.path.basename(root).split('_')[0]
            try:
                id_int = int(id_str)
            except:
                continue
            detected = detector.detectMultiScale(img_np)
            for (x,y,w,h) in detected:
                faces.append(img_np[y:y+h, x:x+w])
                ids.append(id_int)
if len(faces)==0:
    print("No faces found in dataset/")
    exit()
recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.train(faces, np.array(ids))
recognizer.save(TRAINER_FILE)
print("Training complete. Saved to", TRAINER_FILE)
