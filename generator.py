
import os
import json

from groq import Groq
from readability import pack_text, readability


# =========================================================
# CONFIGURATION
# =========================================================

DEFAULT_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()

if DEFAULT_MODEL.lower().startswith("groq_model="):
    DEFAULT_MODEL = DEFAULT_MODEL.split("=", 1)[1].strip()


def _normalize_model_name(model):
    """Remove accidental environment-variable labels from a model ID."""
    value = str(model or DEFAULT_MODEL).strip().strip('"').strip("'")

    prefixes = ("groq_model=", "groq_model:", "model=")
    lowered = value.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            value = value[len(prefix):].strip().strip('"').strip("'")
            break

    return value or "openai/gpt-oss-120b"

N_MCQS = 20
N_SHORT = 5

# Limit input size to reduce Groq token usage.
MAX_SOURCE_CHARS = 1800

# Output token limits for each request.
NOTES_MAX_TOKENS = 1500
MCQ_MAX_TOKENS = 1800
SHORT_MAX_TOKENS = 1200


class GenerationError(Exception):
    """Custom error for study pack generation."""
    pass


# =========================================================
# DIFFICULTY PROFILES
# =========================================================

PROFILES = {
    "beginner": (
        "Use simple English, explain basic concepts, "
        "and create easy questions."
    ),

    "intermediate": (
        "Use clear academic language, examples, "
        "and moderate-level questions."
    ),

    "advanced": (
        "Use detailed explanations, analytical thinking, "
        "and challenging questions."
    )
}


# =========================================================
# PREPARE SOURCE MATERIAL
# =========================================================

def _material(text):

    if not text or not text.strip():
        raise GenerationError(
            "No study material was provided."
        )

    text = text.strip()

    if len(text) > MAX_SOURCE_CHARS:
        text = text[:MAX_SOURCE_CHARS]

    return text


# =========================================================
# COMMON GROQ API FUNCTION
# =========================================================

def _call_tool(
    client,
    model,
    system_prompt,
    user_prompt,
    max_tokens
):

    model = _normalize_model_name(model)

    try:

        response = client.chat.completions.create(

            model=model,

            messages=[
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": user_prompt
                }
            ],

            response_format={
                "type": "json_object"
            },

            temperature=0.3,

            max_tokens=max_tokens,

            timeout=90
        )

        content = response.choices[0].message.content

        if not content:
            raise GenerationError(
                "Groq returned an empty response."
            )

        try:
            result = json.loads(content)

        except json.JSONDecodeError as exc:
            raise GenerationError(
                "Groq returned invalid JSON. Please try again."
            ) from exc

        if not isinstance(result, dict):
            raise GenerationError(
                "Groq returned an unexpected response format."
            )

        return result

    except GenerationError:
        raise

    except Exception as exc:

        raise GenerationError(
            f"Groq API request failed: {exc}"
        ) from exc


# =========================================================
# GENERATE SUMMARY NOTES
# =========================================================

def generate_notes(
    client,
    model,
    material,
    difficulty
):

    system_prompt = """
You are an expert educational content creator.

Create structured study notes from the supplied material.

Return only valid JSON using this structure:

{
    "title": "Study topic title",
    "summary_sections": [
        {
            "heading": "Section heading",
            "points": [
                "Important explanation",
                "Another important point"
            ]
        }
    ],
    "glossary": [
        {
            "term": "Important term",
            "definition": "Definition"
        }
    ],
    "study_order": [
        {
            "topic": "Topic name",
            "reason": "Reason to study this topic",
            "minutes": 15
        }
    ]
}

Rules:
- Create 3 to 5 summary sections.
- Include important concepts only.
- Create 5 to 8 glossary terms.
- Create 3 to 5 study order steps.
- Minutes must be integers.
- Do not invent facts outside the supplied material.
- Keep explanations concise.
"""

    user_prompt = f"""
Difficulty: {difficulty}

Instructions:
{PROFILES.get(difficulty, PROFILES["intermediate"])}

Study material:
{material}

Generate the study notes.
"""

    result = _call_tool(
        client,
        model,
        system_prompt,
        user_prompt,
        NOTES_MAX_TOKENS
    )

    required = [
        "title",
        "summary_sections",
        "glossary",
        "study_order"
    ]

    for key in required:

        if key not in result:
            raise GenerationError(
                f"Summary response is missing: {key}"
            )

    if not isinstance(result["summary_sections"], list):
        raise GenerationError("Invalid summary sections.")

    if not isinstance(result["glossary"], list):
        raise GenerationError("Invalid glossary.")

    if not isinstance(result["study_order"], list):
        raise GenerationError("Invalid study order.")

    return result


# =========================================================
# VALIDATE MCQ
# =========================================================

def _valid_mcq(question):

    if not isinstance(question, dict):
        return False

    if not isinstance(question.get("question"), str):
        return False

    options = question.get("options")

    if not isinstance(options, list):
        return False

    if len(options) != 4:
        return False

    if not all(
        isinstance(option, str) and option.strip()
        for option in options
    ):
        return False

    correct_index = question.get("correct_index")

    if (
        not isinstance(correct_index, int)
        or isinstance(correct_index, bool)
        or correct_index not in range(4)
    ):
        return False

    if not isinstance(question.get("explanation"), str):
        return False

    return True


# =========================================================
# GENERATE MCQs IN SMALL BATCHES
# =========================================================

def generate_mcqs(
    client,
    model,
    material,
    difficulty
):

    all_questions = []

    # Generate 10 questions in each request.
    batch_sizes = [10, 10]

    for batch_number, batch_size in enumerate(
        batch_sizes,
        start=1
    ):

        system_prompt = f"""
You are an expert examination question creator.

Generate exactly {batch_size} multiple-choice questions.

Return only valid JSON using this structure:

{{
    "mcqs": [
        {{
            "question": "Question text",
            "options": [
                "Option A",
                "Option B",
                "Option C",
                "Option D"
            ],
            "correct_index": 0,
            "explanation": "Explanation",
            "topic": "Related topic"
        }}
    ]
}}

Rules:
- Generate exactly {batch_size} questions.
- Every question must have exactly 4 options.
- correct_index must be 0, 1, 2, or 3.
- Only one option must be correct.
- Questions must be based on supplied material.
- Avoid duplicate questions.
- Keep explanations concise.
- Do not include markdown.
"""

        user_prompt = f"""
Difficulty: {difficulty}

Instructions:
{PROFILES.get(difficulty, PROFILES["intermediate"])}

Study material:
{material}

This is MCQ batch {batch_number} of 2.

Generate exactly {batch_size} questions.
"""

        result = _call_tool(
            client,
            model,
            system_prompt,
            user_prompt,
            MCQ_MAX_TOKENS
        )

        questions = result.get("mcqs")

        if not isinstance(questions, list):
            raise GenerationError(
                f"Invalid MCQ response in batch {batch_number}."
            )

        valid_questions = [
            question
            for question in questions
            if _valid_mcq(question)
        ]

        if len(valid_questions) < batch_size:
            raise GenerationError(
                f"Only {len(valid_questions)} valid MCQs "
                f"were returned in batch {batch_number}."
            )

        all_questions.extend(
            valid_questions[:batch_size]
        )

    if len(all_questions) != N_MCQS:
        raise GenerationError(
            "Could not generate exactly 20 MCQs."
        )

    return all_questions


# =========================================================
# GENERATE SHORT ANSWER QUESTIONS
# =========================================================

def generate_short_answers(
    client,
    model,
    material,
    difficulty
):

    system_prompt = """
You are an educational question and answer creator.

Generate exactly 5 short-answer questions.

Return only valid JSON using this structure:

{
    "short_answers": [
        {
            "question": "Question text",
            "model_answer": "Answer",
            "key_points": [
                "Important point 1",
                "Important point 2"
            ]
        }
    ]
}

Rules:
- Generate exactly 5 questions.
- Answers must be clear and concise.
- Include 2 to 4 key points.
- Use only supplied study material.
- Avoid duplicate questions.
"""

    user_prompt = f"""
Difficulty: {difficulty}

Instructions:
{PROFILES.get(difficulty, PROFILES["intermediate"])}

Study material:
{material}

Generate exactly 5 short-answer questions.
"""

    result = _call_tool(
        client,
        model,
        system_prompt,
        user_prompt,
        SHORT_MAX_TOKENS
    )

    questions = result.get("short_answers")

    if not isinstance(questions, list):
        raise GenerationError(
            "Invalid short-answer response."
        )

    if len(questions) < N_SHORT:
        raise GenerationError(
            "Groq generated fewer than 5 short-answer questions."
        )

    questions = questions[:N_SHORT]

    for question in questions:

        if not isinstance(question, dict):
            raise GenerationError(
                "Invalid short-answer question."
            )

        if not isinstance(question.get("question"), str):
            raise GenerationError(
                "A short-answer question is missing."
            )

        if not isinstance(question.get("model_answer"), str):
            raise GenerationError(
                "A model answer is missing."
            )

        if not isinstance(question.get("key_points"), list):
            raise GenerationError(
                "Short-answer key points are invalid."
            )

    return questions


# =========================================================
# BUILD COMPLETE STUDY PACK
# =========================================================

def build_pack(
    text,
    difficulty,
    api_key,
    model=DEFAULT_MODEL,
    source_name="Study Material",
    on_progress=None
):

    if not api_key:
        raise GenerationError(
            "Groq API key is missing."
        )

    if difficulty not in PROFILES:
        difficulty = "intermediate"

    model = _normalize_model_name(model)

    try:

        client = Groq(
            api_key=api_key,
            timeout=90,
            max_retries=1
        )

        material = _material(text)

        # ---------------------------------------------
        # STEP 1: SUMMARY
        # ---------------------------------------------

        if on_progress:
            on_progress(
                0.10,
                "Generating summary notes..."
            )

        notes = generate_notes(
            client,
            model,
            material,
            difficulty
        )

        # ---------------------------------------------
        # STEP 2: MCQs
        # ---------------------------------------------

        if on_progress:
            on_progress(
                0.40,
                "Generating 20 MCQs in two batches..."
            )

        mcqs = generate_mcqs(
            client,
            model,
            material,
            difficulty
        )

        # ---------------------------------------------
        # STEP 3: SHORT ANSWERS
        # ---------------------------------------------

        if on_progress:
            on_progress(
                0.75,
                "Generating 5 short-answer questions..."
            )

        short_answers = generate_short_answers(
            client,
            model,
            material,
            difficulty
        )

        # ---------------------------------------------
        # STEP 4: CREATE COMPLETE PACK
        # ---------------------------------------------

        combined_pack = {
            "title": notes["title"],
            "summary_sections": notes["summary_sections"],
            "mcqs": mcqs,
            "short_answers": short_answers,
            "glossary": notes["glossary"],
            "study_order": notes["study_order"]
        }

        # ---------------------------------------------
        # STEP 5: READABILITY
        # ---------------------------------------------

        if on_progress:
            on_progress(
                0.90,
                "Calculating readability..."
            )

        combined_text = pack_text(combined_pack)

        metrics = readability(combined_text)

        # ---------------------------------------------
        # STEP 6: FINAL STUDY PACK
        # ---------------------------------------------

        pack = {
            "title": notes["title"],
            "difficulty": difficulty,
            "source_name": source_name,

            "summary_sections": notes["summary_sections"],

            "mcqs": mcqs,

            "short_answers": short_answers,

            "glossary": notes["glossary"],

            "study_order": notes["study_order"],

            "metrics": metrics
        }

        if on_progress:
            on_progress(
                1.0,
                "Study pack generated successfully!"
            )

        return pack

    except GenerationError:
        raise

    except Exception as exc:

        raise GenerationError(
            f"Study pack generation failed: {exc}"
        ) from exc
