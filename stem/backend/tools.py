"""Connected tools for STEM: Web Search, PubMed, Medical Image Gen, Diagrams, Quizzes, Flashcards, Study Plan, Emotion & Window control."""

from __future__ import annotations

import base64
import concurrent.futures
import json
import time
import urllib.parse
import urllib.request
import uuid
from typing import Any

from google import genai

from .config import GENERATED_DIR, get_api_key, load_settings


def _ddg_search(query: str, max_results: int) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        from duckduckgo_search import DDGS

        with DDGS(timeout=4) as ddgs:
            for item in ddgs.text(query, max_results=max_results):
                out.append(
                    {
                        "title": item.get("title", ""),
                        "url": item.get("href", ""),
                        "snippet": item.get("body", ""),
                        "source": "Web Search",
                    }
                )
    except Exception:
        pass
    return out


def _wiki_search(query: str) -> dict[str, str] | None:
    try:
        import wikipedia

        titles = wikipedia.search(query, results=1)
        if titles:
            page = wikipedia.page(titles[0], auto_suggest=False)
            return {
                "title": page.title,
                "url": page.url,
                "summary": page.summary[:1000],
            }
    except Exception:
        pass
    return None


def execute_web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """Search DuckDuckGo + Wikipedia concurrently in parallel for ultra-fast results."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_ddg = pool.submit(_ddg_search, query, max_results)
        f_wiki = pool.submit(_wiki_search, query)
        results = f_ddg.result(timeout=5)
        wiki_summary = f_wiki.result(timeout=5)

    if wiki_summary:
        results.append(
            {
                "title": f"Wikipedia: {wiki_summary['title']}",
                "url": wiki_summary["url"],
                "snippet": wiki_summary["summary"][:380],
                "source": "Wikipedia",
            }
        )

    return {
        "query": query,
        "results": results,
        "wikipedia": wiki_summary,
    }


def execute_pubmed_search(query: str, max_results: int = 4) -> dict[str, Any]:
    """Search PubMed NCBI E-utilities for peer-reviewed medical, dental, and physiotherapy papers."""
    papers: list[dict[str, str]] = []
    try:
        q_enc = urllib.parse.quote(query)
        esearch_url = (
            f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
            f"?db=pubmed&term={q_enc}&retmax={max_results}&retmode=json"
        )
        with urllib.request.urlopen(esearch_url, timeout=6) as resp:
            esearch_data = json.loads(resp.read().decode("utf-8"))
        id_list = esearch_data.get("esearchresult", {}).get("idlist", [])
        if id_list:
            ids_str = ",".join(id_list)
            esum_url = (
                f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
                f"?db=pubmed&id={ids_str}&retmode=json"
            )
            with urllib.request.urlopen(esum_url, timeout=6) as resp:
                sum_data = json.loads(resp.read().decode("utf-8")).get("result", {})
            for pmid in id_list:
                info = sum_data.get(pmid, {})
                if isinstance(info, dict):
                    papers.append(
                        {
                            "title": f"PubMed: {info.get('title', 'Article')}",
                            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                            "snippet": f"{info.get('fulljournalname', '')} ({info.get('pubdate', '')}) — PMID: {pmid}",
                            "source": "PubMed",
                        }
                    )
    except Exception as exc:
        papers.append({"title": "PubMed Notice", "url": "", "snippet": str(exc), "source": "PubMed"})
    return {"query": query, "papers": papers}


STANDARD_MEDICAL_BOOKS: list[dict[str, str]] = [
    {"course": "MBBS", "subject": "Anatomy", "title": "BD Chaurasia's Human Anatomy (Vol 1-4)", "author": "B.D. Chaurasia", "focus": "Gross anatomy, osteology, cranial nerves, neuroanatomy"},
    {"course": "MBBS", "subject": "Anatomy", "title": "Gray's Anatomy for Students", "author": "Richard Drake", "focus": "Conceptual anatomy & clinical correlations"},
    {"course": "MBBS", "subject": "Physiology", "title": "Guyton and Hall Textbook of Medical Physiology", "author": "John E. Hall", "focus": "Cardiac cycle, renal JGA, respiratory & neuro physiology"},
    {"course": "MBBS", "subject": "Physiology", "title": "Sembulingam Essentials of Medical Physiology", "author": "K. Sembulingam", "focus": "Concise Indian university exam answers & flowcharts"},
    {"course": "MBBS", "subject": "Pathology", "title": "Robbins & Cotran Pathologic Basis of Disease", "author": "Kumar, Abbas, Aster", "focus": "Cell injury, necrosis, neoplasia, systemic pathology"},
    {"course": "MBBS", "subject": "Pharmacology", "title": "Essentials of Medical Pharmacology", "author": "K.D. Tripathi", "focus": "ANS, antimicrobials, drug classifications & mechanisms"},
    {"course": "MBBS", "subject": "Medicine", "title": "Harrison's Principles of Internal Medicine", "author": "Loscalzo, Fauci", "focus": "Clinical diagnosis, ECG, stroke, emergencies"},
    {"course": "MBBS", "subject": "Surgery", "title": "SRB's Manual of Surgery", "author": "Sriram Bhat M", "focus": "Hernias, thyroid, GI surgery, trauma"},
    {"course": "MBBS", "subject": "OBG", "title": "DC Dutta's Textbook of Obstetrics & Gynecology", "author": "Hiralal Konar", "focus": "Eclampsia, labor stages, PPH, gynecology"},
    {"course": "BDS", "subject": "Dental Anatomy", "title": "Wheeler's Dental Anatomy, Physiology and Occlusion", "author": "Stanley J. Nelson", "focus": "Tooth morphology, cusps, root canals, chronology"},
    {"course": "BDS", "subject": "Oral Pathology", "title": "Shafer's Textbook of Oral Pathology", "author": "R. Rajendran", "focus": "Dental caries zones, odontogenic cysts, tumors"},
    {"course": "BDS", "subject": "Oral Surgery", "title": "Neelima Anil Malik Textbook of Oral and Maxillofacial Surgery", "author": "Neelima Malik", "focus": "Local anesthesia, IANB, Ludwig's angina, fractures"},
    {"course": "BDS", "subject": "Endodontics", "title": "Grossman's Endodontic Practice", "author": "B. Suresh Chandra", "focus": "Access cavity, MB2 canal, NaOCl/EDTA irrigation"},
    {"course": "BDS", "subject": "Periodontology", "title": "Newman and Carranza's Clinical Periodontology", "author": "Michael G. Newman", "focus": "PDL fibers, gingivitis, periodontal surgery"},
    {"course": "BDS", "subject": "Prosthodontics", "title": "Boucher's Prosthodontic Treatment for Edentulous Patients", "author": "George A. Zarb", "focus": "Complete denture retention, Ah-line, occlusion"},
    {"course": "BDS", "subject": "Orthodontics", "title": "Proffit's Contemporary Orthodontics", "author": "William R. Proffit", "focus": "Angle's classification, growth & cephalometrics"},
    {"course": "BPT", "subject": "Biomechanics", "title": "Joint Structure and Function: A Comprehensive Analysis", "author": "Pamela K. Levangie & Cynthia C. Norkin", "focus": "Gait cycle, arthrokinematics, scapulohumeral rhythm"},
    {"course": "BPT", "subject": "Ortho Physiotherapy", "title": "Orthopedic Physical Assessment", "author": "David J. Magee", "focus": "Lachman test, McMurray, capsular patterns"},
    {"course": "BPT", "subject": "Neuro Physiotherapy", "title": "Physical Rehabilitation", "author": "Susan B. O'Sullivan", "focus": "Stroke rehab, PNF techniques, spinal cord injury"},
    {"course": "BPT", "subject": "Electrotherapy", "title": "Clayton's Electrotherapy", "author": "Sheila Kitchen", "focus": "TENS pain gate, 1MHz/3MHz ultrasound, IFT, SWD"},
    {"course": "BPT", "subject": "Exercise Therapy", "title": "Therapeutic Exercise: Foundations and Techniques", "author": "Carolyn Kisner & Lynn Allen Colby", "focus": "ROM, stretching, resistance & PNF"},
    {"course": "BPT", "subject": "Cardiopulmonary PT", "title": "Cash's Textbook of Chest, Heart and Vascular Disorders for Physiotherapists", "author": "Patricia A. Downie", "focus": "Postural drainage, chest PT, ICU mobilization"},
]


def execute_book_search(query: str, course: str = "ALL") -> dict[str, Any]:
    """Search standard BDS/BPT/MBBS textbooks + Open Library + Web book links concurrently."""
    q = query.strip().lower()
    c = course.upper()
    curated = [
        b
        for b in STANDARD_MEDICAL_BOOKS
        if (c == "ALL" or b["course"] == c)
        and (not q or q in b["title"].lower() or q in b["author"].lower() or q in b["subject"].lower() or q in b["focus"].lower())
    ]
    if not curated:
        curated = [b for b in STANDARD_MEDICAL_BOOKS if c == "ALL" or b["course"] == c][:6]

    def _open_library() -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        if not q:
            return out
        try:
            url = f"https://openlibrary.org/search.json?q={urllib.parse.quote(query)}&limit=5"
            with urllib.request.urlopen(url, timeout=5) as resp:
                docs = json.loads(resp.read().decode("utf-8")).get("docs", [])
            for d in docs[:5]:
                key = d.get("key", "")
                authors = ", ".join(d.get("author_name", [])[:2])
                out.append(
                    {
                        "title": d.get("title", "Medical Book"),
                        "author": authors or "Medical Press",
                        "year": str(d.get("first_publish_year", "")),
                        "url": f"https://openlibrary.org{key}" if key else "",
                        "source": "Open Library",
                    }
                )
        except Exception:
            pass
        return out

    def _ddg_books() -> list[dict[str, str]]:
        if not q:
            return []
        return _ddg_search(f"{query} {course if course != 'ALL' else 'medical'} textbook notes", 4)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_ol = pool.submit(_open_library)
        f_ddg = pool.submit(_ddg_books)
        ol_books = f_ol.result(timeout=6)
        web_books = f_ddg.result(timeout=6)

    return {
        "query": query,
        "course": course,
        "curated_books": curated[:8],
        "open_library": ol_books,
        "web_links": web_books,
    }


def generate_medical_structure_image(prompt: str, course: str = "ALL", aspect_ratio: str = "16:9") -> dict[str, Any]:
    """Generate a clear, educational medical/dental/physio anatomical structure image via Nano Banana 2.1."""
    api_key = get_api_key()
    if not api_key:
        return {
            "ok": False,
            "error": "Gemini API key is required for AI anatomical image generation.",
        }

    settings = load_settings()
    image_model = settings.get("image_model", "gemini-nano-banana-2.1")
    course_ctx = {
        "BDS": "dental anatomy, oral histology, or maxillofacial clinical illustration",
        "BPT": "musculoskeletal kinesiology, biomechanics, nerve pathway, or physiotherapy posture illustration",
        "MBBS": "medical textbook anatomical, physiological, or clinical pathology illustration",
        "ALL": "high-clarity medical textbook educational anatomical illustration",
    }.get(course.upper(), "medical textbook anatomical illustration")

    full_prompt = (
        f"Create a clean, textbook-grade {course_ctx} for students. "
        f"Subject: {prompt}. "
        "Style: crisp medical atlas vector/3D educational diagram on a clean light background, "
        "clear color-coded structures, accurate anatomical proportions, legible English anatomical labels, "
        "no blurry text, no watermark."
    )

    try:
        client = genai.Client(api_key=api_key)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            fut = pool.submit(
                client.interactions.create,
                model=image_model,
                input=full_prompt,
                response_format={"type": "image", "aspect_ratio": aspect_ratio, "image_size": "2K"},
            )
            interaction = fut.result(timeout=14.0)
        if getattr(interaction, "output_image", None) and interaction.output_image.data:
            img_bytes = base64.b64decode(interaction.output_image.data)
            filename = f"med_img_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
            out_path = GENERATED_DIR / filename
            out_path.write_bytes(img_bytes)
            return {
                "ok": True,
                "image_url": f"/static/generated/{filename}",
                "prompt": prompt,
                "model": image_model,
            }
        return {"ok": False, "error": "Image model returned no image data."}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


# Function-calling declarations for Gemini Interactions API
STEM_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "web_search",
        "description": (
            "Search the live web and Wikipedia for up-to-date clinical guidelines, "
            "BDS/BPT/MBBS facts, drug dosages, anatomy details, or recent medical research."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Clear medical or academic search query."},
            },
            "required": ["query"],
        },
    },
    {
        "type": "function",
        "name": "pubmed_medical_search",
        "description": "Search PubMed peer-reviewed biomedical, dental, and physiotherapy research papers.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "PubMed clinical or scientific search terms."},
            },
            "required": ["query"],
        },
    },
    {
        "type": "function",
        "name": "generate_medical_structure_image",
        "description": (
            "Generate a visual anatomical, dental, physiological, or biomechanical structure diagram image "
            "when the user asks to generate/create/draw an image or structure to visualize a concept."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Detailed description of the anatomical/dental/physio structure to illustrate with labels.",
                },
                "course": {
                    "type": "string",
                    "enum": ["BDS", "BPT", "MBBS", "ALL"],
                    "description": "Target medical course context.",
                },
            },
            "required": ["prompt"],
        },
    },
    {
        "type": "function",
        "name": "create_visual_diagram",
        "description": (
            "Render an interactive visual learning diagram (flowchart, pathway, mindmap, or cycle) "
            "using Mermaid syntax alongside step-by-step visual callouts so the student learns visually."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Diagram title."},
                "mermaid_code": {
                    "type": "string",
                    "description": "Valid Mermaid diagram code (e.g., flowchart TD or mindmap). Quote node labels containing parentheses or special characters.",
                },
                "key_points": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "3 to 6 concise visual takeaways or memory hooks.",
                },
            },
            "required": ["title", "mermaid_code", "key_points"],
        },
    },
    {
        "type": "function",
        "name": "create_mcq_quiz",
        "description": (
            "Create an interactive multiple-choice quiz (MCQs) for BDS, BPT, or MBBS exam preparation "
            "with clinical vignettes, 4 options, correct answer index, and teaching explanation."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "course": {"type": "string", "enum": ["BDS", "BPT", "MBBS", "ALL"]},
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "options": {"type": "array", "items": {"type": "string"}},
                            "correct_index": {"type": "integer", "description": "0-based index of the correct option."},
                            "explanation": {"type": "string"},
                            "high_yield_pearl": {"type": "string"},
                        },
                        "required": ["question", "options", "correct_index", "explanation"],
                    },
                },
            },
            "required": ["topic", "questions"],
        },
    },
    {
        "type": "function",
        "name": "create_flashcards",
        "description": "Generate interactive flip flashcards for fast active-recall revision in BDS/BPT/MBBS.",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "cards": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "front": {"type": "string", "description": "Prompt, term, or clinical clue"},
                            "back": {"type": "string", "description": "Concise answer, mechanism, or mnemonic"},
                        },
                        "required": ["front", "back"],
                    },
                },
            },
            "required": ["topic", "cards"],
        },
    },
    {
        "type": "function",
        "name": "publish_important_questions",
        "description": (
            "Deliver structured university exam important questions (10-mark essays, 5-mark short notes, "
            "2-mark definitions, viva questions, and memory mnemonics) for BDS, BPT, or MBBS."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "course": {"type": "string", "enum": ["BDS", "BPT", "MBBS", "ALL"]},
                "long_essays": {"type": "array", "items": {"type": "string"}},
                "short_notes": {"type": "array", "items": {"type": "string"}},
                "two_marks": {"type": "array", "items": {"type": "string"}},
                "viva_questions": {"type": "array", "items": {"type": "string"}},
                "mnemonics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["topic", "long_essays", "short_notes", "two_marks"],
        },
    },
    {
        "type": "function",
        "name": "set_stem_emotion",
        "description": (
            "Update STEM's facial expression and emotional mood to match the moment: "
            "friendly, teaching, playful_angry (when student slacks off or needs caring strictness), "
            "caring (when student feels stressed or confused), proud (when student succeeds), focused, worried."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "emotion": {
                    "type": "string",
                    "enum": ["friendly", "teaching", "playful_angry", "caring", "proud", "focused", "worried"],
                },
                "reason": {"type": "string"},
            },
            "required": ["emotion"],
        },
    },
    {
        "type": "function",
        "name": "control_stem_window",
        "description": (
            "Show, wake, minimize, or dismiss STEM when the student calls 'Stem' or says 'Stem nee po' / 'go away'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["wake_open", "dismiss_hide", "minimize_to_pet"],
                },
            },
            "required": ["action"],
        },
    },
]


def execute_tool_call(name: str, arguments: dict[str, Any], side_effects: dict[str, Any]) -> str:
    """Execute a STEM tool call and record structured UI artifacts in side_effects."""
    if name == "web_search":
        res = execute_web_search(arguments.get("query", ""))
        side_effects.setdefault("sources", []).extend(res.get("results", []))
        return json.dumps(res, ensure_ascii=False)

    if name == "pubmed_medical_search":
        res = execute_pubmed_search(arguments.get("query", ""))
        side_effects.setdefault("sources", []).extend(res.get("papers", []))
        return json.dumps(res, ensure_ascii=False)

    if name == "generate_medical_structure_image":
        res = generate_medical_structure_image(
            prompt=arguments.get("prompt", ""),
            course=arguments.get("course", "ALL"),
        )
        if res.get("ok"):
            side_effects.setdefault("images", []).append(res)
        return json.dumps(res, ensure_ascii=False)

    if name == "create_visual_diagram":
        diagram = {
            "title": arguments.get("title", "Visual Concept"),
            "mermaid_code": arguments.get("mermaid_code", ""),
            "key_points": arguments.get("key_points", []),
        }
        side_effects.setdefault("diagrams", []).append(diagram)
        return json.dumps({"ok": True, "rendered": diagram["title"]}, ensure_ascii=False)

    if name == "create_mcq_quiz":
        quiz = {
            "topic": arguments.get("topic", "Medical Quiz"),
            "course": arguments.get("course", "ALL"),
            "questions": arguments.get("questions", []),
        }
        side_effects.setdefault("quizzes", []).append(quiz)
        return json.dumps({"ok": True, "question_count": len(quiz["questions"])}, ensure_ascii=False)

    if name == "create_flashcards":
        fc = {
            "topic": arguments.get("topic", "Revision Flashcards"),
            "cards": arguments.get("cards", []),
        }
        side_effects.setdefault("flashcards", []).append(fc)
        return json.dumps({"ok": True, "card_count": len(fc["cards"])}, ensure_ascii=False)

    if name == "publish_important_questions":
        imp = {
            "topic": arguments.get("topic", "Important Questions"),
            "course": arguments.get("course", "ALL"),
            "long_essays": arguments.get("long_essays", []),
            "short_notes": arguments.get("short_notes", []),
            "two_marks": arguments.get("two_marks", []),
            "viva_questions": arguments.get("viva_questions", []),
            "mnemonics": arguments.get("mnemonics", []),
        }
        side_effects.setdefault("important_questions", []).append(imp)
        return json.dumps({"ok": True, "topic": imp["topic"]}, ensure_ascii=False)

    if name == "set_stem_emotion":
        emotion = arguments.get("emotion", "friendly")
        side_effects["emotion"] = emotion
        side_effects["emotion_reason"] = arguments.get("reason", "")
        return json.dumps({"ok": True, "emotion": emotion}, ensure_ascii=False)

    if name == "control_stem_window":
        action = arguments.get("action", "wake_open")
        side_effects["window_action"] = action
        return json.dumps({"ok": True, "window_action": action}, ensure_ascii=False)

    return json.dumps({"ok": False, "error": f"Unknown tool {name}"}, ensure_ascii=False)
