"""Encrypted storage used by the local AutoFaceLock website."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SECURE_STORAGE = PROJECT_ROOT / "secure_storage"
VAULT_DATA = SECURE_STORAGE / "vault.dat"
KEY_FILE = PROJECT_ROOT / "secret.key"
PLAIN_VAULT = PROJECT_ROOT / "vault"


def _hide_on_windows(path: Path) -> None:
    if os.name == "nt" and path.exists():
        subprocess.run(
            ["attrib", "+h", str(path)],
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


def ensure_storage() -> None:
    """secure_storage/vault.dat is the protected encrypted storage."""
    SECURE_STORAGE.mkdir(exist_ok=True)
    _hide_on_windows(SECURE_STORAGE)


def _fernet() -> Fernet:
    ensure_storage()
    if not KEY_FILE.exists():
        KEY_FILE.write_bytes(Fernet.generate_key())
        _hide_on_windows(KEY_FILE)
    _hide_on_windows(KEY_FILE)
    try:
        return Fernet(KEY_FILE.read_bytes().strip())
    except Exception as exc:
        raise RuntimeError("secret.key is missing or invalid") from exc


def _zip_directory(source: Path) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            relative = path.relative_to(source).as_posix()
            if path.is_dir():
                if not any(path.iterdir()):
                    archive.writestr(relative.rstrip("/") + "/", b"")
            elif path.is_file():
                archive.write(path, relative)
    return buffer.getvalue()


def replace_from_directory(source: Path) -> None:
    """Atomically replace vault.dat only after encryption succeeds."""
    encrypted = _fernet().encrypt(_zip_directory(source))
    temporary = SECURE_STORAGE / "vault.dat.tmp"
    temporary.write_bytes(encrypted)
    # Confirm the new encrypted data is decryptable before replacing the vault.
    _fernet().decrypt(temporary.read_bytes())
    temporary.replace(VAULT_DATA)
    _hide_on_windows(VAULT_DATA)


def _safe_extract(zip_bytes: bytes, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise RuntimeError("Encrypted vault contains an unsafe path") from exc
        archive.extractall(destination)


def decrypt_to_directory(destination: Path) -> None:
    """Decrypt vault.dat into temp_vault after successful face authentication."""
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    if not VAULT_DATA.exists():
        return
    try:
        zip_bytes = _fernet().decrypt(VAULT_DATA.read_bytes())
        _safe_extract(zip_bytes, destination)
    except (InvalidToken, zipfile.BadZipFile) as exc:
        shutil.rmtree(destination, ignore_errors=True)
        raise RuntimeError("Encrypted vault could not be decrypted") from exc


def merge_directory(incoming: Path) -> None:
    """Merge new uploads without ever exposing existing names in plain storage."""
    with tempfile.TemporaryDirectory(prefix="autofacelock_merge_") as temp_name:
        working = Path(temp_name)
        if VAULT_DATA.exists():
            decrypt_to_directory(working)
        for source in incoming.rglob("*"):
            relative = source.relative_to(incoming)
            destination = working / relative
            if source.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            elif source.is_file():
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists():
                    stem, suffix, counter = destination.stem, destination.suffix, 2
                    while destination.exists():
                        destination = destination.with_name(f"{stem}_{counter}{suffix}")
                        counter += 1
                shutil.copy2(source, destination)
        replace_from_directory(working)


def migrate_plain_vault() -> Path | None:
    """Encrypt an old vault and rename it only after verification succeeds."""
    ensure_storage()
    if not PLAIN_VAULT.is_dir() or not any(PLAIN_VAULT.iterdir()):
        return None
    if VAULT_DATA.exists():
        merge_directory(PLAIN_VAULT)
    else:
        replace_from_directory(PLAIN_VAULT)
    # Verification: decrypt to a temporary directory before preserving backup.
    with tempfile.TemporaryDirectory(prefix="autofacelock_verify_") as verify_name:
        verified = Path(verify_name)
        decrypt_to_directory(verified)
        original_files = {
            path.relative_to(PLAIN_VAULT).as_posix()
            for path in PLAIN_VAULT.rglob("*") if path.is_file()
        }
        verified_files = {
            path.relative_to(verified).as_posix()
            for path in verified.rglob("*") if path.is_file()
        }
        if not original_files.issubset(verified_files):
            raise RuntimeError("Migration verification failed; old vault was not changed")
    backup = PROJECT_ROOT / "vault_old_backup"
    counter = 2
    while backup.exists():
        backup = PROJECT_ROOT / f"vault_old_backup_{counter}"
        counter += 1
    PLAIN_VAULT.rename(backup)
    return backup
