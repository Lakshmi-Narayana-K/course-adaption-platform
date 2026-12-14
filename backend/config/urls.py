import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path

PUBLIC_DIR = Path(settings.BASE_DIR) / "spa_dist"


def _serve_spa(_request, resource_path: str = ""):
    """Serve the built Vite portal from backend/public/ (single-service Vercel deploy)."""
    if not PUBLIC_DIR.is_dir():
        raise Http404("Frontend build not present.")
    public_root = PUBLIC_DIR.resolve()
    candidate = (public_root / resource_path.lstrip("/")).resolve()
    if resource_path and candidate.is_file() and candidate.is_relative_to(public_root):
        content_type, _ = mimetypes.guess_type(str(candidate))
        response = FileResponse(candidate.open("rb"), content_type=content_type or "application/octet-stream")
        if resource_path.startswith("assets/"):
            response["Cache-Control"] = "public, max-age=31536000, immutable"
        return response
    index_file = public_root / "index.html"
    if not index_file.is_file():
        raise Http404("Frontend index.html not present.")
    return FileResponse(index_file.open("rb"), content_type="text/html; charset=utf-8")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("adaptation.urls")),
    re_path(r"^(?!api/|admin/)(?P<resource_path>.*)$", _serve_spa),
]
