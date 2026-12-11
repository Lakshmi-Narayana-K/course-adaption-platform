from django.urls import path

from adaptation.views.auth import api_wrapper as auth
from adaptation.views.communications import api_wrapper as communications
from adaptation.views.courses import api_wrapper as courses
from adaptation.views.dashboards import api_wrapper as dashboards
from adaptation.views.notifications import api_wrapper as notifications
from adaptation.views.reference_data import api_wrapper as reference
from adaptation.views.rollouts import api_wrapper as rollouts

urlpatterns = [
    path("auth/login/", auth.LoginView.as_view()),
    path("auth/logout/", auth.LogoutView.as_view()),
    path("auth/me/", auth.MeView.as_view()),
    path("auth/demo-users/", auth.DemoUsersView.as_view()),
    path("meta/", reference.MetaView.as_view()),
    path("programs/", reference.ProgramListView.as_view()),
    path("terms/", reference.TermListView.as_view()),
    path("universities/", reference.UniversityListView.as_view()),
    path("universities/<uuid:pk>/", reference.UniversityDetailView.as_view()),
    path("contacts/", reference.ContactListView.as_view()),
    path("contacts/<uuid:pk>/", reference.ContactDetailView.as_view()),
    path("users/", reference.UserListView.as_view()),
    path("content-teams/", reference.ContentTeamListView.as_view()),
    path("courses/", courses.CourseListView.as_view()),
    path("courses/<uuid:pk>/", courses.CourseDetailView.as_view()),
    path("courses/<uuid:pk>/versions/", courses.CourseVersionListView.as_view()),
    path("versions/<uuid:pk>/", courses.VersionDetailView.as_view()),
    path("versions/<uuid:pk>/review/", courses.VersionReviewView.as_view()),
    path("course-edits/<uuid:pk>/review/", courses.CourseEditReviewView.as_view()),
    path("versions/<uuid:pk>/document/", courses.VersionDocumentView.as_view(),
         name="version-document"),
    path("rollouts/", rollouts.RolloutListView.as_view()),
    path("rollouts/bulk-transition/", rollouts.RolloutBulkTransitionView.as_view()),
    path("rollouts/<uuid:pk>/", rollouts.RolloutDetailView.as_view()),
    path("rollouts/<uuid:pk>/transition/", rollouts.RolloutTransitionView.as_view()),
    path("rollouts/<uuid:pk>/versions/", rollouts.RolloutVersionListView.as_view()),
    path("rollouts/<uuid:pk>/content-stage/", rollouts.RolloutContentStageView.as_view()),
    path("rollouts/<uuid:pk>/beta-access/", rollouts.RolloutBetaAccessView.as_view()),
    path("rollouts/<uuid:pk>/prod-access/", rollouts.RolloutProdAccessView.as_view()),
    path("rollouts/<uuid:pk>/edits/", rollouts.RolloutEditsView.as_view()),
    path("rollouts/<uuid:pk>/edits/<uuid:edit_id>/", rollouts.RolloutRequestedEditView.as_view()),
    path("communications/", communications.CommunicationListView.as_view()),
    path("communications/<uuid:pk>/attachment/",
         communications.CommunicationAttachmentView.as_view(), name="communication-attachment"),
    path("audit-logs/", communications.AuditLogListView.as_view()),
    path("dashboard/", dashboards.DashboardView.as_view()),
    path("notifications/", notifications.NotificationListView.as_view()),
    path("notifications/read/", notifications.NotificationReadView.as_view()),
]
