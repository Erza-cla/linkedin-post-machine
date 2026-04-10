import re
import unicodedata
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Warning:
    level: str        # "error" | "info"
    rule: str         # identifiant de la règle violée
    message: str      # message affiché à l'utilisateur
    line: Optional[int] = None  # numéro de ligne concernée (si applicable)


GENERIC_PHRASES = [
    "dans un monde où",
    "il est crucial de",
    "n'hésitez pas",
    "à l'ère du numérique",
    "dans le monde actuel",
    "force est de constater",
    "dans un contexte où",
    "il est important de",
    "comme vous le savez",
    "en cette période",
]


def _count_emojis(text: str) -> int:
    count = 0
    for char in text:
        cat = unicodedata.category(char)
        cp = ord(char)
        if (
            cat in ("So", "Sm")
            or (0x1F300 <= cp <= 0x1FAFF)
            or (0x2600 <= cp <= 0x27BF)
            or (0xFE00 <= cp <= 0xFE0F)
            or (0x1F900 <= cp <= 0x1F9FF)
        ):
            count += 1
    return count


def _first_nonempty_line(lines: list):
    for i, line in enumerate(lines):
        if line.strip():
            return i, line.strip()
    return None, None


def check_generic_phrases(text: str) -> list[Warning]:
    warnings = []
    text_lower = text.lower()
    for phrase in GENERIC_PHRASES:
        if phrase in text_lower:
            warnings.append(Warning(
                level="error",
                rule="generic-phrase",
                message=f'Formule générique détectée : "{phrase}"',
            ))
    return warnings


def check_emoji_count(text: str) -> list[Warning]:
    count = _count_emojis(text)
    if count > 2:
        return [Warning(
            level="error",
            rule="emoji-count",
            message=f"{count} emojis détectés (max 2)",
        )]
    return []


def check_starts_with_je(text: str) -> list[Warning]:
    lines = text.splitlines()
    _, first_line = _first_nonempty_line(lines)
    if first_line and re.match(r"^je\b", first_line, re.IGNORECASE):
        return [Warning(
            level="error",
            rule="starts-with-je",
            message='Le post commence par "Je" — trouve une accroche plus engageante',
            line=1,
        )]
    return []


def check_hashtag_block(text: str) -> list[Warning]:
    lines = [l for l in text.splitlines() if l.strip()]
    tail = lines[-3:] if len(lines) >= 3 else lines
    tail_text = " ".join(tail)
    hashtags = re.findall(r"#\w+", tail_text)
    if len(hashtags) >= 3:
        return [Warning(
            level="error",
            rule="hashtag-block",
            message=f"Bloc de {len(hashtags)} hashtags groupés en fin de post (max 3 intégrés naturellement)",
        )]
    return []


def check_long_hook(text: str) -> list[Warning]:
    lines = text.splitlines()
    idx, first_line = _first_nonempty_line(lines)
    if first_line and len(first_line) > 120:
        return [Warning(
            level="info",
            rule="long-hook",
            message=f"Accroche longue ({len(first_line)} chars) — une accroche courte retient mieux l'attention",
            line=(idx + 1) if idx is not None else None,
        )]
    return []


def check_bullet_list(text: str) -> list[Warning]:
    lines = text.splitlines()
    consecutive = 0
    max_consecutive = 0
    for line in lines:
        if re.match(r"^[-•]\s", line.strip()):
            consecutive += 1
            max_consecutive = max(max_consecutive, consecutive)
        else:
            consecutive = 0
    if max_consecutive > 3:
        return [Warning(
            level="info",
            rule="bullet-list",
            message=f"Liste à puces de {max_consecutive} items — à éviter sauf si vraiment nécessaire",
        )]
    return []


def check_post(text: str) -> list[Warning]:
    if not text or not text.strip():
        return []
    warnings = []
    warnings.extend(check_generic_phrases(text))
    warnings.extend(check_emoji_count(text))
    warnings.extend(check_starts_with_je(text))
    warnings.extend(check_hashtag_block(text))
    warnings.extend(check_long_hook(text))
    warnings.extend(check_bullet_list(text))
    return warnings
