import json
import math
from pathlib import Path

from database import SessionLocal
from models import Camera

BASE_DIR = Path(__file__).resolve().parent
ZONE_FOLDER = BASE_DIR / "zones"


def _load_local_zones(camera_id):
    path = ZONE_FOLDER / f"camera_{camera_id}.json"

    if not path.exists():
        return []

    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data.get("zones", [])
    except (json.JSONDecodeError, OSError) as error:
        print(f"Erreur chargement zones locales : {error}")
        return []


def load_camera_zones(camera_id):
    """Charge les zones depuis PostgreSQL, source de vérité."""
    db = SessionLocal()

    try:
        camera = db.query(Camera).filter(Camera.id == camera_id).first()

        if camera is None:
            return []

        zones = json.loads(camera.zones_json or "[]")

        if not isinstance(zones, list):
            print(f"Zones invalides pour la caméra {camera_id}")
            return []

        return zones

    except Exception as error:
        print(f"Erreur chargement zones PostgreSQL caméra {camera_id} : {error}")
        return []

    finally:
        db.close()


def zone_to_points(zone, frame_width, frame_height):
    """Convertit une zone en coordonnées pixels pour OpenCV."""
    if not isinstance(zone, dict) or frame_width <= 0 or frame_height <= 0:
        return []

    try:
        if zone.get("type") == "rectangle":
            x = float(zone["x"])
            y = float(zone["y"])
            width = float(zone["width"])
            height = float(zone["height"])

            values = [x, y, width, height]
            if not all(math.isfinite(value) for value in values):
                return []
            if width <= 0 or height <= 0:
                return []

            return [
                [round(x * frame_width), round(y * frame_height)],
                [round((x + width) * frame_width), round(y * frame_height)],
                [round((x + width) * frame_width), round((y + height) * frame_height)],
                [round(x * frame_width), round((y + height) * frame_height)],
            ]

        points = zone.get("points", [])
        if not isinstance(points, list) or len(points) < 3:
            return []

        converted = []
        for point in points:
            if not isinstance(point, (list, tuple)) or len(point) < 2:
                return []

            x, y = float(point[0]), float(point[1])
            if not math.isfinite(x) or not math.isfinite(y):
                return []

            if zone.get("coordinate_system") == "normalized":
                x *= frame_width
                y *= frame_height

            converted.append([round(x), round(y)])

        return converted

    except (KeyError, TypeError, ValueError, OverflowError):
        return []
