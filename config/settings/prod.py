"""Production. Every value comes from environment variables."""
from .base import *  # noqa: F401,F403
from .base import BASE_DIR, DOCUMENT_BUCKET, env_bool

DEBUG = False

# HTTPS everywhere. Render and similar hosts terminate TLS at a proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False  # enable only once the domain is committed to HTTPS

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

if not DOCUMENT_BUCKET:
    # Not an error (the site still starts), but documents on local disk vanish
    # on hosts with ephemeral filesystems. Logged loudly.
    import logging

    logging.getLogger("diamond").warning(
        "DOCUMENT_BUCKET_NAME is not set: uploaded documents are stored on local disk "
        "and will be lost on redeploy unless a persistent disk is attached."
    )
