from django import template
from django.utils.safestring import mark_safe

from .. import seo
from ..models import SchoolProfile

register = template.Library()


@register.inclusion_tag("site/_seo_head.html", takes_context=True)
def seo_head(context, page=None):
    """Canonical, hreflang, Open Graph and JSON-LD tags for a public page (see avto/seo.py)."""
    request = context.get("request")
    school = context.get("school") or SchoolProfile.current()
    data = seo.head_context(request, school, page)
    data["jsonld"] = mark_safe(data["jsonld"])  # already escaped for <script> in seo.head_context
    data["title"] = context.get("seo_title", "")
    return data
