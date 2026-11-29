from django.db import models
from django.contrib.auth.models import User

CATS = [("technical","Technical"),("system_design","System design"),("communication","Communication"),
        ("behavioural","Behavioural"),("strategic","Strategic thinking"),("company","Company knowledge")]
CAT_LABEL = dict(CATS)
KINDS = [("startup","Startup job"),("employment","Corporate job"),("internship","Internship"),("graduate","Graduate programme"),("admission","University admission"),
         ("scholarship","Scholarship"),("visa","Visa practice"),("fellowship","Fellowship"),("pitch","Investor pitch"),("hackathon","Hackathon presentation"),("certification","Certification")]
LEVELS = [("standard","Standard"),("advanced","Advanced"),("expert","Expert")]

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    education = models.TextField(blank=True); experience = models.TextField(blank=True)
    skills = models.TextField(blank=True); interests = models.TextField(blank=True)
    language = models.CharField(max_length=40, default="English"); cv_text = models.TextField(blank=True)
    full_name = models.CharField(max_length=120, blank=True); style = models.CharField(max_length=12, default="balanced"); cv_profile = models.JSONField(default=dict, blank=True)

class Interviewer(models.Model):
    owner = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=60); position = models.CharField(max_length=80)
    personality = models.CharField(max_length=200); style = models.CharField(max_length=80, default="Formal")
    expertise = models.CharField(max_length=200, blank=True); responsibilities = models.TextField()
    objectives = models.CharField(max_length=200, blank=True)
    difficulty = models.CharField(max_length=20, choices=LEVELS, default="advanced")
    image = models.CharField(max_length=120, default="img/i06.png")
    gender = models.CharField(max_length=1, default="m"); pitch = models.FloatField(default=1.0); rate = models.FloatField(default=1.0)
    focus = models.CharField(max_length=120, default="communication")  # comma-separated CATS keys
    voice_name = models.CharField(max_length=30, default="Kore"); public = models.BooleanField(default=False)
    question_bank = models.TextField(blank=True); rubric = models.TextField(blank=True); avatar = models.CharField(max_length=80, blank=True)
    def focus_list(self): return [f for f in self.focus.split(",") if f]
    def __str__(self): return f"{self.name} ({self.position})"

class Workspace(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=160); kind = models.CharField(max_length=20, choices=KINDS, default="employment")
    company = models.CharField(max_length=120, blank=True); position = models.CharField(max_length=120, blank=True)
    date = models.DateField(null=True, blank=True); general = models.BooleanField(default=False)
    duration = models.PositiveIntegerField(default=30); fmt = models.CharField(max_length=80, default="Technical + Behavioural")
    difficulty = models.CharField(max_length=20, choices=LEVELS, default="standard")
    location = models.CharField(max_length=60, default="Online"); prep_days = models.PositiveIntegerField(default=7)
    job_description = models.TextField(blank=True)
    panel = models.ManyToManyField(Interviewer, blank=True)
    research = models.JSONField(default=dict, blank=True); sources = models.JSONField(default=list, blank=True)
    researched_at = models.DateTimeField(null=True, blank=True)
    job_state = models.CharField(max_length=10, default="idle"); job_error = models.TextField(blank=True); job_progress = models.JSONField(default=dict, blank=True)
    identity = models.JSONField(default=dict, blank=True)   # the identity profile of the company or project being discussed (services/identity.py); research is only attached to an entity that matches it
    research_cache = models.JSONField(default=dict, blank=True)   # notes of the research angles already finished, so a run that hit a rate limit resumes instead of starting over
    docs_plan = models.JSONField(default=list, blank=True)   # documents the quick check in the new-interview flow found; the full research later adds to or replaces them
    details = models.JSONField(default=dict, blank=True); documents = models.JSONField(default=dict, blank=True); allocation = models.JSONField(default=dict, blank=True); known_interviewers = models.TextField(blank=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)   # the time the whole team agreed on for the practice interview
    created = models.DateTimeField(auto_now_add=True)
    def weights(self):
        from .services import kinds
        w = (self.research or {}).get("category_weights", {}) or {}; d = kinds.profile(self.kind)["weights"]
        return {k: float(w.get(k) if w.get(k) is not None else d.get(k, 5)) for k, _ in CATS}

class Finding(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="findings")
    claim = models.TextField(); kind = models.CharField(max_length=24, default="inferred")  # confirmed / candidate_reported / inferred
    confidence = models.CharField(max_length=12, default="medium"); relevance = models.CharField(max_length=200, blank=True)
    source_hint = models.CharField(max_length=300, blank=True); source_date = models.CharField(max_length=40, blank=True)
    classification = models.CharField(max_length=24, default="unverified"); source_url = models.CharField(max_length=400, blank=True); source_title = models.CharField(max_length=200, blank=True)
    entity = models.CharField(max_length=160, blank=True)   # which company or project the source is about; a finding about another entity is "wrong_entity"
    retrieved = models.DateField(auto_now_add=True)

class PrepTask(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="tasks")
    due = models.DateField(); title = models.CharField(max_length=160); detail = models.TextField(blank=True)
    category = models.CharField(max_length=20, default="technical"); kind = models.CharField(max_length=12, default="learn")
    done = models.BooleanField(default=False); priority = models.IntegerField(default=5); auto_added = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)   # when it was ticked off: drives the progress graphs
    orig_due = models.DateField(null=True, blank=True)           # the day it was first planned for, set when a missed task is moved forward
    assignee = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tasks")   # who does it in a team; empty means the whole team (or a solo plan)
    query = models.CharField(max_length=160, blank=True, default="")        # a short search phrase for the "read" and "watch" links under the task
    class Meta: ordering = ["due", "-priority", "id"]

class Session(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="sessions")
    mode = models.CharField(max_length=20, default="normal")  # normal/challenging/high_pressure/executive/unknown
    started_at = models.DateTimeField(auto_now_add=True); ended_at = models.DateTimeField(null=True, blank=True)
    recording = models.FileField(upload_to="recordings/", null=True, blank=True)
    covered = models.JSONField(default=list, blank=True); status = models.CharField(max_length=12, default="open")
    vision = models.JSONField(default=dict, blank=True); recording_url = models.CharField(max_length=400, blank=True)
    challenge = models.JSONField(default=dict, blank=True)  # the hands-on task the panel set in this session, if any
    panel_ids = models.JSONField(default=list, blank=True)  # interviewer ids the candidate chose for this session (1 to 3); empty = the workspace panel
    agenda = models.JSONField(default=list, blank=True)     # the panel's shared plan: who covers which area, in what order, how many attempts were made
    assessment = models.JSONField(default=dict, blank=True)  # the private assessment record: role rubric, evidence per competency, objectives done, a short log per answer (never shown to the candidate)
    board = models.JSONField(default=dict, blank=True)      # what the panel has learned so far: claims, gaps, contradictions (shared by all interviewers)
    lobby = models.JSONField(default=dict, blank=True)      # the team waiting room: {"ready": {"<user id>": "<time>"}, "go": true once the coordinator starts (with everyone, or without the ones who are not ready)}

class Turn(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="turns")
    speaker = models.ForeignKey(Interviewer, null=True, blank=True, on_delete=models.SET_NULL)
    role = models.CharField(max_length=12, default="interviewer"); text = models.TextField()
    topic = models.CharField(max_length=120, blank=True); followup = models.BooleanField(default=False)
    offset = models.PositiveIntegerField(default=0); created = models.DateTimeField(auto_now_add=True)
    asr = models.JSONField(default=dict, blank=True)  # speech-recognition quality of this candidate answer (services/transcript.py): {reliable, confidence, issues, language}; unreliable words are never scored
    factcheck = models.JSONField(default=dict, blank=True)  # online fact-check of this candidate answer: {"claims": [{claim, verdict, truth, source}]}

class Evaluation(models.Model):
    session = models.OneToOneField(Session, on_delete=models.CASCADE, related_name="evaluation")
    scores = models.JSONField(default=dict); summary = models.TextField(blank=True)
    observations = models.JSONField(default=list); improvements = models.JSONField(default=list); strengths = models.JSONField(default=list)
    competencies = models.JSONField(default=list, blank=True)   # per competency: rating, evidence, missing evidence, confidence, reason
    unverified = models.JSONField(default=list, blank=True)     # claims the candidate made that nothing in the interview supported
    overall = models.IntegerField(null=True, blank=True)       # the interview score out of 100
    plain = models.JSONField(default=dict, blank=True)   # the plain-language report the candidate reads first: headline, what went well, top priorities to improve, next steps
    breakdown = models.JSONField(default=dict, blank=True)   # how the score was built (scoring.compute): dimensions, confidence, coverage, critical requirements
    verdict = models.CharField(max_length=40, blank=True, default=""); checks = models.JSONField(default=list, blank=True)   # facts the candidate stated that the online check found wrong or unsupported

class MemoryItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE); category = models.CharField(max_length=20)
    score = models.FloatField(default=50); observations = models.PositiveIntegerField(default=0)
    note = models.TextField(blank=True); updated = models.DateTimeField(auto_now=True)
    class Meta: unique_together = ("user", "category")

class Contact(models.Model):
    name = models.CharField(max_length=80); email = models.EmailField(); message = models.TextField(); created = models.DateTimeField(auto_now_add=True)


class TeamMember(models.Model):
    """A teammate who presents together with the coordinator (the workspace owner). Invited by Gmail or any email; shares the workspace once they accept."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="team")
    email = models.EmailField(); user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="team_roles")
    name = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=10, default="invited")   # invited / accepted / declined
    part = models.TextField(blank=True)                           # what this person will present or cover, in their own words
    details = models.JSONField(default=dict, blank=True)
    invited_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="invites_sent")
    created = models.DateTimeField(auto_now_add=True); responded_at = models.DateTimeField(null=True, blank=True)
    class Meta: unique_together = ("workspace", "email")

class TimeSlot(models.Model):
    """A time proposed for the team's practice interview. It is confirmed when every accepted member (and the coordinator) has said yes."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="slots")
    starts = models.DateTimeField(); proposed_by = models.ForeignKey(User, on_delete=models.CASCADE)
    votes = models.JSONField(default=dict, blank=True)   # {"<user id>": "yes" | "no"}
    chosen = models.BooleanField(default=False); created = models.DateTimeField(auto_now_add=True)
    state = models.CharField(max_length=10, default="open")   # open (people are answering) / cancelled (more busy than free) / proceed (going ahead) / replaced (a newer time took over)
    alts = models.JSONField(default=dict, blank=True)         # {"<user id>": ["<ISO time they are free>", ...]}: when each person says they are free instead
    countdown_from = models.DateTimeField(null=True, blank=True)   # when the countdown to this time began (someone said they are free)
    rung = models.JSONField(default=list, blank=True)         # user ids who already heard the alarm for this time
    ai = models.BooleanField(default=False)                   # this time was picked by the AI after another one was cancelled
    note = models.TextField(blank=True)                       # why it was cancelled, or why the AI picked this time
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="children")
    room_code = models.CharField(max_length=14, blank=True, default="", db_index=True)   # the room ID, made the moment the time is confirmed and sent to every member; anyone on the team can join with it


class NoteClear(models.Model):
    """A notification the person cleared from the bell. `sig` is the notification's key plus a fingerprint of its text, so if the text changes (a task moved again, the count changed) it shows once more."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="cleared_notes")
    sig = models.CharField(max_length=190)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "sig")


class TeamMessage(models.Model):
    """The team's group chat (one per workspace). `kind` is "msg" for something a person wrote and "sys" for a note the schedule posts itself (a time was proposed, confirmed, cancelled; the room ID)."""
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="chat")
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="team_messages")
    text = models.TextField(); kind = models.CharField(max_length=4, default="msg")
    created = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ["id"]
