from django.db import migrations

TYPES = [("notes", "Notes", 8, False), ("video-lecture", "Video lecture", 9, False), ("topic-questions", "Topic questions", 10, False)]


def seed(apps, schema_editor):
    ResourceType = apps.get_model("resources", "ResourceType")
    for code, name, order, paper in TYPES:
        ResourceType.objects.get_or_create(code=code, defaults={"name": name, "order": order, "is_paper_related": paper})


class Migration(migrations.Migration):
    dependencies = [("resources", "0003_video_lectures")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
