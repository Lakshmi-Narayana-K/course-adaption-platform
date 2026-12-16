"""Link-first artifact handling with optional file upload.

Files go through Django's default storage, so switching to S3 later is a
settings change (e.g. a django-storages backend), not a code change. Files are
never served from a public media URL; views stream them after a scope check.
"""

import mimetypes
from urllib.parse import urlparse

from django.core.files.uploadedfile import UploadedFile
from django.http import FileResponse

from adaptation.exceptions import DomainError

MAX_ARTIFACT_SIZE_BYTES = 50 * 1024 * 1024
DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ZIP_SIGNATURE = b"PK\x03\x04"
GOOGLE_DOCUMENT_HOSTS = frozenset({"docs.google.com", "drive.google.com"})


class ArtifactStorageService:
    @staticmethod
    def attach(instance, *, file_field: str, uploaded_file: UploadedFile | None,
               name_field: str | None = None) -> None:
        if uploaded_file is None:
            return
        if uploaded_file.size > MAX_ARTIFACT_SIZE_BYTES:
            raise DomainError("Attachments must be 50 MB or smaller.", code="file_too_large")
        try:
            getattr(instance, file_field).save(uploaded_file.name, uploaded_file, save=False)
        except OSError as exc:
            raise DomainError(
                "This environment cannot store uploaded files. Use a Google Docs link instead, "
                "or run the portal locally for Word uploads.",
                code="file_storage_unavailable",
            ) from exc
        if name_field:
            setattr(instance, name_field, uploaded_file.name[:255])

    @staticmethod
    def ensure_link_or_file(link: str, uploaded_file: UploadedFile | None, label: str) -> None:
        if not (link or "").strip() and uploaded_file is None:
            raise DomainError(f"Provide a link or upload a file for the {label}.",
                              code="artifact_required")

    @staticmethod
    def ensure_course_document(link: str, uploaded_file: UploadedFile | None) -> None:
        """Course versions are Word documents (.docx) or Google Docs/Drive links."""
        link = (link or "").strip()
        if link and urlparse(link).hostname not in GOOGLE_DOCUMENT_HOSTS:
            raise DomainError("Links must point to a Google Doc or a Google Drive file.",
                              code="unsupported_link")
        if uploaded_file is None:
            return
        if not uploaded_file.name.lower().endswith(".docx"):
            raise DomainError("Upload the course document as a Word file (.docx).",
                              code="unsupported_file")
        signature = uploaded_file.read(len(ZIP_SIGNATURE))
        uploaded_file.seek(0)
        if signature != ZIP_SIGNATURE:
            raise DomainError("This file is not a valid Word document.", code="unsupported_file")

    @staticmethod
    def stream(field_file, filename: str) -> FileResponse:
        """Inline response for a stored file, typed from its name."""
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if filename.lower().endswith(".docx"):
            content_type = DOCX_CONTENT_TYPE
        return FileResponse(field_file.open("rb"), filename=filename, content_type=content_type)
