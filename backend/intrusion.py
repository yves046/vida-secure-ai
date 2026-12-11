from ultralytics import YOLO
import cv2
import time
import threading
from queue import Queue
import numpy as np
from zones import load_camera_zones, zone_to_points
from services.storage_service import BASE_DIR, get_storage_path

from collections import deque

camera_states = {}
camera_states_lock = threading.Lock()

active_detection_cameras = set()
active_detection_lock = threading.Lock()

def log_event(camera_id, message):
    print(
        f"[VIDA] CAMÉRA {camera_id} | {message}"
    )


def get_camera_state(camera_id):
    with camera_states_lock:
        if camera_id not in camera_states:
            print(f"Chargement de YOLO pour la caméra {camera_id}...")

            camera_states[camera_id] = {
                "tracked_persons": {},
                "tracked_persons_lock": threading.Lock(),
                "frame_buffer": deque(maxlen=100),
                "frame_timestamps": deque(maxlen=100),
                "frame_buffer_lock": threading.Lock(),
                "audio_buffer": None,
                "audio_buffer_lock": threading.Lock(),
                "latest_frame": None,
                "latest_frame_timestamp": None,
                "frame_lock": threading.Lock(),
                "ai_queue": Queue(maxsize=1),
                "result_queue": Queue(maxsize=1),
                "ai_enabled": True,
                "stop_event": threading.Event(),
                "model": YOLO("yolov8n.pt"),
            }

            print(f"YOLO chargé pour la caméra {camera_id}.")

        return camera_states[camera_id]

def stop_camera_detection(camera_id):

    with camera_states_lock:
        state = camera_states.get(camera_id)

    if state is None:
        print(
            f"CAMÉRA {camera_id} : "
            "aucun état actif à arrêter."
        )

        with active_detection_lock:
            active_detection_cameras.discard(camera_id)

        return False

    stop_event = state["stop_event"]
    stop_event.set()

    with state["audio_buffer_lock"]:
        audio_buffer = state.get("audio_buffer")
    if audio_buffer is not None:
        audio_buffer.stop()

    with state["frame_lock"]:
        state["latest_frame"] = None
        state["latest_frame_timestamp"] = None

    print(
        f"CAMÉRA {camera_id} : "
        "arrêt de la détection demandé."
    )

    return True


def wait_for_camera_detection_stop(
    camera_id,
    timeout=10,
    check_interval=0.1
):
    deadline = time.time() + timeout

    while time.time() < deadline:

        with active_detection_lock:
            is_active = (
                camera_id in active_detection_cameras
            )

        if not is_active:
            print(
                f"CAMÉRA {camera_id} : "
                "arrêt réel confirmé."
            )
            return True

        time.sleep(check_interval)

    print(
        f"CAMÉRA {camera_id} : "
        f"arrêt non confirmé après {timeout} secondes."
    )

    return False


def capture_camera(cap, camera_id, rtsp_url):

    state = get_camera_state(camera_id)
    frame_lock = state["frame_lock"]
    ai_queue = state["ai_queue"]
    stop_event = state["stop_event"]

    consecutive_failures = 0
    max_failures = 10
    reconnect_delay = 5

    while not stop_event.is_set():

        ret, frame = cap.read()

        if not ret or frame is None:
            consecutive_failures += 1

            if consecutive_failures < max_failures:
                time.sleep(0.1)
                continue

            print(
                f"CAMÉRA {camera_id} HORS LIGNE : "
                f"{consecutive_failures} lectures consécutives échouées."
            )

            update_camera_status(camera_id, "OFFLINE")

            with frame_lock:
                state["latest_frame"] = None
                state["latest_frame_timestamp"] = None

            cap.release()

            while not stop_event.is_set():
                print(
                    f"CAMÉRA {camera_id} : "
                    f"tentative de reconnexion dans {reconnect_delay} secondes."
                )

                if stop_event.wait(reconnect_delay):
                    break

                new_cap = cv2.VideoCapture(
                    rtsp_url,
                    cv2.CAP_FFMPEG,
                    [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
                        cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000
                    ]
                )

                if not new_cap.isOpened():
                    new_cap.release()
                    continue

                ret, frame = new_cap.read()

                if not ret or frame is None:
                    new_cap.release()
                    continue

                if stop_event.is_set():
                    new_cap.release()
                    break

                cap = new_cap
                consecutive_failures = 0

                with frame_lock:
                    state["latest_frame"] = frame.copy()
                    state["latest_frame_timestamp"] = time.monotonic()

                update_camera_status(camera_id, "ACTIVE")

                print(
                    f"CAMÉRA {camera_id} RECONNECTÉE AVEC SUCCÈS."
                )

                break

        else:
            consecutive_failures = 0

        with frame_lock:
            state["latest_frame"] = frame.copy()
            state["latest_frame_timestamp"] = time.monotonic()

        if state["ai_enabled"]:
            if ai_queue.full():
                try:
                    ai_queue.get_nowait()
                except Exception:
                    pass

            try:
                ai_queue.put_nowait(frame)
            except Exception:
                pass
        else:
            while not ai_queue.empty():
                try:
                    ai_queue.get_nowait()
                except Exception:
                    break


def ai_worker(camera_id):

    state = get_camera_state(camera_id)
    ai_queue = state["ai_queue"]
    result_queue = state["result_queue"]
    stop_event = state["stop_event"]

    zones = []
    last_zones_reload = 0
    ZONES_RELOAD_INTERVAL = 2

    while not stop_event.is_set():

        try:
            frame = ai_queue.get(timeout=1)
        except Exception:
            continue

        if frame is None:
            continue

        if not state["ai_enabled"]:
            continue

        now = time.time()

        if now - last_zones_reload >= ZONES_RELOAD_INTERVAL:
            zones = load_camera_zones(camera_id)
            last_zones_reload = now

        detection = detect_person(
            frame,
            zones,
            camera_id
        )

        if not state["ai_enabled"]:
            with state["tracked_persons_lock"]:
                state["tracked_persons"].clear()
            continue

        detection["timestamp"] = time.time()

        if result_queue.full():
            try:
                result_queue.get_nowait()
            except Exception:
                pass

        try:
            result_queue.put_nowait(detection)
        except Exception:
            pass

def _send_camera_health_notification(event_id, event_type):
    from database import SessionLocal
    from models import CameraHealthEvent, Camera, User
    from mailer import send_camera_health_alert

    if event_type not in ("OFFLINE", "ACTIVE"):
        print(f"TYPE DE NOTIFICATION INVALIDE : {event_type}")
        return False

    db = SessionLocal()

    try:
        event = (
            db.query(CameraHealthEvent)
            .filter(CameraHealthEvent.id == event_id)
            .first()
        )

        if event is None or not event.notifications_enabled:
            return False

        if event_type == "OFFLINE":
            if event.offline_notification_sent:
                return False
            timestamp = event.started_at

        else:
            if event.resolved_at is None:
                return False

            if not event.offline_notification_sent:
                print(
                    f"NOTIFICATION ACTIVE EN ATTENTE : "
                    f"l'e-mail OFFLINE de l'événement {event_id} "
                    "n'a pas encore été confirmé."
                )
                return False

            if event.restored_notification_sent:
                return False

            timestamp = event.resolved_at

        camera = (
            db.query(Camera)
            .filter(Camera.id == event.camera_id)
            .first()
        )

        user = (
            db.query(User)
            .filter(User.id == event.user_id)
            .first()
        )

        if camera is None or user is None or not user.email:
            print(
                "NOTIFICATION SANTÉ : "
                "caméra, client ou e-mail introuvable."
            )
            return False

        camera_name = camera.name
        to_email = user.email
        duration = event.duration_seconds

    except Exception as exc:
        print(
            f"ERREUR LECTURE NOTIFICATION {event_id} : {exc}"
        )
        return False

    finally:
        db.close()

    try:
        send_camera_health_alert(
            to_email=to_email,
            camera_name=camera_name,
            event_type=event_type,
            timestamp=timestamp,
            duration_seconds=duration
        )

        db = SessionLocal()

        try:
            event = (
                db.query(CameraHealthEvent)
                .filter(CameraHealthEvent.id == event_id)
                .first()
            )

            if event is None or not event.notifications_enabled:
                return False

            if event_type == "OFFLINE":
                event.offline_notification_sent = True
            else:
                if not event.offline_notification_sent:
                    return False
                event.restored_notification_sent = True

            db.commit()

            print(
                f"NOTIFICATION {event_type} CONFIRMÉE "
                f"POUR L'ÉVÉNEMENT {event_id}"
            )
            return True

        finally:
            db.close()

    except Exception as exc:
        print(
            f"ÉCHEC NOTIFICATION {event_type}, "
            f"ÉVÉNEMENT {event_id} : {exc}"
        )
        return False



def update_camera_status(camera_id, status, db=None):
    from datetime import datetime
    from database import SessionLocal
    from models import Camera, CameraHealthEvent

    owns_session = db is None

    if owns_session:
        db = SessionLocal()

    try:
        camera = (
            db.query(Camera)
            .filter(Camera.id == camera_id)
            .first()
        )

        if camera is None:
            print(
                f"CAMÉRA {camera_id} INTROUVABLE : "
                f"statut {status} non enregistré."
            )
            return False

        if status == "ACTIVE" and not camera.is_enabled:
            print(
                f"CAMÉRA {camera_id} : "
                "passage à ACTIVE refusé car la caméra est désactivée."
            )
            return False

        now = datetime.utcnow()

        if status == "OFFLINE":
            open_event = (
                db.query(CameraHealthEvent)
                .filter(
                    CameraHealthEvent.camera_id == camera_id,
                    CameraHealthEvent.resolved_at.is_(None),
                )
                .first()
            )

            if open_event is None:
                event = CameraHealthEvent(
                    user_id=camera.user_id,
                    camera_id=camera_id,
                    reason="Flux caméra indisponible",
                    started_at=now,
                    notifications_enabled=True,
                )
                db.add(event)
                print(
                    f"CAMÉRA {camera_id} : "
                    "interruption enregistrée."
                )

        elif status == "ACTIVE":
            open_event = (
                db.query(CameraHealthEvent)
                .filter(
                    CameraHealthEvent.camera_id == camera_id,
                    CameraHealthEvent.resolved_at.is_(None),
                )
                .order_by(CameraHealthEvent.started_at.desc())
                .first()
            )

            if open_event is not None:
                open_event.resolved_at = now
                open_event.duration_seconds = max(
                    0,
                    (now - open_event.started_at).total_seconds(),
                )
                print(
                    f"CAMÉRA {camera_id} : "
                    f"interruption clôturée après "
                    f"{open_event.duration_seconds:.1f} secondes."
                )

        camera.status = status

        if owns_session:
            db.commit()

        print(
            f"CAMÉRA {camera_id} : "
            f"STATUT = {status}"
        )
        return True

    except Exception as exc:
        if owns_session:
            db.rollback()

        print(
            f"ERREUR STATUT CAMÉRA {camera_id} : {exc}"
        )

        if owns_session:
            return False

        raise

    finally:
        if owns_session:
            db.close()


def start_detection(rtsp_url, user_id, camera_id, create_alert_callback):

    from urllib.parse import urlsplit
    print(
        f"[DIAGNOSTIC RTSP] Caméra {camera_id} | "
        f"Hôte reçu : {urlsplit(rtsp_url).hostname}"
    )

    with active_detection_lock:
        if camera_id in active_detection_cameras:
            print(
                f"CAMÉRA {camera_id} : "
                "détection déjà active, double démarrage refusé."
            )
            return False

        active_detection_cameras.add(camera_id)

    print(
        f"CAMÉRA {camera_id} : "
        "détection réservée et démarrage autorisé."
    )

    state = get_camera_state(camera_id)

    frame_buffer = state["frame_buffer"]
    frame_timestamps = state["frame_timestamps"]
    frame_buffer_lock = state["frame_buffer_lock"]
    frame_lock = state["frame_lock"]
    result_queue = state["result_queue"]
    tracked_persons = state["tracked_persons"]
    stop_event = state["stop_event"]

    stop_event.clear()

    reconnect_delay = 5
    offline_status_set = False

    while not stop_event.is_set():

        cap = cv2.VideoCapture(
                    rtsp_url,
                    cv2.CAP_FFMPEG,
                    [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
                        cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000
                    ]
                )

        if cap.isOpened():
            ret, first_frame = cap.read()

            if ret and first_frame is not None:
                if stop_event.is_set():
                    cap.release()
                    break

                break

        cap.release()

        if not offline_status_set:
            print(
                f"CAMÉRA {camera_id} HORS LIGNE : "
                "flux RTSP inaccessible au démarrage."
            )
            update_camera_status(camera_id, "OFFLINE")
            offline_status_set = True

        print(
            f"CAMÉRA {camera_id} : "
            f"nouvelle tentative dans {reconnect_delay} secondes."
        )

        stop_event.wait(reconnect_delay)

    else:
        with active_detection_lock:
            active_detection_cameras.discard(camera_id)

        print(
            f"CAMÉRA {camera_id} : "
            "démarrage annulé avant connexion RTSP."
        )

        return False

    if stop_event.is_set():
        cap.release()

        with active_detection_lock:
            active_detection_cameras.discard(camera_id)

        print(
            f"CAMÉRA {camera_id} : "
            "démarrage annulé avant activation."
        )

        return False

    with frame_lock:
        state["latest_frame"] = first_frame.copy()
        state["latest_frame_timestamp"] = time.monotonic()

    update_camera_status(camera_id, "ACTIVE")

    from services.rtsp_audio import RTSPAudioBuffer

    audio_buffer = RTSPAudioBuffer(
        rtsp_url=rtsp_url,
        enabled_check=lambda: (
            bool(state["ai_enabled"]) and not stop_event.is_set()
        ),
        camera_id=camera_id,
    )

    with state["audio_buffer_lock"]:
        previous_audio_buffer = state.get("audio_buffer")
        state["audio_buffer"] = audio_buffer

    if previous_audio_buffer is not None:
        previous_audio_buffer.stop()

    audio_buffer.start()

    capture_thread = threading.Thread(
        target=capture_camera,
        args=(cap, camera_id, rtsp_url),
        daemon=True
    )

    capture_thread.start()

    ai_thread = threading.Thread(
        target=ai_worker,
        args=(camera_id,),
        daemon=True
    )

    ai_thread.start()

    print("Largeur :", cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    print("Hauteur :", cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    prev_frame = None
    last_detection_time = 0

    last_detection = {
        "detected": False,
        "persons": 0,
        "best_confidence": 0,
        "boxes": []
    }

    COOLDOWN_INTRUSION = 30
    MIN_PRESENCE = 2   # secondes dans la zone avant alerte

    zones = []
    last_zones_reload = 0
    ZONES_RELOAD_INTERVAL = 2

    ai_was_enabled = state["ai_enabled"]

    try:
        while not stop_event.is_set():
            if not state["ai_enabled"]:
                if ai_was_enabled:
                    log_event(camera_id, "Détection IA suspendue.")
                    with state["tracked_persons_lock"]:
                        tracked_persons.clear()
                    while not result_queue.empty():
                        try:
                            result_queue.get_nowait()
                        except Exception:
                            break
                    with frame_buffer_lock:
                        frame_buffer.clear()
                        frame_timestamps.clear()
                    last_detection = {
                        "detected": False,
                        "persons": 0,
                        "best_confidence": 0,
                        "boxes": []
                    }
                    prev_frame = None
                    ai_was_enabled = False
                time.sleep(0.1)
                continue

            if not ai_was_enabled:
                with state["tracked_persons_lock"]:
                    tracked_persons.clear()
                while not result_queue.empty():
                    try:
                        result_queue.get_nowait()
                    except Exception:
                        break
                with frame_buffer_lock:
                    frame_buffer.clear()
                    frame_timestamps.clear()
                last_detection = {
                    "detected": False,
                    "persons": 0,
                    "best_confidence": 0,
                    "boxes": []
                }
                prev_frame = None
                ai_was_enabled = state["ai_enabled"]
                log_event(camera_id, "Détection IA réactivée.")


            now = time.time()

            if now - last_zones_reload >= ZONES_RELOAD_INTERVAL:
                zones = load_camera_zones(camera_id)
                last_zones_reload = now

            with frame_lock:
                latest_frame = state["latest_frame"]
                latest_frame_timestamp = state["latest_frame_timestamp"]

                if latest_frame is not None:
                    frame = latest_frame.copy()

            if latest_frame is None:
                time.sleep(0.1)
                continue

            if latest_frame_timestamp is not None:
                with frame_buffer_lock:
                    if (
                        not frame_timestamps
                        or latest_frame_timestamp > frame_timestamps[-1]
                    ):
                        frame_buffer.append(frame.copy())
                        frame_timestamps.append(latest_frame_timestamp)

            for zone in zones:
                points = zone_to_points(
                    zone,
                    frame.shape[1],
                    frame.shape[0]
                )

                if points is None or len(points) < 3:
                    continue

                pts = np.array(points, np.int32).reshape((-1, 1, 2))

                cv2.polylines(
                    frame,
                    [pts],
                    True,
                    (0, 0, 255),
                    2
                )

                cv2.putText(
                    frame,
                    zone.get("name", "Zone"),
                    tuple(points[0]),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 0, 255),
                    2
                )

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            if prev_frame is None:
                prev_frame = gray
                continue

            diff = cv2.absdiff(prev_frame, gray)
            _, thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)

            motion_score = thresh.sum()

            # Récupération du dernier résultat IA
            if not result_queue.empty():
                last_detection = result_queue.get()

            detection = last_detection

            if (
                detection.get("timestamp") is None
                or time.time() - detection["timestamp"] > 2
            ):
                detection = {
                    "detected": False,
                    "persons": 0,
                    "best_confidence": 0,
                    "boxes": []
                }

            intrusion_confirmed = False
            triggered_zone_name = None
            triggered_persons_count = 0
            triggered_intrusion_duration = 0

            for person in detection["boxes"]:

                track_id = person["track_id"]

                tracked_person = None

                if person["inside_zone"] and track_id is not None:
                    with state["tracked_persons_lock"]:
                        tracked_person = tracked_persons.get(track_id)

                        person_is_confirmed = (
                            tracked_person is not None
                            and tracked_person["zone_name"] == person["zone_name"]
                            and tracked_person["zone_duration"] >= MIN_PRESENCE
                        )
                else:
                    person_is_confirmed = False

                if person_is_confirmed:
                    intrusion_confirmed = True
                    triggered_zone_name = person["zone_name"]
                    break

            if triggered_zone_name is not None:

                persons_in_triggered_zone = [
                    person
                    for person in detection["boxes"]
                    if (
                        person.get("inside_zone")
                        and person.get("zone_name") == triggered_zone_name
                    )
                ]

                triggered_persons_count = len(
                    persons_in_triggered_zone
                )

                triggered_intrusion_duration = max(
                    (
                        float(person.get("zone_duration", 0))
                        for person in persons_in_triggered_zone
                    ),
                    default=0
                )

            if (
                state["ai_enabled"]
                and motion_score > 8000000
                and intrusion_confirmed
                and time.time() - last_detection_time > COOLDOWN_INTRUSION
            ):


                annotated_frame = draw_detections(
                    frame.copy(),
                    detection
                )

                if not detection["detected"]:
                    prev_frame = gray
                    cleanup_tracked_persons(camera_id)
                    continue

                print(
                    f"YOLO : {detection['persons']} personne(s) "
                    f"(confiance {detection['best_confidence']:.2f})"
                )

                last_detection_time = time.time()

                print("PERSONNE DÉTECTÉE PAR YOLO")

                threading.Thread(
                    target=create_alert_callback,
                    args=(
                        user_id,
                        camera_id,
                        triggered_zone_name,
                        triggered_persons_count,
                        triggered_intrusion_duration,
                        detection
                    ),
                    daemon=True
                ).start()

                time.sleep(1)  # éviter spam

            cleanup_tracked_persons(camera_id)

            prev_frame = gray

    finally:
        with state["audio_buffer_lock"]:
            audio_buffer = state.get("audio_buffer")
            state["audio_buffer"] = None

        if audio_buffer is not None:
            audio_buffer.stop()

        with active_detection_lock:
            active_detection_cameras.discard(camera_id)

        print(
            f"CAMÉRA {camera_id} : "
            "détection arrêtée et réservation libérée."
        )

def person_in_zone(box, zones, frame_width, frame_height):
    # Point inférieur central de la personne
    x_center = int((box["x1"] + box["x2"]) / 2)
    y_bottom = int(box["y2"])

    for zone in zones:
        points = zone_to_points(zone, frame_width, frame_height)

        if len(points) < 3:
            continue

        polygon = np.array(points, dtype=np.int32)

        result = cv2.pointPolygonTest(
            polygon,
            (x_center, y_bottom),
            False
        )

        if result >= 0:
            return zone.get("name", "Zone interdite")

    return None


def detect_person(frame, zones, camera_id):

    state = get_camera_state(camera_id)
    tracked_persons = state["tracked_persons"]
    model = state["model"]

    small_frame = cv2.resize(frame, (640, 360))

    results = model.track(
        small_frame,
        persist=True,
        verbose=False,
        classes=[0],
        conf=0.60,
        imgsz=416,
        stream=False
    )

    persons = 0
    best_confidence = 0
    boxes = []

    for result in results:

        if result.boxes is None:
            continue

        for box in result.boxes:

            class_id = int(box.cls[0])
            confidence = float(box.conf[0])

            track_id = None

            if box.id is not None:
                track_id = int(box.id[0])

            if class_id != 0:
                continue

            if confidence < 0.60:
                continue

            if confidence > best_confidence:
                best_confidence = confidence

            scale_x = frame.shape[1] / 640
            scale_y = frame.shape[0] / 360

            x1, y1, x2, y2 = map(int, box.xyxy[0])

            x1 = int(x1 * scale_x)
            y1 = int(y1 * scale_y)
            x2 = int(x2 * scale_x)
            y2 = int(y2 * scale_y)

            box_data = {
                "track_id": track_id,
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "confidence": confidence
            }

            zone_name = person_in_zone(
                box_data,
                zones,
                frame.shape[1],
                frame.shape[0]
            )

            box_data["inside_zone"] = zone_name is not None
            box_data["zone_name"] = zone_name

#            print(
#                f"Zone : {'OUI' if box_data['inside_zone'] else 'NON'}"
#            )    

            boxes.append(box_data)

            if track_id is not None:
                now = time.time()
                ZONE_EXIT_TOLERANCE = 1.0

                with state["tracked_persons_lock"]:
                    tracked = tracked_persons.get(track_id)

                    if tracked is None:
                        tracked = {
                            "first_seen": now,
                            "last_seen": now,
                            "frames": 1,
                            "duration": 0,
                            "zone_name": None,
                            "zone_entered_at": None,
                            "zone_duration": 0,
                            "outside_zone_since": None
                        }
                        tracked_persons[track_id] = tracked
                        is_new_person = True
                    else:
                        tracked["last_seen"] = now
                        tracked["frames"] += 1
                        is_new_person = False

                    duration = tracked["last_seen"] - tracked["first_seen"]
                    tracked["duration"] = duration

                    current_zone = box_data["zone_name"]

                    if current_zone is not None:
                        if (
                            tracked["zone_name"] != current_zone
                            or tracked["zone_entered_at"] is None
                        ):
                            tracked["zone_name"] = current_zone
                            tracked["zone_entered_at"] = now
                            tracked["zone_duration"] = 0

                        tracked["outside_zone_since"] = None
                        tracked["zone_duration"] = (
                            now - tracked["zone_entered_at"]
                        )

                    else:
                        if (
                            tracked["zone_name"] is not None
                            and tracked["zone_entered_at"] is not None
                        ):
                            if tracked["outside_zone_since"] is None:
                                tracked["outside_zone_since"] = now

                            time_outside = now - tracked["outside_zone_since"]

                            if time_outside <= ZONE_EXIT_TOLERANCE:
                                current_zone = tracked["zone_name"]
                                tracked["zone_duration"] = (
                                    now - tracked["zone_entered_at"]
                                )
                            else:
                                tracked["zone_name"] = None
                                tracked["zone_entered_at"] = None
                                tracked["zone_duration"] = 0
                                tracked["outside_zone_since"] = None
                        else:
                            tracked["zone_name"] = None
                            tracked["zone_entered_at"] = None
                            tracked["zone_duration"] = 0
                            tracked["outside_zone_since"] = None

                    zone_duration = tracked["zone_duration"]
                    frames_count = tracked["frames"]

                if is_new_person:
                    print(f"Nouvelle personne : ID {track_id}")

                box_data["inside_zone"] = current_zone is not None
                box_data["zone_name"] = current_zone
                box_data["zone_duration"] = zone_duration

                log_event(
                    camera_id,
                    f"ID {track_id} | "
                    f"Présence totale : {duration:.1f}s | "
                    f"Zone : {current_zone or 'HORS ZONE'} | "
                    f"Durée zone : {zone_duration:.1f}s | "
                    f"Frames : {frames_count}"
                )

    persons = sum(
        1 for person in boxes
        if person["inside_zone"]
    )

    for person in boxes:

        print(
            f"ID={person['track_id']} "
            f"Confiance={person['confidence']:.2f}"
        )

    return {
        "detected": persons > 0,
        "persons": persons,
        "best_confidence": best_confidence,
        "boxes": boxes
    }

def draw_detections(frame, detection):

    for box in detection["boxes"]:

        x1 = box["x1"]
        y1 = box["y1"]
        x2 = box["x2"]
        y2 = box["y2"]

        confidence = box["confidence"]

        cv2.rectangle(
            frame,
            (x1, y1),
            (x2, y2),
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Person {confidence:.2f}",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

    return frame

def cleanup_tracked_persons(camera_id, timeout=5):
    state = get_camera_state(camera_id)
    tracked_persons = state["tracked_persons"]
    now = time.time()
    removed_persons = []

    with state["tracked_persons_lock"]:
        for track_id, person in list(tracked_persons.items()):
            if now - person["last_seen"] > timeout:
                removed_persons.append(
                    (track_id, person["duration"])
                )
                del tracked_persons[track_id]

    for track_id, duration in removed_persons:
        print(
            f"Personne {track_id} sortie après "
            f"{duration:.1f} secondes"
        )

def record_video(
    frames,
    detection,
    frame_timestamps=None,
    audio_chunks=None
):
    import bisect
    import math
    import os
    import shutil
    import subprocess
    import time
    import wave

    if not frames:
        print("Aucune frame disponible pour enregistrer l'incident.")
        return None

    fps = 20.0
    sample_rate = 8000
    frame_window_start = None
    output_frames = list(frames)
    clip_duration = len(output_frames) / fps

    # ----------------------------
    # Vérification des timestamps
    # ----------------------------

    timestamps = None

    if frame_timestamps is not None:
        if len(frame_timestamps) == len(frames):
            try:
                candidate = [float(value) for value in frame_timestamps]

                valid = (
                    all(math.isfinite(value) for value in candidate)
                    and all(
                        candidate[i] > candidate[i - 1]
                        for i in range(1, len(candidate))
                    )
                )

                if valid:
                    timestamps = candidate

            except (TypeError, ValueError):
                timestamps = None

        if timestamps is None:
            print(
                "AVERTISSEMENT : timestamps vidéo invalides. "
                "Vidéo créée sans synchronisation audio."
            )

    # ---------------------------------
    # Reconstruction vidéo à temps réel
    # ---------------------------------

    if timestamps:
        differences = [
            timestamps[i] - timestamps[i - 1]
            for i in range(1, len(timestamps))
        ]

        nominal_interval = (
            float(np.median(differences))
            if differences
            else 1.0 / fps
        )

        nominal_interval = max(
            0.001,
            min(nominal_interval, 1.0)
        )

        estimated_duration = (
            timestamps[-1] - timestamps[0] + nominal_interval
        )

        frame_count = max(
            1,
            int(round(estimated_duration * fps))
        )

        clip_duration = frame_count / fps
        frame_window_start = timestamps[0]

        output_frames = []

        for frame_index in range(frame_count):
            target_time = (
                frame_window_start + frame_index / fps
            )

            source_index = bisect.bisect_right(
                timestamps,
                target_time
            ) - 1

            source_index = max(
                0,
                min(source_index, len(frames) - 1)
            )

            output_frames.append(frames[source_index])

    # ----------------------------
    # Chemins des fichiers
    # ----------------------------

    timestamp = int(time.time())

    video_filename = f"intrusion_{timestamp}.mp4"
    image_filename = f"intrusion_{timestamp}.jpg"

    video_path = os.path.relpath(
        get_storage_path("videos", video_filename),
        BASE_DIR
    )

    image_path = os.path.relpath(
        get_storage_path("images", image_filename),
        BASE_DIR
    )

    video_root, _ = os.path.splitext(video_path)

    silent_video_path = video_root + "_silent.mp4"
    audio_wav_path = video_root + "_audio.wav"

    # ----------------------------
    # Image de preuve
    # ----------------------------

    first_frame = frames[0].copy()

    annotated_frame = draw_detections(
        first_frame,
        detection
    )

    image_saved = cv2.imwrite(
        image_path,
        annotated_frame
    )

    if not image_saved:
        print("ERREUR : impossible de sauvegarder l'image.")
        return None

    # ----------------------------
    # Vidéo intermédiaire
    # ----------------------------

    height, width = first_frame.shape[:2]

    out = cv2.VideoWriter(
        silent_video_path,
        cv2.VideoWriter_fourcc(*"avc1"),
        fps,
        (width, height)
    )

    if not out.isOpened():
        print("ERREUR : VideoWriter impossible à ouvrir.")
        out.release()
        return None

    try:
        for frame in output_frames:
            annotated = draw_detections(
                frame.copy(),
                detection
            )
            out.write(annotated)

    finally:
        out.release()

    if (
        not os.path.exists(silent_video_path)
        or os.path.getsize(silent_video_path) == 0
    ):
        print("ERREUR : vidéo intermédiaire vide.")
        return None

    # ----------------------------
    # Préparation audio PCM
    # ----------------------------

    audio_included = False
    audio_chunks = audio_chunks or []

    try:
        if frame_window_start is not None and audio_chunks:
            total_samples = int(round(
                clip_duration * sample_rate
            ))

            pcm_output = np.zeros(
                total_samples,
                dtype="<i2"
            )

            covered = np.zeros(
                total_samples,
                dtype=np.bool_
            )

            for chunk in audio_chunks:
                chunk_start = float(chunk.start_monotonic)

                pcm = np.frombuffer(
                    chunk.pcm_s16le,
                    dtype="<i2"
                )

                if len(pcm) == 0:
                    continue

                offset = int(round(
                    (chunk_start - frame_window_start) * sample_rate
                ))

                source_start = max(0, -offset)
                destination_start = max(0, offset)

                count = min(
                    len(pcm) - source_start,
                    total_samples - destination_start
                )

                if count <= 0:
                    continue

                destination_end = destination_start + count

                destination_slice = pcm_output[
                    destination_start:destination_end
                ]

                coverage_slice = covered[
                    destination_start:destination_end
                ]

                source_slice = pcm[
                    source_start:source_start + count
                ]

                missing = ~coverage_slice

                destination_slice[missing] = source_slice[missing]
                coverage_slice[:] = True

            copied_samples = int(np.count_nonzero(covered))

            print(
                f"Audio correspondant à la vidéo : "
                f"{copied_samples / sample_rate:.2f} secondes "
                f"sur {clip_duration:.2f} secondes."
            )

            if copied_samples >= sample_rate // 4:
                with wave.open(audio_wav_path, "wb") as wav_file:
                    wav_file.setnchannels(1)
                    wav_file.setsampwidth(2)
                    wav_file.setframerate(sample_rate)
                    wav_file.writeframes(pcm_output.tobytes())

                # ----------------------------
                # Assemblage FFmpeg
                # ----------------------------

                ffmpeg = shutil.which("ffmpeg")

                if ffmpeg:
                    command = [
                        ffmpeg,
                        "-hide_banner",
                        "-loglevel", "error",
                        "-y",
                        "-i", silent_video_path,
                        "-i", audio_wav_path,
                        "-map", "0:v:0",
                        "-map", "1:a:0",
                        "-c:v", "copy",
                        "-c:a", "aac",
                        "-ar", str(sample_rate),
                        "-ac", "1",
                        "-b:a", "64k",
                        "-t", f"{clip_duration:.3f}",
                        "-shortest",
                        "-movflags", "+faststart",
                        video_path
                    ]

                    result = subprocess.run(
                        command,
                        capture_output=True,
                        text=True,
                        timeout=60,
                        check=False
                    )

                    if (
                        result.returncode == 0
                        and os.path.exists(video_path)
                        and os.path.getsize(video_path) > 0
                    ):
                        audio_included = True
                        os.remove(silent_video_path)
                        print("VIDA : audio et vidéo assemblés.")

                    else:
                        print(
                            "AVERTISSEMENT : assemblage audio échoué. "
                            "Conservation de la vidéo silencieuse."
                        )

                        if result.stderr:
                            print(result.stderr[:500])

                        if os.path.exists(video_path):
                            os.remove(video_path)

                else:
                    print("FFmpeg introuvable pour le mux audio.")

    except Exception as exc:
        print(
            "AVERTISSEMENT : erreur de préparation audio :",
            str(exc)
        )

    finally:
        if os.path.exists(audio_wav_path):
            os.remove(audio_wav_path)

    # ----------------------------
    # Vidéo silencieuse de secours
    # ----------------------------

    if not audio_included:
        if os.path.exists(silent_video_path):
            if os.path.exists(video_path):
                os.remove(video_path)

            os.replace(silent_video_path, video_path)

    # ----------------------------
    # Vérification finale
    # ----------------------------

    if (
        not os.path.exists(video_path)
        or os.path.getsize(video_path) == 0
    ):
        print("ERREUR : fichier vidéo final absent ou vide.")
        return None

    print("Vidéo créée :", video_path)
    print("Audio intégré :", audio_included)
    print("Taille :", os.path.getsize(video_path), "octets")

    return {
        "video": video_path,
        "image": image_path,
        "audio_included": audio_included
    }

def process_pending_camera_notifications():
    from database import SessionLocal
    from models import CameraHealthEvent

    db = SessionLocal()

    try:
        events = (
            db.query(CameraHealthEvent)
            .filter(
                CameraHealthEvent.notifications_enabled.is_(True)
            )
            .order_by(CameraHealthEvent.started_at.asc())
            .all()
        )

        pending = [
            (
                event.id,
                event.resolved_at is not None,
                event.offline_notification_sent,
                event.restored_notification_sent
            )
            for event in events
        ]

    except Exception as exc:
        print(
            "ERREUR LECTURE FILE NOTIFICATIONS SANTÉ :",
            exc
        )
        return

    finally:
        db.close()

    for event_id, resolved, offline_sent, restored_sent in pending:
        try:
            if not offline_sent:
                offline_sent = _send_camera_health_notification(
                    event_id,
                    "OFFLINE"
                )

            if resolved and offline_sent and not restored_sent:
                _send_camera_health_notification(
                    event_id,
                    "ACTIVE"
                )

        except Exception as exc:
            print(
                f"ERREUR TRAITEMENT NOTIFICATION "
                f"ÉVÉNEMENT {event_id} : {exc}"
            )
