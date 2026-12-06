"""Load the lessons that ship with the site (content/manifest.json) into the library.

Safe to run on every start-up: rows are matched by a stable key, so nothing is duplicated, and a file that
has gone missing from private storage (a fresh container) is put back. Anything staff edit later (title,
published, free) is left alone once the row exists.
"""
import json
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from apps.academics.models import Subject
from apps.resources.models import Resource, ResourceType, Topic

NAMESPACE = uuid.UUID("6b1c9f2e-3d8a-4a57-9c1e-0d1a9f0b7a11")


class Command(BaseCommand):
    help = "Import the bundled lessons from content/manifest.json (idempotent)."

    def handle(self, *args, **opts):
        root = Path(settings.BASE_DIR) / "content"
        manifest = root / "manifest.json"
        if not manifest.exists():
            self.stdout.write("No content manifest; nothing to import.")
            return
        done = 0
        for item in json.loads(manifest.read_text())["items"]:
            try:
                subject = Subject.objects.get(level__code=item["level"], name=item["subject"])
                rtype = ResourceType.objects.get(code=item["type"])
            except (Subject.DoesNotExist, ResourceType.DoesNotExist) as exc:
                self.stderr.write(f"Skipped {item['title']}: {exc}")
                continue
            topic = None
            if item.get("topic"):
                topic, _ = Topic.objects.get_or_create(subject=subject, number=item["topic"]["number"],
                                                       defaults={"title": item["topic"]["title"]})
            key = f"{item['level']}/{item['subject']}/{item['type']}/{item['title']}"
            res, created = Resource.objects.get_or_create(
                pk=uuid.uuid5(NAMESPACE, key),
                defaults={"subject": subject, "resource_type": rtype, "topic": topic, "title": item["title"],
                          "description": item.get("description", ""), "is_published": item.get("published", True)})
            for field, name in (("file", item.get("file")), ("video_file", item.get("video_file"))):
                if not name:
                    continue
                current = getattr(res, field)
                if current and current.storage.exists(current.name):
                    continue
                src = root / name
                with src.open("rb") as fh:
                    getattr(res, field).save(src.name, File(fh), save=False)
                res.save()
            done += 1
            self.stdout.write(f"{'Created' if created else 'Checked'}: {res.title}")
        self.stdout.write(f"Content ready ({done} items).")
