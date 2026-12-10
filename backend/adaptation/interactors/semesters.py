import re
from datetime import date

from django.db import IntegrityError, transaction

from adaptation.constants.permissions import Permission
from adaptation.domain import access_policy as policy
from adaptation.domain.access_policy import Actor
from adaptation.exceptions import DomainError
from adaptation.models import Program, Term


def semester_code(name: str) -> str:
    """'Odd  semester 2026' -> 'ODD-SEMESTER-2026', so near-duplicate names collide."""
    return re.sub(r"[^A-Z0-9]+", "-", name.upper()).strip("-")


@transaction.atomic
def create_semester(actor: Actor, *, program: Program, name: str, start_date: date,
                    end_date: date) -> Term:
    """A semester any CSI user can add; it is shared with everyone in the program."""
    policy.require(actor, Permission.MANAGE_COURSES)
    name = " ".join(name.split())
    code = semester_code(name)
    if not code:
        raise DomainError("Give the semester a name.", code="name_required")
    if end_date < start_date:
        raise DomainError("The semester must end on or after its start date.")
    existing = Term.objects.filter(program=program, code=code).first()
    if existing is not None:
        raise DomainError(f"A semester named '{existing.name}' already exists.",
                          code="duplicate_semester")
    try:
        with transaction.atomic():
            return Term.objects.create(program=program, code=code, name=name,
                                       start_date=start_date, end_date=end_date)
    except IntegrityError as error:
        raise DomainError(f"A semester named '{name}' already exists.",
                          code="duplicate_semester") from error
