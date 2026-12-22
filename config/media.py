"""Uploaded files served by the app: in development, and where DJANGO_SERVE_MEDIA turns it on."""
from django.conf import settings
from django.http import Http404
from django.views.static import serve


def media(request, path):
    if not (settings.DEBUG or settings.SERVE_MEDIA):
        raise Http404
    return serve(request, path, document_root=settings.MEDIA_ROOT)
