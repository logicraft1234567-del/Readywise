"""Renders core/templates/core/room.html (plus the app_base <head> assets) WITHOUT Django, with fixed context, so the real room front end can run in Chromium."""
import re, json, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[2] / "core"
def build(panel, limit=0):
    t = (ROOT/"templates/core/room.html").read_text()
    st = lambda m: "/static/" + m.group(1)
    t = re.sub(r"\{% static '([^']+)' %\}", st, t)
    head = re.search(r"\{% block head %\}(.*?)\{% endblock %\}", t, re.S).group(1)
    content = re.search(r"\{% block content %\}(.*?)\{% endblock %\}\s*$", t, re.S).group(1)
    # optional blocks that need the database are dropped; the rest is real markup
    content = re.sub(r"\{% if doc_list %\}.*?\{% endif %\}\n", "", content, count=1, flags=re.S)
    content = re.sub(r"\{% if stages\|length > 1 %\}.*?\{% endif %\}\n", "", content, count=1, flags=re.S)
    people = "".join(f'<div class="rm-person on" data-i="{i}"><img src="/static/{p["image"]}" alt=""><div><b>{p["name"]}</b><small>{p["position"]}</small></div></div>' for i, p in enumerate(panel))
    content = re.sub(r"\{% for i in panel %\}.*?\{% endfor %\}", people, content, count=1, flags=re.S)
    content = content.replace("{{ ws.title }}", "Harness interview").replace("{{ ws.duration }}", "15").replace("{{ s.mode }}", "standard")
    content = re.sub(r"\{% if limit %\}.*?\{% endif %\}", "", content, flags=re.S)
    cfg = dict(PANEL_ALL=panel, LIMIT=limit, SID=1, STAGES=[], DUR=15, NON_EN="false", WSID=1)
    content = content.replace("{{ panel_json|safe }}", json.dumps(panel)).replace("{{ limit }}", str(limit)).replace("{{ s.pk }}", "1").replace("{{ stages_json|safe }}", "[]").replace("{{ ws.duration }}", "15").replace("{{ ws.pk }}", "1")
    content = re.sub(r"\{% if lang != \"English\" %\}true\{% else %\}false\{% endif %\}", "false", content)
    content = content.replace("{{ rec_lang }}", "en")
    content = re.sub(r"\{% url 'ws' ws.pk %\}", "/w/1/", content)
    actions = '<a class="btn sm" href="/w/1/">Leave room</a>'
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>room</title>
<script src="/static/js/theme.js"></script><link rel="stylesheet" href="/static/css/fonts.css"><link rel="stylesheet" href="/static/css/app.css"><link rel="stylesheet" href="/static/css/tailwind.css"><link rel="stylesheet" href="/static/css/planner.css"><link rel="stylesheet" href="/static/css/brand.css"><link rel="stylesheet" href="/static/css/polish.css"><link rel="stylesheet" href="/static/css/alive.css">
<script src="/static/vendor/gsap/gsap.min.js"></script><script src="/static/vendor/lucide/lucide.min.js"></script><script src="/static/js/voice.js" defer></script><script src="/static/js/dictate.js" defer></script><script src="/static/vendor/chartjs/chart.umd.js"></script><script>rwChartTheme()</script><script src="/static/js/app.js" defer></script><script src="/static/js/motion.js" defer></script><script src="/static/js/alive.js" defer></script><script src="/static/js/planner.js" defer></script>{head}<script src="/static/js/studio.js" defer></script><link rel="stylesheet" href="/static/css/studio.css"></head>
<body class="focus" data-today="2026-12-02" data-first-name="Tester"><div class="app"><main class="main" id="content"><header class="hdr">{actions}</header><div class="page">{content}</div></main></div></body></html>'''
    return page
if __name__ == "__main__":
    panel = [{"id": 1, "name": "Tom", "position": "CEO", "image": "/static/img/i01.png", "gender": "m", "pitch": 1, "rate": 1, "speaker": None}, {"id": 2, "name": "Sarah", "position": "HR", "image": "img/i02.png", "gender": "f", "pitch": 1, "rate": 1}]
    open("room.html", "w").write(build(panel)); print("ok")
