"""Persist uploaded files in Postgres when the app filesystem is read-only (Vercel demo)."""

import re
import uuid
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstructible import deconstructible

DBSTORE_PREFIX = "dbstore/"
_BLOB_ID_RE = re.compile(rf"^{re.escape(DBSTORE_PREFIX)}([0-9a-f-]{{36}})/")


@deconstructible
class DatabaseFileStorage(Storage):
    def _save(self, name, content):
        from adaptation.models import MediaBlob

        file_name = PurePosixPath(name).name or "upload"
        blob = MediaBlob.objects.create(
            file_name=file_name[:255],
            data=content.read(),
        )
        return f"{DBSTORE_PREFIX}{blob.pk}/{file_name}"

    def open(self, name, mode="rb"):
        blob = self._get_blob(name)
        if blob is None:
            raise FileNotFoundError(name)
        return ContentFile(blob.data, name=blob.file_name)

    def exists(self, name):
        return self._get_blob(name) is not None

    def delete(self, name):
        blob = self._get_blob(name)
        if blob is not None:
            blob.delete()

    def size(self, name):
        blob = self._get_blob(name)
        if blob is None:
            raise FileNotFoundError(name)
        return len(blob.data)

    def path(self, name):
        raise NotImplementedError("Database-backed files have no filesystem path.")

    def _get_blob(self, name):
        from adaptation.models import MediaBlob

        match = _BLOB_ID_RE.match(name)
        if not match:
            return None
        try:
            return MediaBlob.objects.get(pk=uuid.UUID(match.group(1)))
        except (MediaBlob.DoesNotExist, ValueError):
            return None