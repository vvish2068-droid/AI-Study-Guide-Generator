
"""
Study Guide Generator
Groq + Streamlit
Run: python -m streamlit run app.py
"""

import os
import inspect
import streamlit as st

from dotenv import load_dotenv

from generator import (
    DEFAULT_MODEL,
    GenerationError,
    build_pack,
)

from pdf_utils import (
    MAX_PAGES,
    PDFError,
    extract_pdf_text,
    prepare_pasted_text,
)

from exporters import (
    build_pdf,
    mcqs_to_csv,
)


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

load_dotenv(override=True)

st.set_page_config(
    page_title="AI Study Guide Generator",
    page_icon="📚",
    layout="wide",
)

st.title("📚 AI Study Guide Generator")
st.caption(
    "Upload lecture notes or paste your syllabus and generate "
    "summaries, MCQs, short answers, and a complete study guide."
)


# ---------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------

if "pack" not in st.session_state:
    st.session_state["pack"] = None

if "history" not in st.session_state:
    st.session_state["history"] = []


# ---------------------------------------------------------
# SIDEBAR SETTINGS
# ---------------------------------------------------------

with st.sidebar:
    st.header("⚙️ Study Settings")

    difficulty = st.select_slider(
        "Select difficulty level",
        options=["beginner", "intermediate", "advanced"],
        value="intermediate",
    )

    descriptions = {
        "beginner": (
            "Simple explanations, basic concepts, "
            "and easy practice questions."
        ),
        "intermediate": (
            "Exam-oriented explanations, application questions, "
            "and moderate difficulty."
        ),
        "advanced": (
            "Detailed explanations, analytical questions, "
            "and challenging concepts."
        ),
    }

    st.info(descriptions[difficulty])

    st.divider()

    st.subheader("AI Configuration")
    st.write("Provider: Groq")

    model_name = os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip()

    if model_name.lower().startswith("groq_model="):
        model_name = model_name.split("=", 1)[1].strip()

    st.caption(f"Model: {model_name}")

    if os.getenv("GROQ_API_KEY"):
        st.success("Groq API key detected.")
    else:
        st.warning("Groq API key was not detected in your .env file.")

    st.divider()
    st.caption("Maximum PDF pages: " + str(MAX_PAGES))


# ---------------------------------------------------------
# INPUT SECTION
# ---------------------------------------------------------

st.header("📖 Upload Your Study Material")

pdf_tab, text_tab = st.tabs(
    ["📄 Upload PDF", "✍️ Paste Text"]
)

uploaded_file = None
pasted_text = ""

with pdf_tab:
    uploaded_file = st.file_uploader(
        "Choose your lecture PDF",
        type=["pdf"],
        help=f"Maximum allowed pages: {MAX_PAGES}",
    )

with text_tab:
    pasted_text = st.text_area(
        "Paste your syllabus, lecture notes, or study material",
        height=250,
        placeholder="Paste your study material here...",
    )


# ---------------------------------------------------------
# GENERATION FUNCTION
# ---------------------------------------------------------

def run_generation(source_text, source_name, selected_difficulty):

    parameters = inspect.signature(build_pack).parameters

    kwargs = {}

    optional_values = {
        "source_name": source_name,
        "source": source_name,
        "model": model_name,
        "api_key": os.getenv("GROQ_API_KEY"),
        "on_progress": lambda fraction, message: progress_bar.progress(
            min(max(float(fraction), 0.0), 1.0),
            text=str(message),
        ),
    }

    for parameter_name, parameter_value in optional_values.items():
        if parameter_name in parameters:
            kwargs[parameter_name] = parameter_value

    return build_pack(
        source_text,
        selected_difficulty,
        **kwargs,
    )


# ---------------------------------------------------------
# GENERATE BUTTON
# ---------------------------------------------------------

if st.button(
    "🚀 Generate Study Guide",
    type="primary",
    use_container_width=True,
):

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        st.error(
            "GROQ_API_KEY was not found. "
            "Please check your .env file."
        )

    else:
        try:

            if uploaded_file is not None:

                source_text, page_count, truncated = extract_pdf_text(
                    uploaded_file
                )

                source_name = (
                    f"{uploaded_file.name} ({page_count} pages)"
                )

            elif pasted_text.strip():

                source_text, truncated = prepare_pasted_text(
                    pasted_text
                )

                source_name = "Pasted Text"

            else:
                st.warning(
                    "Please upload a PDF or paste some study material."
                )
                st.stop()

            if truncated:
                st.warning(
                    "Your input was longer than the supported limit. "
                    "Only the allowed portion will be processed."
                )

            st.divider()
            st.subheader("🤖 Generating Your Study Guide")

            progress_bar = st.progress(
                0.0,
                text="Preparing your study material...",
            )

            generated_pack = run_generation(
                source_text,
                source_name,
                difficulty,
            )

            progress_bar.progress(
                1.0,
                text="Study guide generated successfully!",
            )

            st.session_state["pack"] = generated_pack

            metrics = generated_pack.get("metrics", {})

            history_item = {
                "source": source_name,
                "difficulty": difficulty,
                "grade": metrics.get("grade", 0),
                "words_per_sentence": metrics.get(
                    "words_per_sentence", 0
                ),
                "total_words": metrics.get("total_words", 0),
            }

            st.session_state["history"].append(history_item)

            st.success("Your study guide is ready!")

        except PDFError as error:
            st.error(f"PDF Error: {error}")

        except GenerationError as error:
            st.error(f"AI Generation Error: {error}")

        except Exception as error:
            st.error(
                "Something went wrong while generating your study guide."
            )
            st.exception(error)


# ---------------------------------------------------------
# DISPLAY RESULTS
# ---------------------------------------------------------

pack = st.session_state.get("pack")

if isinstance(pack, dict):

    st.divider()
    st.header("📚 Your Generated Study Guide")

    st.subheader(pack.get("title", "Study Guide"))

    st.caption(
        f"Difficulty: {pack.get('difficulty', 'Not specified').title()} "
        f"| Source: {pack.get('source_name', 'Study Material')}"
    )

    # -----------------------------------------------------
    # READABILITY METRICS
    # -----------------------------------------------------

    metrics = pack.get("metrics", {})

    if not isinstance(metrics, dict):
        metrics = {}

    st.subheader("📊 Reading Statistics")

    metric1, metric2, metric3 = st.columns(3)

    metric1.metric(
        "Reading Grade Level",
        metrics.get("grade", "N/A"),
    )

    metric2.metric(
        "Words per Sentence",
        metrics.get("words_per_sentence", "N/A"),
    )

    metric3.metric(
        "Total Words",
        metrics.get("total_words", "N/A"),
    )

    # -----------------------------------------------------
    # DOWNLOAD SECTION
    # -----------------------------------------------------

    st.divider()
    st.subheader("⬇️ Download Your Study Materials")

    download1, download2 = st.columns(2)

    try:
        pdf_data = build_pdf(pack)

        download1.download_button(
            label="📄 Download Study Guide PDF",
            data=pdf_data,
            file_name="study_guide.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    except Exception as error:
        download1.error(f"PDF export error: {error}")

    with download2:

        include_header = st.checkbox(
            "Include CSV header row",
            value=False,
        )

        try:
            csv_data = mcqs_to_csv(
                pack.get("mcqs", []),
                include_header,
            )

            st.download_button(
                label="📊 Download MCQs CSV",
                data=csv_data,
                file_name="study_guide_mcqs.csv",
                mime="text/csv",
                use_container_width=True,
            )

        except Exception as error:
            st.error(f"CSV export error: {error}")

    # -----------------------------------------------------
    # RESULT TABS
    # -----------------------------------------------------

    st.divider()

    summary_tab, mcq_tab, short_tab, glossary_tab, study_tab = st.tabs([
        "Summary",
        "MCQs",
        "Short Answers",
        "Glossary",
        "Study Order",
    ])

    # -----------------------------------------------------
    # SUMMARY
    # -----------------------------------------------------

    with summary_tab:

        st.subheader("Summary Notes")

        summary_sections = pack.get("summary_sections", [])

        if not isinstance(summary_sections, list):
            summary_sections = []

        if not summary_sections:
            st.info("No summary sections were generated.")

        for section_number, section in enumerate(
            summary_sections,
            start=1,
        ):

            if not isinstance(section, dict):
                continue

            st.markdown(
                f"### {section_number}. {section.get('heading', 'Topic')}"
            )

            points = section.get("points", [])

            if isinstance(points, list):
                for point in points:
                    st.markdown(f"- {point}")

            st.divider()

    # -----------------------------------------------------
    # MCQ QUESTIONS
    # -----------------------------------------------------

    with mcq_tab:

        st.subheader("Multiple Choice Questions")

        mcqs = pack.get("mcqs", [])

        if not isinstance(mcqs, list):
            mcqs = []

        st.caption(f"Total questions: {len(mcqs)}")

        for question_number, question in enumerate(
            mcqs,
            start=1,
        ):

            if not isinstance(question, dict):
                continue

            st.markdown(
                f"**Q{question_number}. {question.get('question', '')}**"
            )

            options = question.get("options", [])

            if not isinstance(options, list):
                options = []

            for option_index, option in enumerate(options):

                if option_index < 4:
                    letter = "ABCD"[option_index]
                else:
                    letter = str(option_index + 1)

                st.write(f"{letter}) {option}")

            with st.expander("Show correct answer and explanation"):

                correct_index = question.get("correct_index", 0)

                if (
                    isinstance(correct_index, int)
                    and not isinstance(correct_index, bool)
                    and 0 <= correct_index < len(options)
                ):

                    correct_letter = "ABCD"[correct_index]

                    st.success(
                        f"Correct Answer: {correct_letter}) "
                        f"{options[correct_index]}"
                    )

                st.write(
                    question.get(
                        "explanation",
                        "No explanation available.",
                    )
                )

                if question.get("topic"):
                    st.caption(f"Topic: {question['topic']}")

            st.divider()

    # -----------------------------------------------------
    # SHORT ANSWER QUESTIONS
    # -----------------------------------------------------

    with short_tab:

        st.subheader("Short Answer Questions")

        short_answers = pack.get("short_answers", [])

        if not isinstance(short_answers, list):
            short_answers = []

        st.caption(
            f"Total questions: {len(short_answers)}"
        )

        for number, question in enumerate(
            short_answers,
            start=1,
        ):

            if not isinstance(question, dict):
                continue

            st.markdown(
                f"**SA{number}. {question.get('question', '')}**"
            )

            with st.expander("View Model Answer"):

                st.write(
                    question.get(
                        "model_answer",
                        "No model answer available.",
                    )
                )

                key_points = question.get("key_points", [])

                if isinstance(key_points, list) and key_points:
                    st.markdown("**Important Key Points:**")

                    for point in key_points:
                        st.markdown(f"- {point}")

            st.divider()

    # -----------------------------------------------------
    # GLOSSARY
    # -----------------------------------------------------

    with glossary_tab:

        st.subheader("Key Terms and Definitions")

        glossary = pack.get("glossary", [])

        if not isinstance(glossary, list):
            glossary = []

        def get_glossary_term(item):

            if isinstance(item, dict):
                return str(item.get("term", ""))

            if isinstance(item, str):
                return item

            return str(item)

        glossary = sorted(
            glossary,
            key=lambda item: get_glossary_term(item).lower(),
        )

        if not glossary:
            st.info("No glossary terms available.")

        for index, item in enumerate(glossary, start=1):

            if isinstance(item, dict):

                term = str(item.get("term", "Untitled term"))
                definition = str(item.get("definition", ""))

            elif isinstance(item, str):

                term = item
                definition = ""

            else:
                continue

            with st.expander(f"{index}. {term}"):

                if definition:
                    st.write(definition)
                else:
                    st.write(term)

    # -----------------------------------------------------
    # STUDY ORDER
    # -----------------------------------------------------

    with study_tab:

        st.subheader("Recommended Study Plan")

        study_order = pack.get("study_order", [])

        if not isinstance(study_order, list):
            study_order = []

        if not study_order:
            st.info("No study order was generated.")

        for number, step in enumerate(
            study_order,
            start=1,
        ):

            if not isinstance(step, dict):
                continue

            topic = step.get("topic", "Topic")
            minutes = step.get("minutes", 0)
            reason = step.get("reason", "")

            st.markdown(f"### {number}. {topic}")

            st.caption(f"Estimated study time: {minutes} minutes")

            st.write(reason)

            st.divider()


# ---------------------------------------------------------
# GENERATION HISTORY
# ---------------------------------------------------------

history = st.session_state.get("history", [])

if history:

    st.divider()
    st.header("📈 Generation History")

    st.caption(
        "Review your previous study guide generations."
    )

    for number, item in enumerate(
        reversed(history),
        start=1,
    ):

        with st.expander(
            f"Generation {number} - {item['source']}"
        ):

            st.write(f"**Source:** {item['source']}")

            st.write(
                f"**Difficulty:** {item['difficulty'].title()}"
            )

            st.write(
                f"**Reading Grade:** {item['grade']}"
            )

            st.write(
                f"**Words per Sentence:** "
                f"{item['words_per_sentence']}"
            )

            st.write(
                f"**Total Words:** {item['total_words']}"
            )


# ---------------------------------------------------------
# FOOTER
# ---------------------------------------------------------

st.divider()

st.caption(
    "AI Study Guide Generator | Powered by Python, Streamlit and Groq"
)
