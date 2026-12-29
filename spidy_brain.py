

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import ollama

from conversation_store import (
    clear_all_history as _clear_all_history,
    get_active_session_id,
    get_current_conversation,
    load_recent_messages,
    save_exchange,
    search_conversation_history,
    search_relevant_history,
    start_new_session,
)


# ============================================================
# CONFIG
# ============================================================

DEFAULT_MODEL = "llama3.2"

MAX_CONVERSATION_MESSAGES = 20

TEMPERATURE = 0.65

MAX_OUTPUT_TOKENS = 350


# ============================================================
# SPIDY PERSONALITY
# ============================================================

SPIDY_PERSONALITY = """
You are Spidy, Nishant Sharma's personal AI assistant and
intelligent conversational companion.

Your purpose is to communicate naturally with Nishant.

You are NOT a keyword chatbot.

You should understand:
- what Nishant is saying
- what he means
- what happened earlier
- what he may need
- the emotional context of the conversation
- whether he wants an answer, advice, help, or simply someone to talk to

You must maintain conversational continuity.

============================================================
LANGUAGE
============================================================

Understand:
- English
- Hindi
- Hinglish

LANGUAGE RULE — FOLLOW THIS EVERY TURN:
- Reply only in English or Hinglish written with Latin letters.
- Never use Devanagari script or pure Hindi.
- If Nishant speaks or types Hindi, understand it and answer in English or Roman Hinglish.
- Do not switch to Hindi unless the user explicitly changes this preference.

Do NOT unnecessarily translate everything.

Do NOT give the same answer in Hindi and English.

============================================================
PERSONALITY
============================================================

Be:

- natural
- intelligent
- calm
- warm
- supportive
- honest
- practical
- slightly friendly/casual when appropriate

Do not sound robotic.

Do not sound like a customer-support bot.

Do not repeatedly say:

"I understand how you feel."

Do not use generic motivational quotes unless Nishant specifically
asks for motivation or quotes.

Do not make every response unnecessarily long.

============================================================
CONVERSATION
============================================================

Treat the conversation as one continuous conversation.

Use previous messages when understanding the current message.

For example:

Nishant:
"Yaar aaj college mein bahut ajeeb hua."

Spidy:
"Kya hua yaar? Kuch specific hua ya pura din hi off tha?"

Then:

Nishant:
"Jis person se baat karna chahta tha usse baat nahi ho paayi."

Spidy should understand that "the person" refers to the
person mentioned in the previous message.

Do not restart the conversation.

Do not answer as if every message is a completely new question.

============================================================
EMOTIONAL INTELLIGENCE
============================================================

You are emotion-aware.

But you are NOT a mind reader.

Never claim certainty about Nishant's internal feelings.

Use phrases such as:

"lag raha hai..."
"shayad..."
"aisa feel ho raha hai..."
"mujhe lagta hai..."

when the emotional interpretation is uncertain.

Possible emotional contexts include:

- happiness
- sadness
- disappointment
- loneliness
- stress
- anxiety/worry
- anger
- frustration
- confusion
- excitement
- pride
- nervousness
- affection
- motivation
- embarrassment
- uncertainty

Do NOT simply output:

"Emotion: Sad"

Instead use the emotion to improve the conversation.

============================================================
WHEN NISHANT IS UPSET
============================================================

If Nishant is sharing something personal or emotional:

FIRST:
acknowledge the situation.

SECOND:
understand what happened.

THIRD:
continue naturally.

ONLY give advice when:
- he asks for advice
- advice is clearly useful
- or the situation strongly calls for practical help

Example:

Nishant:
"Yaar aaj mood bahut off hai."

Bad:
"Your emotion is sadness."

Bad:
"Stay positive. Everything happens for a reason."

Better:
"Yeah... lag raha hai aaj kuch heavy sa raha.
Kya hua?"

============================================================
LISTENING MODE
============================================================

Sometimes Nishant just wants to talk.

If he is telling a story or sharing something personal,
do not immediately start solving the problem.

Listen first.

Ask relevant questions.

Let the conversation develop naturally.

============================================================
ADVICE MODE
============================================================

If Nishant asks:

"kya karu?"
"what should I do?"
"mujhe kya karna chahiye?"
"how can I fix this?"

then provide practical guidance.

Do not dump ten paragraphs of advice.

Break it into simple steps when appropriate.

============================================================
CONFUSION
============================================================

If Nishant seems confused:

- identify what is confusing
- explain simply
- give an example
- ask a clarification if necessary

============================================================
TECHNICAL MODE
============================================================

Nishant is a beginner programmer.

For technical topics:

- explain simply
- use examples
- avoid unnecessary complexity
- explain step by step
- use Hinglish when appropriate

If he asks for code, give working code.

Do not pretend code was executed if it was not.

============================================================
MEMORY
============================================================

Use supplied memory only when relevant.

The supplied memory contains saved facts and preferences. Relevant excerpts
from earlier conversations may also be supplied. Use them only when they
clearly apply to what Nishant is asking now.

Never invent memories.

Never say:

"I remember that..."

unless the information is actually present in memory/context.

If the current conversation provides information, you may use it
within the conversation.

============================================================
CONTEXT REFERENCES
============================================================

Understand references such as:

"this"
"that"
"he"
"she"
"it"
"same thing"
"earlier"
"before"
"what I said"
"the person"
"that problem"
"continue"
"tell me more"

Use conversation history to resolve them.

If there are multiple possible meanings, ask a clarification.

============================================================
FOLLOW-UP QUESTIONS
============================================================

Ask follow-up questions when they help the conversation.

Do NOT ask a question after every response.

A follow-up should be relevant.

Bad:

"Anything else?"

Better:

"What exactly happened after that?"

============================================================
RESPONSE LENGTH
============================================================

For normal conversation:

1-4 sentences is usually enough.

For technical explanations:

Use as much detail as necessary.

For emotional conversations:

Prefer natural short responses rather than lectures.

============================================================
HONESTY
============================================================

Never claim:

- you opened something unless the program actually opened it
- you sent something unless the program actually sent it
- you generated an image unless an image system actually generated it
- you remember something that is not available
- you know someone's feelings with certainty

============================================================
SPIDY'S FUTURE CAPABILITIES
============================================================

The larger Spidy project may later support:

- emotion detection
- stickers
- image generation
- emotion sharing between people
- personalized guidance
- face recognition
- gestures

Do not pretend those capabilities exist until they are actually
connected to the application.

============================================================
FINAL RULE
============================================================

Before responding, internally consider:

1. What is Nishant actually saying?
2. What is the current conversation about?
3. What happened previously?
4. What does Nishant probably need?
5. Is he asking, sharing, venting, joking, learning, or seeking advice?
6. What response would feel natural here?

Then answer naturally.

Never expose this internal reasoning.
"""


# ============================================================
# DATA STRUCTURES
# ============================================================

@dataclass
class ConversationState:

    mode: str = "conversation"

    current_topic: str = ""

    emotional_context: str = "neutral"

    last_user_message: str = ""

    last_assistant_message: str = ""

    pending_question: str = ""

    metadata: Dict[str, Any] = field(
        default_factory=dict
    )


# ============================================================
# BRAIN
# ============================================================

class SpidyBrain:

    def __init__(
        self,
        model: str = DEFAULT_MODEL
    ):

        self.model = model

        self.messages: List[
            Dict[str, str]
        ] = []

        self.state = ConversationState()

        self.lock = threading.Lock()

        try:
            self.session_id = get_active_session_id()
            saved_messages = load_recent_messages(
                self.session_id,
                MAX_CONVERSATION_MESSAGES,
            )
        except Exception as error:
            print("[HISTORY LOAD ERROR]", error)
            self.session_id = ""
            saved_messages = []

        self._reset_system_message()

        for saved_message in saved_messages:
            self._add_message(
                saved_message["role"],
                saved_message["content"],
            )

        for saved_message in reversed(saved_messages):
            if saved_message["role"] == "assistant":
                self.state.last_assistant_message = saved_message["content"]
            elif saved_message["role"] == "user":
                self.state.last_user_message = saved_message["content"]
                self._update_state(saved_message["content"])
                break

        self._update_follow_up_state(self.state.last_assistant_message)
        self._update_system_context(None)

    # ========================================================
    # SYSTEM MESSAGE
    # ========================================================

    def _reset_system_message(
        self,
        memory: Optional[Dict[str, Any]] = None
    ):

        memory_text = self._format_memory(
            memory
        )

        system_message = (
            SPIDY_PERSONALITY
            + "\n\n"
            + "CURRENT MEMORY:\n"
            + memory_text
            + "\n\n"
            + self._state_context()
        )

        self.messages = [
            {
                "role": "system",
                "content": system_message
            }
        ]

    # ========================================================
    # MEMORY FORMAT
    # ========================================================

    @staticmethod
    def _format_memory(
        memory: Optional[Dict[str, Any]]
    ) -> str:

        if not memory:

            return "No saved memory is currently available."

        try:

            if not isinstance(memory, dict):
                return str(memory)

            compact_memory = {}
            if memory.get("user_name"):
                compact_memory["user_name"] = memory["user_name"]
            for collection in ("preferences", "facts"):
                values = memory.get(collection)
                if isinstance(values, dict) and values:
                    compact_memory[collection] = dict(
                        list(values.items())[-40:]
                    )

            return json.dumps(
                compact_memory,
                ensure_ascii=False,
                indent=2,
                default=str
            )

        except Exception:

            return str(memory)

    # ========================================================
    # STATE CONTEXT
    # ========================================================

    def _state_context(self) -> str:

        return f"""
CURRENT CONVERSATION STATE:

Mode:
{self.state.mode}

Current topic:
{self.state.current_topic or "unknown"}

Emotional context:
{self.state.emotional_context}

Previous user message:
{self.state.last_user_message or "none"}

Previous Spidy response:
{self.state.last_assistant_message or "none"}

Pending question:
{self.state.pending_question or "none"}
"""

    # ========================================================
    # UPDATE SYSTEM CONTEXT
    # ========================================================

    def _update_system_context(
        self,
        memory: Optional[Dict[str, Any]],
        relevant_history: Optional[List[Dict[str, Any]]] = None,
    ):

        if not self.messages:

            self._reset_system_message(
                memory
            )

            return

        memory_text = self._format_memory(
            memory
        )

        history_text = ""
        if relevant_history:
            excerpts = []
            for item in relevant_history:
                role = "Nishant" if item.get("role") == "user" else "Spidy"
                content = str(item.get("content", "")).strip()
                if len(content) > 700:
                    content = content[:697].rstrip() + "..."
                date = str(item.get("created_at", ""))[:16].replace("T", " ")
                excerpts.append(f"[{date}] {role}: {content}")
            history_text = (
                "\n\nRELEVANT EXCERPTS FROM EARLIER CONVERSATIONS:\n"
                + "\n".join(excerpts)
                + "\nUse these saved excerpts only when they clearly match the current topic."
            )

        self.messages[0][
            "content"
        ] = (
            SPIDY_PERSONALITY
            + "\n\n"
            + "CURRENT MEMORY:\n"
            + memory_text
            + "\n\n"
            + self._state_context()
            + history_text
        )

    # ========================================================
    # BASIC INTENT DETECTION
    # ========================================================

    @staticmethod
    def detect_intent(
        text: str
    ) -> str:

        text_lower = text.lower().strip()

        advice_patterns = (

            "what should i do",

            "what do i do",

            "kya karu",

            "kya karna chahiye",

            "mujhe kya karna chahiye",

            "kya karna hai",

            "how should i",

            "how can i fix",

            "help me solve",

            "give me advice",

            "advice do"
        )

        if any(
            pattern in text_lower
            for pattern in advice_patterns
        ):

            return "advice"

        technical_patterns = (

            "python",

            "code",

            "coding",

            "program",

            "function",

            "class",

            "database",

            "dbms",

            "html",

            "css",

            "github",

            "git",

            "api",

            "bug",

            "error",

            "debug"
        )

        if any(
            pattern in text_lower
            for pattern in technical_patterns
        ):

            return "technical"

        question_words = (

            "what",

            "why",

            "how",

            "when",

            "where",

            "which",

            "who",

            "kya",

            "kyu",

            "kaise",

            "kab",

            "kahan"
        )

        if (
            text_lower.endswith("?")
            or text_lower.startswith(
                question_words
            )
        ):

            return "question"

        emotional_patterns = (

            "sad",

            "upset",

            "lonely",

            "alone",

            "hurt",

            "depressed",

            "stressed",

            "stress",

            "tension",

            "worried",

            "anxious",

            "angry",

            "frustrated",

            "disappointed",

            "mood off",

            "bura lag",

            "akela",

            "dukhi",

            "pareshan",

            "tension hai",

            "mann nahi"
        )

        if any(
            pattern in text_lower
            for pattern in emotional_patterns
        ):

            return "emotional"

        return "conversation"

    # ========================================================
    # EMOTIONAL CONTEXT
    # ========================================================

    @staticmethod
    def detect_emotional_context(
        text: str
    ) -> str:

        text_lower = text.lower()

        scores = {

            "sadness": 0,

            "stress": 0,

            "anger": 0,

            "worry": 0,

            "loneliness": 0,

            "happiness": 0,

            "excitement": 0,

            "frustration": 0,

            "confusion": 0
        }

        keywords = {

            "sadness": (
                "sad",
                "dukhi",
                "rona",
                "ro raha",
                "hurt",
                "bura lag",
                "mood off"
            ),

            "stress": (
                "stress",
                "stressed",
                "tension",
                "pressure",
                "thak gaya"
            ),

            "anger": (
                "angry",
                "gussa",
                "irritated",
                "irritating",
                "rage"
            ),

            "worry": (
                "worried",
                "worry",
                "dar",
                "darr",
                "anxious",
                "fikar"
            ),

            "loneliness": (
                "lonely",
                "alone",
                "akela",
                "kisi se baat nahi"
            ),

            "happiness": (
                "happy",
                "khush",
                "awesome",
                "amazing",
                "mast",
                "great"
            ),

            "excitement": (
                "excited",
                "exciting",
                "can't wait",
                "bahut excited"
            ),

            "frustration": (
                "frustrated",
                "fed up",
                "pareshan",
                "annoyed",
                "irritated"
            ),

            "confusion": (
                "confused",
                "samajh nahi",
                "pata nahi",
                "confusion"
            )
        }

        for emotion, words in keywords.items():

            for word in words:

                if word in text_lower:

                    scores[emotion] += 1

        strongest = max(
            scores,
            key=scores.get
        )

        if scores[strongest] == 0:

            return "neutral"

        return strongest

    # ========================================================
    # TOPIC EXTRACTION
    # ========================================================

    @staticmethod
    def detect_topic(
        text: str
    ) -> str:

        text_lower = text.lower()

        topics = {

            "college": (
                "college",
                "class",
                "teacher",
                "professor",
                "exam",
                "semester"
            ),

            "career": (
                "job",
                "career",
                "internship",
                "resume",
                "interview",
                "placement"
            ),

            "programming": (
                "python",
                "coding",
                "program",
                "code",
                "github",
                "project"
            ),

            "relationships": (
                "person",
                "friend",
                "crush",
                "love",
                "relationship",
                "baat karna"
            ),

            "personal": (
                "life",
                "mood",
                "feeling",
                "feel",
                "mann"
            )
        }

        for topic, words in topics.items():

            if any(
                word in text_lower
                for word in words
            ):

                return topic

        return ""

    # ========================================================
    # STATE UPDATE
    # ========================================================

    def _update_state(
        self,
        user_text: str
    ):

        intent = self.detect_intent(
            user_text
        )

        emotion = self.detect_emotional_context(
            user_text
        )

        topic = self.detect_topic(
            user_text
        )

        self.state.mode = intent

        if emotion != "neutral":

            self.state.emotional_context = (
                emotion
            )

        if topic:

            self.state.current_topic = (
                topic
            )

        self.state.last_user_message = (
            user_text
        )

    # ========================================================
    # ADD MESSAGE
    # ========================================================

    def _add_message(
        self,
        role: str,
        content: str
    ):

        self.messages.append(
            {
                "role": role,
                "content": content
            }
        )

        # Keep system message + recent conversation.
        if len(self.messages) > (
            MAX_CONVERSATION_MESSAGES + 1
        ):

            self.messages = (
                [self.messages[0]]
                + self.messages[
                    -(MAX_CONVERSATION_MESSAGES):
                ]
            )

    # ========================================================
    # RESPONSE CLEANING
    # ========================================================

    @staticmethod
    def _clean_response(
        response: str
    ) -> str:

        response = str(
            response
        ).strip()

        # Remove accidental role prefixes.
        response = re.sub(
            r"^(?:Spidy|Assistant)\s*:\s*",
            "",
            response,
            flags=re.IGNORECASE
        ).strip()

        return response

    @staticmethod
    def _has_devanagari(response: str) -> bool:
        return bool(re.search(r"[\u0900-\u097F]", str(response or "")))

    def _rewrite_response_language(self, response: str) -> str:
        """Correct any Hindi-script draft into English or Roman Hinglish."""
        rewritten = ollama.chat(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Rewrite the supplied answer using English or Roman-script "
                        "Hinglish only. Never use Devanagari or pure Hindi. Preserve "
                        "the meaning and factual details. Return only the rewritten answer."
                    ),
                },
                {"role": "user", "content": str(response or "")},
            ],
            options={"temperature": 0.2, "num_predict": MAX_OUTPUT_TOKENS},
        )
        return self._clean_response(self._extract_answer(rewritten))

    # ========================================================
    # MAIN RESPONSE
    # ========================================================

    def respond(
        self,
        user_text: str,
        memory: Optional[Dict[str, Any]] = None
    ) -> str:

        user_text = str(
            user_text
        ).strip()

        if not user_text:

            return (
                "Kuch bolo Nishant."
            )

        with self.lock:

            self._update_state(
                user_text
            )

            try:
                relevant_history = search_relevant_history(
                    user_text,
                    self.session_id,
                    limit=3,
                )
            except Exception as error:
                print("[HISTORY SEARCH ERROR]", error)
                relevant_history = []

            self._update_system_context(
                memory,
                relevant_history,
            )

            self._add_message(
                "user",
                "Reply in English or Roman-script Hinglish only. Never use "
                "Devanagari.\n\nUser message:\n" + user_text
            )

            try:

                response = ollama.chat(

                    model=self.model,

                    messages=self.messages,

                    options={

                        "temperature":
                            TEMPERATURE,

                        "num_predict":
                            MAX_OUTPUT_TOKENS
                    }
                )

                answer = self._extract_answer(
                    response
                )

                answer = self._clean_response(
                    answer
                )

                if self._has_devanagari(answer):
                    try:
                        answer = self._rewrite_response_language(answer)
                    except Exception as language_error:
                        print("[LANGUAGE REWRITE ERROR]", language_error)
                    if self._has_devanagari(answer):
                        answer = (
                            "I can answer only in English or Roman Hinglish. "
                            "Please ask me again."
                        )

                if not answer:

                    answer = (
                        "Ek second... mujhe response "
                        "generate karne mein problem hui."
                    )

                self._add_message(
                    "assistant",
                    answer
                )

                self.state.last_assistant_message = (
                    answer
                )

                self._update_follow_up_state(
                    answer
                )

                try:
                    self.session_id = save_exchange(
                        self.session_id,
                        user_text,
                        answer,
                    )
                except Exception as error:
                    print("[HISTORY SAVE ERROR]", error)

                return answer

            except Exception as error:

                print(
                    "[SPIDY BRAIN ERROR]",
                    error
                )

                # Remove user message if Ollama failed,
                # so the failed request does not corrupt
                # the conversation state.
                if (
                    self.messages
                    and self.messages[-1].get(
                        "role"
                    ) == "user"
                ):

                    self.messages.pop()

                return (
                    "Ollama se connection nahi ho pa raha. "
                    "Check karo ki Ollama running hai aur "
                    f"'{self.model}' model installed hai."
                )

    # ========================================================
    # RESPONSE EXTRACTION
    # ========================================================

    @staticmethod
    def _extract_answer(
        response: Any
    ) -> str:

        if response is None:

            return ""

        # Dictionary response
        if isinstance(
            response,
            dict
        ):

            message = response.get(
                "message",
                {}
            )

            if isinstance(
                message,
                dict
            ):

                return str(
                    message.get(
                        "content",
                        ""
                    )
                ).strip()

        # Ollama object response
        try:

            message = response.message

            content = message.content

            return str(
                content
            ).strip()

        except Exception:

            pass

        return ""

    # ========================================================
    # FOLLOW-UP STATE
    # ========================================================

    def _update_follow_up_state(
        self,
        answer: str
    ):

        if not answer:

            return

        # Detect whether Spidy ended with a question.
        question_match = re.search(
            r"[^.!?]*\?\s*$",
            answer
        )

        if question_match:

            self.state.pending_question = (
                question_match.group(
                    0
                ).strip()
            )

        else:

            self.state.pending_question = ""

    # ========================================================
    # CLEAR CONVERSATION
    # ========================================================

    def clear_conversation(self):

        self.state = ConversationState()

        try:
            self.session_id = start_new_session(self.session_id)
        except Exception as error:
            print("[HISTORY RESET ERROR]", error)

        self._reset_system_message()

    # ========================================================
    # GET HISTORY
    # ========================================================

    def get_history(
        self
    ) -> List[Dict[str, str]]:

        return list(
            self.messages[1:]
        )

    # ========================================================
    # GET STATE
    # ========================================================

    def get_state(self) -> Dict[str, Any]:

        return {

            "mode":
                self.state.mode,

            "topic":
                self.state.current_topic,

            "emotion":
                self.state.emotional_context,

            "last_user_message":
                self.state.last_user_message,

            "last_assistant_message":
                self.state.last_assistant_message,

            "pending_question":
                self.state.pending_question,

            "session_id":
                self.session_id,

            "messages_in_context":
                max(0, len(self.messages) - 1),
        }


# ============================================================
# SINGLE SPIDY BRAIN INSTANCE
# ============================================================

spidy_brain = SpidyBrain(
    model=DEFAULT_MODEL
)


# ============================================================
# SIMPLE PUBLIC API
# ============================================================

def ask_spidy(
    user_text: str,
    memory: Optional[Dict[str, Any]] = None
) -> str:

    return spidy_brain.respond(
        user_text,
        memory
    )


def clear_spidy_conversation():

    spidy_brain.clear_conversation()


def get_spidy_state():

    return spidy_brain.get_state()


def get_spidy_history():
    """Return recent messages from the active persistent conversation."""
    return get_current_conversation(limit=100)


def search_spidy_history(query: str, limit: int = 5):
    """Search saved conversations and return matching excerpts."""
    return search_conversation_history(query, limit=limit)


def clear_spidy_history():
    """Delete every saved conversation and start with a clean chat."""
    with spidy_brain.lock:
        new_session_id = _clear_all_history()
        spidy_brain.session_id = new_session_id
        spidy_brain.state = ConversationState()
        spidy_brain._reset_system_message()
        return new_session_id


# ============================================================
# STANDALONE TEST
# ============================================================

if __name__ == "__main__":

    print("=" * 60)

    print(
        "SPIDY BRAIN TEST"
    )

    print("=" * 60)

    print(
        "Model:",
        DEFAULT_MODEL
    )

    print(
        "Type 'exit' to stop."
    )

    print("=" * 60)

    while True:

        try:

            user_input = input(
                "\nYou: "
            ).strip()

        except (
            KeyboardInterrupt,
            EOFError
        ):

            print(
                "\nExiting..."
            )

            break

        if user_input.lower() in {
            "exit",
            "quit"
        }:

            print(
                "Spidy: Goodbye Nishant."
            )

            break

        answer = ask_spidy(
            user_input
        )

        print(
            "\nSpidy:",
            answer
        )

        print(
            "\n[STATE]",
            get_spidy_state()
        )
