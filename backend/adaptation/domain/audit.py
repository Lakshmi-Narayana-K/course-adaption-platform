import json

from django.core.serializers.json import DjangoJSONEncoder
from django.forms.models import model_to_dict

from adaptation.domain.notifications import notify_for
from adaptation.models import AuditLog


def to_json_safe(data: dict | None) -> dict:
    if not data:
        return {}
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder))


def snapshot(instance, fields: list[str] | None = None) -> dict:
    data = model_to_dict(instance, fields=fields)
    for key, value in list(data.items()):
        if hasattr(value, "name") and hasattr(value, "url"):
            data[key] = value.name or ""
        elif isinstance(value, list):
            data[key] = [getattr(item, "pk", item) for item in value]
    return to_json_safe(data)


def record_audit(
    *,
    entity_type: str,
    actor_user,
    event_type: str,
    rollout=None,
    course=None,
    on_behalf_of: str = "",
    from_status: str = "",
    to_status: str = "",
    before: dict | None = None,
    after: dict | None = None,
    duration_in_previous_status_sec: int | None = None,
) -> AuditLog:
    log = AuditLog.objects.create(
        entity_type=entity_type,
        rollout=rollout,
        course=course or (rollout.course if rollout else None),
        actor=actor_user,
        on_behalf_of=on_behalf_of or "",
        event_type=event_type,
        from_status=from_status or "",
        to_status=to_status or "",
        before_data=to_json_safe(before),
        after_data=to_json_safe(after),
        duration_in_previous_status_sec=duration_in_previous_status_sec,
    )
    notify_for(log)
    return log
