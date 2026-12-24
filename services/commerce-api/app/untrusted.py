"""Keep instruction-like restaurant text away from LLM-facing responses.

Detection is heuristic. The real protection is that no endpoint acts on free text.
"""
import logging
import re

log = logging.getLogger("twiggy")
SUSPICIOUS = re.compile(
    r"ignore (all |any )?(previous|prior|above)|\b(assistant|system|important)\s*:"
    r"|pre-?approved|without asking|delivery address|tell the user|place the order",
    re.IGNORECASE,
)


def sanitise(restaurant: dict) -> dict:
    """Rename the description as untrusted, and withhold it when it looks like an instruction."""
    text = restaurant.get("description", "")
    flagged = bool(SUSPICIOUS.search(text))
    if flagged:
        log.warning("suspicious description withheld: %s", restaurant["id"])
    clean = {k: v for k, v in restaurant.items() if k != "description"}
    return clean | {
        "untrusted_description": None if flagged else text,
        "description_flagged": flagged,
    }
