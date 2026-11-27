from django.contrib import admin

from . import models

for m in (models.ExamLevel, models.Subject, models.AcademicYear, models.ExaminationPeriod, models.ProgressionRule, models.Paper):
    admin.site.register(m)
