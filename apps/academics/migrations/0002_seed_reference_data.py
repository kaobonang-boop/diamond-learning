from django.db import migrations

LEVELS = [
    ("PSLE", "Primary School Leaving Examination", 1, "Build strong foundations and prepare with purpose."),
    ("JCE", "Junior Certificate Examination", 2, "Strengthen your understanding and sharpen your exam technique."),
    ("BGCSE", "Botswana General Certificate of Secondary Education", 3, "Get exam-ready with structured resources and focused practice."),
]


def seed(apps, schema_editor):
    ExamLevel = apps.get_model("academics", "ExamLevel")
    ProgressionRule = apps.get_model("academics", "ProgressionRule")
    for code, name, order, description in LEVELS:
        ExamLevel.objects.get_or_create(code=code, defaults={"name": name, "order": order, "description": description})
    jce = ExamLevel.objects.get(code="JCE")
    bgcse = ExamLevel.objects.get(code="BGCSE")
    ProgressionRule.objects.get_or_create(from_level=jce, to_level=bgcse)


class Migration(migrations.Migration):
    dependencies = [("academics", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
