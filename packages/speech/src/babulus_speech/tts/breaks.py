"""Shared block-boundary and punctuation pause markers for TTS backends.

Must match embed/src/generator/hash.ts BABULUS_BREAK_MARKER and
BABULUS_PAUSE_MARKER exactly. The embed generator inserts break markers
after headings, paragraphs, list items, and blockquotes automatically (plus
wherever a page explicitly marks data-babulus-break), and pause markers
wherever data-babulus-pause is marked.

Punctuation hints such as em-dashes, quotation dashes, double hyphens,
spaced en-dashes, and ellipses are split via split_on_pauses so each
backend can insert a brief, natural hesitation gap (PAUSE_SILENCE_SECONDS)
between phrases, distinct from the longer paragraph breath (BREAK_SILENCE_SECONDS).
"""

from __future__ import annotations

import re

BABULUS_BREAK_MARKER = "[[babulus:break]]"
BABULUS_PAUSE_MARKER = "[[babulus:pause]]"
BABULUS_VOICE_RESET_MARKER = "[[babulus:voice:reset]]"

DEFAULT_PAUSE_SILENCE_SECONDS = 0.45
DEFAULT_BREAK_SILENCE_SECONDS = 0.75

_VOICE_TOKEN_REGEX = re.compile(r"(\[\[babulus:voice:[^\]]+\]\]|\[\[babulus:break\]\])")
_VOICE_MARKER_STRIP_REGEX = re.compile(r"\[\[babulus:voice:[^\]]+\]\]")

_PAUSE_SPLIT_REGEX = re.compile(
    r"\s*(?:"
    r"\[\[babulus:pause\]\]"
    r"|—"
    r"|―"
    r"|(?<=\s)–(?=\s)"
    r"|--"
    r"|…"
    r"|\.{3,}"
    r")\s*"
)


def split_on_breaks(text: str) -> list[str]:
    """Split TTS input into segments on the block-boundary pause marker.

    Strips any embedded voice markers so backends that do not support
    multi-speaker synthesis do not synthesize the marker strings phonetically.

    :param text: Full TTS input, possibly containing BABULUS_BREAK_MARKER.
    :returns: Non-empty, trimmed segments in original order.
    """
    cleaned = _VOICE_MARKER_STRIP_REGEX.sub("", text)
    segments = [s.strip() for s in cleaned.split(BABULUS_BREAK_MARKER)]
    return [s for s in segments if s]


def split_on_pauses(text: str) -> list[str]:
    """Split speech text into phrases on em-dashes and pause punctuation hints.

    Strips pause markers, em-dashes, and trims whitespace so backends can
    insert a brief silence gap between phrases without synthesizing pause
    markers or dashes phonetically.

    :param text: Input speech string within a block.
    :returns: Non-empty, trimmed speech phrases in original order.
    """
    cleaned = _VOICE_MARKER_STRIP_REGEX.sub("", text)
    parts = _PAUSE_SPLIT_REGEX.split(cleaned)
    return [p.strip() for p in parts if p.strip()]


def parse_voiced_segments(text: str, default_voice: str) -> list[tuple[str, str]]:
    """Parse TTS input into (text_block, voice_id) segments.

    Handles inline voice markers ([[babulus:voice:<id>]] and [[babulus:voice:reset]])
    and block break markers ([[babulus:break]]).

    :param text: Full TTS input.
    :param default_voice: Default voice identifier to use for unannotated text.
    :returns: List of (segment_text, voice_id) tuples in original order.
    """
    tokens = _VOICE_TOKEN_REGEX.split(text)
    current_voice = default_voice
    results: list[tuple[str, str]] = []

    for token in tokens:
        token_strip = token.strip()
        if not token_strip or token_strip == BABULUS_BREAK_MARKER:
            continue
        if token_strip == BABULUS_VOICE_RESET_MARKER:
            current_voice = default_voice
            continue
        if token_strip.startswith("[[babulus:voice:") and token_strip.endswith("]]"):
            voice_id = token_strip[len("[[babulus:voice:") : -2].strip()
            if not voice_id or voice_id == "reset":
                current_voice = default_voice
            else:
                current_voice = voice_id
            continue

        results.append((token_strip, current_voice))

    return results
