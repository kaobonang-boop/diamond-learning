"""The folders a student sees when they open a subject. Each folder gathers one or more resource types."""

FOLDERS = [
    {"slug": "past-papers", "title": "Past papers", "blurb": "Question papers with their mark schemes and examiner reports, year by year.",
     "types": ["question-paper", "mark-scheme", "examiner-report"]},
    {"slug": "notes", "title": "Notes", "blurb": "Clear notes written to the current course outline, topic by topic.",
     "types": ["notes", "revision-notes", "study-guide"]},
    {"slug": "video-lectures", "title": "Video lectures", "blurb": "Animated lessons with real examples. Watch and rewatch as often as you need.",
     "types": ["video-lecture"]},
    {"slug": "topic-questions", "title": "Topic questions", "blurb": "Exam-style questions grouped by topic, with answers to check yourself.",
     "types": ["topic-questions"]},
    {"slug": "syllabus", "title": "Syllabus", "blurb": "The official syllabus, so you know exactly what can be examined.",
     "types": ["syllabus"]},
    {"slug": "extras", "title": "Formula sheets and extras", "blurb": "Quick-reference sheets, exam tips and other helpful material.",
     "types": ["other"]},
]
BY_SLUG = {f["slug"]: f for f in FOLDERS}
