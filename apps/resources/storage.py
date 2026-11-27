"""
Private document storage.

Documents are never reachable by a public URL. Locally they sit in
PRIVATE_MEDIA_ROOT (which is not served by any URL route or WhiteNoise); in
production they live in a private S3-compatible bucket. Either way, the only
way to read one is through apps.resources.views, after an access check.
"""
import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    """Reads PRIVATE_MEDIA_ROOT lazily (so tests can point it elsewhere) and has no URL."""

    @property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None

    def url(self, name):
        raise ValueError("Private documents have no public URL.")


def private_storage():
    if settings.DOCUMENT_BUCKET:
        from storages.backends.s3 import S3Storage

        return S3Storage(
            bucket_name=settings.DOCUMENT_BUCKET,
            endpoint_url=settings.DOCUMENT_BUCKET_ENDPOINT or None,
            region_name=settings.DOCUMENT_BUCKET_REGION,
            access_key=settings.DOCUMENT_BUCKET_ACCESS_KEY,
            secret_key=settings.DOCUMENT_BUCKET_SECRET_KEY,
            default_acl=None,
            querystring_auth=True,
            file_overwrite=False,
        )
    return PrivateFileSystemStorage()
