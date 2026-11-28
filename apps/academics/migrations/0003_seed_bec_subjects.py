"""Subjects taken from the Botswana Examinations Council published timetables.

PSLE: 2026 timetable (bec.co.bw, 07.01.2026). BGCSE: 2026 timetable (19.05.26), standard syllabuses only.
JCE: checked against the 2026 JCE final timetable (EA/AA/P03/T02.v2, dated 01 Feb 2026): the same 17 syllabuses.
Administrators can add, rename or deactivate subjects in /manage/ afterwards. get_or_create: safe to re-run.
"""
from django.db import migrations
from django.utils.text import slugify

SUBJECTS = {
    "PSLE": ["Setswana", "English", "Mathematics", "Science", "Social Studies", "Agriculture", "Religious and Moral Education"],
    "JCE": ["Setswana", "English", "Mathematics", "Science", "Social Studies", "Agriculture", "Design and Technology", "Moral Education",
            "Home Economics", "Commerce and Office Procedures", "Commerce and Accounting", "Religious Education", "French", "Art", "Music",
            "Physical Education", "General Science"],
    "BGCSE": ["Additional Mathematics", "Statistics", "Religious Education", "Geography", "Business Studies", "Science (Single Award)",
              "Science (Double Award)", "History", "Hospitality and Tourism Studies", "Mathematics", "English Language", "Chemistry", "Physics",
              "Biology", "Human and Social Biology", "Social Studies", "Development Studies", "Literature in English", "Design and Technology",
              "Computer Studies", "Commerce", "Agriculture", "Food and Nutrition", "Fashion and Fabrics", "Home Management", "Accounting",
              "Physical Education", "Music", "French", "Setswana", "Art and Design", "Animal Production", "Field Crop Production", "Horticulture"],
}


def seed(apps, schema_editor):
    ExamLevel, Subject = apps.get_model("academics", "ExamLevel"), apps.get_model("academics", "Subject")
    for code, names in SUBJECTS.items():
        level = ExamLevel.objects.filter(code=code).first()
        if level is None:
            continue
        for name in names:
            Subject.objects.get_or_create(level=level, name=name, defaults={"slug": slugify(name)})


class Migration(migrations.Migration):
    dependencies = [("academics", "0002_seed_reference_data")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
