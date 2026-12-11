import threading
import time

tracked_persons = {}
tracked_persons_lock = threading.Lock()

errors = []

def update_persons():
    try:
        for i in range(2000):
            with tracked_persons_lock:
                tracked_persons[i] = {
                    "last_seen": time.time(),
                    "duration": 0
                }
    except Exception as error:
        errors.append(error)

def read_persons():
    try:
        for _ in range(2000):
            with tracked_persons_lock:
                list(tracked_persons.items())
    except Exception as error:
        errors.append(error)

def cleanup_persons():
    try:
        for _ in range(200):
            with tracked_persons_lock:
                for person_id in list(tracked_persons):
                    if person_id % 2 == 0:
                        del tracked_persons[person_id]
    except Exception as error:
        errors.append(error)

threads = [
    threading.Thread(target=update_persons),
    threading.Thread(target=read_persons),
    threading.Thread(target=cleanup_persons),
]

for thread in threads:
    thread.start()

for thread in threads:
    thread.join()

print("Erreurs :", errors)
print("Personnes restantes :", len(tracked_persons))
print("TEST TERMINÉ")
