"""Photo and display order for subjects.

Photos live in static/img/subjects/ (see docs/photo-credits.md). A subject with no entry here
simply shows a plain tile, so adding a subject in /manage/ never breaks the page.
"""

PHOTO = {
    "English": "english", "English Language": "english", "Literature in English": "literature",
    "Mathematics": "mathematics", "Additional Mathematics": "additional-mathematics", "Statistics": "statistics",
    "Science": "science", "General Science": "science-general", "Science (Single Award)": "science", "Science (Double Award)": "science-double",
    "Biology": "biology", "Human and Social Biology": "human-social-biology", "Chemistry": "chemistry", "Physics": "physics",
    "Setswana": "setswana", "French": "french",
    "Social Studies": "social-studies", "Development Studies": "development-studies", "Geography": "geography", "History": "history",
    "Religious Education": "religion", "Religious and Moral Education": "religion", "Moral Education": "moral-education",
    "Agriculture": "agriculture-crops", "Animal Production": "animal-production", "Field Crop Production": "field-crop", "Horticulture": "horticulture",
    "Commerce": "commerce", "Commerce and Accounting": "accounting", "Commerce and Office Procedures": "office-procedures",
    "Business Studies": "business", "Accounting": "accounting",
    "Design and Technology": "design-technology", "Computer Studies": "computer",
    "Home Economics": "home", "Home Management": "home", "Food and Nutrition": "food", "Fashion and Fabrics": "fashion",
    "Art": "art", "Art and Design": "art-and-design", "Music": "music-piano", "Physical Education": "physical-education",
    "Hospitality and Tourism Studies": "hospitality",
}

# Where a level needs its own picture for the same subject name: (level code, subject name) -> key.
PHOTO_BY_LEVEL = {
    ("BGCSE", "Setswana"): "setswana-basket-2",
    ("JCE", "Agriculture"): "agriculture-vegetables",
    ("BGCSE", "English Language"): "english-writing",
    ("BGCSE", "French"): "french-arc",
    ("BGCSE", "Physical Education"): "pe-football",
    ("BGCSE", "Mathematics"): "mathematics-shapes",
    ("JCE", "Music"): "music-flute",
    ("BGCSE", "Religious Education"): "religion-glass",
}

# Core subjects first (Mathematics, the sciences, English, Setswana), then Agriculture, Social Studies and
# Moral Education, then everything else A to Z.
_FIRST = [
    "Mathematics", "Additional Mathematics",
    "Science", "General Science", "Science (Single Award)", "Science (Double Award)",
    "Biology", "Chemistry", "Physics", "Human and Social Biology",
    "English", "English Language",
    "Setswana",
    "Agriculture",
    "Social Studies",
    "Moral Education",
]
_RANK = {name: i for i, name in enumerate(_FIRST)}


def photo_for(name, level_code=None):
    return PHOTO_BY_LEVEL.get((level_code, name)) or PHOTO.get(name)


def sort_subjects(subjects):
    """Order subjects: core subjects, Agriculture, Social Studies, Moral Education, then the rest A to Z (level first when mixed)."""
    return sorted(subjects, key=lambda s: (s.level.order, _RANK.get(s.name, len(_FIRST)), s.name))


# Photos for the level panels on the home page (static/img/levels/<key>.jpg).
# Stock photos (unedited) of students in school uniform (see docs/photo-credits.md); replace by overwriting
# static/img/levels/jce.jpg and bgcse.jpg.
LEVEL_PHOTO = {"JCE": "jce", "BGCSE": "bgcse"}


# Home page strip: the subjects students find hardest come first, so a new visitor sees them straight away.
_STRIP_TIER_0 = [
    "Mathematics", "Additional Mathematics",
    "Science", "Science (Single Award)", "Science (Double Award)", "General Science",
    "Biology", "Chemistry", "Physics", "Human and Social Biology",
]
_STRIP_TIER_1 = [
    "Business Studies", "Statistics", "Accounting", "Commerce and Accounting",
    "Commerce and Office Procedures", "Commerce",
]


def _strip_rank(name):
    if name in _STRIP_TIER_0:
        return (0, _STRIP_TIER_0.index(name))
    if name in _STRIP_TIER_1:
        return (1, _STRIP_TIER_1.index(name))
    if name in ("English", "English Language"):
        return (2, 0)
    return (3, 0)


def strip_subjects(levels, limit=18):
    """A mixed, photo-bearing selection of subjects for the home page strip.

    Order: Mathematics and the sciences first, then Business Studies, Statistics and Accounting, then English, then the rest
    (A to Z). The same subject at two levels sits side by side. A subject whose photo is
    already in the strip is skipped.
    """
    from apps.academics.models import Subject
    subjects = Subject.objects.select_related("level").filter(level__in=levels, is_active=True)
    ordered = sorted(subjects, key=lambda s: (_strip_rank(s.name), s.name, s.level.order))
    chosen, seen = [], set()
    for subject in ordered:
        key = photo_for(subject.name, subject.level.code)
        if key and key not in seen:
            seen.add(key)
            chosen.append(subject)
    return chosen[:limit]
