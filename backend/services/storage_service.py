import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

STORAGE_DIRECTORIES = {
    "images": BASE_DIR / "incidents",
    "videos": BASE_DIR / "videos",
    "reports": BASE_DIR,
}


def get_storage_path(category, filename):
    if category not in STORAGE_DIRECTORIES:
        raise ValueError(f"Catégorie de stockage inconnue : {category}")

    safe_filename = os.path.basename(filename)

    if not safe_filename or safe_filename in {".", ".."}:
        raise ValueError("Nom de fichier invalide")

    return STORAGE_DIRECTORIES[category] / safe_filename


def save_file(source_path, category, filename=None):
    source = Path(source_path)

    if not source.is_file():
        raise FileNotFoundError(f"Fichier source introuvable : {source}")

    destination_name = filename or source.name
    destination = get_storage_path(category, destination_name)

    destination.parent.mkdir(parents=True, exist_ok=True)

    if source.resolve() != destination.resolve():
        shutil.copy2(source, destination)

    return str(destination.relative_to(BASE_DIR))


def file_exists(category, filename):
    path = get_storage_path(category, filename)
    return path.is_file()
