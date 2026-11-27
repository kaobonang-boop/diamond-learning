from django.db import migrations

TYPES = [
    ("question-paper", "Question paper", 1, True),
    ("mark-scheme", "Mark scheme", 2, True),
    ("examiner-report", "Examiner report", 3, True),
    ("syllabus", "Syllabus document", 4, False),
    ("revision-notes", "Revision notes", 5, False),
    ("study-guide", "Study guide", 6, False),
    ("other", "Other learning resource", 7, False),
]


def seed(apps, schema_editor):
    ResourceType = apps.get_model("resources", "ResourceType")
    for code, name, order, paper in TYPES:
        ResourceType.objects.get_or_create(code=code, defaults={"name": name, "order": order, "is_paper_related": paper})


class Migration(migrations.Migration):
    dependencies = [("resources", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
