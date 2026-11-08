import re
from typing import Any

_SECTION_CODE = re.compile(r"§.?", re.DOTALL)
_RICH_TEXT_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
_WHITESPACE = re.compile(r"[ \t]+")


def strip_section_codes(text: str) -> str:
    """Remove Minecraft style ``§`` formatting codes."""
    return _SECTION_CODE.sub("", text)


def strip_rich_text(text: str) -> str:
    """Remove Unity style rich text tags such as ``<color=red>``."""
    return _RICH_TEXT_TAG.sub("", text)


def clean(text: str | None) -> str | None:
    """Collapse runs of spaces, strip surrounding whitespace, turn empty into ``None``."""
    if text is None:
        return None
    lines = [_WHITESPACE.sub(" ", line).strip() for line in text.splitlines()]
    result = "\n".join(lines).strip()
    return result or None


def flatten_chat_component(component: Any) -> str:
    """Render a Minecraft JSON text component as plain text."""
    if isinstance(component, str):
        return component
    if isinstance(component, list):
        return "".join(flatten_chat_component(part) for part in component)
    if isinstance(component, dict):
        text = component.get("text", "")
        if not isinstance(text, str):
            text = str(text)
        if not text and isinstance(component.get("translate"), str):
            text = component["translate"]
        extra = component.get("extra", [])
        return text + (flatten_chat_component(extra) if isinstance(extra, list) else "")
    return ""
