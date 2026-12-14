from django.contrib import admin

from adaptation.models import (
    AuditLog,
    CommunicationEntry,
    ContentTeam,
    Course,
    CourseEditProposal,
    CourseRollout,
    CourseVersion,
    Notification,
    Program,
    RequestedEdit,
    Term,
    University,
    UniversityContact,
    UniversityTermCalendar,
    UserProfile,
    WorkingDayHoliday,
)


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")


class UniversityContactInline(admin.TabularInline):
    model = UniversityContact
    extra = 0
    fields = ("name", "designation", "email", "phone", "has_portal_login", "user")


@admin.register(University)
class UniversityAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "program", "portal_login_enabled", "default_coordinator",
                    "is_active")
    list_filter = ("program", "portal_login_enabled", "is_active")
    search_fields = ("code", "name")
    inlines = [UniversityContactInline]


@admin.register(UniversityContact)
class UniversityContactAdmin(admin.ModelAdmin):
    list_display = ("name", "designation", "university", "email", "has_portal_login")
    list_filter = ("designation", "university", "has_portal_login")
    search_fields = ("name", "email")


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "program", "start_date", "end_date", "is_active")
    list_filter = ("program", "is_active")


@admin.register(UniversityTermCalendar)
class UniversityTermCalendarAdmin(admin.ModelAdmin):
    list_display = (
        "university", "term", "start_date", "end_date",
        "teaching_days_per_week", "exam_prep_days", "excluded_days", "buffer_slots",
    )
    list_filter = ("term", "university", "teaching_days_per_week")


@admin.register(WorkingDayHoliday)
class WorkingDayHolidayAdmin(admin.ModelAdmin):
    list_display = ("date", "name", "program")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "program", "university")
    list_filter = ("role", "university")
    search_fields = ("user__username", "user__email")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "program", "updated_at")
    list_filter = ("program",)
    search_fields = ("code", "title")


@admin.register(CourseVersion)
class CourseVersionAdmin(admin.ModelAdmin):
    list_display = ("course", "version_number", "rollout", "review_status", "created_by",
                    "created_at")
    list_filter = ("course", "review_status")
    search_fields = ("course__code",)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(CourseEditProposal)
class CourseEditProposalAdmin(admin.ModelAdmin):
    list_display = ("course", "status", "proposed_by", "reviewed_by", "created_at")
    list_filter = ("status",)
    readonly_fields = ("proposed_data", "previous_data")


@admin.register(ContentTeam)
class ContentTeamAdmin(admin.ModelAdmin):
    list_display = ("name", "program", "is_active")
    list_filter = ("program", "is_active")
    search_fields = ("name",)
    filter_horizontal = ("members",)


@admin.register(CourseRollout)
class CourseRolloutAdmin(admin.ModelAdmin):
    list_display = ("university", "course", "term", "status", "is_tentative", "coordinator",
                    "content_team", "status_changed_at")
    list_filter = ("status", "is_tentative", "initiated_by_side", "term", "university",
                   "content_team")
    search_fields = ("university__code", "course__code")


@admin.register(RequestedEdit)
class RequestedEditAdmin(admin.ModelAdmin):
    list_display = ("rollout", "description", "added_later", "done_at")
    list_filter = ("added_later",)
    readonly_fields = ("request_log",)


@admin.register(CommunicationEntry)
class CommunicationEntryAdmin(admin.ModelAdmin):
    list_display = ("course", "rollout", "entry_type", "channel", "visibility", "author")
    list_filter = ("entry_type", "channel", "visibility")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "entity_type", "event_type", "actor", "on_behalf_of",
                    "from_status", "to_status")
    list_filter = ("entity_type", "event_type")

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "recipient", "title", "read_at")
    list_filter = ("read_at",)
    raw_id_fields = ("recipient", "audit_log", "rollout", "course")
