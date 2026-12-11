import os
import json
from pathlib import Path
from getpass import getpass
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from database import engine
import models

load_dotenv(Path(".env"), override=False)

CAMERA_ID = 1
OLD_IP = "192.168.1.65"
NEW_IP = "192.168.1.64"

if os.getenv("VIDA_MODE", "LOCAL").upper() != "LOCAL":
    raise SystemExit("Mode VIDA différent de LOCAL. Arrêt.")

with Session(engine) as session:
    camera = session.get(models.Camera, CAMERA_ID)

    if camera is None:
        raise SystemExit("Caméra introuvable.")

    if not camera.is_enabled:
        raise SystemExit("Caméra désactivée. Arrêt.")

    parsed = urlsplit(camera.rtsp_url)

    if parsed.hostname != OLD_IP:
        raise SystemExit(
            f"Adresse inattendue : {parsed.hostname}. Arrêt."
        )

    userinfo = (
        parsed.netloc.rsplit("@", 1)[0] + "@"
        if "@" in parsed.netloc else ""
    )
    port = f":{parsed.port}" if parsed.port else ""

    new_url = urlunsplit((
        parsed.scheme,
        userinfo + NEW_IP + port,
        parsed.path,
        parsed.query,
        parsed.fragment,
    ))

print("\n===== MODIFICATION PROPOSÉE =====")
print("Caméra :", camera.name)
print("Identifiant :", CAMERA_ID)
print("Ancienne IP :", OLD_IP)
print("Nouvelle IP :", NEW_IP)
print("Port :", parsed.port or 554)
print("Identifiants RTSP : conservés.")

confirmation = input(
    "\nTape OUI pour autoriser la modification : "
).strip()

if confirmation != "OUI":
    raise SystemExit("Modification annulée.")

token = getpass("\nJeton de session client (saisie masquée) : ").strip()

if not token:
    raise SystemExit("Jeton absent. Arrêt.")

request = Request(
    "http://127.0.0.1:8000/cameras/1",
    data=json.dumps({"rtsp_url": new_url}).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    },
    method="PUT",
)

try:
    with urlopen(request, timeout=25) as response:
        result = json.loads(response.read().decode("utf-8"))

    print("\n===== RÉSULTAT API =====")
    print(json.dumps(result, indent=2, ensure_ascii=False))

except HTTPError as error:
    print("Erreur HTTP :", error.code)
    print(error.read().decode("utf-8", errors="replace"))
except URLError as error:
    print("Backend inaccessible :", error.reason)
