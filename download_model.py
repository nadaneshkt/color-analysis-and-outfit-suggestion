import requests

url = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
filename = "face_landmarker.task"

print(f"Downloading {filename}...")
response = requests.get(url)
with open(filename, "wb") as f:
    f.write(response.content)
print("Download complete!")
