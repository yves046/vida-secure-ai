import main  # Charge d'abord la configuration Neon.

import json
import re
import shutil
import subprocess
from pathlib import Path
from sqlalchemy.orm import Session
from database import engine
import models

ffmpeg = shutil.which("ffmpeg")
ffprobe = shutil.which("ffprobe")

if not ffmpeg or not ffprobe:
    raise SystemExit("FFmpeg ou FFprobe introuvable.")

with Session(engine) as session:
    camera = session.get(models.Camera, 1)

    if camera is None:
        raise SystemExit("Caméra introuvable.")

    url = camera.rtsp_url

output = Path("/tmp/vida_audio_probe.m4a")

command = [
    ffmpeg,
    "-hide_banner",
    "-loglevel", "error",
    "-rtsp_transport", "tcp",
    "-i", url,
    "-map", "0:a:0",
    "-vn",
    "-c:a", "aac",
    "-b:a", "64k",
    "-t", "8",
    "-y",
    str(output),
]

print("Test de capture audio simultanée...")
print("Durée demandée : 8 secondes")

try:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=30,
    )
except subprocess.TimeoutExpired:
    raise SystemExit("Délai dépassé pendant la capture audio.")

if result.returncode != 0:
    error = re.sub(
        r"rtsp://\S+",
        "rtsp://[URL MASQUÉE]",
        result.stderr or ""
    )
    print("ÉCHEC DE CAPTURE :")
    print(error[-1500:])
    raise SystemExit(1)

if not output.exists() or output.stat().st_size == 0:
    raise SystemExit("Fichier audio absent ou vide.")

probe = subprocess.run(
    [
        ffprobe,
        "-v", "error",
        "-show_entries",
        "stream=codec_type,codec_name,channels,sample_rate",
        "-show_entries", "format=duration",
        "-of", "json",
        str(output),
    ],
    capture_output=True,
    text=True,
    timeout=15,
)

if probe.returncode != 0:
    raise SystemExit("Impossible de vérifier le fichier audio.")

data = json.loads(probe.stdout)

print("\n===== RÉSULTAT =====")
print("Fichier :", output)
print("Taille :", output.stat().st_size, "octets")
print("Durée :", data.get("format", {}).get("duration"), "secondes")

for stream in data.get("streams", []):
    print({
        "type": stream.get("codec_type"),
        "codec": stream.get("codec_name"),
        "channels": stream.get("channels"),
        "sample_rate": stream.get("sample_rate"),
    })

levels = subprocess.run(
    [
        ffmpeg,
        "-hide_banner",
        "-i", str(output),
        "-af", "volumedetect",
        "-f", "null",
        "-",
    ],
    capture_output=True,
    text=True,
    timeout=15,
)

print("\n===== NIVEAU SONORE =====")
for line in levels.stderr.splitlines():
    if "mean_volume" in line or "max_volume" in line:
        print(line)

print("\nTEST TERMINÉ.")
