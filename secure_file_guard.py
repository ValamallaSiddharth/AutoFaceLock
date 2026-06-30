from vault_manager import open_vault, lock_vault


def check_face_access():
    try:
        import face_auth
    except Exception as e:
        print(f"[ERROR] Could not import face_auth.py: {e}")
        return False

    possible_functions = [
        "authenticate_face",
        "authenticate_user",
        "verify_face",
        "check_face",
        "recognize_face",
        "run_face_auth",
        "is_authorized"
    ]

    for name in possible_functions:
        func = getattr(face_auth, name, None)

        if callable(func):
            result = func()

            if isinstance(result, tuple):
                return bool(result[0])

            return bool(result)

    print("[ERROR] No face authentication function found in face_auth.py.")
    return False


def main():
    while True:
        print("\n===== Secure File Guard =====")
        print("1. Open protected folder")
        print("2. Lock temp_vault")
        print("3. Exit")

        choice = input("\nChoose option: ").strip()

        if choice == "1":
            print("\nChecking face...")
            if check_face_access():
                print("Access Granted.")
                open_vault()
            else:
                print("Access Denied.")

        elif choice == "2":
            lock_vault()

        elif choice == "3":
            print("Exiting...")
            break

        else:
            print("[ERROR] Invalid option.")


if __name__ == "__main__":
    main()