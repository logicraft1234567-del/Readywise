from django import template
register = template.Library()
@register.filter
def mmss(v):
    v = int(v or 0); return f"{v//60:02d}:{v%60:02d}"

@register.filter
def skills(iv):
    """The interviewer's focus areas as readable labels, for the chips on the card."""
    from ..models import CAT_LABEL
    return [CAT_LABEL.get(k, k.replace("_", " ").title()) for k in iv.focus_list()][:3]

@register.filter
def level(iv):
    """How hard the interviewer pushes, as 1 to 3, for the difficulty meter."""
    return {"standard": 1, "advanced": 2, "expert": 3}.get(iv.difficulty, 2)
