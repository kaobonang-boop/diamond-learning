"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_wsgi_application()


def _import_bundled_content():
    """Put the lessons shipped in content/ into the library at start-up (idempotent, serialised across workers).

    Private storage on the current host plan is wiped on every deploy, so this restores the files each time.
    """
    import fcntl
    import tempfile

    from django.core.management import call_command

    try:
        with open(f"{tempfile.gettempdir()}/diamond-import.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            call_command("import_content")
    except Exception as exc:  # never stop the site from starting over lesson content
        import logging
        logging.getLogger(__name__).warning("Bundled content import failed: %s", exc)


_import_bundled_content()
