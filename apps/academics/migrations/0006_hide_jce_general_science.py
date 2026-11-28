from django.db import migrations

# BEC's JCE timetables (2023 and 2025) list General Science Papers 1 and 2 (43/1 and 43/2) as "for private candidates
# only": school students sit Science (14). The subject is hidden, not deleted, so staff can switch it back on in /manage/.


def forwards(apps, schema_editor):
    Subject = apps.get_model("academics", "Subject")
    Subject.objects.filter(level__code="JCE", name="General Science").update(is_active=False)


def backwards(apps, schema_editor):
    Subject = apps.get_model("academics", "Subject")
    Subject.objects.filter(level__code="JCE", name="General Science").update(is_active=True)


class Migration(migrations.Migration):
    dependencies = [("academics", "0005_retire_psle")]
    operations = [migrations.RunPython(forwards, backwards)]
