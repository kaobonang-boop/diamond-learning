from django.db import migrations

# code: (old seed text, new text). Only replaced while the old text is unchanged,
# so descriptions edited by staff are never overwritten.
TEXT = {
    "PSLE": (
        "Build strong foundations and prepare with purpose.",
        "Preparation for the end-of-primary examination written at Standard 7. "
        "Study notes, topic questions and past papers are organised by subject and topic, "
        "so pupils can revise one topic at a time and then practise in the style of the real paper.",
    ),
    "JCE": (
        "Strengthen your understanding and sharpen your exam technique.",
        "For Form 3 students sitting the Junior Certificate Examination. "
        "Revise subject by subject with study notes and topic questions, "
        "then work through past papers to sharpen your exam technique before the real thing.",
    ),
    "BGCSE": (
        "Get exam-ready with structured resources and focused practice.",
        "For Form 5 students working towards the Botswana General Certificate of Secondary Education. "
        "Find study notes, topic questions and past papers for each subject, "
        "arranged by year and paper so you can practise exactly the way the examination is set.",
    ),
}


def forwards(apps, schema_editor):
    ExamLevel = apps.get_model("academics", "ExamLevel")
    for code, (old, new) in TEXT.items():
        ExamLevel.objects.filter(code=code, description=old).update(description=new)


def backwards(apps, schema_editor):
    ExamLevel = apps.get_model("academics", "ExamLevel")
    for code, (old, new) in TEXT.items():
        ExamLevel.objects.filter(code=code, description=new).update(description=old)


class Migration(migrations.Migration):
    dependencies = [("academics", "0003_seed_bec_subjects")]
    operations = [migrations.RunPython(forwards, backwards)]
