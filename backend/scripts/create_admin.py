from getpass import getpass

from app.core.security import hash_password
from app.db.session import get_db
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository


def create_admin():

    name = input("Admin Name: ").strip()
    email = input("Admin Email: ").strip().lower()
    password = getpass("Admin Password: ")
    confirm_password = getpass("Confirm Password: ")

    if len(name) < 2 or "@" not in email:
        print("Invalid name or email.")
        return

    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return

    if len(password.encode("utf-8")) > 72:
        print("Password is too long for bcrypt.")
        return

    if password != confirm_password:
        print("Passwords do not match.")
        return

    db_generator = get_db()
    db = next(db_generator)

    try:
        repository = UserRepository(db)

        existing_user = repository.get_by_email(email)

        if existing_user:
            print("Email already registered.")
            return

        admin = User(
            name=name,
            email=email,
            password_hash=hash_password(password),
            role="ADMIN",
            is_active=True
        )

        db.add(admin)
        db.commit()

        print("Admin account created successfully!")

    except Exception:
        db.rollback()
        print("Admin account creation failed.")
        raise

    finally:
        db_generator.close()


if __name__ == "__main__":
    create_admin()