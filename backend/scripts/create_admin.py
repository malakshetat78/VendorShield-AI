"""Create an admin account. The password is typed, so it does not end up in shell history."""
from __future__ import annotations

import getpass
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password, password_problem
from app.models import User
from app.models.enums import Role
from app.schemas import Email


def main() -> int:
    try:
        email = TypeAdapter(Email).validate_python(input("Email: "))
    except ValidationError:
        print("That is not a valid email address.")
        return 1
    name = input("Full name: ").strip()
    password = getpass.getpass("Password: ")
    if problem := password_problem(password, email):
        print(problem)
        return 1
    if password != getpass.getpass("Repeat password: "):
        print("The passwords do not match.")
        return 1
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)):
            print("An account with this email already exists.")
            return 1
        db.add(User(email=email, full_name=name or email, role=Role.admin, password_hash=hash_password(password)))
        db.commit()
    print(f"Created admin {email}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
