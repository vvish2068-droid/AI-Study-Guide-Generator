"""Step 4 - A measurable proof that difficulty changes the output.

Uses the Flesch-Kincaid grade formula:
    0.39 * (words / sentences) + 11.8 * (syllables / words) - 15.59
"""
import re


def _syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    groups = re.findall(r"[aeiouy]+", word)
    count = len(groups)
    if word.endswith("e") and not word.endswith(("le", "ee")) and count > 1:
        count -= 1
    return max(count, 1)


def readability(text: str) -> dict:
    sentences = [s for s in re.split(r"[.!?]+(?:\s|$)", text) if s.strip()]
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    if not sentences or not words:
        return {"grade": 0.0, "words_per_sentence": 0.0, "total_words": 0}
    syl = sum(_syllables(w) for w in words)
    wps = len(words) / len(sentences)
    grade = 0.39 * wps + 11.8 * (syl / len(words)) - 15.59
    return {
        "grade": round(max(grade, 0.0), 1),
        "words_per_sentence": round(wps, 1),
        "total_words": len(words),
    }


def pack_text(pack: dict) -> str:
    """Flatten the written parts of a study pack for measuring."""
    parts = []
    for sec in pack["summary_sections"]:
        parts.extend(p.rstrip(".") + "." for p in sec["points"])
    for q in pack["mcqs"]:
        parts.append(q["question"].rstrip(".?") + ".")
        parts.append(q["explanation"])
    for q in pack["short_answers"]:
        parts.append(q["model_answer"])
    return " ".join(parts)