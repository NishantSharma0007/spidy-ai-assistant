import json
import os
import re
import platform
import socket
import math
import struct
import webbrowser
from datetime import datetime
from urllib.parse import quote_plus

import psutil
import ollama
import speech_recognition as sr

from voice_engine import speak, stop_voice


# =========================================================
# OPTIONAL MODULES
# =========================================================

try:
    from memory_manager import (
        load_memory,
        save_memory,
        remember_fact,
        remember_preference,
        get_memory,
        forget_memory,
        format_memory,
        search_memory,
    )
    MEMORY_AVAILABLE = True
except ImportError as error:
    print("[MEMORY] Module unavailable:", error)
    load_memory = save_memory = None
    remember_fact = remember_preference = None
    get_memory = forget_memory = None
    format_memory = search_memory = None
    MEMORY_AVAILABLE = False

try:
    from spidy_brain import (
        ask_spidy,
        clear_spidy_conversation,
        clear_spidy_history,
        get_spidy_history,
        search_spidy_history,
        get_spidy_state,
    )

    SPIDY_BRAIN_AVAILABLE = True
    print("[BRAIN] Natural conversation brain connected.")
except ImportError as error:
    print("[BRAIN] spidy_brain.py not available:", error)
    ask_spidy = None
    clear_spidy_conversation = None
    clear_spidy_history = None
    get_spidy_history = None
    search_spidy_history = None
    get_spidy_state = None
    SPIDY_BRAIN_AVAILABLE = False

try:
    from vision import (
        analyze_camera as _analyze_camera,
        analyze_screen as _analyze_screen,
    )

    VISION_AVAILABLE = True
    VISION_ERROR = ""
except Exception as error:
    VISION_ERROR = f"{type(error).__name__}: {error}"
    print("[VISION] Vision module unavailable:", VISION_ERROR)
    _analyze_camera = None
    _analyze_screen = None
    VISION_AVAILABLE = False

# =========================================================
# FACE IDENTITY
# =========================================================

try:
    from face_identity import SpidyFaceIdentity

    FACE_AVAILABLE = True

except Exception as error:
    print("[FACE] Face identity unavailable:", error)

    SpidyFaceIdentity = None
    FACE_AVAILABLE = False


# =========================================================
# SETTINGS
# =========================================================

ASSISTANT_NAME = "Spidy"

OLLAMA_MODEL = "llama3.2"

MAX_HISTORY = 10

conversation_history = []

_conversation_clear_callback = None
_vision_enabled = False

recognizer = sr.Recognizer()

face_identity = None
current_identity = None


# =========================================================
# MEMORY
# =========================================================

def get_memory_text():
    """Return structured saved facts and preferences for the local AI brain."""
    if get_memory is None:
        return {}
    try:
        memory = get_memory()
        return memory if isinstance(memory, dict) else {}
    except Exception as error:
        print("[MEMORY ERROR]", error)
        return {}


def set_vision_enabled(enabled):
    """Allow or block camera analysis requested through Spidy."""
    global _vision_enabled
    _vision_enabled = bool(enabled) and VISION_AVAILABLE
    return _vision_enabled


def analyze_vision_camera(prompt="Describe the scene and visible objects."):
    """Run one camera capture through the local vision model."""
    if not VISION_AVAILABLE or _analyze_camera is None:
        return "Vision module load nahi hui. `vision.py` check karo."
    if not _vision_enabled:
        return "Vision OFF hai. GUI mein VISION: ON karke phir try karo."
    return _analyze_camera(prompt=prompt)


def analyze_vision_screen(prompt="Describe what is visible on my screen."):
    """Analyze one screen snapshot, only after the user enables Vision and clicks."""
    if not VISION_AVAILABLE or _analyze_screen is None:
        return "Screen vision module load nahi hui. `vision.py` check karo."
    if not _vision_enabled:
        return "Vision OFF hai. GUI mein VISION: ON karke phir try karo."
    return _analyze_screen(prompt=prompt)



def initialize_memory():
    """
    Load Spidy memory at startup.
    """

    if load_memory:

        try:
            load_memory()

            print("[MEMORY] Loaded.")

        except Exception as error:

            print("[MEMORY ERROR]", error)


def remember_user_fact(text):
    """Save a fact, accepting either a sentence or key-value text."""
    if remember_fact is None:
        return "Memory manager available nahi hai."
    fact = re.sub(
        r"^(remember|yaad rakhna|yaad rakh)\s*", "", str(text), flags=re.IGNORECASE
    ).strip()
    if not fact:
        return "Kya yaad rakhna hai, Nishant?"
    try:
        result = remember_fact(fact)
        return f"Theek hai Nishant, {result.lower()}"
    except Exception as error:
        print("[MEMORY SAVE ERROR]", error)
        return f"Memory save nahi hui: {error}"



def remember_user_preference(text):
    """Save a preference, updating an existing key when one is supplied."""
    if remember_preference is None:
        return "Memory manager available nahi hai."
    preference = re.sub(
        r"^(my preference is|meri preference hai|mujhe pasand hai)\s*",
        "", str(text), flags=re.IGNORECASE,
    ).strip()
    if not preference:
        return "Kaunsi preference yaad rakhni hai?"
    try:
        result = remember_preference(preference)
        return f"Theek hai Nishant, {result.lower()}"
    except Exception as error:
        print("[MEMORY SAVE ERROR]", error)
        return f"Preference save nahi hui: {error}"



# GUI callback used by voice commands to control the webcam safely.
_face_control_callback = None

def set_face_control_callback(callback):
    """Register the GUI callback for start/stop face-recognition commands."""
    global _face_control_callback
    _face_control_callback = callback

def request_face_control(action):
    """Request face-recognition control from the active GUI."""
    if _face_control_callback is None:
        return False
    try:
        _face_control_callback(action)
        return True
    except Exception as error:
        print("[FACE CONTROL ERROR]", error)
        return False


# =========================================================
# FACE RECOGNITION
# =========================================================

def initialize_face_recognition():
    """
    Initialize Spidy face identity system.
    """

    global face_identity

    if not FACE_AVAILABLE:
        print("[FACE] Face module unavailable.")
        return False

    try:

        face_identity = SpidyFaceIdentity()

        print("[FACE] Face identity initialized successfully.")

        return True

    except Exception as error:

        face_identity = None

        print(
            "[FACE] Initialization failed:",
            error
        )

        return False


def identify_person(frame):
    """
    Identify a person from an OpenCV frame.

    Returns a dictionary.
    """

    global current_identity

    if face_identity is None:

        return {
            "name": "Unknown",
            "recognized": False,
            "faces": 0,
            "results": [],
        }

    try:

        result = face_identity.identify(frame)

        if isinstance(result, dict):

            name = result.get(
                "name",
                "Unknown"
            )

            recognized = result.get(
                "recognized",
                False
            )

            if recognized:

                current_identity = name

            return result

    except Exception as error:

        print(
            "[FACE] Identification error:",
            error
        )

    return {
        "name": "Unknown",
        "recognized": False,
        "faces": 0,
        "results": [],
    }


def get_current_identity():
    """
    Return currently recognized identity.
    """

    return current_identity


def face_greeting():
    """
    Generate greeting based on recognized identity.
    """

    if current_identity:

        return (
            f"Hello {current_identity}, "
            f"Spidy is ready."
        )

    return "Hello, Spidy is ready."


# =========================================================
# GESTURE INTEGRATION
# =========================================================

def handle_gesture(gesture_name):
    """
    Convert gesture into an action.

    GUI can use this function.
    """

    if not gesture_name:
        return {
            "action": "none"
        }

    gesture = str(
        gesture_name
    ).strip().upper()

    # -----------------------------------------------------
    # THUMBS UP
    # -----------------------------------------------------

    if gesture == "THUMBS_UP":

        return {
            "action": "send"
        }

    # -----------------------------------------------------
    # OPEN PALM
    # -----------------------------------------------------

    if gesture == "OPEN_PALM":

        try:
            stop_voice()
        except Exception:
            pass

        return {
            "action": "stop_voice"
        }

    # -----------------------------------------------------
    # FIST
    # -----------------------------------------------------

    if gesture == "FIST":

        return {
            "action": "listen"
        }

    # -----------------------------------------------------
    # SWIPE RIGHT
    # -----------------------------------------------------

    if gesture == "SWIPE_RIGHT":

        return {
            "action": "scroll_down"
        }

    # -----------------------------------------------------
    # SWIPE LEFT
    # -----------------------------------------------------

    if gesture == "SWIPE_LEFT":

        return {
            "action": "scroll_up"
        }

    return {
        "action": "none"
    }


# =========================================================
# GOOGLE SEARCH
# =========================================================

def search_google(query):

    query = query.strip()

    if not query:

        return "Kya search karna hai, Nishant?"

    url = (
        "https://www.google.com/search?q="
        + quote_plus(query)
    )

    webbrowser.open(url)

    return (
        f"Google par search kar raha hoon: "
        f"{query}"
    )


# =========================================================
# YOUTUBE SEARCH
# =========================================================

def search_youtube(query):

    query = query.strip()

    if not query:

        webbrowser.open(
            "https://www.youtube.com"
        )

        return "YouTube khol diya."

    url = (
        "https://www.youtube.com/results?search_query="
        + quote_plus(query)
    )

    webbrowser.open(url)

    return (
        f"YouTube par search kar raha hoon: "
        f"{query}"
    )


def _platform_query_from_command(command, platform):
    """Extract a web-search topic from English or Hinglish word orders."""
    text = re.sub(r"\s+", " ", str(command or "")).strip(" .,!?")
    platform_patterns = {
        "youtube": r"(?:\byou\s*tube\b|यूट्यूब|यू\s*ट्यूब)",
        "google": r"(?:\bgoogle\b|गूगल)",
    }
    platform_pattern = platform_patterns.get(platform)
    if not platform_pattern or not re.search(
        platform_pattern, text, flags=re.IGNORECASE
    ):
        return None
    if not re.search(
        r"\b(?:search|find|look\s+up|dhoondo|dhundo|karo|karna|करो|करना|सर्च|खोजो|खोज|ढूंढो|ढूँढो)\b",
        text,
        flags=re.IGNORECASE,
    ):
        return None

    query = re.sub(platform_pattern, " ", text, flags=re.IGNORECASE)
    query = re.sub(
        r"\b(?:please|hey\s+spidy|spidy|search|find|look\s+up|for|on|in|at|par|per|pe|mein|me|पर|पे|में|द्वारा|dhoondo|dhundo|karo|karna|kar|kar\s+do|karke|dikhao|now|करो|करना|कर|सर्च|खोजो|खोज|ढूंढो|ढूँढो)\b",
        " ",
        query,
        flags=re.IGNORECASE,
    )
    query = re.sub(r"\s+", " ", query).strip(" .,!?:;")
    return query or None


# =========================================================
# WEBSITE OPEN
# =========================================================

def open_website(name):

    websites = {

        "google":
            "https://www.google.com",

        "youtube":
            "https://www.youtube.com",

        "github":
            "https://github.com",

        "linkedin":
            "https://www.linkedin.com",

        "chatgpt":
            "https://chatgpt.com",

        "gmail":
            "https://mail.google.com",

        "stackoverflow":
            "https://stackoverflow.com",

        "pycharm":
            "https://www.jetbrains.com/pycharm/",
    }

    key = name.strip().lower()

    if key in websites:

        webbrowser.open(
            websites[key]
        )

        return (
            f"{key.title()} khol diya."
        )

    return None


# =========================================================
# SYSTEM INFORMATION
# =========================================================

def system_information():

    try:

        ram = psutil.virtual_memory()

        cpu = psutil.cpu_percent(
            interval=0.3
        )

        return (
            f"Computer: {socket.gethostname()}\n"
            f"Operating system: "
            f"{platform.system()} "
            f"{platform.release()}\n"
            f"CPU usage: {cpu}%\n"
            f"RAM usage: {ram.percent}%\n"
            f"Available RAM: "
            f"{ram.available / (1024 ** 3):.2f} GB"
        )

    except Exception as error:

        return (
            f"System information error: "
            f"{error}"
        )


# =========================================================
# OLD OLLAMA FALLBACK
# =========================================================

def _has_devanagari(text):
    return bool(re.search(r"[\u0900-\u097F]", str(text or "")))


def _enforce_english_or_hinglish(text):
    """Keep every spoken/chat reply in English or Roman-script Hinglish."""
    answer = str(text or "").strip()
    if not answer or not _has_devanagari(answer):
        return answer

    try:
        rewritten = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Rewrite the answer in English or Roman-script Hinglish only. "
                        "Never use Devanagari script. Preserve its meaning and facts. "
                        "Return only the rewritten answer."
                    ),
                },
                {"role": "user", "content": answer},
            ],
            options={"temperature": 0.2, "num_predict": 350},
        )
        answer = str(rewritten["message"]["content"] or "").strip()
    except Exception as error:
        print("[LANGUAGE REWRITE ERROR]", error)

    if _has_devanagari(answer):
        return "I can reply only in English or Roman Hinglish. Please ask me again."
    return answer or "I can reply only in English or Roman Hinglish. Please ask me again."

def ask_ai_fallback(user_text):

    global conversation_history

    memory_text = get_memory_text()

    system_prompt = (
        "You are Spidy, Nishant Sharma's desktop AI assistant. "
        "Be helpful, friendly, natural and practical. "
        "Reply only in English or Roman-script Hinglish. "
        "Never write in Devanagari or pure Hindi, even if the user does. "
        "Understand context from previous messages. "
        "Do not unnecessarily repeat yourself. "
        "Do not pretend that an action happened if it did not happen. "
        f"Saved memory: {json.dumps(memory_text, ensure_ascii=False)}"
    )

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        }
    ]

    messages.extend(
        conversation_history[-MAX_HISTORY:]
    )

    messages.append(
        {
            "role": "user",
            "content": user_text,
        }
    )

    try:

        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=messages,
            options={
                "temperature": 0.6,
                "num_predict": 350,
            },
        )

        answer = (
            response["message"]["content"]
            .strip()
        )

        conversation_history.append(
            {
                "role": "user",
                "content": user_text,
            }
        )

        conversation_history.append(
            {
                "role": "assistant",
                "content": answer,
            }
        )

        conversation_history = (
            conversation_history[-MAX_HISTORY:]
        )

        return answer

    except Exception as error:

        print(
            "[OLLAMA ERROR]",
            error
        )

        return (
            "I can't connect to Ollama. Please check that Ollama is running."
        )


# =========================================================
# SPIDY AI BRAIN
# =========================================================

def ask_ai(user_text):
    """Answer with SpidyBrain and pass it the structured local memory."""
    if not user_text:
        return "Please say something."
    memory = get_memory_text()
    if SPIDY_BRAIN_AVAILABLE and ask_spidy:
        try:
            answer = ask_spidy(user_text, memory=memory)
            if answer:
                return _enforce_english_or_hinglish(answer)
        except Exception as error:
            print("[BRAIN ERROR]", error)
            print("[BRAIN] Falling back to Ollama.")
    return _enforce_english_or_hinglish(ask_ai_fallback(user_text))



# =========================================================
# CLEAR SPIDY CONVERSATION
# =========================================================

def set_conversation_clear_callback(callback):
    """Register a thread-safe GUI notification for conversation resets."""
    global _conversation_clear_callback
    _conversation_clear_callback = callback


def _notify_conversation_cleared():
    if _conversation_clear_callback:
        try:
            _conversation_clear_callback()
        except Exception as error:
            print("[CHAT UI RESET ERROR]", error)


def clear_spidy_chat():
    """Start a fresh chat and keep earlier sessions in local history."""
    global conversation_history
    conversation_history = []
    if clear_spidy_conversation:
        try:
            clear_spidy_conversation()
        except Exception as error:
            print("[BRAIN CLEAR ERROR]", error)
    _notify_conversation_cleared()


def clear_all_spidy_history():
    """Permanently remove every saved chat and start a clean conversation."""
    global conversation_history
    conversation_history = []
    if clear_spidy_history:
        try:
            clear_spidy_history()
        except Exception as error:
            print("[BRAIN HISTORY DELETE ERROR]", error)
            return "Chat history clear nahi ho paayi."
    _notify_conversation_cleared()
    return "Saari saved chat history clear kar di."


def get_conversation_history():
    """Return the active chat for display in the desktop window."""
    if get_spidy_history:
        try:
            return get_spidy_history()
        except Exception as error:
            print("[BRAIN HISTORY ERROR]", error)
    return []


def search_chat_history(query):
    """Search saved conversation excerpts using local keyword matching."""
    if not search_spidy_history:
        return "Chat history search available nahi hai."
    try:
        results = search_spidy_history(query, limit=5)
    except Exception as error:
        print("[BRAIN HISTORY SEARCH ERROR]", error)
        return "Chat history search mein problem hui."
    if not results:
        return f"'{query}' ke liye purani chat mein kuch nahi mila."
    lines = ["Purani chat mein ye relevant baatein mili:"]
    for item in results:
        speaker = "Tum" if item.get("role") == "user" else "Spidy"
        created = str(item.get("created_at", ""))[:16].replace("T", " ")
        content = re.sub(r"\s+", " ", str(item.get("content", ""))).strip()
        if len(content) > 240:
            content = content[:237].rstrip() + "..."
        lines.append(f"- [{created}] {speaker}: {content}")
    return "\n".join(lines)



# =========================================================
# SPIDY BRAIN STATE
# =========================================================

def get_brain_state():

    if get_spidy_state:

        try:

            return get_spidy_state()

        except Exception as error:

            print(
                "[BRAIN STATE ERROR]",
                error
            )

    return {}


# =========================================================
# COMMAND PROCESSOR
# =========================================================

def _process_command(command):

    if not command or not str(command).strip():

        return "Kuch bolo Nishant."

    text = str(command).strip()

    lower = text.lower().strip()

    normalized = re.sub(
        r"\s+",
        " ",
        lower
    )

    # =====================================================
    # FACE RECOGNITION VOICE CONTROLS
    # =====================================================

    stop_face_phrases = (
        "stop face recognition", "turn off face recognition",
        "disable face recognition", "face recognition band",
        "face scan band", "stop face scan", "stop face scanning",
        "face recognition roko", "face scan roko",
    )
    start_face_phrases = (
        "start face recognition", "turn on face recognition",
        "enable face recognition", "face recognition chalu",
        "start face scan", "start face scanning",
        "face recognition start karo", "face scan start karo",
    )

    if any(phrase in normalized for phrase in stop_face_phrases):
        if request_face_control("stop"):
            return "Theek hai Nishant, face recognition rok di hai. Spidy chalta rahega."
        return "Face recognition control ke liye Spidy GUI open rakho."

    if any(phrase in normalized for phrase in start_face_phrases):
        if request_face_control("start"):
            return "Theek hai Nishant, face recognition start kar rahi hoon."
        return "Face recognition control ke liye Spidy GUI open rakho."

    # =====================================================
    # STOP SPEECH
    # =====================================================

    if any(
        phrase in normalized
        for phrase in (
            "stop speaking",
            "stop voice",
            "chup ho jao",
            "bolna band",
            "speech stop",
            "stop talking",
        )
    ):

        stop_voice()

        return "Theek hai Nishant."

    # =====================================================
    # GREETINGS
    # =====================================================

    if normalized in (
        "hello",
        "hi",
        "hey",
        "hello spidy",
        "hi spidy",
    ):

        return (
            "Hello Nishant! "
            "How can I help you?"
        )

    # =====================================================
    # TIME
    # =====================================================

    if any(
        phrase in normalized
        for phrase in (
            "current time",
            "what time",
            "time batao",
            "kitne baje",
            "time kya hai",
        )
    ):

        return datetime.now().strftime(
            "Abhi time %I:%M %p hai."
        )

    # =====================================================
    # DATE
    # =====================================================

    if any(
        phrase in normalized
        for phrase in (
            "today date",
            "current date",
            "date batao",
            "aaj ki date",
            "aaj ki tarikh",
        )
    ):

        return datetime.now().strftime(
            "Aaj %d %B %Y hai."
        )

    # =====================================================
    # SYSTEM INFORMATION
    # =====================================================

    if any(
        phrase in normalized
        for phrase in (
            "system information",
            "cpu usage",
            "ram usage",
            "computer details",
            "system status",
            "system info",
        )
    ):

        return system_information()

    # =====================================================
    # FACE STATUS
    # =====================================================

    if normalized in (
        "who am i",
        "who i am",
        "do you recognize me",
        "recognize me",
        "face status",
        "meri identity kya hai",
    ):

        if current_identity:

            return (
                f"Main tumhe recognize kar raha hoon, "
                f"{current_identity}."
            )

        return (
            "Abhi face recognition se tumhari "
            "identity confirm nahi hui."
        )

    # =====================================================
    # FACE GREETING
    # =====================================================

    if normalized in (
        "face greeting",
        "greet me",
        "mujhe greet karo",
    ):

        return face_greeting()

    # =====================================================
    # VOICE TEST
    # =====================================================

    if normalized in (
        "test voice",
        "voice test",
        "awaaz test",
        "test speech",
    ):

        speak(
            "Hello Nishant. "
            "Spidy voice is working.",
            wait=False
        )

        return "Voice test start kar diya."

    # =====================================================
    # REMEMBER FACT
    # =====================================================

    if normalized.startswith(
        (
            "remember ",
            "yaad rakhna ",
            "yaad rakh ",
        )
    ):

        return remember_user_fact(
            text
        )

    # =====================================================
    # PREFERENCE
    # =====================================================

    if normalized.startswith(
        (
            "my preference is ",
            "meri preference hai ",
            "mujhe pasand hai ",
        )
    ):

        return remember_user_preference(
            text
        )

    # =====================================================
    # MEMORY AND CHAT HISTORY
    # =====================================================

    screen_prefixes = (
        "analyze screen", "analyse screen", "look at my screen",
        "look at the screen", "what is on my screen",
        "what's on my screen", "describe my screen",
        "what is visible on screen", "what's visible on screen",
    )
    screen_text = normalized.rstrip(" ?.! ")
    for prefix in screen_prefixes:
        if (
            screen_text == prefix
            or screen_text.startswith(prefix + " ")
            or screen_text.startswith(prefix + ":")
            or screen_text.startswith(prefix + ",")
        ):
            prompt = text[len(prefix):].lstrip(" ?.:,-")
            if not prompt:
                prompt = (
                    "Describe the visible desktop, active application, and readable text. "
                    "Only report what is visibly shown; reply naturally in Hinglish."
                )
            return analyze_vision_screen(prompt)

    vision_prefixes = (
        "analyze vision", "analyse vision", "analyze camera", "analyse camera",
        "look at the camera", "look at camera", "describe the scene",
        "what do you see", "vision",
    )
    vision_text = normalized.rstrip(" ?.! ")
    for prefix in vision_prefixes:
        if (
            vision_text == prefix
            or vision_text.startswith(prefix + " ")
            or vision_text.startswith(prefix + ":")
            or vision_text.startswith(prefix + ",")
        ):
            prompt = text[len(prefix):].lstrip(" ?.:,-")
            if not prompt:
                prompt = "Describe the scene and prominent visible objects. Reply in Hinglish."
            return analyze_vision_camera(prompt)

    if normalized in (
        "show memory", "show my memory", "what do you remember about me",
        "what do you know about me", "memory dikhao", "meri memory dikhao",
        "spidy ko kya yaad hai", "meri yaadein kya hain",
    ):
        return format_memory() if format_memory else "Memory manager available nahi hai."

    if normalized in (
        "forget all memory", "clear all memory", "erase all memory",
        "meri puri memory bhool jao",
    ):
        return forget_memory() if forget_memory else "Memory manager available nahi hai."

    forget_match = re.match(
        r"^(?:forget memory|forget|bhool jao|bhool ja)\s+(?!chat history$)(.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if forget_match:
        key = forget_match.group(1).strip()
        return forget_memory(key) if forget_memory else "Memory manager available nahi hai."

    memory_search = re.match(
        r"^(?:search memory|find memory|memory search|memory mein dhoondo)\s+(.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if memory_search:
        results = search_memory(memory_search.group(1)) if search_memory else []
        if not results:
            return "Is topic par koi saved fact ya preference nahi mili."
        return "\n".join(
            f"- {item['category'].title()} — {item['key']}: {item['value']}"
            for item in results
        )

    history_search = re.match(
        r"^(?:search chat history|search conversation history|find in chat history|purani chat dhoondo)\s+(.+)$",
        text,
        flags=re.IGNORECASE,
    )
    if history_search:
        return search_chat_history(history_search.group(1).strip())

    if normalized in (
        "forget chat history", "clear chat history", "delete chat history",
        "erase chat history", "saari chat history mita do",
    ):
        return clear_all_spidy_history()
    # =====================================================
    # YOUTUBE SEARCH
    # =====================================================

    youtube_query = _platform_query_from_command(text, "youtube")
    if youtube_query:
        return search_youtube(
            youtube_query
        )

    # =====================================================
    # GOOGLE SEARCH
    # =====================================================

    google_query = _platform_query_from_command(text, "google")
    if google_query:
        return search_google(
            google_query
        )

    # =====================================================
    # GENERIC SEARCH
    # =====================================================

    search_match = re.match(
        r"^(?:search for|google search|search|find on google)"
        r"\s+(.+)$",
        text,
        flags=re.IGNORECASE,
    )

    if search_match:

        return search_google(
            search_match.group(1)
        )

    # =====================================================
    # OPEN WEBSITE
    # =====================================================

    open_match = re.match(
        r"^(?:open|kholo|khol do|launch)"
        r"\s+(.+)$",
        text,
        flags=re.IGNORECASE,
    )

    if open_match:

        target = (
            open_match
            .group(1)
            .strip()
            .lower()
        )

        for suffix in (
            " website",
            " site",
            " app",
        ):

            if target.endswith(
                suffix
            ):

                target = (
                    target[
                        :-len(suffix)
                    ]
                    .strip()
                )

        result = open_website(
            target
        )

        if result:

            return result

        if (
            "." in target
            and " " not in target
        ):

            url = (
                target
                if target.startswith(
                    (
                        "http://",
                        "https://",
                    )
                )
                else
                "https://" + target
            )

            webbrowser.open(
                url
            )

            return (
                f"{target} kholne ki "
                f"koshish kar raha hoon."
            )

    # =====================================================
    # CLEAR CONVERSATION
    # =====================================================

    if normalized in (
        "clear conversation",
        "clear chat memory",
        "new conversation",
        "conversation reset",
        "reset chat",
    ):

        clear_spidy_chat()

        return (
            "Theek hai Nishant. "
            "Nayi conversation start kar di. Purani chats local history mein hain."
        )

    # =====================================================
    # DEFAULT
    # =====================================================
    #
    # Important:
    # Normal conversation goes to spidy_brain.py.
    #
    # =====================================================

    return ask_ai(
        text
    )


def process_command(command):
    """Run a command and keep the final visible/spoken reply in Latin script."""
    return _enforce_english_or_hinglish(_process_command(command))


# =========================================================
# SPEECH RECOGNITION
# =========================================================

def recognize_audio(
    timeout=10,
    phrase_time_limit=10,
):
    device_index = get_microphone_device_index()

    def record_from(device):
        with sr.Microphone(device_index=device) as source:
            recognizer.dynamic_energy_threshold = True
            recognizer.energy_threshold = 200
            recognizer.pause_threshold = 0.8
            recognizer.non_speaking_duration = 0.45
            print("[VOICE] Calibrating microphone. Wait briefly before speaking.")
            recognizer.adjust_for_ambient_noise(source, duration=0.45)
            print("[VOICE] Listening... Speak now.")
            return recognizer.listen(
                source,
                timeout=timeout,
                phrase_time_limit=phrase_time_limit,
            )

    try:
        candidates = _microphone_input_indices(preferred=device_index)
        if not candidates:
            raise RuntimeError(
                "Koi microphone input device nahi mila. Windows Sound > Input mein "
                "Microphone Array enable/select karo, phir Spidy restart karo."
            )

        audio = None
        open_errors = []
        for candidate in candidates:
            try:
                audio = record_from(candidate)
                print(f"[MIC] Listening through input device {candidate}.")
                break
            except sr.WaitTimeoutError:
                return ""
            except Exception as error:
                open_errors.append(f"device {candidate}: {error}")
                print(f"[MIC] Input {candidate} could not open; trying the next listed mic.")

        if audio is None:
            raise RuntimeError(
                "Listed microphones open nahi ho paaye. Windows Sound > Input mein "
                "Microphone Array enable/select karo. Tried: " + " | ".join(open_errors[-3:])
            )

        # Try English first so Hinglish web commands keep their Latin site and
        # action words (for example, "YouTube par Python search karo").
        for language in ("en-IN", "hi-IN"):
            try:
                result = recognizer.recognize_google(audio, language=language)
                print(f"[VOICE] Recognized ({language}):", result)
                if result.strip():
                    return result.strip()
            except sr.UnknownValueError:
                continue
            except sr.RequestError as error:
                raise RuntimeError(
                    "Speech recognition ko internet service nahi mil rahi. "
                    f"Internet check karo. Details: {error}"
                ) from error

        return ""
    except sr.WaitTimeoutError:
        return ""
    except Exception as error:
        print("[MIC / VOICE ERROR]", error)
        raise RuntimeError(str(error)) from error


def test_microphone_input(duration=2.0):
    """Measure a user-started mic sample locally; it is not saved or uploaded."""
    device_index = get_microphone_device_index()

    try:
        candidates = _microphone_input_indices(preferred=device_index)
        if not candidates:
            raise RuntimeError("Koi microphone input device enumerate nahi hua.")

        audio = None
        open_errors = []
        for candidate in candidates:
            try:
                with sr.Microphone(device_index=candidate) as source:
                    audio = recognizer.record(source, duration=duration)
                print(f"[MIC TEST] Captured from input device {candidate}.")
                break
            except Exception as error:
                open_errors.append(f"device {candidate}: {error}")
                print(f"[MIC TEST] Input {candidate} could not open; trying the next listed mic.")

        if audio is None:
            raise RuntimeError("Listed microphones open nahi ho paaye: " + " | ".join(open_errors[-3:]))

        raw = audio.frame_data
        count = len(raw) // 2
        if count == 0:
            return "Mic se audio data nahi mila. Windows mic permission aur input device check karo."
        samples = struct.unpack("<" + ("h" * count), raw[:count * 2])
        rms = math.sqrt(sum(sample * sample for sample in samples) / count)
        peak = max(abs(sample) for sample in samples)
        if rms < 45 or peak < 120:
            return (
                f"Mic open hua, lekin signal bahut low hai (RMS {rms:.0f}, peak {peak}). "
                "Windows Settings > Privacy & security > Microphone mein desktop-app access ON karo, "
                "aur Settings > System > Sound mein sahi input select karke volume badhao."
            )
        return (
            f"Mic signal aa raha hai (RMS {rms:.0f}, peak {peak}). "
            "Ab MIC: LISTEN dabakar bolo; transcript na aaye to internet/speech-service error chat mein dekho."
        )
    except Exception as error:
        print("[MIC TEST ERROR]", error)
        return (
            "Mic open nahi ho pa raha. Windows Settings > Privacy & security > Microphone mein "
            f"desktop-app access ON karo. Details: {error}"
        )


def get_microphone_device_index():
    """Return the selected input, resolving a missing Windows default to a real mic."""
    configured = os.environ.get("SPIDY_MICROPHONE_INDEX", "default").strip().casefold()
    if configured in ("", "default", "auto"):
        candidates = _microphone_input_indices()
        if candidates:
            print(f"[MIC] Using available input device {candidates[0]} instead of Windows default.")
            return candidates[0]
        return None
    try:
        return int(configured)
    except ValueError:
        return None


def _microphone_input_indices(preferred=None):
    """List usable physical input IDs, preferring the selected/default device."""
    audio = None
    candidates = []
    try:
        pyaudio_module = sr.Microphone.get_pyaudio()
        audio = pyaudio_module.PyAudio()
        default_index = None
        try:
            default_info = audio.get_default_input_device_info()
            if int(default_info.get("maxInputChannels", 0)) > 0:
                default_index = int(default_info["index"])
        except Exception:
            pass

        available = []
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            if int(info.get("maxInputChannels", 0)) < 1:
                continue
            name = str(info.get("name", "")).casefold()
            if "sound mapper" in name or "primary sound capture" in name:
                continue
            available.append(index)

        for index in (preferred, default_index, *available):
            if index is None:
                continue
            try:
                index = int(index)
            except (TypeError, ValueError):
                continue
            if index not in candidates:
                candidates.append(index)
    except Exception as error:
        print("[MIC] Could not enumerate input devices:", error)
    finally:
        if audio is not None:
            try:
                audio.terminate()
            except Exception:
                pass
    return candidates


def set_microphone_device(device_index):
    """Select a PortAudio input for both mic tests and speech recognition."""
    if device_index is None:
        os.environ["SPIDY_MICROPHONE_INDEX"] = "default"
    else:
        os.environ["SPIDY_MICROPHONE_INDEX"] = str(int(device_index))
    return get_microphone_device_index()


def list_microphone_devices():
    """List actual input devices so the GUI can switch away from a silent one."""
    audio = None
    devices = [("Windows default microphone", None)]
    try:
        pyaudio_module = sr.Microphone.get_pyaudio()
        audio = pyaudio_module.PyAudio()
        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            if int(info.get("maxInputChannels", 0)) < 1:
                continue
            name = str(info.get("name", f"Input {index}")).strip()
            if "sound mapper" in name.casefold() or "primary sound capture" in name.casefold():
                continue
            devices.append((f"{name[:30]} · {index}", index))
    except Exception as error:
        print("[MIC DEVICES] Could not enumerate inputs:", error)
    finally:
        if audio is not None:
            try:
                audio.terminate()
            except Exception:
                pass
    return devices


# =========================================================
# INITIALIZATION
# =========================================================

initialize_memory()

initialize_face_recognition()


# =========================================================
# STARTUP STATUS
# =========================================================

print()
print("=" * 60)
print("SPIDY IS READY")
print("=" * 60)

if SPIDY_BRAIN_AVAILABLE:
    print("Natural Brain: ON")
else:
    print("Natural Brain: OFF")

if face_identity is not None:
    print("Face Recognition: ON")
else:
    print("Face Recognition: OFF")

print("Gesture Integration: READY")
print("=" * 60)


# =========================================================
# CLI MODE
# =========================================================

if __name__ == "__main__":

    print()
    print("Type 'exit' to close.")
    print()

    while True:

        try:

            command = input(
                "You: "
            ).strip()

            if command.lower() in (
                "exit",
                "quit",
                "close spidy",
            ):

                speak(
                    "Goodbye Nishant.",
                    wait=True
                )

                break

            answer = process_command(
                command
            )

            print(
                "Spidy:",
                answer
            )

            # CLI speaking
            speak(
                answer,
                wait=False
            )

        except KeyboardInterrupt:

            print()
            print(
                "Spidy stopped."
            )

            break

        except Exception as error:

            print(
                "[SPIDY ERROR]",
                error
            )


def get_face_control_action():
    return None
