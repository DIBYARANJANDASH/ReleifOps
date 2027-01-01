"""Command line setup: python -m app.cli create-org --name ... --admin-email ..."""

import argparse
import getpass
import os
import sys

from pydantic import ValidationError

from app.db.session import session_factory
from app.domain.enums import Role
from app.schemas.identity import NewUser
from app.services import users
from app.services.errors import ServiceError


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-org", help="create an organization and its first admin")
    create.add_argument("--name", required=True)
    create.add_argument("--admin-email", required=True)
    create.add_argument("--admin-name", required=True)
    args = parser.parse_args()

    # Never a command-line argument: those are visible to other processes and shell history.
    password = os.environ.get("RELIEFOPS_ADMIN_PASSWORD") or getpass.getpass(
        "Admin password (12+ characters): "
    )
    try:
        admin = NewUser(
            email=args.admin_email,
            display_name=args.admin_name,
            password=password,
            roles=[Role.ADMIN],
            reason="Initial setup",
        )
        with session_factory()() as db:
            organization, _ = users.create_organization(db, args.name, admin)
    except ValidationError as error:
        for item in error.errors():
            print(f"{item['loc'][0]}: {item['msg']}", file=sys.stderr)
        return 1
    except ServiceError as error:
        print(error.message, file=sys.stderr)
        return 1
    print(f"Created organization {organization.id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
