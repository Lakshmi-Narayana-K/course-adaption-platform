from django.contrib.auth import get_user_model

from adaptation.constants.enums import Role


def university_portal_users(university) -> list:
    if not university.portal_login_enabled:
        return []
    User = get_user_model()
    return list(
        User.objects.filter(
            profile__role=Role.UNIVERSITY_USER, profile__university=university, is_active=True
        )
    )


def change_request_internal_recipients(change_request) -> list:
    users = [change_request.owner, change_request.assigned_content]
    if change_request.rollout.coordinator_id:
        users.append(change_request.rollout.coordinator)
    return [user for user in users if user is not None]


def rollout_internal_recipients(rollout) -> list:
    return [user for user in [rollout.coordinator] if user is not None]


def instructor_validators(rollout) -> list:
    User = get_user_model()
    return list(
        User.objects.filter(
            profile__role=Role.INSTRUCTOR_VALIDATOR,
            profile__university=rollout.university,
            is_active=True,
        )
    )
