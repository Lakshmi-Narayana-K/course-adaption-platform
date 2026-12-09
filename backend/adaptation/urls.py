from django.urls import path

from adaptation.views.auth import api_wrapper as auth
from adaptation.views.change_requests import api_wrapper as change_requests
from adaptation.views.communications import api_wrapper as communications
from adaptation.views.courses import api_wrapper as courses
from adaptation.views.dashboards import api_wrapper as dashboards
from adaptation.views.reference_data import api_wrapper as reference
from adaptation.views.rollouts import api_wrapper as rollouts
from adaptation.views.slots import api_wrapper as slots

urlpatterns = [
    path("auth/login/", auth.LoginView.as_view()),
    path("auth/logout/", auth.LogoutView.as_view()),
    path("auth/me/", auth.MeView.as_view()),
    path("auth/demo-users/", auth.DemoUsersView.as_view()),
    path("meta/", reference.MetaView.as_view()),
    path("programs/", reference.ProgramListView.as_view()),
    path("teams/", reference.TeamListView.as_view()),
    path("terms/", reference.TermListView.as_view()),
    path("universities/", reference.UniversityListView.as_view()),
    path("universities/<uuid:pk>/", reference.UniversityDetailView.as_view()),
    path("campuses/", reference.CampusListView.as_view()),
    path("contacts/", reference.ContactListView.as_view()),
    path("contacts/<uuid:pk>/", reference.ContactDetailView.as_view()),
    path("users/", reference.UserListView.as_view()),
    path("courses/", courses.CourseListView.as_view()),
    path("courses/<uuid:pk>/", courses.CourseDetailView.as_view()),
    path("courses/<uuid:pk>/versions/", courses.CourseVersionListView.as_view()),
    path("courses/<uuid:pk>/slot-fit/", courses.CourseSlotFitView.as_view()),
    path("versions/<uuid:pk>/", courses.VersionDetailView.as_view()),
    path("versions/<uuid:pk>/publish/", courses.VersionPublishView.as_view()),
    path("rollouts/", rollouts.RolloutListView.as_view()),
    path("rollouts/<uuid:pk>/", rollouts.RolloutDetailView.as_view()),
    path("rollouts/<uuid:pk>/transition/", rollouts.RolloutTransitionView.as_view()),
    path("rollouts/<uuid:pk>/approvals/", rollouts.RolloutApprovalListView.as_view()),
    path("rollouts/<uuid:pk>/versions/", rollouts.RolloutVersionListView.as_view()),
    path("rollouts/<uuid:pk>/validations/", rollouts.RolloutValidationListView.as_view()),
    path("change-requests/", change_requests.ChangeRequestListView.as_view()),
    path("change-requests/<uuid:pk>/", change_requests.ChangeRequestDetailView.as_view()),
    path("change-requests/<uuid:pk>/transition/",
         change_requests.ChangeRequestTransitionView.as_view()),
    path("communications/", communications.CommunicationListView.as_view()),
    path("audit-logs/", communications.AuditLogListView.as_view()),
    path("slots/", slots.SlotListView.as_view()),
    path("slots/<uuid:pk>/", slots.SlotDetailView.as_view()),
    path("dashboards/csi/", dashboards.CsiDashboardView.as_view()),
    path("dashboards/content/", dashboards.ContentDashboardView.as_view()),
    path("dashboards/leadership/", dashboards.LeadershipDashboardView.as_view()),
    path("notifications/", dashboards.NotificationLogListView.as_view()),
]
