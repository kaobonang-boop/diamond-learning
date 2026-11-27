"""
The academic structure: Level -> Subject -> Year -> Paper.

Everything here is admin-managed data, so a change in Botswana's syllabuses or
subject offerings never needs a code change.
"""
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ExamLevel(models.Model):
    code = models.CharField(max_length=10, unique=True, help_text="Short code, e.g. PSLE, JCE, BGCSE.")
    name = models.CharField(max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "code"]

    def __str__(self):
        return self.code


class Subject(models.Model):
    level = models.ForeignKey(ExamLevel, on_delete=models.PROTECT, related_name="subjects")
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["level__order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["level", "slug"], name="unique_subject_slug_per_level"),
            models.UniqueConstraint(fields=["level", "name"], name="unique_subject_name_per_level"),
        ]

    def __str__(self):
        return f"{self.name} ({self.level.code})"


class AcademicYear(models.Model):
    year = models.PositiveSmallIntegerField(
        unique=True, validators=[MinValueValidator(1990), MaxValueValidator(2100)]
    )

    class Meta:
        ordering = ["-year"]

    def __str__(self):
        return str(self.year)


class ExaminationPeriod(models.Model):
    """The window a level sits its examinations. Subscriptions never run past ends_on."""

    level = models.ForeignKey(ExamLevel, on_delete=models.CASCADE, related_name="periods")
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name="periods")
    name = models.CharField(max_length=120, blank=True)
    starts_on = models.DateField()
    ends_on = models.DateField(help_text="Final day of the examination period.")

    class Meta:
        ordering = ["-ends_on"]
        constraints = [
            models.UniqueConstraint(fields=["level", "academic_year"], name="one_period_per_level_year"),
            models.CheckConstraint(condition=models.Q(ends_on__gte=models.F("starts_on")), name="period_ends_after_start"),
        ]

    def __str__(self):
        return self.name or f"{self.level.code} {self.academic_year}"

    def clean(self):
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValidationError("The final day cannot be before the first day.")


class ProgressionRule(models.Model):
    """After a level's examination period ends, students are invited to move up."""

    from_level = models.ForeignKey(ExamLevel, on_delete=models.CASCADE, related_name="progression_from")
    to_level = models.ForeignKey(ExamLevel, on_delete=models.CASCADE, related_name="progression_to")
    prompt_text = models.CharField(
        max_length=240,
        blank=True,
        help_text="Shown to students once their examination period has ended. Leave blank for the default.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["from_level", "to_level"], name="unique_progression_rule"),
            models.CheckConstraint(condition=~models.Q(from_level=models.F("to_level")), name="progression_different_levels"),
        ]

    def __str__(self):
        return f"{self.from_level.code} -> {self.to_level.code}"


class Paper(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="papers")
    year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="papers")
    number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(20)])
    title = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-year__year", "subject__name", "number"]
        constraints = [
            models.UniqueConstraint(fields=["subject", "year", "number"], name="unique_paper_per_subject_year"),
        ]

    def __str__(self):
        return f"{self.subject.name} {self.year} Paper {self.number}"
