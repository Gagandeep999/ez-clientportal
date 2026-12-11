import re
from collections.abc import Sequence

from app.models import AutoCategoryRule


def match_auto_category_rule(description: str, rules: Sequence[AutoCategoryRule]) -> int | None:
    for rule in rules:
        if re.search(rule.pattern, description, re.IGNORECASE):
            return rule.category_id
    return None
