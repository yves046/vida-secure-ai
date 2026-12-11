import main  # Charger la configuration Neon en premier.

import time
import wave

from sqlalchemy.orm import Session
from database import engine
import models

from services.rtsp_audio import (
    RTSPAudioBuffer,
    SAMPLE_RATE,
    CHANNELS,
)


with Session(engine) as session:
    camera = session.get(models.Camera, 1)

    if camera is None:
        raise SystemExit("Caméra introuvable.")

    rtsp_url = camera.rtsp_url


enabled = True

audio = RTSPAudioBuffer(
    rtsp_url=rtsp_url,
    enabled_check=lambda: enabled,
    camera_id=1,
)

audio.start()

print("Capture audio en cours pendant 10 secondes.")

for second in range(10):
    time.sleep(1)

    chunks = audio.snapshot()
    duration = sum(
        len(chunk.pcm_s16le) / (SAMPLE_RATE * CHANNELS * 2)
        for chunk in chunks
    )

    print(
        f"{second + 1}/10 secondes | "
        f"{len(chunks)} blocs | "
        f"{duration:.2f} secondes en mémoire"
    )

chunks = audio.snapshot()
audio.stop()

if not chunks:
    raise SystemExit("ÉCHEC : aucun bloc audio capturé.")

output = "/tmp/vida_audio_buffer_test.wav"

with wave.open(output, "wb") as wav:
    wav.setnchannels(CHANNELS)
    wav.setsampwidth(2)
    wav.setframerate(SAMPLE_RATE)
    wav.writeframes(
        b"".join(chunk.pcm_s16le for chunk in chunks)
    )

duration = sum(
    len(chunk.pcm_s16le) / (SAMPLE_RATE * CHANNELS * 2)
    for chunk in chunks
)

max_gap = max(
    (
        max(
            0,
            chunks[i].start_monotonic
            - chunks[i - 1].end_monotonic
        )
        for i in range(1, len(chunks))
    ),
    default=0,
)

print("\n===== RÉSULTAT =====")
print("Blocs audio :", len(chunks))
print("Durée cumulée :", round(duration, 2), "secondes")
print("Plus grand intervalle entre blocs :", round(max_gap, 3), "s")
print("Fichier WAV :", output)

if duration < 5:
    raise SystemExit("Buffer audio insuffisant.")

print("\nBUFFER AUDIO VALIDÉ.")
