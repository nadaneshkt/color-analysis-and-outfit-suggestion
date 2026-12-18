import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np

def extract_forehead_hex(image_path):
    # DEBUG: confirm image loads
    img = cv2.imread(r"C:\Users\HP\new project\testpic.jpeg")
    if img is None:
        print("ERROR: Image not found at path")
        return None
    
    print(f"Image loaded: {img.shape}")  # Should print height, width, channels
    
    # Resize if image is too large (MediaPipe struggles with very large images)
    h, w = img.shape[:2]
    if w > 1000:
        scale = 1000 / w
        img = cv2.resize(img, (1000, int(h * scale)))
        print(f"Resized to: {img.shape}")
    
    h, w = img.shape[:2]
    rgb_frame = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    
    # Save a copy to confirm correct image is loading
    cv2.imwrite("debug_loaded.jpg", img)
    print("Saved debug_loaded.jpg — check this file to confirm correct image")
    
    base_options = python.BaseOptions(model_asset_path='face_landmarker.task')
    options = vision.FaceLandmarkerOptions(
        base_options=base_options,
        num_faces=1,
        min_face_detection_confidence=0.3,  # Lower threshold
        min_face_presence_confidence=0.3
    )
    
    with vision.FaceLandmarker.create_from_options(options) as landmarker:
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        detection_result = landmarker.detect(mp_image)
        
        print(f"Faces detected: {len(detection_result.face_landmarks)}")
        
        if not detection_result.face_landmarks:
            print("ERROR: No face detected")
            return None
            
        landmarks = detection_result.face_landmarks[0]
        forehead_points = [10, 67, 69, 104, 108, 151]
        pixels = []
        
        for idx in forehead_points:
            lm = landmarks[idx]
            x, y = int(lm.x * w), int(lm.y * h)
            region = rgb_frame[max(0,y-2):y+3, max(0,x-2):x+3]
            pixels.extend(region.reshape(-1, 3).tolist())
        
        avg = [int(sum(c)/len(pixels)) for c in zip(*pixels)]
        hex_color = '#{:02X}{:02X}{:02X}'.format(avg[0], avg[1], avg[2])
        return hex_color

# Use the new project folder path, not OneDrive
result = extract_forehead_hex(r"C:\Users\HP\new project\project.jpg")
print(f"Forehead hex: {result}")