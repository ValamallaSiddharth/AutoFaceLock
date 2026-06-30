import os
import shutil
import zipfile
import subprocess
import stat
import time
from pathlib import Path
from cryptography.fernet import Fernet


BASE_DIR = Path(__file__).resolve().parent

# Hidden encrypted storage
HIDDEN_STORE = BASE_DIR / ".vault_store"
ENCRYPTED_FILE = HIDDEN_STORE / "vault.afl"
KEY_FILE = HIDDEN_STORE / "vault.key"

# This appears ONLY while working
TEMP_VAULT = BASE_DIR / "temp_vault"

# Old visible folder from previous version - only used once for migration
OLD_VISIBLE_FOLDER = BASE_DIR / "My_Private_Folder"


def hide_windows(path: Path):
    if os.name == "nt" and path.exists():
        subprocess.run(["attrib", "+h", "+s", str(path)], check=False)


def clear_windows_attrs(path: Path):
    if os.name == "nt" and path.exists():
        subprocess.run(["attrib", "-h", "-s", "-r", str(path)], check=False)


def clear_folder_attrs(path: Path):
    if os.name == "nt" and path.exists():
        subprocess.run(["attrib", "-h", "-s", "-r", str(path)], check=False)
        subprocess.run(
            f'attrib -h -s -r "{path}\\*" /S /D',
            shell=True,
            check=False
        )


def setup_storage():
    HIDDEN_STORE.mkdir(exist_ok=True)
    hide_windows(HIDDEN_STORE)


def get_key():
    setup_storage()

    if not KEY_FILE.exists():
        KEY_FILE.write_bytes(Fernet.generate_key())
        hide_windows(KEY_FILE)

    return KEY_FILE.read_bytes()


def get_fernet():
    return Fernet(get_key())


def open_folder(path: Path):
    if os.name == "nt":
        os.startfile(path)
    else:
        print(f"Open this folder manually: {path}")


def zip_folder(source_folder: Path, zip_path: Path):
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zipf:
        for root, dirs, files in os.walk(source_folder):
            root_path = Path(root)

            # Save empty folders also
            for folder in dirs:
                folder_path = root_path / folder
                try:
                    if not any(folder_path.iterdir()):
                        arcname = folder_path.relative_to(source_folder).as_posix() + "/"
                        zipf.writestr(arcname, "")
                except Exception:
                    pass

            for file in files:
                file_path = root_path / file
                arcname = file_path.relative_to(source_folder)

                try:
                    zipf.write(file_path, arcname)
                except Exception as e:
                    print(f"[SKIPPED] Could not lock this file: {file_path}")
                    print(f"Reason: {e}")


def encrypt_folder(source_folder: Path):
    setup_storage()

    temp_zip = HIDDEN_STORE / "_temp_vault.zip"
    temp_encrypted = HIDDEN_STORE / "vault.afl.tmp"

    try:
        zip_folder(source_folder, temp_zip)

        encrypted_data = get_fernet().encrypt(temp_zip.read_bytes())
        temp_encrypted.write_bytes(encrypted_data)

        # Replace old encrypted vault safely
        if ENCRYPTED_FILE.exists():
            clear_windows_attrs(ENCRYPTED_FILE)

        temp_encrypted.replace(ENCRYPTED_FILE)

        hide_windows(HIDDEN_STORE)
        hide_windows(ENCRYPTED_FILE)

    finally:
        temp_zip.unlink(missing_ok=True)
        temp_encrypted.unlink(missing_ok=True)


def make_writable_and_retry(func, path, exc_info):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def delete_folder_safely(folder: Path):
    if not folder.exists():
        return True

    clear_folder_attrs(folder)

    while folder.exists():
        try:
            shutil.rmtree(folder, onerror=make_writable_and_retry)
            return True

        except Exception as e:
            print("\n[WARNING] Windows blocked folder removal.")
            print(f"Blocked folder: {folder}")
            print(f"Reason: {e}")
            print("\nClose files, VS Code windows, terminals, or Explorer tabs opened inside this folder.")
            input("After closing them, press Enter to retry deleting... ")

            time.sleep(1)

    return True


def decrypt_to_temp_vault():
    setup_storage()

    if TEMP_VAULT.exists():
        print("[INFO] temp_vault is already open.")
        return True

    if not ENCRYPTED_FILE.exists():
        print("[INFO] No encrypted vault found. Creating empty temp_vault...")
        TEMP_VAULT.mkdir(exist_ok=True)
        return True

    print("[INFO] Decrypting vault into temp_vault...")

    try:
        encrypted_data = ENCRYPTED_FILE.read_bytes()
        decrypted_data = get_fernet().decrypt(encrypted_data)
    except Exception:
        print("[ERROR] Could not decrypt vault. Key missing/wrong or vault corrupted.")
        return False

    temp_zip = HIDDEN_STORE / "_open_temp.zip"
    temp_zip.write_bytes(decrypted_data)

    TEMP_VAULT.mkdir(exist_ok=True)

    try:
        with zipfile.ZipFile(temp_zip, "r") as zipf:
            zipf.extractall(TEMP_VAULT)
    except Exception as e:
        print(f"[ERROR] Could not extract vault: {e}")
        return False
    finally:
        temp_zip.unlink(missing_ok=True)

    return True


def migrate_old_visible_folder():
    """
    One-time migration:
    If My_Private_Folder exists, encrypt it and remove it.
    After this, My_Private_Folder will never be used again.
    """
    if OLD_VISIBLE_FOLDER.exists():
        print("[INFO] Found old visible My_Private_Folder.")
        print("[INFO] Converting it into hidden encrypted vault...")

        encrypt_folder(OLD_VISIBLE_FOLDER)
        delete_folder_safely(OLD_VISIBLE_FOLDER)

        print("[OK] My_Private_Folder encrypted and removed.")


def lock_vault():
    setup_storage()

    # Lock temp_vault first
    if TEMP_VAULT.exists():
        print("[INFO] Locking temp_vault...")
        encrypt_folder(TEMP_VAULT)
        delete_folder_safely(TEMP_VAULT)
        print("[OK] temp_vault locked and removed.")
        return

    # Old folder migration
    if OLD_VISIBLE_FOLDER.exists():
        migrate_old_visible_folder()
        return

    print("[INFO] Nothing open to lock.")


def open_vault():
    setup_storage()

    # Remove old visible folder by encrypting it first
    migrate_old_visible_folder()

    if decrypt_to_temp_vault():
        open_folder(TEMP_VAULT)

        print("\n[IMPORTANT]")
        print("Work only inside temp_vault.")
        print("When your work is done, close opened files/programs from temp_vault.")
        input("Then press Enter here to lock and remove temp_vault... ")

        lock_vault()


# Compatibility names for old imports
def encrypt_vault():
    lock_vault()


def decrypt_vault():
    open_vault()


def open_encrypted_vault():
    open_vault()