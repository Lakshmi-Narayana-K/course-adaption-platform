from django.contrib import admin

from adaptation.models import (
    Approval,
    AuditLog,
    Campus,
    ChangeRequest,
    CommunicationEntry,
    Course,
    CourseRollout,
    CourseVersion,
    NotificationLog,
    Program,
    SlotInfo,
    Team,
    Term,
    University,
    UniversityContact,
    UserProfile,
    ValidationFeedback,
    WorkingDayHoliday,
)


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    search_fields = ("code", "name")


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")


class CampusInline(admin.TabularInline):
    model = Campus
    extra = 0


class UniversityContactInline(admin.TabularInline):
    model = UniversityContact
    extra = 0
    fields = ("name", "designation", "email", "phone", "campus", "has_portal_login", "user")


@admin.register(University)
class UniversityAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "program",
        "portal_login_enabled",
        "requires_bos_approval",
        "default_coordinator",
        "is_active",
    )
    list_filter = ("program", "portal_login_enabled", "requires_bos_approval", "is_active")
    search_fields = ("code", "name")
    inlines = [CampusInline, UniversityContactInline]


@admin.register(Campus)
class CampusAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "university", "is_active")
    list_filter = ("university",)


@admin.register(UniversityContact)
class UniversityContactAdmin(admin.ModelAdmin):
    list_display = ("name", "designation", "university", "campus", "email", "has_portal_login")
    list_filter = ("designation", "university", "has_portal_login")
    search_fields = ("name", "email")


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "program", "start_date", "end_date", "is_active")
    list_filter = ("program", "is_active")


@admin.register(WorkingDayHoliday)
class WorkingDayHolidayAdmin(admin.ModelAdmin):
    list_display = ("date", "name", "program")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "team", "program", "university", "campus")
    list_filter = ("role", "team", "university")
    search_fields = ("user__username", "user__email")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "program", "base_content_hours", "updated_at")
    list_filter = ("program",)
    search_fields = ("code", "title")


@admin.register(CourseVersion)
class CourseVersionAdmin(admin.ModelAdmin):
    list_display = (
        "course",
        "version_label",
        "university",
        "term",
        "publish_status",
        "is_deviation_from_base",
        "created_by",
        "created_at",
    )
    list_filter = ("publish_status", "is_deviation_from_base", "university", "term")
    search_fields = ("course__code", "version_label")

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.publish_status == "published":
            return [field.name for field in self.model._meta.fields]
        return super().get_readonly_fields(request, obj)


@admin.register(CourseRollout)
class CourseRolloutAdmin(admin.ModelAdmin):
    list_display = ("university", "course", "term", "status", "coordinator", "status_changed_at")
    list_filter = ("status", "term", "university")
    search_fields = ("university__code", "course__code")


@admin.register(Approval)
class ApprovalAdmin(admin.ModelAdmin):
    list_display = ("rollout", "approval_type", "decision", "approver_name", "decided_at")
    list_filter = ("approval_type", "decision")


@admin.register(SlotInfo)
class SlotInfoAdmin(admin.ModelAdmin):
    list_display = (
        "university",
        "course",
        "term",
        "allotted_hours",
        "content_hours",
        "self_learning_hours",
    )
    list_filter = ("term", "university")


@admin.register(ChangeRequest)
class ChangeRequestAdmin(admin.ModelAdmin):
    list_display = (
        "reference_code",
        "university",
        "course",
        "term",
        "request_type",
        "status",
        "owner",
        "priority",
        "sla_due_at",
    )
    list_filter = ("status", "request_type", "priority", "university", "term")
    search_fields = ("reference_code", "description", "target_module_or_topic")
    filter_horizontal = ("involved_teams",)


@admin.register(CommunicationEntry)
class CommunicationEntryAdmin(admin.ModelAdmin):
    list_display = ("rollout", "change_request", "entry_type", "channel", "visibility", "author")
    list_filter = ("entry_type", "channel", "visibility")


@admin.register(ValidationFeedback)
class ValidationFeedbackAdmin(admin.ModelAdmin):
    list_display = ("rollout", "outcome", "validator", "campus", "created_at")
    list_filter = ("outcome",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "entity_type",
        "event_type",
        "actor",
        "on_behalf_of",
        "from_status",
        "to_status",
    )
    list_filter = ("entity_type", "event_type")

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "event_type", "recipient_email", "status")
    list_filter = ("status", "event_type")
