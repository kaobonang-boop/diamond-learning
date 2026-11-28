from django.db import migrations

# PSLE is hidden, not deleted: nothing is lost, and staff can switch it back on in /manage/ if it returns.


def forwards(apps, schema_editor):
    ExamLevel, Subject = apps.get_model("academics", "ExamLevel"), apps.get_model("academics", "Subject")
    ExamLevel.objects.filter(code="PSLE").update(is_active=False)
    Subject.objects.filter(level__code="PSLE").update(is_active=False)


def backwards(apps, schema_editor):
    ExamLevel, Subject = apps.get_model("academics", "ExamLevel"), apps.get_model("academics", "Subject")
    ExamLevel.objects.filter(code="PSLE").update(is_active=True)
    Subject.objects.filter(level__code="PSLE").update(is_active=True)


class Migration(migrations.Migration):
    dependencies = [("academics", "0004_richer_level_descriptions")]
    operations = [migrations.RunPython(forwards, backwards)]
