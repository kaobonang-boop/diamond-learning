import io
import mimetypes
import re
from urllib.parse import quote

from django_ratelimit.decorators import ratelimit

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.access import can_access_resource
from apps.academics.subject_art import sort_subjects
from apps.academics.models import AcademicYear, Subject
from apps.dashboard.activity import record
from apps.dashboard.models import StudentActivity
from apps.subscriptions.services import has_active_subscription

from .folders import BY_SLUG, FOLDERS
from .models import RecentlyViewedResource, Resource, ResourceType, SavedResource

SORTS = {"newest": ("-year__year", "-created_at"), "oldest": ("year__year", "created_at"), "title": ("title",)}


def _student_level(user):
    profile = getattr(user, "profile", None)
    return profile.level if profile else None


def _visible(user):
    """Everything a student of this level may SEE listed (access to open is checked separately)."""
    qs = Resource.objects.select_related("subject__level", "paper", "year", "resource_type").filter(is_published=True)
    level = _student_level(user)
    if user.is_staff and level is None:
        return qs
    return qs.filter(subject__level=level) if level else qs.none()


@login_required
def library(request):
    user = request.user
    level = _student_level(user)
    if level is None and not user.is_staff:
        return redirect("core:home")
    base = _visible(user)
    subjects = sort_subjects(Subject.objects.select_related("level").filter(is_active=True, level__is_active=True, **({"level": level} if level else {})))
    counts = dict(base.values_list("subject_id").annotate(n=Count("pk")))
    subject_cards = [{"subject": s, "count": counts.get(s.pk, 0)} for s in subjects]
    q = request.GET.get("q", "").strip()
    subject, year, paper, rtype = (request.GET.get(k, "") for k in ("subject", "year", "paper", "type"))
    sort = request.GET.get("sort", "newest")
    qs = base
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(subject__name__icontains=q))
    if subject.isdigit():
        qs = qs.filter(subject_id=subject)
    if year.isdigit():
        qs = qs.filter(year__year=year)
    if paper.isdigit():
        qs = qs.filter(paper__number=paper)
    if rtype:
        qs = qs.filter(resource_type__code=rtype)
    qs = qs.order_by(*SORTS.get(sort, SORTS["newest"]))
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    subscribed = has_active_subscription(user)
    saved_ids = set(SavedResource.objects.filter(user=user, resource__in=page.object_list).values_list("resource_id", flat=True))
    for r in page.object_list:
        r.user_can_open = can_access_resource(user, r)
        r.is_saved = r.pk in saved_ids
    params = request.GET.copy()
    params.pop("page", None)
    ctx = {
        "level": level, "page": page, "subjects": subjects, "subject_cards": subject_cards, "subscribed": subscribed,
        "years": AcademicYear.objects.filter(resources__in=base).distinct().order_by("-year"),
        "types": ResourceType.objects.filter(resources__in=base).distinct(),
        "paper_numbers": sorted(set(base.exclude(paper=None).values_list("paper__number", flat=True))),
        "f": {"q": q, "subject": subject, "year": year, "paper": paper, "type": rtype, "sort": sort},
        "qs": params.urlencode(), "total": qs.count(),
    }
    return render(request, "resources/library.html", ctx)


def _subject_or_404(user, pk):
    subject = get_object_or_404(Subject.objects.select_related("level"), pk=pk, is_active=True, level__is_active=True)
    level = _student_level(user)
    if level is not None and level.pk != subject.level_id:
        raise Http404
    if level is None and not user.is_staff:
        raise Http404
    return subject


@login_required
def subject_hub(request, pk):
    """Opening a subject shows its folders: past papers, notes, video lectures, topic questions and so on."""
    subject = _subject_or_404(request.user, pk)
    rows = _visible(request.user).filter(subject=subject).values_list("resource_type__code").annotate(n=Count("pk"))
    per_type = dict(rows)
    folders = [{**f, "count": sum(per_type.get(t, 0) for t in f["types"])} for f in FOLDERS]
    return render(request, "resources/subject_hub.html", {"subject": subject, "level": subject.level, "folders": folders,
                                                          "total": sum(f["count"] for f in folders)})


@login_required
def subject_folder(request, pk, folder):
    subject = _subject_or_404(request.user, pk)
    info = BY_SLUG.get(folder)
    if info is None:
        raise Http404
    qs = _visible(request.user).filter(subject=subject, resource_type__code__in=info["types"]).select_related("topic")
    items = list(qs.order_by("-year__year", "paper__number", "resource_type__order", "title"))
    if folder != "past-papers":
        items.sort(key=lambda r: (r.topic.number if r.topic_id else 10_000, r.resource_type.order, r.title))
    for r in items:
        r.user_can_open = can_access_resource(request.user, r)
    groups = []
    if folder == "past-papers":
        for r in items:
            y = r.year.year if r.year_id else None
            if not groups or groups[-1]["year"] != y:
                groups.append({"year": y, "papers": []})
            n = r.paper.number if r.paper_id else None
            if not groups[-1]["papers"] or groups[-1]["papers"][-1]["number"] != n:
                groups[-1]["papers"].append({"number": n, "items": []})
            groups[-1]["papers"][-1]["items"].append(r)
    topic_groups = []
    if folder != "past-papers":
        for r in items:
            t = r.topic if r.topic_id else None
            if not topic_groups or topic_groups[-1]["topic"] != t:
                topic_groups.append({"topic": t, "items": []})
            topic_groups[-1]["items"].append(r)
    return render(request, "resources/subject_folder.html", {
        "subject": subject, "level": subject.level, "folder": info, "items": items, "groups": groups, "topic_groups": topic_groups,
        "subscribed": has_active_subscription(request.user)})


def _open_or_404(request, pk):
    resource = get_object_or_404(Resource.objects.select_related("subject__level", "paper", "year", "resource_type"), pk=pk)
    # Unauthorised and non-existent look the same to avoid leaking what exists.
    if not request.user.is_authenticated:
        raise Http404
    return resource


@login_required
def detail(request, pk):
    resource = _open_or_404(request, pk)
    if not can_access_resource(request.user, resource):
        level = _student_level(request.user)
        if not resource.is_published or level is None or level.pk != resource.subject.level_id:
            raise Http404
        return render(request, "resources/locked.html", {"resource": resource}, status=403)
    related = None
    if resource.paper_id:
        others = Resource.objects.filter(paper=resource.paper, is_published=True).exclude(pk=resource.pk).select_related("resource_type")
        related = [r for r in others if can_access_resource(request.user, r)]
    record(request.user, StudentActivity.Action.VIEW, resource)
    if request.user.is_student:
        rv, created = RecentlyViewedResource.objects.get_or_create(user=request.user, resource=resource)
        if not created:
            rv.view_count += 1
            rv.save()
    is_saved = SavedResource.objects.filter(user=request.user, resource=resource).exists()
    companion = next((r for r in related or [] if r.resource_type.code in ("mark-scheme", "question-paper")), None)
    ctx = {"resource": resource, "related": related, "companion": companion, "is_saved": is_saved}
    if resource.is_hosted_video or not resource.is_video:
        # Our own files open in the full-screen protected reader, never as a downloadable file.
        ctx["pages"] = [] if resource.is_hosted_video else range(1, _page_count(resource) + 1)
        ctx["mark"] = _mark_text(request.user)
        return render(request, "resources/reader.html", ctx)
    return render(request, "resources/viewer.html", ctx)


@login_required
def side_by_side(request, pk, other_pk):
    a, b = _open_or_404(request, pk), _open_or_404(request, other_pk)
    if not (can_access_resource(request.user, a) and can_access_resource(request.user, b)) or a.paper_id != b.paper_id or not a.paper_id:
        raise Http404
    record(request.user, StudentActivity.Action.VIEW, a)
    record(request.user, StudentActivity.Action.VIEW, b)
    return render(request, "resources/side_by_side.html", {"left": a, "right": b, "left_pages": range(1, _page_count(a) + 1),
                                                           "right_pages": range(1, _page_count(b) + 1), "mark": _mark_text(request.user)})


def _stream(resource, disposition):
    try:
        fh = resource.file.open("rb")
    except (FileNotFoundError, ValueError, OSError):
        raise Http404
    filename = quote(f"{resource.title}.pdf")
    resp = FileResponse(fh, content_type="application/pdf")
    resp["Content-Disposition"] = f"{disposition}; filename*=UTF-8''{filename}"
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Length"] = resource.file_size or resource.file.size
    return resp


# ---- protected reader --------------------------------------------------------
# Students never receive the PDF or the MP4 as a file to keep. Pages are drawn on the server as watermarked
# images (the watermark names the signed-in student), and video is streamed with no download control.
# Staff may still fetch the original PDF to check what they uploaded.

def _pdf_bytes(resource):
    try:
        with resource.file.open("rb") as fh:
            return fh.read()
    except (FileNotFoundError, ValueError, OSError):
        raise Http404


def _page_count(resource):
    import pypdfium2 as pdfium
    try:
        return len(pdfium.PdfDocument(_pdf_bytes(resource)))
    except pdfium.PdfiumError:
        raise Http404


def _mark_text(user):
    return f"{user.get_full_name() or user.email} · {user.email} · #{user.pk}"


def _watermark(img, text):
    from PIL import Image, ImageDraw, ImageFont
    w, h = img.size
    font = ImageFont.load_default(size=max(14, w // 62))
    layer = Image.new("RGBA", (int(w * 1.5), int(h * 1.5)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    step_y, step_x = max(90, h // 9), int(font.getlength(text)) + 70
    for row, y in enumerate(range(0, layer.height, step_y)):
        for x in range(-step_x + (row % 2) * step_x // 2, layer.width, step_x):
            d.text((x, y), text, font=font, fill=(20, 40, 80, 46))
    layer = layer.rotate(28, resample=Image.BICUBIC, expand=False)
    left, top = (layer.width - w) // 2, (layer.height - h) // 2
    img = img.convert("RGBA")
    img.alpha_composite(layer.crop((left, top, left + w, top + h)))
    d = ImageDraw.Draw(img)
    foot = ImageFont.load_default(size=max(11, w // 90))
    d.text((12, h - foot.size - 8), "Diamond Learning · " + text, font=foot, fill=(20, 40, 80, 120))
    return img.convert("RGB")


@login_required
@ratelimit(key="user", rate="900/h", block=True)
def page_image(request, pk, number):
    import pypdfium2 as pdfium
    resource = _open_or_404(request, pk)
    if not can_access_resource(request.user, resource) or resource.is_video:
        raise Http404
    try:
        pdf = pdfium.PdfDocument(_pdf_bytes(resource))
        if not 1 <= number <= len(pdf):
            raise Http404
        page = pdf[number - 1]
        want = request.GET.get("w", "1100")
        width = min(max(int(want) if want.isdigit() else 1100, 600), 2200)
        img = page.render(scale=width / page.get_width()).to_pil()
    except pdfium.PdfiumError:
        raise Http404
    img = _watermark(img, _mark_text(request.user))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82, optimize=True)
    resp = HttpResponse(buf.getvalue(), content_type="image/jpeg")
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Disposition"] = "inline"
    return resp


def _iter_range(fh, start, end, chunk=256 * 1024):
    fh.seek(start)
    left = end - start + 1
    try:
        while left > 0:
            data = fh.read(min(chunk, left))
            if not data:
                break
            left -= len(data)
            yield data
    finally:
        fh.close()


@login_required
def video(request, pk):
    resource = _open_or_404(request, pk)
    if not can_access_resource(request.user, resource) or not resource.is_hosted_video:
        raise Http404
    try:
        fh = resource.video_file.open("rb")
        size = resource.video_file.size
    except (FileNotFoundError, ValueError, OSError):
        raise Http404
    start, end, status = 0, size - 1, 200
    m = re.match(r"bytes=(\d*)-(\d*)$", request.headers.get("Range", ""))
    if m and (m.group(1) or m.group(2)):
        if m.group(1):
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else size - 1
        else:
            start = max(size - int(m.group(2)), 0)
        end = min(end, size - 1)
        if start > end or start >= size:
            fh.close()
            resp = HttpResponse(status=416)
            resp["Content-Range"] = f"bytes */{size}"
            return resp
        status = 206
    resp = StreamingHttpResponse(_iter_range(fh, start, end), status=status, content_type="video/mp4")
    resp["Accept-Ranges"] = "bytes"
    resp["Content-Length"] = str(end - start + 1)
    if status == 206:
        resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    resp["Cache-Control"] = "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Disposition"] = "inline"
    return resp


@login_required
def file(request, pk):
    resource = _open_or_404(request, pk)
    if not request.user.is_staff or not can_access_resource(request.user, resource) or not resource.file:
        raise Http404
    return _stream(resource, "inline")


@login_required
def download(request, pk):
    resource = _open_or_404(request, pk)
    if not request.user.is_staff or not can_access_resource(request.user, resource) or not resource.file:
        raise Http404
    record(request.user, StudentActivity.Action.DOWNLOAD, resource)
    return _stream(resource, "attachment")


@login_required
@require_POST
def toggle_save(request, pk):
    resource = _open_or_404(request, pk)
    if not can_access_resource(request.user, resource) or not request.user.is_student:
        raise Http404
    obj, created = SavedResource.objects.get_or_create(user=request.user, resource=resource)
    if created:
        record(request.user, StudentActivity.Action.SAVE, resource)
        messages.success(request, "Saved to your dashboard.")
    else:
        obj.delete()
        record(request.user, StudentActivity.Action.UNSAVE, resource)
        messages.success(request, "Removed from your saved resources.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else "library:detail", *([] if nxt.startswith("/") else [pk]))
