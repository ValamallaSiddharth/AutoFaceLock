from datetime import datetime
from config import ACCESS_LOG

def log_access(name, status):
    with open(ACCESS_LOG, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now()} - {name} - {status}\n")