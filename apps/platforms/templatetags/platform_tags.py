# templatetags/platform_tags.py
from django import template

register = template.Library()


@register.filter
def get_credential_value(post_data, credential_id):
    """Get credential value from POST data"""
    if not post_data:
        return ""

    key = f"credential_{credential_id}"
    return post_data.get(key, "") if hasattr(post_data, "get") else ""
