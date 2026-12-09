"""Must-have or nice-to-have: what a job description really asks for.

The fit engine used to treat every skill it found in a JD the same way, so a
"Python is a plus" line looked as urgent as "Python required". This module
splits the two with rules that can be pointed at in the text.

Evidence, strongest first:
  1. the clause around the mention  ("Docker is a plus")
  2. the sentence around it         ("2 years of experience with SQL")
  3. the nearest heading above it   ("Nice to have:" followed by bullets)
  4. default: must-have, because a JD that lists a skill usually asks for it

Inside one piece of text the cue closest to the skill wins, and a tie goes to
must-have. A skill mentioned twice is must-have if any mention is must-have.

What it cannot do: read intent. "Familiarity with Go is preferred" is nice-to-
have, "Go is required" is must-have, and a JD that lists everything in one
comma sentence with no cues is all must-have by the default. The verdict is
reported with the cue that decided it, so a wrong call is visible rather than
hidden.
"""

import re

from . import skills

NICE_CUES = [
    (re.compile(r"\bnice[\s-]to[\s-]have\b", re.I), "nice to have"),
    (re.compile(r"\bpreferred\b|\bpreferably\b", re.I), "preferred"),
    (re.compile(r"\b(?:is|are|would\s+be)\s+a\s+plus\b|\ba\s+plus\b|\bplus\s+point\b", re.I), "a plus"),
    (re.compile(r"\bbonus\b", re.I), "bonus"),
    (re.compile(r"\bgood\s+to\s+have\b", re.I), "good to have"),
    (re.compile(r"\bdesirable\b", re.I), "desirable"),
    (re.compile(r"\badvantage\b", re.I), "advantage"),
    (re.compile(r"\boptional\b", re.I), "optional"),
    (re.compile(r"\bexposure\s+to\b", re.I), "exposure to"),
    (re.compile(r"\bfamiliarity\s+with\b", re.I), "familiarity with"),
    (re.compile(r"\bextra\s+credit\b", re.I), "extra credit"),
    (re.compile(r"\bwould\s+be\s+(?:great|nice|ideal)\b", re.I), "would be great"),
]

MUST_CUES = [
    (re.compile(r"\bmust[\s-]have\b|\bmust\b", re.I), "must have"),
    (re.compile(r"\brequired?\b|\brequirements?\b", re.I), "required"),
    (re.compile(r"\bessential\b", re.I), "essential"),
    (re.compile(r"\bproficien(?:t|cy)\b", re.I), "proficiency"),
    (re.compile(r"\bstrong\b|\bsolid\b", re.I), "strong"),
    (re.compile(r"\bhands[\s-]on\b", re.I), "hands-on"),
    (re.compile(r"\bexperience\s+(?:with|in|of)\b", re.I), "experience with"),
    (re.compile(r"\bexpertise\b", re.I), "expertise"),
    (re.compile(r"\bminimum\b|\bat\s+least\b", re.I), "minimum"),
    (re.compile(r"\bdemonstrated\b|\bproven\b", re.I), "demonstrated"),
]

HEADING_NICE = re.compile(
    r"nice[\s-]to[\s-]have|preferred|bonus|good\s+to\s+have|added\s+advantage|desirable|optional",
    re.I)
HEADING_MUST = re.compile(
    r"requirement|required|must[\s-]have|minimum|qualification|essential|"
    r"what\s+you(?:'ll)?\s+need|skills?\s+needed|skills?\s+required",
    re.I)

_BULLET = re.compile(r"^\s*(?:[-*\u2022\u00b7]|\d+[.)])\s+")


def _nearest(cues, chunk: str, a: int, b: int):
    """Closest cue of one list to the span [a, b) inside chunk."""
    best = None
    for pattern, label in cues:
        for m in pattern.finditer(chunk):
            # distance 0 when the cue touches or overlaps the span
            if m.end() <= a:
                dist = a - m.end()
            elif m.start() >= b:
                dist = m.start() - b
            else:
                dist = 0
            if best is None or dist < best[0]:
                best = (dist, label)
    return best


_SENTENCE_END = re.compile(r"[.!?](?=\s|$)|\n")


def _sentence_bounds(text: str, a: int, b: int) -> tuple[int, int]:
    """Sentence around a span. A full stop only ends a sentence before space or end of text."""
    left = 0
    for m in _SENTENCE_END.finditer(text, 0, a):
        left = m.end()
    m = _SENTENCE_END.search(text, b)
    right = m.start() if m else len(text)
    return left, right


def _clause_bounds(text: str, a: int, b: int, lo: int, hi: int) -> tuple[int, int]:
    """Comma/semicolon/colon/line clause around a span, kept inside [lo, hi)."""
    found = max(text.rfind(ch, lo, a) for ch in ",;:\n")
    left = found + 1 if found >= lo else lo
    right_candidates = [text.find(ch, b, hi) for ch in ",;:\n"]
    right_candidates = [i for i in right_candidates if i != -1]
    right = min(right_candidates) if right_candidates else hi
    return left, right


def _headings(text: str) -> list[tuple[int, int, int, str, str]]:
    """(line_index, block, offset, priority, label) for lines that look like headings.

    A heading only governs its own block: a blank line ends it, so bullets under
    "Nice to have:" inherit it but a later paragraph does not.
    """
    out = []
    offset = 0
    block = 0
    for i, line in enumerate(text.split("\n")):
        stripped = line.strip()
        if not stripped:
            block += 1
            offset += len(line) + 1
            continue
        if (len(stripped) <= 70 and len(stripped.split()) <= 7
                and not _BULLET.match(line) and not stripped.endswith(".")):
            body = stripped.rstrip(":").strip()
            for pattern, prio in ((HEADING_NICE, "nice"), (HEADING_MUST, "must")):
                m = pattern.search(body)
                if m and m.start() <= 4:
                    out.append((i, block, offset, prio, body))
                    break
        offset += len(line) + 1
    return out


def _decide(chunk: str, a: int, b: int):
    """(priority, label, where) for a span inside a piece of text, or None."""
    nice = _nearest(NICE_CUES, chunk, a, b)
    must = _nearest(MUST_CUES, chunk, a, b)
    if nice and must:
        if must[0] <= nice[0]:
            return "must", must[1], True
        return "nice", nice[1], True
    if nice:
        return "nice", nice[1], True
    if must:
        return "must", must[1], True
    return None


def classify(text: str) -> dict[str, dict]:
    """{skill: {"priority", "cue", "where", "quote"}} for every skill found."""
    clean = skills.clean_for_matching(text)
    spans = skills.match_spans(clean)
    heads = _headings(clean)
    line_of = [0] * (len(clean) + 1)
    block_of_line: list[int] = [0]
    line = 0
    for i, ch in enumerate(clean):
        line_of[i] = line
        if ch == "\n":
            line += 1
    line_of[len(clean)] = line
    block = 0
    for raw in clean.split("\n"):
        block_of_line.append(block)
        if not raw.strip():
            block += 1

    out: dict[str, dict] = {}
    for skill, a, b in spans:
        verdict = None
        where = ""
        sa, sb = _sentence_bounds(clean, a, b)
        ca, cb = _clause_bounds(clean, a, b, sa, sb)
        for label, (lo, hi) in (("clause", (ca, cb)), ("sentence", (sa, sb))):
            found = _decide(clean[lo:hi], a - lo, b - lo)
            if found:
                prio, cue, _ = found
                verdict = (prio, cue)
                where = label
                quote = " ".join(clean[lo:hi].split())
                break
        if verdict is None:
            mine = line_of[min(a, len(clean))]
            my_block = block_of_line[min(mine + 1, len(block_of_line) - 1)]
            above = [h for h in heads if h[0] < mine and h[1] == my_block]
            if above:
                _i, _b, _off, prio, label = above[-1]
                verdict = (prio, f"under \"{label}\"")
                where = "heading"
                quote = label
            else:
                verdict = ("must", "no cue in the JD")
                where = "default"
                quote = " ".join(clean[max(0, a - 40):b + 40].split())

        prio, cue = verdict
        prev = out.get(skill)
        # a skill mentioned more than once is must-have if any mention is
        if prev is None or (prev["priority"] == "nice" and prio == "must"):
            out[skill] = {"priority": prio, "cue": cue, "where": where, "quote": quote}
    return out


def split(prio: dict[str, dict], names: list[str]) -> tuple[list[str], list[str]]:
    """Split a list of skill names into (must_have, nice_to_have) using prio."""
    must, nice = [], []
    for name in names:
        (must if prio.get(name, {}).get("priority", "must") == "must" else nice).append(name)
    return must, nice
