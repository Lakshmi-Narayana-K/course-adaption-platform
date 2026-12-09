"""Link-first artifact handling with optional file upload.

Files go through Django's default storage, so switching to S3 later is a
settings change (e.g. a django-storages backend), not a code change.
"""

from django.core.files.uploadedfile import UploadedFile

from adaptation.exceptions import DomainError

MAX_ARTIFACT_SIZE_BYTES = 50 * 1024 * 1024


class ArtifactStorageService:
    @staticmethod
    def attach(instance, *, file_field: str, uploaded_file: UploadedFile | None,
               name_field: str | None = None) -> None:
        if uploaded_file is None:
            return
        if uploaded_file.size > MAX_ARTIFACT_SIZE_BYTES:
            raise DomainError("Attachments must be 50 MB or smaller.", code="file_too_large")
        getattr(instance, file_field).save(uploaded_file.name, uploaded_file, save=False)
        if name_field:
            setattr(instance, name_field, uploaded_file.name[:255])

    @staticmethod
    def ensure_link_or_file(link: str, uploaded_file: UploadedFile | None, label: str) -> None:
        if not (link or "").strip() and uploaded_file is None:
            raise DomainError(f"Provide a link or upload a file for the {label}.",
                              code="artifact_required")

    @staticmethod
    def url(field_file, request=None) -> str:
        if not field_file:
            return ""
        url = field_file.url
        return request.build_absolute_uri(url) if request else url
