"""Archive E2E test courses/rollouts left from manual QA (codes like E2E101)."""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from adaptation.domain.access_policy import build_actor
from adaptation.interactors import platform_admin as platform_ops
from adaptation.models import Course, UserProfile


class Command(BaseCommand):
    help = "Archive courses and rollouts whose code or notes match E2E test patterns."

    def handle(self, *args, **options):
        actor_user = UserProfile.objects.filter(role="platform_admin").select_related("user").first()
        if actor_user is None:
            self.stderr.write("No platform_admin user found; run seed_demo_data first.")
            return
        actor = build_actor(actor_user.user)
        patterns = ("E2E101", "E2E101")
        courses = Course.objects.filter(
            archived_at__isnull=True,
        ).filter(code__icontains="E2E")
        count = 0
        with transaction.atomic():
            for course in courses:
                platform_ops.archive_course(actor, course)
                count += 1
                self.stdout.write(f"Archived course {course.code}")
        self.stdout.write(self.style.SUCCESS(f"Archived {count} course(s) at {timezone.now().isoformat()}"))