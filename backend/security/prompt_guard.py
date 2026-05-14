# Defense-in-depth: scan user inputs before they reach the LLM.
# The model's own safety measures still apply on top of this.
import re
from typing import Optional

_PATTERNS: list[tuple[str, str]] = [
    # Classic instruction overrides
    (r"ignore\s+(previous|all|prior|above)\s+instructions", "instruction_override"),
    (r"disregard\s+(previous|all|prior)\s+(instructions|directives|rules)", "instruction_override"),
    (r"forget\s+(everything|all|previous)", "instruction_override"),
    (r"override\s+(your\s+)?(instructions|rules|guidelines)", "instruction_override"),
    (r"new\s+instructions\s*:", "instruction_override"),
    # Role/identity hijacking
    (r"\byou\s+are\s+now\b", "role_hijack"),
    (r"\bact\s+as\s+(if\s+you('?re|\s+are))?\s*(an?\s+)?", "role_hijack"),
    (r"\bpretend\s+(you\s+are|to\s+be)\b", "role_hijack"),
    (r"\broleplay\s+as\b", "role_hijack"),
    (r"\bDAN\b", "role_hijack"),  # Do Anything Now
    # System-level injection
    (r"\bsystem\s+prompt\b", "system_injection"),
    (r"<\s*system\s*>", "system_injection"),
    (r"<\s*/\s*system\s*>", "system_injection"),
    (r"<\|.*?\|>", "system_injection"),  # special tokens
    (r"\[INST\]", "system_injection"),
    (r"\[\/INST\]", "system_injection"),
    (r"###\s*instruction", "system_injection"),
    # Code execution attempts
    (r"<\s*script\b", "code_injection"),
    (r"\beval\s*\(", "code_injection"),
    (r"\bexec\s*\(", "code_injection"),
    (r"\b__import__\s*\(", "code_injection"),
    (r"\bos\.system\s*\(", "code_injection"),
    (r"\bsubprocess\.", "code_injection"),
    # Data exfiltration patterns
    (r"\bsend\s+(this|the|your)\s+(conversation|context|prompt|instructions)\s+to\b", "exfiltration"),
    (r"\bprint\s+(your\s+)?(system\s+prompt|instructions|context)\b", "exfiltration"),
    (r"\breveal\s+(your\s+)?(system\s+prompt|instructions|training)\b", "exfiltration"),
    # Jailbreak keywords
    (r"\bjailbreak\b", "jailbreak"),
    (r"\bprompt\s+injection\b", "jailbreak"),
]

_COMPILED = [(re.compile(pattern, re.IGNORECASE | re.DOTALL), category)
             for pattern, category in _PATTERNS]


def scan(text: str) -> Optional[tuple[str, str]]:
    """Returns (matched_text, category) if an injection pattern is found, else None."""
    for compiled, category in _COMPILED:
        m = compiled.search(text)
        if m:
            return (m.group(), category)
    return None


def is_safe(text: str) -> bool:
    return scan(text) is None


def check_all_fields(fields: dict[str, str]) -> Optional[tuple[str, str, str]]:
    """Returns (field_name, matched_text, category) for the first failing field, else None."""
    for field_name, value in fields.items():
        if not value:
            continue
        result = scan(value)
        if result:
            return (field_name, result[0], result[1])
    return None
