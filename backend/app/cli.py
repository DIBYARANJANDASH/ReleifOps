"""Command line setup: python -m app.cli create-org --name ... --admin-email ..."""

import argparse
import getpass
import os
import sys
import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import User
from app.db.session import session_factory
from app.domain.enums import Role
from app.schemas.identity import NewUser
from app.schemas.reports import ReportSubmission
from app.schemas.resources import NewResource
from app.services import reports, resources, users
from app.services.errors import ServiceError
from app.services.principal import Principal

# Invented for demonstration. None of these events happened.
DEMO_REPORTS = [
    ("SYNTHETIC: Flood water rising near the river bridge, 40 people trapped, need boats and food",
     (20.2961, 85.8245)),
    ("SYNTHETIC: Water rising by the river bridge, people trapped on roofs", (20.2968, 85.8251)),
    ("SYNTHETIC: Landslide, road blocked, 12 residents need drinking water", (20.3500, 85.7800)),
    ("SYNTHETIC: Wall collapsed at the old market, urgent medical supplies needed", None),
]


DEMO_STOCK = [
    ("SYNTHETIC North depot", "food", 120, (20.33, 85.82)),
    ("SYNTHETIC North depot", "drinking_water", 300, (20.33, 85.82)),
    ("SYNTHETIC South depot", "rescue_equipment", 4, (20.25, 85.84)),
    ("SYNTHETIC South depot", "medical_supplies", 25, (20.25, 85.84)),
]


def seed_demo(db: Session, password: str) -> list[str]:
    def account(name: str, role: Role) -> NewUser:
        return NewUser(
            email=f"{name}@demo.example",
            display_name=f"Demo {name}",
            password=password,
            roles=[role],
            reason="Demo data",
        )

    organization, admin = users.create_organization(
        db, "Demo Relief (synthetic)", account("admin", Role.ADMIN)
    )

    def acting(user_id: uuid.UUID, role: Role) -> Principal:
        return Principal(user_id, organization.id, frozenset({role}), uuid.uuid4())

    people = {}
    for name, role in (
        ("coordinator", Role.COORDINATOR),
        ("volunteer", Role.VOLUNTEER),
        ("manager", Role.RESOURCE_MANAGER),
    ):
        user = users.create_user(db, acting(admin.id, Role.ADMIN), account(name, role))
        people[name] = acting(user.id, role)
    for index, (text, point) in enumerate(DEMO_REPORTS):
        location = {"latitude": point[0], "longitude": point[1]} if point else None
        reports.submit_report(
            db,
            people["volunteer"],
            ReportSubmission.model_validate({"text": text, "location": location}),
            f"demo-report-{organization.id.hex[:12]}-{index}",
        )
    for depot, kind, quantity, point in DEMO_STOCK:
        resources.create_resource(
            db,
            people["manager"],
            NewResource.model_validate(
                {
                    "depot_name": depot,
                    "resource_type": kind,
                    "available": quantity,
                    "location": {"latitude": point[0], "longitude": point[1]},
                }
            ),
        )
    return [f"{n}@demo.example" for n in ("coordinator", "volunteer", "manager", "admin")]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-org", help="create an organization and its first admin")
    create.add_argument("--name", required=True)
    create.add_argument("--admin-email", required=True)
    create.add_argument("--admin-name", required=True)
    seed = commands.add_parser("seed-demo", help="create a demo organization with synthetic data")
    seed.add_argument("--skip-if-exists", action="store_true")
    args = parser.parse_args()

    if args.command == "seed-demo" and args.skip_if_exists:
        with session_factory()() as db:
            if db.scalar(select(User.id).where(User.email == "admin@demo.example")):
                print("Demo data already exists; nothing changed.")
                return 0

    # Never a command-line argument: those are visible to other processes and shell history.
    password = os.environ.get("RELIEFOPS_ADMIN_PASSWORD") or getpass.getpass(
        "Password for the new account(s), 12+ characters: "
    )
    try:
        if args.command == "seed-demo":
            with session_factory()() as db:
                emails = seed_demo(db, password)
            print("Sign in with your chosen password as:", ", ".join(emails))
            print("Now run the worker so the sample reports reach the review queue.")
            return 0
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
