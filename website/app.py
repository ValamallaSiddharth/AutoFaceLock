"""Local Flask web application for AutoFaceLock Secure Vault."""

from __future__ import annotations

import base64
import binascii
import os
import secrets
import shutil
import sys
import threading
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

from encrypted_storage import (
    decrypt_to_directory,
    ensure_storage,
    merge_directory,
    migrate_plain_vault,
)


WEBSITE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = WEBSITE_DIR.parent
TEMP_VAULT_DIR = PROJECT_ROOT / "temp_vault"
INTRUDER_DIR = PROJECT_ROOT / "intruders"

# Allow this file to import the existing project modules when started directly.
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

_FACE_AUTH_IMPORT_ERROR = None
try:
    from face_auth import (
        get_last_auth_message as _get_last_auth_message,
        verify_face as _existing_verify_face,
    )
    from logger import log_access
except Exception as exc:  # Keep the website usable enough to report setup errors.
    _existing_verify_face = None
    _get_last_auth_message = lambda: "Unauthorized person detected."
    log_access = lambda _name, _status: None
    _FACE_AUTH_IMPORT_ERROR = exc


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("AUTOFACELOCK_SECRET_KEY", secrets.token_hex(32)),
    MAX_CONTENT_LENGTH=512 * 1024 * 1024,
    TEMPLATES_AUTO_RELOAD=True,
)

INTRUDER_DIR.mkdir(exist_ok=True)

# secure_storage/vault.dat is encrypted protected storage.
# temp_vault is created only after face authentication and deleted when locked.
STORAGE_STARTUP_ERROR = None
MIGRATED_VAULT_BACKUP = None
try:
    ensure_storage()
    MIGRATED_VAULT_BACKUP = migrate_plain_vault()
    if MIGRATED_VAULT_BACKUP:
        print(f"[OK] Old vault encrypted. Backup kept at: {MIGRATED_VAULT_BACKUP}")
    # A new server session always starts locked; only the temporary copy is removed.
    if TEMP_VAULT_DIR.exists():
        shutil.rmtree(TEMP_VAULT_DIR)
except Exception as exc:
    STORAGE_STARTUP_ERROR = str(exc)
    print(f"[ERROR] Encrypted storage setup failed: {exc}")
_authentication_lock = threading.Lock()
_vault_operation_lock = threading.RLock()
@contextmanager
def _project_working_directory():
    """Run existing face-auth code with its expected project-relative paths."""
    old_directory = Path.cwd()
    os.chdir(PROJECT_ROOT)
    try:
        yield
    finally:
        os.chdir(old_directory)


def run_face_authentication() -> bool:
    """Use the existing OpenCV verifier and return its authorization result."""
    if _existing_verify_face is None:
        raise RuntimeError(
            "Could not load the existing face authentication module"
        ) from _FACE_AUTH_IMPORT_ERROR

    # A local webcam can only serve one authentication request at a time.
    with _authentication_lock, _project_working_directory():
        return bool(_existing_verify_face())


def _temp_vault_contains_files() -> bool:
    """Return True only when temp_vault exists and has at least one real file."""
    return TEMP_VAULT_DIR.is_dir() and any(
        path.is_file() for path in TEMP_VAULT_DIR.rglob("*")
    )


def _vault_is_unlocked() -> bool:
    """Keep the session state aligned with the temporary working copy."""
    if not session.get("vault_unlocked") or not TEMP_VAULT_DIR.is_dir():
        return False

    # An empty temp folder is valid only immediately after an authenticated
    # unlock of an empty vault. It must not unlock a new/default session.
    return _temp_vault_contains_files() or bool(session.get("allow_empty_temp"))


@app.before_request
def initialize_vault_state():
    """Default to locked, except when a populated temp_vault already exists."""
    if "vault_unlocked" not in session:
        session["vault_unlocked"] = False
        session["allow_empty_temp"] = False


def _safe_relative_upload_path(raw_name: str) -> Path | None:
    """Sanitize every part of a browser-provided file or folder path."""
    normalized = raw_name.replace("\\", "/")
    raw_path = PurePosixPath(normalized)
    if (
        raw_path.is_absolute()
        or PureWindowsPath(normalized).is_absolute()
        or ".." in raw_path.parts
    ):
        return None

    safe_parts = []
    for part in raw_path.parts:
        if part in ("", "."):
            continue
        safe_part = secure_filename(part)
        if not safe_part:
            return None
        safe_parts.append(safe_part)

    return Path(*safe_parts) if safe_parts else None


def _copy_vault_to_temporary() -> None:
    """Decrypt protected vault.dat into the authenticated working copy."""
    decrypt_to_directory(TEMP_VAULT_DIR)


def _remove_temp_vault() -> None:
    """Delete only the disposable working copy."""
    if TEMP_VAULT_DIR.exists():
        shutil.rmtree(TEMP_VAULT_DIR)


def _list_temporary_files() -> list[dict[str, str]]:
    files = []
    if not TEMP_VAULT_DIR.is_dir():
        return files

    for path in sorted(TEMP_VAULT_DIR.iterdir()):
        if not path.is_file():
            continue
        stat = path.stat()
        relative_path = path.relative_to(TEMP_VAULT_DIR)
        parent = relative_path.parent.as_posix()
        files.append(
            {
                "name": path.name,
                "folder": "Vault root" if parent == "." else parent,
                "relative_path": relative_path.as_posix(),
                "size": _format_size(stat.st_size),
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime(
                    "%d %b %Y, %I:%M %p"
                ),
            }
        )
    return files


def _list_temporary_folders() -> list[dict[str, object]]:
    folders = []
    if not TEMP_VAULT_DIR.is_dir():
        return folders
    for path in sorted(TEMP_VAULT_DIR.iterdir()):
        if not path.is_dir():
            continue
        contained_files = [item for item in path.rglob("*") if item.is_file()]
        folders.append({
            "name": path.name,
            "file_count": len(contained_files),
            "size": _format_size(sum(item.stat().st_size for item in contained_files)),
            "files": [
                {
                    "name": item.name,
                    "relative_path": item.relative_to(TEMP_VAULT_DIR).as_posix(),
                    "inside_path": item.relative_to(path).as_posix(),
                    "size": _format_size(item.stat().st_size),
                }
                for item in contained_files
            ],
        })
    return folders


def _safe_folder_name(value: str) -> str | None:
    if not value or "/" in value or "\\" in value or value in {".", ".."}:
        return None
    safe = secure_filename(value)
    return safe if safe and safe == value else None


def _format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def _resolve_temp_file(filename: str) -> Path:
    """Resolve a requested file and guarantee it remains inside temp_vault."""
    candidate = (TEMP_VAULT_DIR / filename).resolve()
    root = TEMP_VAULT_DIR.resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        abort(404)
    if not candidate.is_file():
        abort(404)
    return candidate


def _recent_access_activity(limit: int = 5) -> list[dict[str, str]]:
    log_path = PROJECT_ROOT / "access_log.txt"
    if not log_path.exists():
        return []
    activities = []
    for line in reversed(log_path.read_text(encoding="utf-8", errors="replace").splitlines()):
        parts = line.rsplit(" - ", 2)
        if len(parts) != 3:
            continue
        timestamp, name, status = parts
        normalized = status.upper()
        if normalized == "AUTHORIZED":
            message = "Face verified - Vault unlocked"
        elif normalized == "LOCKED":
            message = "Vault locked - Temporary files removed"
        elif normalized in {"UNAUTHORIZED", "INTRUDER"}:
            message = f"Unauthorized attempt - {name}"
        else:
            message = f"{status.title()} - {name}"
        activities.append({"message": message, "timestamp": timestamp})
        if len(activities) == limit:
            break
    return activities


def _intruder_summary(unlocked: bool) -> dict[str, object]:
    images = sorted(
        (path for path in INTRUDER_DIR.iterdir() if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    latest = images[0] if images else None
    return {
        "count": len(images),
        "latest_name": latest.name if latest else None,
        "latest_time": datetime.fromtimestamp(latest.stat().st_mtime).strftime("%d %b %Y, %I:%M %p") if latest else None,
        "show_image": bool(unlocked and latest),
    }


def _render_home():
    unlocked = _vault_is_unlocked()
    files = _list_temporary_files() if unlocked else []
    folders = _list_temporary_folders() if unlocked else []
    total_file_count = len(files) + sum(folder["file_count"] for folder in folders)
    return render_template(
        "index.html", unlocked=unlocked, files=files, folders=folders,
        total_file_count=total_file_count,
        activities=_recent_access_activity(),
        intruder=_intruder_summary(unlocked),
    )


@app.after_request
def prevent_sensitive_page_caching(response):
    if request.endpoint not in {"static"}:
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    return response


@app.errorhandler(413)
def upload_too_large(_error):
    message = "Upload is too large. The local limit is 512 MB per request."
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": False, "error": message}), 413
    flash(message, "error")
    return redirect(url_for("index", _anchor="vault-control"))


@app.get("/")
def index():
    return _render_home()


@app.get("/upload")
def upload_page():
    """Never leave a browser on the upload endpoint."""
    return redirect(url_for("index"))


@app.post("/upload")
@app.post("/vault/add-files")
def upload():
    """Stage uploads briefly, then merge them into encrypted vault.dat."""
    try:
        if STORAGE_STARTUP_ERROR:
            raise RuntimeError(STORAGE_STARTUP_ERROR)
        uploads = [item for item in request.files.getlist("files") if item and item.filename]
        if not uploads:
            raise ValueError("No files were selected")
        was_unlocked = _vault_is_unlocked()
        with _vault_operation_lock, tempfile.TemporaryDirectory(prefix="autofacelock_upload_") as temp_name:
            staging = Path(temp_name)
            for uploaded in uploads:
                relative_path = _safe_relative_upload_path(uploaded.filename)
                if relative_path is None:
                    raise ValueError(f"Unsafe upload path: {uploaded.filename!r}")
                destination = staging / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                uploaded.save(destination)
            merge_directory(staging)
            if was_unlocked:
                _copy_vault_to_temporary()
                session["vault_unlocked"] = True
                session["allow_empty_temp"] = False
        flash("Files encrypted and added to secure vault", "success")
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": True, "redirect": url_for("index")})
    except Exception as exc:
        app.logger.exception("Encrypted upload failed")
        message = f"Upload encryption failed: {exc}"
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": message}), 400
        flash(message, "error")
    return redirect(url_for("index"))


@app.post("/vault/add-files-json")
def upload_json_fallback():
    """Browser-compatible upload path that still writes only encrypted storage."""
    try:
        if STORAGE_STARTUP_ERROR:
            raise RuntimeError(STORAGE_STARTUP_ERROR)
        payload = request.get_json(silent=False)
        items = payload.get("files", []) if isinstance(payload, dict) else []
        if not items or len(items) > 5000:
            raise ValueError("No files selected or too many files")
        was_unlocked = _vault_is_unlocked()
        with _vault_operation_lock, tempfile.TemporaryDirectory(prefix="autofacelock_upload_") as temp_name:
            staging = Path(temp_name)
            for item in items:
                relative_path = _safe_relative_upload_path(str(item.get("path", "")))
                encoded = item.get("content")
                if relative_path is None or not isinstance(encoded, str):
                    raise ValueError("Unsafe filename or invalid content")
                try:
                    content = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError(f"Invalid content for {relative_path.name}") from exc
                destination = staging / relative_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
            merge_directory(staging)
            if was_unlocked:
                _copy_vault_to_temporary()
                session["vault_unlocked"] = True
                session["allow_empty_temp"] = False
        flash("Files encrypted and added to secure vault", "success")
        return jsonify({"ok": True, "redirect": url_for("index")})
    except Exception as exc:
        app.logger.exception("Encrypted JSON upload failed")
        return jsonify({"ok": False, "error": f"Upload encryption failed: {exc}"}), 400


@app.post("/unlock")
def unlock():
    session["vault_unlocked"] = False
    session["allow_empty_temp"] = False

    # Never authenticate against or display a stale temporary copy.
    try:
        with _vault_operation_lock:
            _remove_temp_vault()
    except Exception:
        app.logger.exception("Could not remove old temp_vault before authentication")
        flash("Close any open temporary vault files, then try unlocking again.", "error")
        return redirect(url_for("index", _anchor="vault-control"))

    try:
        authorized = run_face_authentication()
    except Exception:
        app.logger.exception("Face authentication could not start")
        flash(
            "Face authentication could not start. Check the webcam, trainer.yml, labels.txt, and OpenCV setup.",
            "error",
        )
        return redirect(url_for("index", _anchor="vault-control"))

    if not authorized:
        flash(_get_last_auth_message() or "Unauthorized person detected.", "error")
        return redirect(url_for("index", _anchor="vault-control"))

    try:
        with _vault_operation_lock:
            _copy_vault_to_temporary()
    except Exception:
        app.logger.exception("Could not create temp_vault")
        session["vault_unlocked"] = False
        session["allow_empty_temp"] = False
        flash("Authentication succeeded, but the temporary vault could not be created.", "error")
        return redirect(url_for("index", _anchor="vault-control"))

    session["vault_unlocked"] = True
    session["allow_empty_temp"] = not _temp_vault_contains_files()
    flash("Face verified. Vault unlocked.", "success")
    return redirect(url_for("files", _anchor="vault-files"))


@app.post("/lock")
def lock():
    session["vault_unlocked"] = False
    session["allow_empty_temp"] = False
    try:
        with _vault_operation_lock:
            had_temporary_vault = TEMP_VAULT_DIR.exists()
            _remove_temp_vault()
    except Exception:
        app.logger.exception("Could not remove temp_vault")
        flash("Close any open vault files, then try locking again.", "error")
        return redirect(url_for("index", _anchor="vault-control"))

    if had_temporary_vault:
        log_access("Vault", "LOCKED")
    flash("Vault locked successfully. Temporary files were removed.", "success")
    return redirect(url_for("index", _anchor="vault-control"))


@app.get("/files")
def files():
    if not _vault_is_unlocked():
        flash("Authenticate first to view protected files.", "error")
        return redirect(url_for("index", _anchor="vault-control"))
    return _render_home()


@app.get("/intruder/latest")
def latest_intruder_image():
    if not _vault_is_unlocked():
        abort(403)
    images = sorted(
        (path for path in INTRUDER_DIR.iterdir() if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not images:
        abort(404)
    return send_file(images[0], as_attachment=False)


@app.get("/download/<path:filename>")
def download(filename: str):
    if not _vault_is_unlocked():
        abort(403)
    return send_file(_resolve_temp_file(filename), as_attachment=True)


@app.get("/open/<path:filename>")
def open_file(filename: str):
    if not _vault_is_unlocked():
        abort(403)
    return send_file(_resolve_temp_file(filename), as_attachment=False)


if __name__ == "__main__":
    print("AutoFaceLock website: http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
