"""Creates the login you use to approve or reject corrections."""

import sys
from getpass import getpass

from app.security import hash_password
from scripts.setup_database import owner_connection


def create_reviewer(email: str, password: str) -> None:
    """Save a reviewer. Running it again for the same email resets the password."""
    with owner_connection() as connection:
        connection.execute(
            "INSERT INTO users (email, password_hash) VALUES (%s, %s) "
            "ON CONFLICT (email) DO UPDATE SET password_hash = excluded.password_hash",
            (email.strip().lower(), hash_password(password)),
        )


if __name__ == "__main__":
    new_email = input("Email: ")
    new_password = getpass("Password (at least 10 characters, stays hidden): ")
    if "@" not in new_email:
        sys.exit("That does not look like an email address.")
    if len(new_password) < 10:
        sys.exit("The password must have at least 10 characters.")
    create_reviewer(new_email, new_password)
    print("Reviewer saved. You can now log in.")
