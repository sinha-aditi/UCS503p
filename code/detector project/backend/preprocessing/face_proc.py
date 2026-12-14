import cv2
import numpy as np

# Pre-trained Haar Cascade for frontal face detection
face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
)


def preprocess_face(image_input, target_size=(48, 48)):
    """
    Preprocess a facial image for the facial CNN.
    Accepts a file path, image bytes, or a numpy array (BGR).
    Returns an array of shape (1, 48, 48, 1).
    """
    if isinstance(image_input, str):
        img = cv2.imread(image_input)
    elif isinstance(image_input, bytes):
        nparr = np.frombuffer(image_input, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    elif isinstance(image_input, np.ndarray):
        img = image_input
    else:
        raise ValueError("Unsupported image input format.")

    if img is None:
        raise ValueError("Could not decode image.")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    faces = face_cascade.detectMultiScale(
        gray, scaleFactor=1.3, minNeighbors=5, minSize=(30, 30)
    )

    if len(faces) == 0:
        face_roi = gray   # no face found: fall back to the whole frame
    else:
        x, y, w, h = max(faces, key=lambda b: b[2] * b[3])   # largest face
        face_roi = gray[y:y + h, x:x + w]

    resized = cv2.resize(face_roi, target_size, interpolation=cv2.INTER_AREA)
    normalized = resized.astype('float32') / 255.0
    return np.expand_dims(normalized, axis=(0, -1))
