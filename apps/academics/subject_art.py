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

# English first, then Mathematics, then the sciences, then everything else A to Z.
_FIRST = [
    "English", "English Language",
    "Mathematics", "Additional Mathematics",
    "Science", "General Science", "Science (Single Award)", "Science (Double Award)",
    "Biology", "Chemistry", "Physics", "Human and Social Biology",
]
_RANK = {name: i for i, name in enumerate(_FIRST)}


def photo_for(name, level_code=None):
    return PHOTO_BY_LEVEL.get((level_code, name)) or PHOTO.get(name)


def sort_subjects(subjects):
    """Order subjects: English, Mathematics, sciences, then the rest alphabetically (level first when mixed)."""
    return sorted(subjects, key=lambda s: (s.level.order, _RANK.get(s.name, len(_FIRST)), s.name))


# Photos for the level panels on the home page (static/img/levels/<key>.jpg).
# Stock photos of students in school uniform (credits in docs/photo-credits.md). Swap for photos of the
# actual school uniforms by replacing static/img/levels/jce.jpg and bgcse.jpg.
LEVEL_PHOTO = {"JCE": "jce", "BGCSE": "bgcse"}


def strip_subjects(levels, limit=14):
    """A mixed, photo-bearing selection of subjects for the home page strip.

    Takes each level's subjects in display order and alternates between levels, so a visitor
    sees both JCE and BGCSE; skips a subject whose photo is already in the strip.
    """
    from itertools import zip_longest
    from apps.academics.models import Subject
    per_level = []
    for level in levels:
        subjects = sort_subjects(Subject.objects.select_related("level").filter(level=level, is_active=True))
        per_level.append(subjects)
    chosen, seen = [], set()
    for group in zip_longest(*per_level):
        for subject in group:
            if subject is None:
                continue
            key = photo_for(subject.name, subject.level.code)
            if key and key not in seen:
                seen.add(key)
                chosen.append(subject)
    return chosen[:limit]
