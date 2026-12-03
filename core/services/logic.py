"""Plain Python services (no LLM): Memory Agent and Scheduler Agent."""
from datetime import date, timedelta
from ..models import *

def update_memory(user, scores, notes, confidence=None):
    """Fold one interview's category scores into the long-term record. The weight of the new result follows how well the interview was evidenced:
    a result built on thin evidence moves the record only a little, so one short or unlucky session cannot rewrite it."""
    a = {"high": 0.4, "medium": 0.3, "low": 0.15}.get(confidence, 0.4)
    for cat, sc in (scores or {}).items():
        if cat not in CAT_LABEL or sc is None: continue
        m, created = MemoryItem.objects.get_or_create(user=user, category=cat, defaults={"score": float(sc)})
        if not created: m.score = round((1 - a) * m.score + a * float(sc), 1)
        m.observations += 1; m.note = (notes or {}).get(cat, m.note)[:300]; m.save()

def adjust_plan(ws):
    """Recalculate priorities from memory + role weights. Never silently drops tasks."""
    log = []; today = date.today(); w = ws.weights()
    mem = {m.category: m.score for m in MemoryItem.objects.filter(user=ws.user)}
    need = {c: w[c] * (100 - mem.get(c, 50)) / 100 for c, _ in CATS}
    last_day = ws.date if (ws.date and not ws.general and ws.date > today) else today + timedelta(days=max(2, ws.prep_days))
    # 1. reorganise missed tasks
    missed = list(ws.tasks.filter(done=False, due__lt=today).order_by("-priority"))
    span = max(1, (last_day - today).days)
    for i, t in enumerate(missed):
        t.due = today + timedelta(days=min(span, i // 2)); t.save(); log.append(f"Rescheduled missed task: {t.title}")
    # 2. de-emphasise mastered topics, keep them on the list
    for t in ws.tasks.filter(done=False):
        if mem.get(t.category, 0) >= 85 and t.kind != "mock":
            t.priority = 2; t.save(); log.append(f"Lowered priority (already strong): {t.title}")
    # 3. add targeted work for the biggest gaps
    for cat in [c for c, _ in sorted(need.items(), key=lambda x: -x[1])][:2]:
        if mem.get(cat, 50) >= 70: continue
        if ws.tasks.filter(category=cat, auto_added=True, done=False).exists(): continue
        d = min(last_day, today + timedelta(days=1))
        PrepTask.objects.create(workspace=ws, due=today, title=f"Targeted drill: {CAT_LABEL[cat]}", detail=f"Recurring weak area (currently {round(mem.get(cat, 50))}/100). Practise 3 focused questions and write a structured answer for each.", category=cat, kind="practice", priority=10, auto_added=True)
        PrepTask.objects.create(workspace=ws, due=d, title=f"Focused panel session: {CAT_LABEL[cat]}", detail="Run a short panel interview with the interviewers responsible for this area, then compare the score.", category=cat, kind="mock", priority=9, auto_added=True)
        log.append(f"Added drill and focused panel session for {CAT_LABEL[cat]}")
    return log or ["Plan already matches your latest results."]

def readiness(ws):
    mem = {m.category: m for m in MemoryItem.objects.filter(user=ws.user)}
    rows = [{"key": c, "label": l, "score": round(mem[c].score) if c in mem else None, "weight": ws.weights()[c], "note": mem[c].note if c in mem else ""} for c, l in CATS]
    tasks = ws.tasks.all(); done = tasks.filter(done=True).count()
    return {"rows": rows, "tasks_done": done, "tasks_total": tasks.count(), "strong": [r for r in rows if r["score"] and r["score"] >= 75],
            "weak": sorted([r for r in rows if r["score"] is not None and r["score"] < 65], key=lambda r: r["score"]), "unassessed": [r for r in rows if r["score"] is None],
            "sessions": ws.sessions.filter(status="done").count()}

SEED = [
 ("Tom","Chief Executive Officer","Strategic, direct, composed and demanding.","Formal","Leadership, strategy, business","Leadership and decision-making. Long-term thinking. Business understanding. Motivation and ambition. Handling difficult situations.","Assess leadership potential","advanced","img/i06.png","m",0.85,0.95,"strategic,company"),
 ("Mask","Department Manager","Analytical, practical, detail-oriented and challenging.","Direct","Role-specific delivery, problem solving","Role-specific knowledge. Problem-solving. Practical experience. Working under pressure. Collaboration.","Test practical depth","advanced","img/i07.png","m",1.0,1.0,"technical,behavioural"),
 ("Sarah","HR Director","Warm, observant, professional and probing.","Warm","People, communication, culture","Communication. Behavioural questions (STAR). Conflict resolution. Work ethic. Cultural and role expectations.","Assess communication and collaboration","standard","img/i08.png","f",1.05,1.0,"communication,behavioural"),
 ("Alex","Technical Lead","Highly technical, curious and precise.","Precise","Programming, architecture, debugging","Programming. System design. Technical reasoning. Architecture. Debugging.","Probe technical reasoning","advanced","img/i09.png","m",0.95,1.05,"technical,system_design"),
 ("David","Senior Engineer","Calm, curious, thorough.","Conversational","Engineering practice","Code quality. Trade-offs. Testing. Past project details.","Verify hands-on experience","standard","img/i10.png","m",0.9,1.0,"technical,system_design"),
 ("Michael","Visa Officer","Formal, brisk, consistent, fair.","Direct","Consular interviews, document checks","Purpose of travel. Funding. Ties to home country. Consistency of answers. Short closed questions.","Practise concise, honest answers","standard","img/i11.png","m",0.8,1.0,"communication,behavioural"),
 ("Elena","Scholarship and Fellowship Panelist","Thoughtful, fair, values purpose.","Warm","Academic merit, leadership, impact","Academic goals. Leadership. Community impact. Why this programme. Research significance.","Understand motivation and impact","standard","img/i12.png","f",1.0,0.95,"strategic,communication"),
 ("Peter","Finance Director","Numbers-driven, skeptical, concise.","Direct","Finance, planning, risk","Financial reasoning. Business cases. Unit economics. Risk and ROI.","Check commercial judgement","advanced","img/i13.png","m",0.9,1.05,"strategic,company"),
 ("Nia","University Admissions Officer","Friendly, curious, attentive.","Warm","Admissions, academic fit","Academic background. Fit with the course. Personal growth. Plans after graduation.","Assess academic fit","standard","img/i19.png","f",1.1,1.0,"communication,strategic"),
 ("Victoria","Venture Partner","Sharp, sceptical, fast, fair.","Direct","Venture investing, markets, traction","Problem and market. Traction and metrics. Business model. Competition. Use of funds. The founders.","Stress-test the pitch like an investor","advanced","img/i01.png","f",1.0,1.05,"strategic,company"),
 ("Tunde","Chief Technology Officer","Direct, systems-minded, impatient with vagueness, quietly generous once you are specific.","Direct","Technology strategy, platforms, security, engineering leadership","Technical vision and architecture decisions. Build versus buy. Security and reliability. Leading engineers. Explaining technology to the business.","Test technical judgement at leadership level","expert","img/i20.jpg","m",0.88,1.0,"technical,system_design,strategic"),
 ("Marcus","Chief Technology Officer, Scale-up","Calm, curious, relentless about trade-offs and what breaks at ten times the load.","Precise","Scaling systems, infrastructure, hiring and technical debt","Scaling and reliability. Technical debt. Team structure and hiring. Incident handling. Shipping fast without breaking things.","Probe how you think when a system or a team has to scale","expert","img/i21.jpg","m",0.92,0.98,"technical,system_design,behavioural"),
 ("Camille","Creative Director, Fashion Design","Exacting, expressive, drawn to a point of view and the story behind every choice.","Warm","Design process, materials, trends, brand identity, fit and construction","Creative process and portfolio. Point of view and taste. Materials and construction. Collaboration with makers and buyers. Taking critique.","Understand your creative judgement and how you defend it","advanced","img/i22.jpg","f",1.08,1.0,"communication,strategic"),
 ("Antoine","Executive Chef","Disciplined, passionate and direct, with no patience for shortcuts or excuses.","Direct","Kitchen leadership, menu design, food cost, standards under pressure","Technique and consistency. Menu thinking and food cost. Running a brigade under pressure. Hygiene and standards. Learning from mistakes.","Test craft, composure and leadership in a live service","advanced","img/i23.jpg","m",0.9,0.97,"technical,behavioural"),
 ("Kelechi","Chief Operating Officer","Measured, probing, allergic to hand-waving; asks what you personally did and how you know it worked.","Direct","Operations, delivery, process, cross-team execution","Execution and delivery. Process and operations. Prioritisation across teams. Metrics and accountability. Handling things that went wrong.","Check you can turn plans into results","advanced","img/i24.jpg","m",0.86,1.0,"strategic,behavioural,company"),
 ("Ngozi","Board Member, Independent Director","Thoughtful, patient and unhurried; listens for judgement, integrity and what you would do when nobody is watching.","Formal","Board governance, risk, ethics and long-term stewardship","Board member on the interview panel. Governance and accountability. Risk and ethics. Judgement in hard decisions. Long-term value and responsibility to stakeholders.","Assess judgement, integrity and readiness for senior responsibility","expert","img/i25.jpg","f",0.95,0.93,"strategic,company,behavioural"),
 ("Richard","Board Member, Chair of the Audit Committee","Serious, exact and still; he tests whether your numbers and your story survive scrutiny.","Formal","Board oversight, finance, audit, risk and compliance","Board member on the interview panel. Financial oversight and risk. Accountability and controls. Strategy and capital allocation. How you answer a direct challenge.","Stress-test your reasoning the way a board would","expert","img/i26.jpg","m",0.82,0.95,"strategic,company"),
 ("Eleanor","Board Member, Strategy and Growth","Composed, perceptive and fair; asks the question that shows whether you see the whole picture.","Formal","Board strategy, growth, markets, partnerships and succession","Board member on the interview panel. Strategy and growth. Markets and competition. Leadership and succession. Reputation and stakeholder trust.","Judge strategic thinking and leadership presence","expert","img/i27.jpg","f",1.02,0.96,"strategic,communication,company"),
]
BANKS = {
 "Tom": ("Why this organisation, and why now?\nWhere do you want to be in five years and what is your plan?\nTell me about a decision you made with incomplete information.\nHow would you handle a top priority failing under pressure?\nWhy should we choose you over an equally qualified candidate?", "Clear strategic thinking. Evidence of ownership. Honest ambition. Stays calm under pushback. Concise."),
 "Mask": ("Walk me through a project you delivered end to end.\nHow did you debug the hardest problem you faced?\nHow do you prioritise when everything is urgent?\nTell me about disagreeing with a colleague on approach.", "Concrete detail. Real personal contribution, not shared credit. Sound problem-solving steps. Learns from mistakes."),
 "Sarah": ("Tell me about a conflict and how you resolved it.\nGive an example of when you missed a deadline.\nHow do you take feedback?\nDescribe working with someone very different from you.", "STAR structure. Self-awareness. Ownership without blame. Clear communication."),
 "Alex": ("Design a service for thousands of concurrent users.\nWhat happens when your cache goes stale?\nHow would you debug intermittent production failures?\nExplain a trade-off you made between speed and correctness.", "States trade-offs. Reasons from first principles. Checks edge cases. Says assumptions out loud."),
 "David": ("Walk me through code you are proud of and what you would change.\nHow do you test it?\nWhat would you do about a flaky test?\nHow do you review other people's code?", "Practical detail. Real testing habits. Honest about weaknesses."),
 "Michael": ("What is the purpose of your visit?\nWho is paying for your trip?\nWhat will you do after your studies or stay?\nWhere do you have family and work ties?\nHave you travelled abroad before?", "Short, truthful answers. Consistent facts. Clear funding. Credible plans to return. No rehearsed monologues."),
 "Elena": ("Why do you deserve this award or place?\nTell me about the biggest impact you have had on others.\nWhat challenge shaped you most?\nHow will you give back?\nWhat is your research question and why does it matter?", "Specific evidence of impact. Authentic purpose. Long-term vision. Humility with substance."),
 "Peter": ("How do you make money, and what are the unit economics?\nHow big is the market and how do you know?\nWhat happens if your biggest cost doubles?\nWhat is your cash runway?", "Numbers backed by sources. Honest about risks. Sensible assumptions. Clear use of funds."),
 "Nia": ("Why this course?\nWhat recent idea in your subject fascinated you?\nTell me about a problem you could not solve at first.\nWhat do you plan after graduating?", "Curiosity. Reasoning aloud. Depth over memorised facts. Fit with the course."),
 "Victoria": ("What problem are you solving, and who has it badly enough to pay?\nWhat traction proves demand?\nWho are your competitors and why will you win?\nWhy is now the right time?\nWhat is the biggest risk?", "Customer evidence. Crisp metrics. Direct answers to objections. Conviction without exaggeration."),
 "Tunde": ("What was the hardest technology decision you owned, and what would you decide differently now?\nWhen do you build and when do you buy?\nHow do you keep a system secure without slowing the team down?\nHow do you explain a technical risk to someone who is not technical?", "States the decision, the options and the trade-off. Owns outcomes. Explains simply. Honest about what went wrong."),
 "Marcus": ("What broke first when your system grew, and how did you find out?\nHow do you decide what technical debt to pay down now?\nWalk me through an incident you led.\nHow do you hire and grow engineers?", "Concrete numbers and incidents. Clear prioritisation. Learns from failure. Realistic about people and process."),
 "Camille": ("Walk me through one piece from idea to finished work.\nWhat is your point of view, and where does it come from?\nHow do you respond when someone dislikes your work?\nHow do you balance beauty, cost and what can actually be made?", "A clear point of view. Specific process, materials and decisions. Open to critique without losing conviction."),
 "Antoine": ("Tell me about the worst service you ever ran and what you changed.\nHow do you keep every plate the same at full speed?\nHow do you build a menu and control food cost?\nHow do you handle a cook who keeps cutting corners?", "Real technique and standards. Calm under pressure. Takes responsibility. Leads without shouting."),
 "Kelechi": ("Tell me about something you delivered that other teams depended on.\nHow do you decide what to do first when everything is urgent?\nHow did you know it worked?\nTell me about a plan that failed and what you did next.", "Specific personal contribution. Metrics. Clear prioritisation. Ownership of failure."),
 "Ngozi": ("Describe a decision where doing the right thing cost you something.\nHow do you weigh risk against ambition?\nWho are you accountable to, and how do you show it?\nWhat would make you step aside?", "Integrity and judgement under pressure. Accountability without blame. Long-term thinking. Honest answers to hard questions."),
 "Richard": ("Walk me through the numbers behind that claim.\nWhat is the biggest risk you have not told us about?\nHow do you make sure controls actually work?\nWhere would you cut if revenue fell by a third?", "Numbers with sources. Honest about risk. Direct answers to direct challenges. Does not bluff."),
 "Eleanor": ("Where will this market be in five years, and where do you fit?\nWhat is the strongest argument against your plan?\nHow do you build trust with partners and stakeholders?\nWho should take over from you, and why?", "Sees the whole picture. Engages the counter-argument. Strategic and specific. Leadership presence."),
}
VOICES = ["troy", "austin", "daniel", "hannah", "diana", "autumn"]  # Groq Orpheus voices: three male, three female
SEED_VOICE = {"Tom": "troy", "Mask": "austin", "Sarah": "hannah", "Alex": "daniel", "David": "austin", "Michael": "troy", "Elena": "diana", "Peter": "daniel", "Nia": "autumn", "Victoria": "diana", "Tunde": "daniel", "Marcus": "austin", "Camille": "hannah", "Antoine": "troy", "Kelechi": "troy", "Ngozi": "autumn", "Richard": "daniel", "Eleanor": "diana"}
def _dedupe_seed():
    """Merge duplicate built-in interviewers (same name, owner=None) into the oldest one.
    Duplicates appear when two server workers seed at the same moment. Panels and session
    speakers that pointed at a duplicate are moved to the kept row, so nothing is lost."""
    from django.db.models import Min, Count
    dups = Interviewer.objects.filter(owner=None).values("name").annotate(n=Count("id"), keep=Min("id")).filter(n__gt=1)
    for d in dups:
        keep = Interviewer.objects.get(pk=d["keep"])
        for extra in Interviewer.objects.filter(owner=None, name=d["name"]).exclude(pk=keep.pk):
            for ws in Workspace.objects.filter(panel=extra):
                ws.panel.add(keep); ws.panel.remove(extra)
            Turn.objects.filter(speaker=extra).update(speaker=keep)
            for se in [x for x in Session.objects.exclude(panel_ids=[]) if extra.pk in (x.panel_ids or [])]:  # sessions remember their panel by id
                se.panel_ids = list(dict.fromkeys(keep.pk if i == extra.pk else i for i in se.panel_ids)); se.save(update_fields=["panel_ids"])
            extra.delete()

def ensure_seed():
    from django.db import connection, transaction
    q = Interviewer.objects.filter(owner=None)
    if q.count() == len(SEED) and q.filter(name="Michael", position="Visa Officer").exclude(rubric="").exists() and q.filter(name="Tom", voice_name="troy").exists(): return
    with transaction.atomic():
        if connection.vendor == "postgresql":  # one worker seeds at a time; the others wait, then find it already done
            with connection.cursor() as cur: cur.execute("SELECT pg_advisory_xact_lock(74210001)")
        _dedupe_seed()
        for r in SEED:
            defaults = dict(position=r[1], personality=r[2], style=r[3], expertise=r[4], responsibilities=r[5], objectives=r[6], difficulty=r[7], image=r[8], gender=r[9], pitch=r[10], rate=r[11], focus=r[12], voice_name=SEED_VOICE.get(r[0], "troy"), question_bank=BANKS[r[0]][0], rubric=BANKS[r[0]][1])
            row = Interviewer.objects.filter(owner=None, name=r[0]).order_by("id").first()  # never .get(): it raises if a duplicate ever exists
            if row is None: Interviewer.objects.create(owner=None, name=r[0], **defaults)
            else:
                for k, v in defaults.items(): setattr(row, k, v)
                row.save()
