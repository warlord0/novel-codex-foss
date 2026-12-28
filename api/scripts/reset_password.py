"""Set a new random owner password and print it. Use when the password is lost.

Run inside the API container:
    python scripts/reset_password.py

This ends every logged-in session. API tokens keep working.
"""

import secrets
import sys
from pathlib import Path

# Ensure the api/ directory is on sys.path so the app modules resolve
sys.path.insert(0, str(Path(__file__).parent.parent))

from database import SessionLocal  # noqa: E402
from services import auth  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        owner = auth.get_owner(db)
        if owner is None:
            sys.exit("No owner record yet. Start the app once, then run this again.")
        password = secrets.token_urlsafe(15)
        auth.set_password(db, owner, password)
    print(f"New password: {password}")
    print("Log in with it, then change it under Account.")


if __name__ == "__main__":
    main()
