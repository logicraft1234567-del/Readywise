import datetime
import json, re, time
from datetime import date, timedelta
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.conf import settings
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import *
from .services import team, agents, ai, logic, docs, tts, stt, storage, kinds, panelplan, langs, wizard, factcheck, planner, live, lobby, schedule, warmup
from .services import transcript as tsq, findings as fnd
from . import jobs

AVATARS = ["img/i06.png","img/i07.png","img/i08.png","img/i09.png","img/i10.png","img/i11.png","img/i12.png","img/i13.png","img/i19.png"]
KIND_CARDS = kinds.cards()
LIMITS = {"normal":0,"challenging":120,"high_pressure":60,"executive":90,"unknown":90}

def ajax(fn):
    def w(*a, **k):
        try: return fn(*a, **k)
        except ai.AIError as e: return JsonResponse({"error": str(e)}, status=400)
    w.__name__ = fn.__name__; return w

def mine(model, request, pk, owner=False):
    """The person's own object. Teammates who accepted an invitation share the workspace, its sessions and reports; owner=True is for what only the coordinator may do."""
    allowed = Workspace.objects.filter(user=request.user) if owner else team.workspaces_for(request.user)
    return get_object_or_404(allowed, pk=pk) if model is Workspace else get_object_or_404(model.objects.filter(workspace__in=allowed), pk=pk)

FAQS = [("Is ReadyWise a mock interview website?","No. It is a preparation department: it researches your opportunity, builds a panel, trains you, runs the interview and adjusts your plan."),
("Does it predict whether I will get the job, place or visa?","No. Visa, admission and scholarship simulations are practice only. ReadyWise shows a transparent readiness picture and never a hiring probability."),
("Where does the research come from?","Groq's web-search model. Each finding is marked confirmed, candidate-reported or inferred, with a confidence level. Forum posts are never treated as company policy."),
("Do I need a camera?","The camera is optional. You can answer by voice or by typing. Recording only starts if you tick the consent box."),
("Can I create my own interviewer?","Yes. Set a name, role, personality, focus areas and difficulty, then reuse that interviewer in any workspace."),
("What happens if I miss a day?","The scheduler moves missed tasks onto the days you have left. Nothing essential is dropped silently.")]
# ---------- public ----------
def guide(request):
    logic.ensure_seed()
    return render(request, "core/guide.html", {"team": Interviewer.objects.filter(owner=None)[:3]})

def landing(request):
    if request.user.is_authenticated: return redirect("dashboard")
    logic.ensure_seed()
    return render(request, "core/landing.html", {"team": Interviewer.objects.filter(owner=None)[:9], "faqs": FAQS})

@require_POST
def contact(request):
    Contact.objects.create(name=request.POST.get("name", "")[:80], email=request.POST.get("email", ""), message=request.POST.get("message", ""))
    messages.success(request, "Thanks. Your message has been received.")
    return redirect("/#contact")

def register(request):
    if request.user.is_authenticated: return redirect("dashboard")
    if request.method == "POST":
        u, e, p = request.POST.get("username", "").strip(), request.POST.get("email", ""), request.POST.get("password", "")
        if len(p) < 8: messages.error(request, "Use a password with at least 8 characters.")
        elif not u or User.objects.filter(username__iexact=u).exists(): messages.error(request, "That username is taken. Pick another one, or log in if it's yours.")
        else:
            try:
                with transaction.atomic(): user = User.objects.create_user(u, e, p)
            except IntegrityError:  # a double submit created it a moment ago
                messages.error(request, "That username was just taken. If it's yours, log in instead.")
            else: agents.profile_of(user); login(request, user); return redirect("welcome")
    return render(request, "core/auth.html", {"mode": "register", "team": Interviewer.objects.filter(owner=None)[:5]})

def login_view(request):
    if request.user.is_authenticated: return redirect("dashboard")
    if request.method == "POST":
        user = authenticate(request, username=request.POST.get("username"), password=request.POST.get("password"))
        if user: login(request, user); return redirect(request.GET.get("next") or "dashboard")
        messages.error(request, "Wrong username or password.")
    return render(request, "core/auth.html", {"mode": "login", "team": Interviewer.objects.filter(owner=None)[:5]})

def logout_view(request): logout(request); return redirect("landing")

# ---------- app ----------
def _upcoming(rows):
    """The interview to put first: the nearest one that still has a date ahead, otherwise the most recent one."""
    dated = [r for r in rows if r["left"] is not None and r["left"] >= 0]
    return min(dated, key=lambda r: r["left"]) if dated else (rows[0] if rows else None)

@login_required
def dashboard(request):
    """Only what matters today: the interview coming up, today's tasks, the score trend and the interviews in progress. The deeper analysis is on the Analytics page."""
    logic.ensure_seed(); p = agents.profile_of(request.user); today = date.today()
    rows = []
    for w in team.workspaces_for(request.user).order_by("-created"):
        t = w.tasks.count(); d = w.tasks.filter(done=True).count(); sess = w.sessions.filter(status="done").count()
        steps = [bool(w.researched_at), t > 0, sess > 0]
        nxt = ["Run research", "Generate your plan", "Sit your first interview"][steps.index(False)] if False in steps else "Keep practising"
        rows.append({"w": w, "pct": round(100 * d / t) if t else 0, "tasks": t, "done": d, "sessions": sess, "steps": steps, "next": nxt,
                     "left": (w.date - today).days if w.date and not w.general else None, "panel": list(w.panel.all()), "diff": w.get_difficulty_display(), "kind_icon": kinds.profile(w.kind)["icon"]})
    hour = timezone.localtime().hour; hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    progress = planner.progress(request.user); focus = _upcoming(rows)
    due = team.tasks_for(request.user).filter(done=False, due__lte=today).count()
    done_sessions = Session.objects.filter(workspace__in=team.workspaces_for(request.user), status="done").count()
    graph = {"series": progress["series"]}   # only the score line is drawn here
    return render(request, "core/dashboard.html", {"rows": rows, "others": [r for r in rows if r is not focus], "focus": focus, "profile": p, "hello": hello,
        "display_name": (p.full_name.split()[0] if p.full_name else request.user.username), "progress": progress, "graph": graph,
        "stats": {"due": due, "sessions": done_sessions}})

@login_required
def analytics(request):
    """The full analysis: skills first against latest, the skills memory, daily activity, plan completion and every evaluated session."""
    logic.ensure_seed(); mem = {m.category: round(m.score) for m in MemoryItem.objects.filter(user=request.user)}
    progress = planner.progress(request.user); scored = list(mem.values())
    sessions = Session.objects.filter(workspace__in=team.workspaces_for(request.user), status="done").select_related("workspace", "evaluation").order_by("-started_at")[:12]
    return render(request, "core/analytics.html", {"progress": progress, "mem_json": json.dumps([mem.get(c, 0) for c, _ in CATS]), "labels": json.dumps([l for _, l in CATS]),
        "mem": [(l, mem.get(c)) for c, l in CATS], "sessions": sessions, "avg": round(sum(scored) / len(scored)) if scored else None})

@login_required
def search(request):
    """Header search: the person's own interviews, prep tasks, reports and interviewers. With nothing typed it offers recent interviews and today's tasks."""
    from django.db.models import Q
    q = request.GET.get("q", "").strip()[:80]; u = request.user; today = date.today(); groups = []
    def add(label, items):
        if items: groups.append({"label": label, "items": items})
    def ws_item(w): return {"icon": "folder", "title": w.title, "sub": " ".join(x for x in (w.company, w.position) if x) or w.get_kind_display(), "url": f"/w/{w.pk}/"}
    def task_item(t): return {"icon": "circle-check" if t.done else "circle", "title": t.title, "sub": f"{t.workspace.title}, {'done' if t.done else 'due ' + t.due.strftime('%b %d')}", "url": f"/tasks/?w={t.workspace_id}#t{t.pk}"}
    if not q:
        add("Recent interviews", [ws_item(w) for w in team.workspaces_for(u).order_by("-created")[:4]])
        add("Due today", [task_item(t) for t in team.tasks_for(u).filter(done=False, due__lte=today).select_related("workspace")[:4]])
        return JsonResponse({"q": q, "groups": groups})
    add("Interviews", [ws_item(w) for w in team.workspaces_for(u).filter(Q(title__icontains=q) | Q(company__icontains=q) | Q(position__icontains=q)).order_by("-created")[:5]])
    add("Prep tasks", [task_item(t) for t in team.tasks_for(u).filter(Q(title__icontains=q) | Q(detail__icontains=q)).select_related("workspace").order_by("done", "due")[:6]])
    sess = Session.objects.filter(workspace__in=team.workspaces_for(u), status="done").filter(Q(workspace__title__icontains=q) | Q(workspace__company__icontains=q) | Q(evaluation__summary__icontains=q)).select_related("workspace", "evaluation").order_by("-started_at").distinct()[:4]
    add("Reports", [{"icon": "file-text", "title": s.workspace.title, "sub": f"{timezone.localtime(s.started_at):%b %d, %Y}" + (f", score {s.evaluation.overall}" if getattr(getattr(s, "evaluation", None), "overall", None) is not None else ""), "url": f"/report/{s.pk}/"} for s in sess])
    add("Interviewers", [{"icon": "user-round", "title": i.name, "sub": i.position, "url": "/interviewers/"} for i in Interviewer.objects.filter(Q(owner=None) | Q(owner=u)).filter(Q(name__icontains=q) | Q(position__icontains=q) | Q(expertise__icontains=q))[:4]])
    return JsonResponse({"q": q, "groups": groups})

def _save_profile(request, p):
    """Save profile answers from either the full profile page or the guided welcome flow. Only fields that were sent are changed."""
    for f in ("full_name", "education", "experience", "skills", "interests"):
        if f in request.POST: setattr(p, f, request.POST.get(f, "")[:4000])
    if "language" in request.POST: p.language = request.POST.get("language") if request.POST.get("language") in dict(langs.LANGS) else "English"
    if "style" in request.POST: p.style = request.POST.get("style") if request.POST.get("style") in ("friendly", "balanced", "strict") else "balanced"
    new_cv = bool(request.FILES.get("cv"))
    if new_cv: p.cv_text = docs.extract_text(request.FILES["cv"])
    p.save()
    if (new_cv or request.POST.get("reanalyse")) and p.cv_text:
        try: agents.analyse_cv(p); messages.success(request, "Profile saved and your CV was analysed.")
        except ai.AIError as e: messages.error(request, f"Profile saved, but the CV analysis failed: {e}")
    else: messages.success(request, "Profile saved.")

@login_required
def profile(request):
    p = agents.profile_of(request.user)
    if request.method == "POST":
        _save_profile(request, p); return redirect("profile")
    return render(request, "core/profile.html", {"p": p, "langs": [n for n, _ in langs.LANGS]})

SKILL_IDEAS = ["Communication", "Teamwork", "Problem solving", "Leadership", "Excel", "Python", "Writing", "Public speaking", "Data analysis", "Project management"]
FIELD_IDEAS = ["Software engineering", "Data and AI", "Finance", "Marketing", "Product", "Design", "Consulting", "Healthcare", "Research", "Startups"]

def welcome_config(p):
    """The guided first-time profile flow: one question at a time, all skippable."""
    style = [{"value": "friendly", "label": "Friendly", "desc": "Warm and encouraging. Good for building confidence.", "icon": "smile"},
             {"value": "balanced", "label": "Balanced", "desc": "Professional, fair and realistic.", "icon": "scale"},
             {"value": "strict", "label": "Strict", "desc": "Exacting and challenging, like a tough panel.", "icon": "flame"}]
    steps = [
        {"id": "intro", "type": "intro", "q": "Hi, I'm your ReadyWise coach", "help": "Let's get to know you in about a minute, so every question I ask is about your real story. You can skip anything and fill it in later.", "cta": "Let's go", "say": "Welcome! This only takes a minute."},
        {"id": "name", "name": "full_name", "type": "text", "label": "Name", "q": "First things first: what should your interviewers call you?", "ph": "Your name", "eg": "Ada Okafor", "say": "I'll make sure the panel gets it right."},
        {"id": "lang", "name": "language", "type": "select", "label": "Language", "q": "Which language do you want to practise in, {name}?", "help": "I'll ask the questions and write your feedback in it.", "options": [{"value": n, "label": n} for n, _ in langs.LANGS], "say": "Nice to meet you, {name}!"},
        {"id": "style", "name": "style", "type": "select", "label": "Interviewer style", "q": "How tough should your interviewers be?", "help": "You can change this any time.", "options": style, "say": "Pick the vibe you want to train with."},
        {"id": "edu", "name": "education", "type": "textarea", "label": "Education", "q": "Tell me about your education.", "help": "School, degree, courses, anything you're proud of.", "ph": "", "eg": "BSc Computer Science, University of Lagos, 2024. Final project on fraud detection."},
        {"id": "exp", "name": "experience", "type": "textarea", "label": "Experience", "q": "What work or project experience do you have?", "help": "Jobs, internships, volunteering, side projects. Numbers help.", "eg": "Interned at a fintech for 3 months, built a dashboard used by 40 agents.", "say": "This is gold for realistic questions."},
        {"id": "skills", "name": "skills", "type": "tags", "label": "Skills", "q": "What are your strongest skills?", "help": "Type a skill and press Enter, or tap a suggestion.", "suggest": SKILL_IDEAS, "ph": "Type a skill and press Enter"},
        {"id": "interests", "name": "interests", "type": "tags", "label": "Career interests", "q": "What roles or fields are you aiming for?", "help": "This helps me recommend the right kind of practice.", "suggest": FIELD_IDEAS, "ph": "Type a field and press Enter"},
        {"id": "cv", "type": "file", "file": "cv", "accept": ".pdf,.docx,.txt", "label": "CV", "q": "Got a CV? Drop it here.", "help": "I'll read it and turn it into a profile, so interviewers ask about your real background. Skip if you don't have it handy.", "dropLabel": "Drop your CV here, or click to choose", "say": "Last one. Then you're done!"},
    ]
    return {"mode": "profile", "steps": steps, "user": "", "values": {"full_name": p.full_name, "language": p.language or "English", "style": p.style or "balanced", "education": p.education, "experience": p.experience, "skills": p.skills, "interests": p.interests},
            "skipAll": {"label": "Skip setup", "next": "dashboard"}, "launchTitle": "Setting up your space", "launch": ["Saving your answers…", "Reading your CV, if you added one…", "Getting your dashboard ready…"],
            "finish": {"title": "You're all set, {name}!", "text": "Your profile is ready. Let's create your first interview and I'll research it, pick your panel and build your plan.",
                       "buttons": [{"label": "Create my first interview →", "next": "interview", "primary": True}, {"label": "Take me to my dashboard", "next": "dashboard"}]}}

@login_required
def welcome(request):
    p = agents.profile_of(request.user)
    if request.method == "POST":
        _save_profile(request, p); return redirect("ws_new" if request.POST.get("next") == "interview" else "dashboard")
    return render(request, "core/welcome.html", {"cfg": welcome_config(p)})

@login_required
@require_POST
@ajax
def wizard_adapt(request):
    """After each answer in the new-interview flow: what should be asked next for this person?"""
    d = json.loads(request.body or b"{}"); kind = d.get("kind")
    if kind not in kinds.PROFILES: return JsonResponse({"error": "Unknown interview type."}, status=400)
    raw = d.get("answers") if isinstance(d.get("answers"), dict) else {}
    ans = {str(k)[:30]: str(v)[:wizard.DOC_CHARS + 200] for k, v in raw.items()}
    rem = [str(k)[:30] for k in (d.get("remaining") or [])][:40]
    cust = [{"key": str(c.get("key"))[:6], "q": str(c.get("q", ""))[:200], "answered": bool(c.get("answered"))} for c in (d.get("custom") or []) if isinstance(c, dict)][:wizard.MAX_EXTRA]
    return JsonResponse(wizard.adapt(kind, ans, rem, cust))

@login_required
@require_POST
def wizard_docs(request):
    """The quick check just before the flow asks for documents: which ones does this interview expect? Always answers (falls back to a short list)."""
    try: d = json.loads(request.body or b"{}")
    except ValueError: d = {}
    kind = d.get("kind")
    if kind not in kinds.PROFILES: return JsonResponse({"error": "Unknown interview type."}, status=400)
    return JsonResponse(wizard.docs_research(kind, str(d.get("company", "")), str(d.get("position", "")), str(d.get("jd", ""))))

DOC_TEXT_MAX = 6000

@login_required
@require_POST
def wizard_doc(request):
    """Reads an uploaded CV or document and sends back its text, so the guide can see it, the person can check what was read, and the
    questions that follow are about what is really in it."""
    f = request.FILES.get("file")
    if not f: return JsonResponse({"error": "No file was sent."}, status=400)
    if f.size > 8 * 1024 * 1024: return JsonResponse({"error": "That file is too big. Use one under 8 MB, or paste the text."}, status=400)
    try: text = docs.extract_text(f)
    except Exception: return JsonResponse({"error": "I could not open that file. Use a PDF, Word or text file, or paste the text."}, status=400)
    text = "\n".join(l.strip() for l in text.replace("\r", "").split("\n")).strip()
    text = "\n".join(l for i, l in enumerate(text.split("\n")) if l or (i and text.split("\n")[i - 1]))   # collapse runs of blank lines
    if len(text) < 20: return JsonResponse({"error": "I could not find any text in that file (a scanned page, perhaps). Paste the text instead."}, status=400)
    return JsonResponse({"text": text[:DOC_TEXT_MAX], "truncated": len(text) > DOC_TEXT_MAX})

def _read_doc(P, FILES, text_name, file_name):
    """The text of a document question: what was typed or filled in wins; otherwise the uploaded file is read on the server."""
    txt = P.get(text_name, "").strip()
    f = FILES.get(file_name)
    if not txt and f:
        try: txt = docs.extract_text(f).strip()
        except Exception: txt = ""
    return txt

@login_required
def workspace_new(request):
    if request.method == "POST":
        P = request.POST; kind = P.get("kind") if P.get("kind") in kinds.PROFILES else "startup"; pf = kinds.profile(kind); pre = kind + "__"
        jd = _read_doc(P, request.FILES, pre + "jd", "jd")
        dk = kinds.doc(kind)["key"]; mydoc = _read_doc(P, request.FILES, pre + dk, "doc_" + dk)[:12000]   # the required document: CV, pitch deck...
        prof = agents.profile_of(request.user)
        if not mydoc and dk == "cv" and prof.cv_text: mydoc = prof.cv_text[:12000]                          # fall back on the CV saved in the profile
        details = {f["short"]: P.get(pre + f["key"], "").strip()[:900] for f in pf["fields"] if P.get(pre + f["key"], "").strip()}
        for n in range(1, wizard.MAX_EXTRA + 1):   # follow-up questions the guide added for this person: the answer and the label travel together
            a_, q_ = P.get(f"{pre}x{n}", "").strip(), P.get(f"{pre}xq{n}", "").strip()
            if a_ and q_: details[q_[:60]] = a_[:900]
        d = P.get("date") or None; company = P.get(pre + "company", ""); position = P.get(pre + "position", "")
        ws = Workspace.objects.create(user=request.user, title=P.get("title") or f"{company} {position}".strip() or pf["label"], kind=kind, company=company, position=position, date=d, general=not d,
            duration=int(P.get("duration") or pf["duration"]), fmt=pf["format"], known_interviewers=P.get("known_interviewers", "")[:500], prep_days=int(P.get("prep_days") or 7), job_description=jd, details=details,
            documents={dk: mydoc} if mydoc else {})
        try: plan = json.loads(P.get("docs_manifest") or "[]")
        except ValueError: plan = []
        keep, have = [], {}
        for m in (plan if isinstance(plan, list) else [])[:8]:   # the documents the quick check found: what was given is saved with the same keys the workspace checklist uses
            if not isinstance(m, dict): continue
            mk = re.sub(r"[^a-z0-9_]", "", str(m.get("key", "")).lower())[:30]
            if not mk or not str(m.get("label", "")).strip(): continue
            keep.append({"key": mk, "label": str(m["label"])[:90], "why": str(m.get("why", ""))[:200], "must": bool(m.get("must", True))})
            txt = _read_doc(P, request.FILES, pre + "doc_" + mk, "xdoc_" + mk)[:DOC_TEXT_MAX]
            if txt: have["doc_" + mk] = txt
        if keep or have: ws.docs_plan = keep; ws.documents = dict(ws.documents or {}, **have); ws.save(update_fields=["docs_plan", "documents"])
        if dk == "cv" and mydoc and not prof.cv_text: prof.cv_text = mydoc; prof.save()   # first CV ever given: keep it on the profile so the next interview starts with it
        logic.ensure_seed(); panelplan.allocate(ws)  # the system assigns the panel and difficulty
        if kind in kinds.TEAM_KINDS and P.get(pre + "teammates", "").strip(): team.invite(ws, P.get(pre + "teammates"), request.user)   # becomes the coordinator of the team they list
        return redirect("ws", pk=ws.pk)
    return render(request, "core/ws_new.html", {"cfg": interview_config(request.GET.get("kind", ""), agents.profile_of(request.user)), "doc_files": sorted({"doc_" + d["key"] for d in kinds.DOCS.values()})})

KIND_EMOJI = {"startup": "🚀", "employment": "💼", "internship": "🎒", "graduate": "🎓", "admission": "🏫", "scholarship": "🏅", "visa": "✈️", "fellowship": "🔬", "pitch": "📈", "hackathon": "🏆", "certification": "✅"}
NAME_EG = {"startup": ("Flutterwave", "Backend engineer"), "employment": ("Microsoft", "Product manager"), "internship": ("Google", "Software engineering intern"), "graduate": ("Unilever", "Future Leaders Programme"),
           "admission": ("University of Edinburgh", "MSc Data Science"), "scholarship": ("Chevening", "Master's degree"), "visa": ("United Kingdom", "Student visa"), "fellowship": ("Fulbright at Harvard", "Public health research"),
           "pitch": ("Omega", "Y Combinator seed round"), "hackathon": ("Orbit", "ETHGlobal hackathon"), "certification": ("AWS", "Solutions Architect Associate")}
APP, WHY, DOCSEC = "Your application", "Why you chose it", "Your documents"   # the three main parts of the new-interview flow
CHAPTER_SAY = {APP: "Let's start with your application.", WHY: "Now the reasons behind it. This is what makes the practice personal.", kinds.YOU: "A little more about you, so the questions fit your real background.",
               kinds.INT: "Almost done with the questions. A few about the interview itself.", DOCSEC: "Last part: your documents. First I'll check which ones this interview expects."}

def interview_config(preselect="", profile=None):
    """The guided new-interview flow. Every interview type has its own questions, one at a time; only the essential ones cannot be skipped."""
    kc = {}
    for k in kinds.ORDER:
        pf = kinds.profile(k); co, po = NAME_EG[k]; steps = []; seen = set()
        def chapter(sec):
            sec = APP if sec == kinds.OPP else sec; first = sec not in seen; seen.add(sec); return {"chapter": sec, "say": CHAPTER_SAY[sec]} if first else {"chapter": sec}
        steps.append(dict(id="company", name=f"{k}__company", type="text", label=pf["company_label"], q=("What's " + pf["company_label"].lower() + "?") if pf["company_label"].lower().startswith("your ") else f"What's the {pf['company_label'].lower()}?", eg=co, req=True, adapt=True, reqMsg="I need this to research the right thing.", **chapter(APP)))
        steps.append(dict(id="position", name=f"{k}__position", type="text", label=pf["position_label"].split(",")[0], q=f"And the {pf['position_label'].split(',')[0].lower()}?", eg=po, req=True, adapt=True, reqMsg="I need this to research the right thing.", **chapter(APP)))
        def add(f, sec=None):
            st = dict(id=f["key"], name=f"{k}__{f['key']}", type=f["type"], label=f["short"], q=f["label"], eg=f["ph"], req=f["req"], adapt=True, reqMsg="This one matters for a good result. A few words is enough.", **chapter(sec or f["sec"]))
            if f["type"] == "select": st["options"] = [{"value": o, "label": o} for o in f["options"]]
            if f["type"] == "text" and len(f["ph"]) > 60: st["type"] = "textarea"
            steps.append(st)
        why_keys = kinds.WHY_KEYS.get(k, []); by_key = {f["key"]: f for f in pf["fields"]}
        for f in [f for f in pf["fields"] if f["sec"] == kinds.OPP and f["key"] not in why_keys]: add(f)       # part 1: your application
        steps.append(dict(id="jd", name=f"{k}__jd", type="doc", file="jd", accept=".pdf,.docx,.txt", label=pf["doc_label"], q=f"Do you have the {pf['doc_label'].lower()}?", help="Paste the text or upload it, and I'll ask about what is really in it. Skip it if you don't have it yet.", eg="", dropLabel="Drop a file here, or click to choose", chapter=APP, adapt=True))
        for x in why_keys:                                                                                       # part 2: why you chose it
            if x in by_key: add(by_key[x], WHY)
        for f in pf["fields"]:                                                                                     # the rest of your story and the interview itself
            if f["sec"] != kinds.OPP and f["key"] not in why_keys: add(f)
        d = kinds.doc(k); have = bool(d["profile_cv"] and profile and (profile.cv_text or "").strip()); doc_steps = [dict(id="docscan", type="research", chapter=DOCSEC, say=CHAPTER_SAY[DOCSEC], q="Checking which documents this interview expects", help="A quick look at what a real panel asks applicants to bring, so I only ask for what matters.", company=k + "__company", position=k + "__position", noSkip=True)]
        doc_steps.append(dict(id=d["key"], name=f"{k}__{d['key']}", type="doc", file="doc_" + d["key"], accept=".pdf,.docx,.txt", label=d["short"], q=d["q"], req=True, ph=d["ph"], dropLabel=d["drop"], eg="", chapter=DOCSEC,
                              help=("I loaded the CV from your profile. Check it, replace it by pasting a different one, or upload a file." if have else d["help"]), reqMsg="I need this one so I can ask about your real background. Paste it or upload a file."))
        if d["key"] == "cv": doc_steps[-1].update(pasteOnly=True, minLen=80, ph="Copy your CV and paste it here. Typing is switched off.")   # a CV is pasted or uploaded, never typed
        if k in kinds.TEAM_KINDS: doc_steps.append(dict(id="teammates", name=f"{k}__teammates", type="textarea", label="Teammates", chapter=DOCSEC, max=600, eg="ada@gmail.com\nkola@gmail.com", q="Do you have other members who will present together with you?",
                                                      help="Add their email addresses, one per line (up to four). Each one gets an invitation in their ReadyWise notifications. You become the coordinator: you manage the plan and the team, everyone fills in their own part, and the tasks are shared out between you. Skip this if you are presenting alone."))
        kc[k] = {"label": pf["label"], "blurb": pf["blurb"], "emoji": KIND_EMOJI[k], "icon": pf["icon"], "duration": pf["duration"], "palette": pf["anim"]["c"], "plan": [x["label"] for x in pf["plan"]], "steps": steps, "docSteps": doc_steps, "docKey": d["key"],
                 "hello": f"A {pf['label'].lower()}. I know exactly how to research that."}
    head = [{"id": "intro", "type": "intro", "q": "Let's set up your interview", "help": "A few quick questions, one at a time. Then I'll research it, build your panel and your plan. Skip anything that isn't essential.", "cta": "Start", "say": "Ready when you are."},
            {"id": "kind", "name": "kind", "type": "kind", "req": True, "label": "Type", "q": "What are you preparing for?", "help": "Pick the closest match. Each one gets its own research and its own questions.", "say": "Every type is researched differently."}]
    tail = [{"id": "known", "name": "known_interviewers", "type": "textarea", "label": "Known interviewers", "chapter": kinds.INT, "q": "Do you know who will interview you?", "help": "Names and roles help. I only look at public professional information.", "eg": "Jane Doe, VP Engineering", "max": 500},
            {"id": "date", "name": "date", "type": "date", "label": "Interview date", "chapter": kinds.INT, "q": "When is the interview?", "help": "No date yet? No problem. I'll plan around the time you have.", "say": "Time to plan the countdown."},
            {"id": "dur", "name": "duration", "type": "range", "label": "Length", "chapter": kinds.INT, "q": "How long will the interview be?", "help": "Your practice interviews will match it.", "min": 5, "max": 90, "step": 5, "def": 30, "unit": " min", "presets": [10, 20, 30, 45, 60]}]
    return {"mode": "interview", "kinds": kc, "head": head, "tail": tail, "review": {"button": "Create my workspace"}, "values": dict({"kind": preselect} if preselect in kc else {}, **{f"{k}__cv": profile.cv_text[:6000] for k in kc if kinds.doc(k)["profile_cv"] and profile and (profile.cv_text or "").strip()}), "docUrl": "/w/doc/", "startAfterKind": preselect in kc,
            "adaptUrl": "/w/adapt/", "docsUrl": "/w/docs/", "launchTitle": "Building your workspace", "launch": ["Creating your workspace…", "Choosing your interviewers…", "Laying out your journey…"]}

@login_required
def workspace(request, pk):
    logic.ensure_seed(); ws = mine(Workspace, request, pk)
    mode, mode_why = panelplan.choose_mode(ws); pf = kinds.profile(ws.kind)
    tasks = list(ws.tasks.all()); ready = logic.readiness(ws); sessions = list(ws.sessions.order_by("-started_at")); has_done = any(x.status == "done" for x in sessions)
    researched = bool(ws.researched_at)
    journey = [{"id": "research", "label": "Research", "tag": "Learn the terrain", "done": researched},
               {"id": "panel", "label": "Panel", "tag": "Meet your interviewers", "done": researched},
               {"id": "plan", "label": "Prep plan", "tag": "Your countdown", "done": bool(tasks)},
               {"id": "interview", "label": "Practice", "tag": "Face the panel", "done": has_done},
               {"id": "ready", "label": "Readiness", "tag": "See where you stand", "done": has_done and ready["tasks_total"] > 0 and ready["tasks_done"] >= ready["tasks_total"]}]
    nxt = next((j["id"] for j in journey if not j["done"]), "ready")
    jdata = {"ws": ws.pk, "next": nxt, "done": [j["id"] for j in journey if j["done"]], "order": [j["id"] for j in journey], "labels": {j["id"]: j["label"] for j in journey},
             "has_tasks": bool(tasks), "researched": researched, "plan_url": f"/w/{ws.pk}/plan/", "panel": [i.name for i in ws.panel.all()]}
    left = (ws.date - date.today()).days if ws.date and not ws.general else None
    sched = schedule.status(ws)
    return render(request, "core/workspace.html", {"live": _live_slot(ws, request.user), "sched": sched, "locked": sched["passed"], "team_ws": lobby.is_team(ws), "is_coord": team.is_coordinator(request.user, ws), "team_n": team.size(ws), "team_kind": True, "doc_list": agents.doc_checklist(ws), "needs_size": bool((ws.allocation or {}).get("needs_choice")), "ws": ws, "r": ws.research or {}, "findings": ws.findings.all(), "panel": ws.panel.all(), "mode": mode, "mode_why": mode_why, "kind_label": pf["label"],
        "journey": journey, "journey_next": nxt, "jdata": jdata, "days_left": left, "tasks": tasks, "plan": [planner.card(t, ws, date.today()) for t in tasks], "ready": ready, "sessions": sessions, "today": date.today(),
        "rs_ui": {"kind": ws.kind, "title": pf["anim"]["title"], "sig": pf["anim"]["sig"], "colors": pf["anim"]["c"], "speed": pf["anim"]["speed"], "steps": kinds.research_steps(ws.kind), "name": ws.company or ws.title,
                  "job": f"/w/{ws.pk}/job/", "run": f"/w/{ws.pk}/research/", "running": ws.job_state == "running"}, "plan_steps": kinds.research_steps(ws.kind)[:-2]})

@login_required
@require_POST
@ajax
def do_research(request, pk):
    ws = mine(Workspace, request, pk, owner=True); pr = ws.job_progress or {}
    if ws.job_state == "running" and time.time() - (pr.get("t") or 0) < 300:   # one run at a time: a second click (or tab) joins the running one instead of doubling the AI requests
        return JsonResponse({"ok": True, "job": f"/w/{pk}/job/", "already_running": True})
    q = jobs.dispatch(jobs.research_task, pk); return JsonResponse({"ok": True, "job": f"/w/{pk}/job/" if q else None})

@login_required
@require_POST
@ajax
def do_plan(request, pk): mine(Workspace, request, pk, owner=True); q = jobs.dispatch(jobs.plan_task, pk); return JsonResponse({"ok": True, "job": f"/w/{pk}/job/" if q else None})

@login_required
@require_POST
def do_adjust(request, pk):
    return JsonResponse({"ok": True, "log": logic.adjust_plan(mine(Workspace, request, pk, owner=True))})

@login_required
@require_POST
def do_allocate(request, pk):
    ws = mine(Workspace, request, pk, owner=True)
    try: size = int(json.loads(request.body or b"{}").get("size") or 0) or None
    except (ValueError, TypeError, AttributeError): size = None
    if size and not panelplan.research_size(ws): ws.allocation = dict(ws.allocation or {}, chosen=max(1, min(3, size))); ws.save(update_fields=["allocation"])   # the candidate only chooses when the research could not tell
    panelplan.allocate(ws, use_ai=False, size=size if not panelplan.research_size(ws) else None)   # at once, by rules
    if ws.research: panelplan.refine_later(ws.pk)   # then the AI improves the pick in the background
    return JsonResponse({"ok": True, "size": ws.panel.count()})

@login_required
@require_POST
def ws_docs(request, pk):
    """Add (or remove) one of the documents this interview expects. This is where candidates drop what the research said the process needs: never inside the interview."""
    ws = mine(Workspace, request, pk, owner=True); r = ws.research if isinstance(ws.research, dict) else {}
    key = request.POST.get("key", ""); allowed = {d["key"] for d in agents.required_docs(ws)} | {"extra"}
    if key not in allowed: return JsonResponse({"error": "That document is not on the list for this interview."}, status=400)
    text = _read_doc(request.POST, request.FILES, "text", "file")[:DOC_TEXT_MAX]
    d = dict(ws.documents or {})
    if request.POST.get("remove"): d.pop("doc_" + key, None)
    elif len(text.strip()) < 10: return JsonResponse({"error": "I could not read any text there. Paste the text, or upload a PDF, Word or text file."}, status=400)
    else: d["doc_" + key] = text
    ws.documents = d; ws.save(update_fields=["documents"]); got, miss = agents.doc_status(ws)
    return JsonResponse({"ok": True, "have": got, "missing": miss})

@login_required
@require_POST
def ws_delete(request, pk): mine(Workspace, request, pk, owner=True).delete(); return redirect("dashboard")

@login_required
@require_POST
def toggle_task(request, pk):
    """Tick a task off (or undo it) whenever the person has done it, today's tasks and upcoming ones alike."""
    planner.reschedule_missed(request.user)
    t = mine(PrepTask, request, pk)
    if t.assignee_id and t.assignee_id != request.user.id and t.workspace.user_id != request.user.id: return JsonResponse({"error": "This task belongs to a teammate."}, status=403)
    day = planner.today()
    t.done = not t.done; t.completed_at = timezone.now() if t.done else None; t.save(update_fields=["done", "completed_at"])
    n = PrepTask.objects.filter(workspace=t.workspace); return JsonResponse({"done": t.done, "id": t.pk, "state": "done" if t.done else "today" if t.due <= day else "later", "workspace_id": t.workspace_id, "done_count": n.filter(done=True).count(), "total": n.count(), "due_count": team.tasks_for(request.user).filter(done=False, due__lte=day).count()})

@login_required
def notifications(request):
    planner.reschedule_missed(request.user); return JsonResponse(planner.notifications(request.user))

@login_required
@require_POST
def notifications_clear(request):
    """Clear all: hides every notification that does not need an answer. Tasks stay in the plan."""
    return JsonResponse(planner.clear_all(request.user))

@login_required
def team_page(request, pk):
    """The team of one workspace: the coordinator invites people and shares the tasks; everybody fills in their own part and votes on a time for the practice interview."""
    ws = mine(Workspace, request, pk); coord = team.is_coordinator(request.user, ws); me = ws.team.filter(user=request.user, status="accepted").first()
    open_ = lambda u: ws.tasks.filter(done=False, assignee=u).count()
    people = [{"name": team.display(ws.user), "role": "Coordinator", "part": (ws.details or {}).get("coordinator_part", ""), "me": coord, "tasks": open_(ws.user), "status": "accepted"}]
    for m in ws.team.exclude(status="declined").select_related("user").order_by("id"):
        people.append({"id": m.pk, "name": m.name or m.email, "email": m.email, "role": "Teammate", "part": m.part, "me": m.user_id == request.user.id, "tasks": open_(m.user) if m.user else 0, "status": m.status})
    shared = ws.tasks.filter(done=False, assignee=None).count(); my_part = (ws.details or {}).get("coordinator_part", "") if coord else (me.part if me else "")
    return render(request, "core/team.html", {"ws": ws, "coord": coord, "people": people, "my_part": my_part, "slots": _slot_views(ws, request.user), "sig": team.signature(ws),
                                              "room": team.MAX_TEAM - team.size(ws), "max": team.MAX_TEAM, "shared": shared, "has_plan": ws.tasks.exists(), "kind": kinds.profile(ws.kind)["label"], "scheduled": ws.scheduled_at, "locked": schedule.passed(ws),
                                              "live": _live_slot(ws, request.user), "chat": team.chat_items(ws, request.user), "me_name": team.display(request.user), "n_people": len(team.people(ws)), "ready_plan": ws.tasks.exists()})

@login_required
@require_POST
def team_invite(request, pk):
    ws = mine(Workspace, request, pk, owner=True); invited, problems = team.invite(ws, request.POST.get("emails", ""), request.user)
    if invited: messages.success(request, f"Invited {', '.join(m.email for m in invited)}. They will see the invitation in their notifications.")
    for p_ in problems: messages.error(request, p_)
    if not invited and not problems: messages.error(request, "Type at least one valid email address.")
    return redirect("team", pk=pk)

@login_required
@require_POST
def team_remove(request, pk, mid):
    ws = mine(Workspace, request, pk, owner=True); get_object_or_404(TeamMember, pk=mid, workspace=ws).delete(); team.split_tasks(ws); messages.success(request, "Removed from the team. Their open tasks were shared out again."); return redirect("team", pk=pk)

@login_required
@require_POST
def team_part(request, pk):
    ws = mine(Workspace, request, pk); text = request.POST.get("part", "").strip()[:900]; coord = team.is_coordinator(request.user, ws)
    if coord: ws.details = dict(ws.details or {}, coordinator_part=text); ws.save(update_fields=["details"])
    else:
        m = get_object_or_404(TeamMember, workspace=ws, user=request.user, status="accepted"); m.part = text; m.name = request.POST.get("name", "").strip()[:80] or m.name; m.save()
    if ws.tasks.filter(done=False).exists() and len(team.people(ws)) > 1: team.split_tasks(ws)   # the tasks follow what each person says they will present
    messages.success(request, "Your part is saved."); return redirect("team", pk=pk)

@login_required
@require_POST
def team_split(request, pk):
    ws = mine(Workspace, request, pk, owner=True)
    if not ws.tasks.exists(): messages.error(request, "Generate the plan first, then the tasks can be shared out."); return redirect("team", pk=pk)
    load = team.split_tasks(ws); messages.success(request, "Tasks shared out between " + str(len(load) or 1) + " people." if load else "You are the only person on the team, so every task is yours."); return redirect("team", pk=pk)

def _slot_views(ws, user):
    for s in ws.slots.filter(state__in=("open", "proceed")): team.sync(s)   # cancels, starts countdowns and lets a time go ahead before it is drawn
    return [team.slot_view(s, user) for s in ws.slots.exclude(state="replaced").order_by("-created")[:8]]

def _live_slot(ws, user):
    """The confirmed time (with its room ID) the team is working towards, as the page draws it, or None."""
    s = ws.slots.filter(chosen=True).exclude(room_code="").order_by("-id").first()
    return team.slot_view(s, user) if s else None

def _xhr(request): return request.headers.get("X-Requested-With") == "XMLHttpRequest"

def _reply(request, pk, msg, ok=True, **extra):
    """Team actions answer the bell's buttons with JSON and the team page's forms with a redirect."""
    if _xhr(request): return JsonResponse(dict(ok=ok, message=msg, **extra, **({} if ok else {"error": msg})), status=200 if ok else 400)
    (messages.success if ok else messages.error)(request, msg); return redirect("team", pk=pk)

def _local_dt(raw):
    return timezone.make_aware(datetime.datetime.strptime(raw.strip().replace("T", " ")[:16], "%Y-%m-%d %H:%M"))

@login_required
@require_POST
def team_slot(request, pk):
    """Only the coordinator sets the time; everyone else is told and answers free or busy."""
    ws = mine(Workspace, request, pk)
    if not team.is_coordinator(request.user, ws): return _reply(request, pk, "Only the coordinator sets the time. You will be asked to say if you are free.", ok=False)
    try:
        starts = _local_dt(f"{request.POST.get('date', '')} {request.POST.get('time', '')}"); slot = team.propose_slot(ws, request.user, starts)
        return _reply(request, pk, "Time confirmed. Everyone is free then." if slot.chosen else "Time sent. Everyone on the team was notified and asked if they are free.")
    except ValueError as e: return _reply(request, pk, str(e) if "future" in str(e) or "several" in str(e) else "Pick a date and a time.", ok=False)

@login_required
@require_POST
def team_vote(request, pk, sid):
    ws = mine(Workspace, request, pk); slot = get_object_or_404(TimeSlot, pk=sid, workspace=ws)
    try: slot = team.vote_slot(slot, request.user, request.POST.get("vote") == "yes")
    except ValueError as e: return _reply(request, pk, str(e), ok=False)
    yes = request.POST.get("vote") == "yes"
    msg = "Time confirmed. Everyone is free then." if slot.chosen else "The time was cancelled because more people are busy than free. Tell us when you are free." if slot.state == "cancelled" else "You are marked free. The countdown has started." if yes and slot.countdown_from else "You are marked free." if yes else "You are marked busy. Tell us when you are free instead."
    return _reply(request, pk, msg, state=slot.state, needs_times=team.slot_view(slot, request.user)["needs_times"])

@login_required
@require_POST
def team_times(request, pk, sid):
    """A person says when they ARE free. Several people giving different times is fine: the AI picks what works best."""
    ws = mine(Workspace, request, pk); slot = get_object_or_404(TimeSlot, pk=sid, workspace=ws); raw = request.POST.getlist("when") or request.POST.getlist("when[]")
    try:
        times = [_local_dt(x) for x in raw if x.strip()]; team.give_times(slot, request.user, times); slot.refresh_from_db()
        newer = slot.children.order_by("-id").first()
        return _reply(request, pk, "The AI picked a new time from everyone's answers. It was sent to the whole team to approve." if newer else "Thanks. The AI will pick the best time once everyone who was busy has answered.", picked=bool(newer))
    except ValueError as e: return _reply(request, pk, str(e) if "future" in str(e) else "Pick a date and a time.", ok=False)

@login_required
@require_POST
def team_proceed(request, pk, sid):
    """The coordinator carries on at this time without the people who are busy."""
    ws = mine(Workspace, request, pk, owner=True); slot = get_object_or_404(TimeSlot, pk=sid, workspace=ws)
    try: team.proceed(slot, request.user)
    except ValueError as e: return _reply(request, pk, str(e), ok=False)
    return _reply(request, pk, "Going ahead without the people who are busy. The countdown has started and everyone was told.")

@login_required
@require_POST
def team_pick(request, pk, sid):
    """The coordinator asks the AI to pick the best time now, from the times people have already given."""
    ws = mine(Workspace, request, pk, owner=True); slot = get_object_or_404(TimeSlot, pk=sid, workspace=ws); new = team.pick_now(slot)
    return _reply(request, pk, "The AI picked a time and sent it to the team to approve." if new else "Nobody has given a time yet, so the AI has nothing to choose from.", ok=bool(new))

@login_required
@require_POST
def team_alarm(request, pk, sid):
    ws = mine(Workspace, request, pk); team.ack_alarm(get_object_or_404(TimeSlot, pk=sid, workspace=ws), request.user); return JsonResponse({"ok": True})

@login_required
def team_state(request, pk):
    ws = mine(Workspace, request, pk); _slot_views(ws, request.user); return JsonResponse({"sig": team.signature(ws)})

@login_required
@require_POST
def invite_respond(request, mid, action):
    m = get_object_or_404(TeamMember, pk=mid, status="invited")
    if (request.user.email or "").lower() != m.email.lower(): return JsonResponse({"error": "This invitation is for another email address."}, status=403)
    team.respond(m, request.user, action == "accept"); return JsonResponse({"ok": True, "url": f"/w/{m.workspace_id}/team/" if action == "accept" else ""})

def _blocked(s, user):
    """Why this interview cannot start yet, as a JSON error, or None. Once it is running nothing is blocked."""
    if lobby.is_team(s.workspace) and user.id != s.workspace.user_id: return JsonResponse({"error": "Only the coordinator's room runs the panel. Answer from your own room."}, status=403)
    if (s.assessment or {}).get("clock"): return None
    sc = schedule.status(s.workspace)
    if sc["passed"]: return JsonResponse({"error": schedule.CLOSED.format(when=sc["when"]), "closed": True}, status=403)
    why = lobby.gate(s, user)
    return JsonResponse({"error": why, "waiting": True}, status=409) if why else None

def _start_clock(s):
    """Starts the interview clock once, the first time the room asks for anything."""
    a = dict(s.assessment or {})
    if s.status == "open" and not a.get("clock"): a["clock"] = True; s.assessment = a; s.started_at = timezone.now(); s.save(update_fields=["assessment", "started_at"])
    return s

@login_required
def tasks_page(request):
    """Every prep task in one place: what to do today (missed ones are moved forward), what is coming up, and what is done."""
    day = planner.today(); planner.reschedule_missed(request.user)
    wsq = team.workspaces_for(request.user).order_by("-created"); wid = request.GET.get("w"); sel_ws = wsq.filter(pk=wid).first() if (wid or "").isdigit() else None
    qs = team.tasks_for(request.user).select_related("workspace")
    if sel_ws: qs = qs.filter(workspace=sel_ws)
    open_ = [planner.card(t, day=day) for t in qs.filter(done=False).order_by("due", "-priority", "id")]
    done = [planner.card(t, day=day) for t in qs.filter(done=True, due__gte=day - timedelta(days=14)).order_by("-due", "-id")[:40]]
    week = sum(1 for t in done if t["due"] >= (day - timedelta(days=6)).isoformat())
    stats = {"today": sum(1 for t in open_ if t["state"] == "today"), "later": sum(1 for t in open_ if t["state"] == "later"), "week": week, "moved": sum(1 for t in open_ if t["moved"])}
    return render(request, "core/tasks.html", {"tasks_json": open_ + done, "workspaces": wsq, "sel_ws": sel_ws, "stats": stats, "has_any": team.tasks_for(request.user).exists(), "today": day.isoformat()})

@login_required
def calendar_page(request):
    """A month grid of interview dates. Prep tasks are on the Tasks page; the calendar only says how many fall on a day and links there."""
    import calendar as cal
    planner.reschedule_missed(request.user); day = planner.today()
    try: y, m = (int(x) for x in request.GET.get("m", "").split("-")); first = date(y, m, 1)
    except (ValueError, TypeError): first = day.replace(day=1)
    wsq = team.workspaces_for(request.user).order_by("-created"); wid = request.GET.get("w"); sel_ws = wsq.filter(pk=wid).first() if (wid or "").isdigit() else None
    weeks = cal.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month)
    tq = team.tasks_for(request.user).filter(due__gte=weeks[0][0], due__lte=weeks[-1][-1])
    if sel_ws: tq = tq.filter(workspace=sel_ws)
    by = {}
    for t in tq.values_list("due", flat=True): by[t] = by.get(t, 0) + 1   # only how many tasks fall on a day; the tasks themselves are on the Tasks page
    events = {}
    for w in wsq.filter(general=False, date__gte=weeks[0][0], date__lte=weeks[-1][-1]):
        if not sel_ws or sel_ws.pk == w.pk: events.setdefault(w.date, []).append({"title": w.title, "workspace_id": w.pk})
    selected = date.fromisoformat(request.GET["d"]) if request.GET.get("d", "")[:4].isdigit() and len(request.GET["d"]) == 10 else (day if day.month == first.month and day.year == first.year else first)
    grid = [[{"date": d, "iso": d.isoformat(), "in": d.month == first.month, "today": d == day, "count": by.get(d, 0), "events": events.get(d, [])} for d in wk] for wk in weeks]
    prev_m = (first - timedelta(days=1)).replace(day=1); next_m = (first + timedelta(days=32)).replace(day=1)
    data = {d.isoformat(): {"count": by.get(d, 0), "events": events.get(d, []), "label": f"{d:%A %d %B}"} for d in sorted(set(by) | set(events) | {selected})}
    return render(request, "core/calendar.html", {"grid": grid, "first": first, "prev_m": f"{prev_m:%Y-%m}", "next_m": f"{next_m:%Y-%m}", "this_m": f"{day:%Y-%m}", "workspaces": wsq, "sel_ws": sel_ws,
        "days_json": data, "selected": selected.isoformat(), "today": day.isoformat(), "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]})

# ---------- interview room ----------
@login_required
@require_POST
def new_session(request, pk):
    ws = mine(Workspace, request, pk)
    if not team.is_coordinator(request.user, ws):   # only the coordinator opens the room; everybody else joins it with the room ID
        messages.error(request, "Only the coordinator opens the interview room. Join it with the room ID you were sent."); return redirect("join")
    sc = schedule.status(ws)
    if sc["passed"]: messages.error(request, schedule.CLOSED.format(when=sc["when"])); return redirect(f"/w/{ws.pk}/#interview")
    if not ws.panel.exists(): panelplan.allocate(ws)
    s = Session.objects.create(workspace=ws, mode=panelplan.choose_mode(ws)[0]); return redirect("room", pk=s.pk)

def _iv(i): return {"id": i.id, "name": i.name, "position": i.position, "image": f"/static/{i.image}", "gender": i.gender, "pitch": i.pitch, "rate": i.rate}

@login_required
def room(request, pk):
    s = mine(Session, request, pk); prof = agents.profile_of(request.user)
    sc = schedule.status(s.workspace)
    if s.status == "open" and not (s.assessment or {}).get("clock") and sc["passed"]:   # a room that never started cannot be opened after its time
        messages.error(request, schedule.CLOSED.format(when=sc["when"])); return redirect(f"/w/{s.workspace_id}/#interview")
    if not s.workspace.panel.exists(): panelplan.allocate(s.workspace)   # ReadyWise, not the candidate, decides who is on the panel
    cands = agents.session_panel(s)
    if s.status == "open" and not (s.assessment or {}).get("clock") and (not lobby.is_team(s.workspace) or team.is_coordinator(request.user, s.workspace)):
        try:
            if warmup.claim(s): jobs.dispatch(jobs.warm_task, s.pk)   # the panel gets ready in the background while the candidate checks the camera and waits in the lobby
        except Exception: pass
    return render(request, "core/room.html", {"doc_list": agents.doc_checklist(s.workspace), "s": s, "ws": s.workspace, "panel": cands, "limit": LIMITS.get(s.mode, 0), "rec_lang": langs.code(agents.session_language(s)), "lang": agents.session_language(s),
        "panel_json": json.dumps([_iv(i) for i in cands]), "lobby": lobby.state(s, request.user), "lobby_json": json.dumps(lobby.state(s, request.user))})

@login_required
@require_POST
@ajax
def dictate(request):
    """Speak-to-fill for any form field. Returns the transcript; the browser puts it in the field and the person can edit it."""
    f = request.FILES.get("audio")
    if not f: return JsonResponse({"error": "No audio was received."}, status=400)
    # no prompt: an instruction-like prompt can leak into the transcript or bias it. The language is the person's profile language, so accented speech is not guessed as another language.
    return JsonResponse(stt.transcribe(f.read(), f.content_type or "audio/webm", langs.code(agents.profile_of(request.user).language), ""))

@login_required
@require_POST
@ajax
def room_stt(request, pk):
    """Transcribe one recorded answer. The browser sends its own microphone audio; nothing is guessed if nothing was heard."""
    s = mine(Session, request, pk); f = request.FILES.get("audio")
    if not f: return JsonResponse({"error": "No audio was received."}, status=400)
    ws = s.workspace   # vocabulary only: an instruction-like prompt ("Job interview answer. Role: ...") leaks into the transcript as words the candidate never said
    hint = ", ".join(x for x in (ws.company, ws.position, (agents.profile_of(ws.user).skills or "")[:160]) if x)
    lang = agents.session_language(s)   # the interview's language, fixed for the whole session: recognition is never left to guess it
    r = stt.transcribe(f.read(), f.content_type or "audio/webm", langs.code(lang), hint)
    if r.get("heard") and r.get("reliable") is False:   # words in the wrong language or with low confidence are not an answer: nothing is saved or scored; the room asks the candidate to repeat or type
        return JsonResponse({"text": "", "heard": False, "reason": "unreliable", "reliable": False, "confidence": r.get("confidence", 0), "issues": r.get("issues", []),
                             "message": "I could not capture that clearly. Please say it again, or type your answer."})
    return JsonResponse(r)

@login_required
@require_POST
@ajax
def room_turn(request, pk):
    s = mine(Session, request, pk); d = json.loads(request.body)
    stop = _blocked(s, request.user)
    if stop: return stop
    s = _start_clock(s)   # the interview clock starts when the panel first speaks, not while the candidate was still checking the camera
    elapsed = int((timezone.now() - s.started_at).total_seconds())
    try: ct = float(d.get("t")); elapsed = min(elapsed, int(ct) + 3) if 0 <= ct < 86400 else elapsed   # the room's own clock wins when it is smaller, so time spent before joining is never taken from the interview
    except (TypeError, ValueError): pass
    if d.get("answer") is not None:
        tag = {"interrupted": "[interrupting the interviewer] ", "build": agents.BUILD_TAG, "cut_off": "[the panel stopped the candidate because the answer ran long] "}.get(d.get("tag"), "")
        if s.status != "open": return JsonResponse({"error": "This interview has ended."}, status=400)
        team_on = lobby.is_team(s.workspace); who = lobby.claim(s, d.get("remote_id")) if team_on else None
        by_id, by_name = (who["user"], who["name"]) if who else (request.user.id, team.display(request.user))
        body = (tag + (f"{by_name}: " if team_on else "") + (d["answer"].strip() or "(no answer given)"))[:9000 if d.get("tag") == "build" else 3000]
        asr = {} if d.get("tag") == "build" or not d["answer"].strip() else tsq.assess(d["answer"], agents.session_language(s))   # recorded with the turn; unreliable words are excluded from the evaluation
        cand = Turn.objects.create(session=s, role="candidate", text=body, offset=elapsed, asr=asr)
        if team_on: lobby.mark(s, cand.id, by_id, by_name)
        if d.get("tag") != "build" and tsq.usable(asr) and factcheck.worth_checking(cand.text):   # the dedicated fact-check key looks up what was just claimed; the panel hears the result before its next question
            lastq = s.turns.filter(role="interviewer").order_by("-id").first(); factcheck.start(cand, lastq.text if lastq else "")
    t, end, intro = agents.next_turn(s, elapsed)
    if end:   # the interview is over: the evaluation starts now, while the closing words are still being spoken, so the report is ready almost at once
        try: jobs.prefetch_evaluation(s.pk)
        except Exception: pass
    floor = None
    if lobby.is_team(s.workspace):
        if not end and not intro: lobby.assign_floor(s, t.text)
        floor = lobby.floor_info(s, request.user)
    return JsonResponse({"floor": floor, "speaker": _iv(t.speaker), "text": t.text, "end": end, "reason": getattr(t, "end_reason", ""), "intro": intro, "limit": LIMITS.get(s.mode, 0), "turn_id": t.id, "grounded": getattr(t, "grounded", None), "challenge": getattr(t, "challenge", None), "n": s.turns.filter(role="interviewer").count()})

@login_required
@require_POST
def room_recording(request, pk):
    s = mine(Session, request, pk)
    f = request.FILES.get("rec")
    if f:
        try: url = storage.upload(f.read(), f"s{s.pk}.webm", "video/webm")
        except Exception: url = None
        if url: s.recording_url = url
        else: f.seek(0); s.recording = f
        s.save()
    return JsonResponse({"ok": True})

@login_required
@require_POST
@ajax
def room_finish(request, pk):
    s = mine(Session, request, pk)
    try: d = json.loads(request.body or b"{}")
    except ValueError: d = {}
    frames = [f for f in (d.get("frames") or [])[:5] if isinstance(f, str) and len(f) < 400000]
    if not s.ended_at: s.ended_at = timezone.now()
    if d.get("reason") in ("finished", "unprofessional") and not (s.assessment or {}).get("ended_by"):   # the live interviewer ended it itself
        a = dict(s.assessment or {}); a["ended_by"] = d["reason"]; s.assessment = a
    s.status = "evaluating"; s.save()
    cam = d.get("camera") if isinstance(d.get("camera"), dict) else None
    if cam:  # only plain numbers from the browser are kept
        cam = {k: (round(float(v), 1) if isinstance(v, (int, float)) else {str(a)[:12]: int(b) for a, b in list(v.items())[:8] if isinstance(b, (int, float))}) for k, v in list(cam.items())[:8] if isinstance(v, (int, float, dict))}
    q = jobs.dispatch(jobs.finalize_task, s.pk, frames, cam)
    return JsonResponse({"url": f"/report/{s.pk}/", "job": f"/room/{s.pk}/job/" if q else None})

@login_required
def ws_job(request, pk):
    ws = mine(Workspace, request, pk); pr = ws.job_progress or {}; stale = ws.job_state == "running" and bool(pr.get("t")) and time.time() - pr["t"] > 300  # no progress for 5 minutes: the run was interrupted
    return JsonResponse({"state": ws.job_state, "error": ws.job_error, "progress": pr, "stale": stale})

@login_required
def room_job(request, pk):
    s = mine(Session, request, pk); return JsonResponse({"state": s.status, "url": f"/report/{s.pk}/", "error": "Evaluation failed. Open the room again to retry." if s.status == "error" else ""})

SAY = {"retry": "I did not catch an answer. Please go ahead when you are ready.", "nudge": "Take your time. Whenever you are ready."}

@login_required
@require_POST
@ajax
def room_tts(request, pk):
    s = mine(Session, request, pk); d = json.loads(request.body or b"{}")
    if d.get("say") in SAY:  # fixed phrases only, spoken by an interviewer of this session: nobody can use this endpoint to voice arbitrary text
        iv = next((i for i in agents.session_panel(s) if i.id == d.get("speaker_id")), None) or agents.session_panel(s)[0]; text = SAY[d["say"]]
    else:
        t = get_object_or_404(Turn, pk=d.get("turn_id"), session=s); iv, text = t.speaker, t.text
    if (agents.profile_of(s.workspace.user).language or "English") != "English": return JsonResponse({"error": "Voice audio is English only for now; your browser voice is used instead."}, status=400)
    if isinstance(d.get("part"), int) and d["part"] >= 0:   # the browser asks for the reply piece by piece so the first sentence can play while the rest is made
        wav, n = tts.synth_part(text, iv.voice_name, d["part"]); r = HttpResponse(wav, content_type="audio/wav"); r["X-Parts"] = str(n); r["Access-Control-Expose-Headers"] = "X-Parts"; return r
    return HttpResponse(tts.synth(text, iv.voice_name), content_type="audio/wav")

@login_required
def plan_ics(request, pk):
    ws = mine(Workspace, request, pk); esc = lambda x: x.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ReadyWise//EN"]
    for t in ws.tasks.filter(done=False):
        L += ["BEGIN:VEVENT", f"UID:rw-{t.pk}@readywise", f"DTSTAMP:{timezone.now():%Y%m%dT%H%M%SZ}", f"DTSTART;VALUE=DATE:{t.due:%Y%m%d}", f"SUMMARY:{esc(t.title)}", f"DESCRIPTION:{esc(t.detail)}", "END:VEVENT"]
    r = HttpResponse("\r\n".join(L + ["END:VCALENDAR"]), content_type="text/calendar"); r["Content-Disposition"] = 'attachment; filename="readywise-plan.ics"'; return r

@login_required
def readiness_page(request, pk):
    ws = mine(Workspace, request, pk)
    return render(request, "core/readiness.html", {"ws": ws, "r": ws.research or {}, "ready": logic.readiness(ws), "panel": ws.panel.all(), "revise": ws.tasks.filter(done=False, category__in=["technical", "system_design"])[:8],
        "left": (ws.date - date.today()).days if ws.date and not ws.general else None, "today": date.today()})

@login_required
@require_POST
def interviewer_publish(request, pk):
    i = get_object_or_404(Interviewer, pk=pk, owner=request.user); i.public = not i.public; i.save(); return redirect("interviewers")

@login_required
@require_POST
def interviewer_clone(request, pk):
    i = get_object_or_404(Interviewer, pk=pk, public=True)
    if i.owner_id != request.user.id: i.pk = None; i.owner = request.user; i.public = False; i.save(); messages.success(request, f"{i.name} was added to your library.")
    return redirect("interviewers")

@login_required
def report(request, pk):
    s = mine(Session, request, pk); ev = getattr(s, "evaluation", None); rp = None
    if ev:
        pl = ev.plain or {}   # reports made before the plain-language section existed are built from their older fields
        first = lambda t: (t.split(". ")[0].strip().rstrip(".") + ".") if t else ""
        rp = {"headline": pl.get("headline") or first(ev.summary), "good": pl.get("good") or [{"title": x, "detail": ""} for x in (ev.strengths or [])[:3] if isinstance(x, str)],
              "priorities": pl.get("priorities") or [{"title": x, "what_happened": "", "why_it_matters": "", "try_this": ""} for x in (ev.improvements or [])[:3] if isinstance(x, str)], "next_steps": pl.get("next_steps") or []}
        rp["band"] = "warn" if ev.overall is None else "ok" if ev.overall >= 70 else "warn" if ev.overall >= 55 else "bad"
    wt = kinds.profile(s.workspace.kind)["weights"]   # a skill this type of interview barely weighs (technical for a visa interview) is not shown
    skills = [{"label": l, "score": ev.scores.get(c)} for c, l in CATS if ev and isinstance(ev.scores.get(c), (int, float)) and wt.get(c, 5) >= 3]
    checks = [fnd.migrate_legacy(c) for c in (ev.checks if ev else []) if isinstance(c, dict)]
    bd = (ev.breakdown or {}) if ev else {}
    ctx_ = {"s": s, "ws": s.workspace, "ev": ev, "rp": rp, "skills": skills, "turns": s.turns.select_related("speaker"),
            "verified_false": [c for c in checks if c["classification"] == fnd.VERIFIED_FALSE and c.get("penalty_eligible")],   # the only external findings that can cost points
            "research_checks": [c for c in checks if not (c["classification"] == fnd.VERIFIED_FALSE and c.get("penalty_eligible"))],   # shown separately: never part of the performance score
            "dims_assessed": [d for d in bd.get("dimensions", []) if d.get("weight") and d.get("assessed")], "dims_unassessed": [d for d in bd.get("dimensions", []) if d.get("weight") and not d.get("assessed")],
            "crit_met": [c for c in bd.get("critical", {}).get("items", []) if c["status"] == "met"], "crit_not_met": [c for c in bd.get("critical", {}).get("items", []) if c["status"] == "not_met"],
            "crit_na": [c for c in bd.get("critical", {}).get("items", []) if c["status"] == "not_assessed"],
            "strong": [c for c in (ev.competencies if ev else []) if isinstance(c, dict) and c.get("score") is not None and c["score"] >= 70],
            "weak": [c for c in (ev.competencies if ev else []) if isinstance(c, dict) and c.get("score") is not None and c["score"] < 55 and c.get("rating") in ("not_demonstrated", "partial")]}
    return render(request, "core/report.html", ctx_)

# ---------- interviewer marketplace ----------
@login_required
def interviewers(request):
    logic.ensure_seed()
    return render(request, "core/interviewers.html", {"builtin": Interviewer.objects.filter(owner=None), "mine": Interviewer.objects.filter(owner=request.user), "community": Interviewer.objects.filter(public=True).exclude(owner=request.user).exclude(owner=None)})

@login_required
def interviewer_new(request):
    if request.method == "POST":
        P = request.POST
        Interviewer.objects.create(owner=request.user, name=P.get("name", "Interviewer")[:60], position=P.get("position", "")[:80], personality=P.get("personality", ""), style=P.get("style", "Formal"),
            expertise=P.get("expertise", ""), responsibilities=P.get("responsibilities", ""), objectives=P.get("objectives", ""), difficulty=P.get("difficulty", "advanced"), image=P.get("image", AVATARS[0]),
            question_bank=P.get("question_bank", ""), rubric=P.get("rubric", ""), gender=P.get("gender", "m"), voice_name=P.get("voice_name") or ("hannah" if P.get("gender") == "f" else "daniel"), focus=",".join(P.getlist("focus")) or "communication")
        messages.success(request, "Interviewer created."); return redirect("interviewers")
    return render(request, "core/interviewer_new.html", {"avatars": AVATARS, "cats": CATS, "levels": LEVELS, "voices": logic.VOICES})


# ---------- live voice (Gemini Live): the browser talks to Google directly with a one-session token; the server only mints it and keeps the transcript ----------
@login_required
@require_POST
@ajax
def room_live_token(request, pk):
    s = mine(Session, request, pk)
    if s.status != "open": return JsonResponse({"error": "This interview has ended."}, status=400)
    if not live.enabled(): return JsonResponse({"error": "Live voice is not set up on this server."}, status=400)
    if lobby.is_team(s.workspace): return JsonResponse({"error": "Live voice is not available in a team interview. The standard interview is used."}, status=400)
    stop = _blocked(s, request.user)
    if stop: return stop
    try: body = json.loads(request.body or b"{}")
    except ValueError: body = {}
    if not body.get("warm"): s = _start_clock(s)   # the clock starts when the interview does; a connection opened early in the lobby ("warm") does not start it
    try: return JsonResponse(live.mint(s, only=body["iv"]) if isinstance(body.get("iv"), int) else live.mint(s))   # one interviewer's token for a reconnect, otherwise the whole panel
    except Exception: return JsonResponse({"error": "The live voice could not start."}, status=502)

@login_required
@require_POST
@ajax
def room_live_turns(request, pk):
    """Saves what was said (from Gemini's transcription of the audio) as ordinary turns, so the existing evaluation and report work unchanged.
    A hands-on submission arrives with build=true: it keeps its line breaks and carries the same tag the standard flow uses."""
    s = mine(Session, request, pk)
    if s.status != "open": return JsonResponse({"error": "This interview has ended."}, status=400)
    try: d = json.loads(request.body or b"{}")
    except ValueError: d = {}
    panel = {i.id: i for i in live.panel_of(s)}; lead = next(iter(panel.values())); elapsed = int((timezone.now() - s.started_at).total_seconds()); saved = 0
    for t in (d.get("turns") or [])[:20]:
        if not isinstance(t, dict): continue
        cand = t.get("role") == "candidate"; build = cand and bool(t.get("build"))
        text = (agents.BUILD_TAG + str(t.get("text", "")).strip())[:9000] if build else " ".join(str(t.get("text", "")).split())[:3000]
        if not text.strip() or text == agents.BUILD_TAG: continue
        if cand and not build and tsq.is_duplicate_turn(text, [x.text for x in s.turns.filter(role="candidate").order_by("-id")[:3]][::-1]): continue   # the same fragment sent twice
        asr = tsq.assess(text, agents.session_language(s)) if (cand and not build) else {}   # live transcription auto-detected languages before; every candidate turn is now checked against the interview's language
        turn = Turn.objects.create(session=s, speaker=None if cand else panel.get(t.get("speaker"), lead), role="candidate" if cand else "interviewer", text=text, offset=elapsed, asr=asr); saved += 1
        if cand and not build and tsq.usable(asr) and factcheck.worth_checking(turn.text):
            lastq = s.turns.filter(role="interviewer").order_by("-id").first()
            try: factcheck.start(turn, lastq.text if lastq else "")
            except Exception: pass
    return JsonResponse({"ok": True, "saved": saved})

@login_required
@require_POST
@ajax
def room_live_facts(request, pk):
    """Verified corrections the interviewer has not used yet, as a private note the browser passes to the live model when it is quiet. Each is handed over once."""
    s = mine(Session, request, pk)
    if s.status != "open": return JsonResponse({"text": ""})
    pairs = factcheck.pending_for_panel(list(s.turns.order_by("id")))
    if not pairs: return JsonResponse({"text": ""})
    factcheck.mark_used(pairs)
    return JsonResponse({"text": "PRIVATE NOTE FOR YOU ONLY (never mention research, sources or fact-checking to the candidate).\n" + agents.fact_block(pairs)
                         + "\nChallenge the candidate directly, once, with the specific verified figure, in one or two sentences, as a natural follow-up. Do not apologise for raising it."})

@login_required
@require_POST
@ajax
def room_live_challenge(request, pk):
    """The hands-on task, set by the same generator the standard interview uses, once the conversation is under way and enough time remains.
    final=true means do not ask again (task set, not applicable to this role, or too late); final=false means try again later."""
    s = mine(Session, request, pk)
    if s.status != "open": return JsonResponse({"challenge": None, "final": True})
    ws = s.workspace; remaining = ws.duration * 60 - int((timezone.now() - s.started_at).total_seconds())
    try: body = json.loads(request.body or b"{}")
    except ValueError: body = {}
    plan = agents.build_plan(s)
    if s.challenge or plan is None or remaining <= 540: return JsonResponse({"challenge": None, "final": True})
    if s.turns.filter(role="interviewer").count() < 4 and body.get("answer") is None: return JsonResponse({"challenge": None, "final": False})
    if plan == "ask":   # research could not tell whether this interview has a coding exercise: the interviewer asks the candidate once
        agents.set_build_choice(s, "asked"); return JsonResponse({"challenge": None, "ask": True, "final": False})
    if plan == "asked":
        if body.get("answer") is None: return JsonResponse({"challenge": None, "final": False})
        yes = agents.wants_build(str(body.get("answer"))); agents.set_build_choice(s, "yes" if yes else "no")
        if not yes: return JsonResponse({"challenge": None, "declined": True, "final": True})
    try: ch = agents.make_challenge(s)
    except ai.AIError: ch = None
    if not ch or not ch.get("brief"): return JsonResponse({"challenge": None, "final": False})
    s.challenge = ch; s.save(update_fields=["challenge"])
    return JsonResponse({"challenge": ch, "final": True})

# ---------- team waiting room and rescheduling ----------
@login_required
def room_lobby(request, pk):
    """The waiting room as it is now. The room polls this so everybody sees who is ready."""
    s = mine(Session, request, pk); return JsonResponse(lobby.state(s, request.user))

@login_required
def room_warm(request, pk):
    """How ready the panel is. The room page asks every second or so while the candidate is in setup or the lobby; Join waits for it only if it is not done yet."""
    s = mine(Session, request, pk)
    if s.status != "open": return JsonResponse({"state": "none", "ready": True, "live": False})
    if not lobby.is_team(s.workspace) or team.is_coordinator(request.user, s.workspace):
        try:
            if warmup.claim(s): jobs.dispatch(jobs.warm_task, s.pk)
        except Exception: pass
    s.refresh_from_db(fields=["lobby"]); return JsonResponse(warmup.state(s))

@login_required
@require_POST
def room_check(request, pk):
    """The camera and microphone check passed on this device: the door to the lobby opens for this person."""
    s = mine(Session, request, pk)
    try: d = json.loads(request.body or b"{}")
    except ValueError: d = {}
    try: s = lobby.set_checked(s, request.user, bool(d.get("cam", True)), bool(d.get("mic", True)))
    except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse(dict(lobby.state(s, request.user), ok=True))

@login_required
@require_POST
def room_ready(request, pk):
    """A teammate checks in (ready=1) or takes it back (ready=0)."""
    s = mine(Session, request, pk)
    try: s = lobby.set_ready(s, request.user, request.POST.get("ready", "1") != "0")
    except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse(dict(lobby.state(s, request.user), ok=True))

@login_required
@require_POST
def room_go(request, pk):
    """The coordinator opens the interview: with everyone, or without the people who are not ready."""
    s = mine(Session, request, pk, owner=True); sc = schedule.status(s.workspace)
    if sc["passed"] and not (s.assessment or {}).get("clock"): return JsonResponse({"error": schedule.CLOSED.format(when=sc["when"]), "closed": True}, status=403)
    try: left = lobby.go(s, request.user)
    except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
    s.refresh_from_db(fields=["lobby"]); return JsonResponse(dict(lobby.state(s, request.user), ok=True, left=left))

@login_required
@require_POST
def ws_new_time(request, pk):
    """A missed interview is never moved. For a solo candidate this sets a NEW interview date; a team sets a new time on the team page so everyone can say if they are free."""
    ws = mine(Workspace, request, pk, owner=True)
    if lobby.is_team(ws): messages.error(request, "Set the new time on the team page so everyone can say if they are free."); return redirect("team", pk=ws.pk)
    try: day = datetime.date.fromisoformat((request.POST.get("date") or "").strip())
    except ValueError: messages.error(request, "Pick the new date."); return redirect(f"/w/{ws.pk}/#interview")
    if day < timezone.localdate(): messages.error(request, "Pick today or a day in the future."); return redirect(f"/w/{ws.pk}/#interview")
    ws.date = day; ws.scheduled_at = None; ws.save(update_fields=["date", "scheduled_at"])
    try: logic.adjust_plan(ws)   # tasks that were missed are spread over the days that are left
    except Exception: pass
    messages.success(request, f"New interview date set: {day:%A %d %B}. The one that was missed stays missed."); return redirect(f"/w/{ws.pk}/#interview")


# ---------- group chat ----------
@login_required
def team_chat(request, pk):
    """The team chat: GET returns the messages after ?after=<id>, POST sends one."""
    ws = mine(Workspace, request, pk)
    if request.method == "POST":
        try: m = team.post_message(ws, request.user, request.POST.get("text", ""))
        except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
        return JsonResponse({"ok": True, "id": m.id})
    try: after = int(request.GET.get("after") or 0)
    except ValueError: after = 0
    return JsonResponse({"items": team.chat_items(ws, request.user, after), "n": len(team.people(ws))})


# ---------- the room ID ----------
@login_required
def join_page(request):
    """Type the room ID the coordinator's confirmed time gave you."""
    if request.method == "POST":
        code = team.clean_code(request.POST.get("code", ""))
        if not code: messages.error(request, "A room ID looks like RW-K7M-4QX. Check it and try again."); return redirect("join")
        return redirect("join_code", code=code)
    mine_ = [team.slot_view(s, request.user) for s in TimeSlot.objects.filter(workspace__in=team.workspaces_for(request.user), chosen=True).exclude(room_code="").select_related("workspace").order_by("-starts")[:6]]
    return render(request, "core/join.html", {"slots": [x for x in mine_ if not x["missed"]], "code": request.GET.get("code", "")})

@login_required
def join_code(request, code):
    """Resolves a room ID: opens the interview room (device check first, then the lobby) for a member of that team."""
    slot = team.slot_for_code(code, request.user)
    if not slot: messages.error(request, "That room ID does not match an interview you are on. It may be an older time that was replaced."); return redirect("join")
    ws = slot.workspace; coord = team.is_coordinator(request.user, ws); view = team.slot_view(slot, request.user)
    if view["missed"]: messages.error(request, "That interview was missed and cannot be rescheduled. The coordinator can set another time."); return redirect("team", pk=ws.pk)
    s = ws.sessions.filter(status="open", started_at__gte=slot.created).order_by("-id").first()
    if s: return redirect("room", pk=s.pk)
    if coord:
        if not ws.panel.exists(): panelplan.allocate(ws)
        s = Session.objects.create(workspace=ws, mode=panelplan.choose_mode(ws)[0]); return redirect("room", pk=s.pk)
    return render(request, "core/join_wait.html", {"ws": ws, "slot": view, "code": slot.room_code})

@login_required
def join_status(request, code):
    """Polled by the waiting page: the room URL as soon as the coordinator has opened it."""
    slot = team.slot_for_code(code, request.user)
    if not slot: return JsonResponse({"open": False, "gone": True})
    s = slot.workspace.sessions.filter(status="open", started_at__gte=slot.created).order_by("-id").first()
    return JsonResponse({"open": bool(s), "url": f"/room/{s.pk}/" if s else ""})


@login_required
def team_feed(request, pk):
    """What a teammate's device follows: the new turns (panel questions and everyone's answers), who has the floor, and whether the interview is over."""
    s = mine(Session, request, pk); lb = s.lobby or {}; by = lb.get("by") or {}
    try: after = int(request.GET.get("after") or 0)
    except ValueError: after = 0
    coord = team.display(s.workspace.user); out = []
    for t in s.turns.filter(id__gt=after).select_related("speaker").order_by("id")[:40]:
        if t.role == "interviewer":
            out.append({"id": t.id, "role": "interviewer", "text": t.text, "speaker": _iv(t.speaker) if t.speaker else {"id": 0, "name": "Panel", "position": "", "gender": "m", "pitch": 1.0, "rate": 1.0, "image": ""}})
        else:
            b = by.get(str(t.id)) or {}; name = b.get("name") or coord
            out.append({"id": t.id, "role": "candidate", "text": lobby.clean(t.text, name), "by": b.get("id") or s.workspace.user_id, "name": name})
    running = bool((s.assessment or {}).get("clock"))
    return JsonResponse({"turns": out, "floor": lobby.floor_info(s, request.user), "ended": s.status != "open", "me": request.user.id,
                         "elapsed": int((timezone.now() - s.started_at).total_seconds()) if running else None})

@login_required
@require_POST
def team_answer(request, pk):
    """A teammate sends the answer they just gave, from their own device. The coordinator's room picks it up and the panel carries on."""
    s = mine(Session, request, pk)
    try: d = json.loads(request.body or b"{}")
    except ValueError: d = {}
    try: lobby.submit_answer(s, request.user, str(d.get("text", "")), str(d.get("tag") or ""))
    except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse({"ok": True})

@login_required
@require_POST
def team_take(request, pk):
    """The coordinator's room asks if the person with the floor has answered yet."""
    s = mine(Session, request, pk, owner=True)
    try: r = lobby.take_answer(s, request.user)
    except ValueError as e: return JsonResponse({"error": str(e)}, status=400)
    return JsonResponse(r or {"none": True})

@login_required
@require_POST
def team_floor(request, pk):
    """The coordinator hands the floor to someone."""
    s = mine(Session, request, pk, owner=True)
    try: d = json.loads(request.body or b"{}"); lobby.set_floor(s, request.user, int(d.get("user")))
    except (ValueError, TypeError) as e: return JsonResponse({"error": str(e) if isinstance(e, ValueError) and str(e) and "int()" not in str(e) else "Pick someone on the team."}, status=400)
    return JsonResponse({"ok": True, "floor": lobby.floor_info(s, request.user)})
