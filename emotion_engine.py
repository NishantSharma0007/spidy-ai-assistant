# emotion_engine.py
# ============================================================
# SPIDY AI - EMOTION ENGINE
# Version: 1.0
#
# Purpose:
#   Understand expressed emotions from text and generate:
#       - Emotion
#       - Feeling
#       - Intensity
#       - Confidence
#       - Suggested response
#       - Guidance
#       - Sticker
#       - Image mood
#
# This module is intentionally independent from main.py/gui.py.
# ============================================================

import re
from datetime import datetime


class EmotionEngine:
    """
    Spidy's basic emotion intelligence engine.

    It analyzes expressed text and returns structured
    emotion information.
    """

    def __init__(self):
        self.emotions = {
            "happy": {
                "feelings": [
                    "joy",
                    "happiness",
                    "excitement",
                    "satisfaction",
                ],
                "keywords": [
                    "happy",
                    "happiness",
                    "khush",
                    "khushi",
                    "excited",
                    "exciting",
                    "great",
                    "awesome",
                    "amazing",
                    "wonderful",
                    "glad",
                    "celebrate",
                    "celebration",
                    "success",
                    "won",
                    "win",
                    "completed",
                    "complete",
                    "finally",
                    "mast",
                    "maza",
                    "acha",
                    "accha",
                    "achha",
                ],
                "stickers": ["😊", "😄", "🎉", "🥳", "❤️"],
            },

            "sad": {
                "feelings": [
                    "sadness",
                    "loneliness",
                    "disappointment",
                    "hurt",
                ],
                "keywords": [
                    "sad",
                    "sadness",
                    "dukhi",
                    "dukh",
                    "udaas",
                    "udas",
                    "lonely",
                    "alone",
                    "akela",
                    "akeli",
                    "cry",
                    "crying",
                    "rona",
                    "ro",
                    "hurt",
                    "pain",
                    "dard",
                    "disappointed",
                    "disappointment",
                    "miss",
                    "missing",
                    "yaad",
                    "broken",
                    "heartbroken",
                ],
                "stickers": ["😔", "🥺", "🫂", "💙", "😢"],
            },

            "angry": {
                "feelings": [
                    "anger",
                    "frustration",
                    "irritation",
                    "annoyance",
                ],
                "keywords": [
                    "angry",
                    "anger",
                    "gussa",
                    "gusse",
                    "gussa aa",
                    "frustrated",
                    "frustration",
                    "irritated",
                    "irritation",
                    "annoyed",
                    "annoying",
                    "hate",
                    "nafrat",
                    "pagal",
                    "bakwas",
                ],
                "stickers": ["😡", "😤", "🤬", "💢", "🧘"],
            },

            "fear": {
                "feelings": [
                    "fear",
                    "anxiety",
                    "worry",
                    "nervousness",
                ],
                "keywords": [
                    "afraid",
                    "fear",
                    "scared",
                    "dar",
                    "darr",
                    "dara",
                    "ghabra",
                    "ghabrahat",
                    "nervous",
                    "nervousness",
                    "anxiety",
                    "anxious",
                    "worried",
                    "worry",
                    "tension",
                    "tensed",
                    "panic",
                    "danger",
                ],
                "stickers": ["😨", "😰", "🫂", "🧘", "💙"],
            },

            "stressed": {
                "feelings": [
                    "stress",
                    "pressure",
                    "overthinking",
                    "mental fatigue",
                ],
                "keywords": [
                    "stress",
                    "stressed",
                    "pressure",
                    "load",
                    "overthinking",
                    "overthink",
                    "thak",
                    "thaka",
                    "thaki",
                    "tired",
                    "exhausted",
                    "exhaustion",
                    "burden",
                    "problem",
                    "problems",
                    "assignment",
                    "exam",
                    "exams",
                    "deadline",
                ],
                "stickers": ["😣", "😩", "🧘", "💙", "🫂"],
            },

            "confused": {
                "feelings": [
                    "confusion",
                    "uncertainty",
                    "doubt",
                ],
                "keywords": [
                    "confused",
                    "confusion",
                    "confuse",
                    "samajh nahi",
                    "samajh nhi",
                    "pata nahi",
                    "dont know",
                    "don't know",
                    "not understand",
                    "understand nahi",
                    "doubt",
                    "doubt hai",
                    "unclear",
                    "what",
                    "why",
                    "how",
                ],
                "stickers": ["🤔", "😕", "❓", "🧐"],
            },

            "excited": {
                "feelings": [
                    "excitement",
                    "anticipation",
                    "enthusiasm",
                ],
                "keywords": [
                    "excited",
                    "exciting",
                    "super excited",
                    "can't wait",
                    "cant wait",
                    "waiting",
                    "finally",
                    "wow",
                    "woohoo",
                    "let's go",
                    "lets go",
                    "hyped",
                    "hype",
                ],
                "stickers": ["🤩", "🔥", "🎉", "🚀", "🥳"],
            },

            "love": {
                "feelings": [
                    "love",
                    "affection",
                    "care",
                    "attachment",
                ],
                "keywords": [
                    "love",
                    "loved",
                    "loving",
                    "pyaar",
                    "pyar",
                    "mohabbat",
                    "care",
                    "caring",
                    "affection",
                    "dear",
                    "special",
                    "important",
                ],
                "stickers": ["❤️", "🥰", "😍", "🫶", "💖"],
            },

            "neutral": {
                "feelings": [
                    "neutral",
                    "normal",
                    "calm",
                ],
                "keywords": [],
                "stickers": ["🙂", "👍"],
            },
        }

        self.intensity_words = {
            "low": [
                "little",
                "slightly",
                "thoda",
                "thodi",
                "maybe",
                "perhaps",
                "normal",
            ],
            "medium": [
                "quite",
                "pretty",
                "kaafi",
                "kafi",
                "really",
                "bahut",
                "very",
            ],
            "high": [
                "extremely",
                "extreme",
                "too much",
                "bahut zyada",
                "bohot zyada",
                "bilkul",
                "completely",
                "totally",
                "severely",
                "strongly",
            ],
        }

        self.negative_words = [
            "not",
            "no",
            "never",
            "nahi",
            "nhi",
            "mat",
            "don't",
            "dont",
            "can't",
            "cant",
        ]

    # --------------------------------------------------------
    # TEXT CLEANING
    # --------------------------------------------------------

    def clean_text(self, text):
        """
        Clean user text before analysis.
        """

        if not isinstance(text, str):
            return ""

        text = text.lower().strip()

        text = re.sub(r"\s+", " ", text)

        return text

    # --------------------------------------------------------
    # KEYWORD MATCHING
    # --------------------------------------------------------

    def _keyword_score(self, text, keyword):
        """
        Give a score for a keyword match.

        Longer phrases receive slightly higher priority.
        """

        if not keyword:
            return 0

        if keyword in text:
            return max(1, len(keyword.split()))

        return 0

    def _calculate_emotion_scores(self, text):
        """
        Calculate score for every emotion.
        """

        scores = {}

        for emotion, data in self.emotions.items():

            score = 0

            for keyword in data["keywords"]:
                score += self._keyword_score(text, keyword)

            scores[emotion] = score

        return scores

    # --------------------------------------------------------
    # INTENSITY
    # --------------------------------------------------------

    def detect_intensity(self, text, emotion_score=0):
        """
        Detect emotional intensity.

        Returns:
            low / medium / high
        """

        high_count = 0
        medium_count = 0
        low_count = 0

        for word in self.intensity_words["high"]:
            if word in text:
                high_count += 1

        for word in self.intensity_words["medium"]:
            if word in text:
                medium_count += 1

        for word in self.intensity_words["low"]:
            if word in text:
                low_count += 1

        if high_count > 0:
            return "high"

        if medium_count > 0:
            return "medium"

        if emotion_score >= 4:
            return "medium"

        if low_count > 0:
            return "low"

        return "medium"

    # --------------------------------------------------------
    # FEELING
    # --------------------------------------------------------

    def detect_feeling(self, emotion, text):
        """
        Select a more specific feeling from the detected emotion.
        """

        text = self.clean_text(text)

        if emotion == "sad":

            if any(word in text for word in [
                "alone",
                "lonely",
                "akela",
                "akeli",
                "loneliness",
            ]):
                return "loneliness"

            if any(word in text for word in [
                "miss",
                "missing",
                "yaad",
            ]):
                return "missing someone"

            if any(word in text for word in [
                "hurt",
                "pain",
                "dard",
                "broken",
            ]):
                return "hurt"

            return "sadness"

        if emotion == "angry":

            if any(word in text for word in [
                "frustrated",
                "frustration",
            ]):
                return "frustration"

            if any(word in text for word in [
                "annoyed",
                "irritated",
            ]):
                return "irritation"

            return "anger"

        if emotion == "fear":

            if any(word in text for word in [
                "tension",
                "tensed",
                "worried",
                "worry",
            ]):
                return "worry"

            if any(word in text for word in [
                "anxiety",
                "anxious",
            ]):
                return "anxiety"

            return "fear"

        if emotion == "stressed":

            if any(word in text for word in [
                "overthinking",
                "overthink",
            ]):
                return "overthinking"

            if any(word in text for word in [
                "exam",
                "exams",
                "assignment",
                "deadline",
            ]):
                return "academic pressure"

            return "stress"

        if emotion == "happy":
            return "happiness"

        if emotion == "excited":
            return "excitement"

        if emotion == "confused":
            return "confusion"

        if emotion == "love":
            return "affection"

        return "calm"

    # --------------------------------------------------------
    # CONFIDENCE
    # --------------------------------------------------------

    def calculate_confidence(self, score, total_score):
        """
        Calculate a simple confidence value.
        """

        if total_score <= 0:
            return 0.35

        confidence = score / total_score

        # Keep confidence between 0.35 and 0.98
        confidence = max(0.35, min(0.98, confidence))

        return round(confidence, 2)

    # --------------------------------------------------------
    # RESPONSE
    # --------------------------------------------------------

    def generate_response(self, emotion, feeling, intensity):
        """
        Generate a basic supportive response.
        """

        if emotion == "happy":
            return (
                "That's great! 😊 It sounds like you're feeling positive. "
                "Enjoy this moment and keep that energy going."
            )

        if emotion == "sad":
            return (
                "It sounds like you're going through a difficult moment. "
                "I'm here to listen. You don't have to handle everything alone."
            )

        if emotion == "angry":
            return (
                "It sounds like you're really frustrated. "
                "Let's take a small pause before deciding what to do next."
            )

        if emotion == "fear":
            return (
                "It sounds like something is making you worried. "
                "Let's slow things down and handle the situation one step at a time."
            )

        if emotion == "stressed":
            return (
                "You seem to be under some pressure. "
                "Let's break the problem into smaller steps instead of handling everything at once."
            )

        if emotion == "confused":
            return (
                "It sounds like you're unsure about something. "
                "Let's break it down step by step."
            )

        if emotion == "excited":
            return (
                "That's exciting! 🔥 Enjoy the moment and let's make the most of it."
            )

        if emotion == "love":
            return (
                "It sounds like you really care about someone. ❤️ "
                "That's a meaningful feeling."
            )

        return (
            "I'm listening. Tell me a little more about what you're feeling."
        )

    # --------------------------------------------------------
    # GUIDANCE
    # --------------------------------------------------------

    def generate_guidance(self, emotion, feeling, intensity):
        """
        Generate practical guidance.
        """

        if emotion == "sad":
            return (
                "Take some time to express what you're feeling. "
                "If possible, talk to someone you trust."
            )

        if emotion == "angry":
            return (
                "Take a short pause, breathe slowly, and avoid making an "
                "important decision while highly angry."
            )

        if emotion == "fear":
            return (
                "Identify what is causing the fear and separate the problem "
                "into things you can control and things you cannot."
            )

        if emotion == "stressed":
            return (
                "Take a short break, choose one priority, and complete it "
                "before moving to the next task."
            )

        if emotion == "confused":
            return (
                "Write down what you know, what you don't know, and the "
                "single question you need to solve first."
            )

        if emotion == "happy":
            return (
                "Enjoy the positive moment and use the energy for something "
                "meaningful."
            )

        if emotion == "excited":
            return (
                "Use your excitement positively and turn it into action."
            )

        if emotion == "love":
            return (
                "Express your care respectfully and communicate honestly."
            )

        return (
            "Stay aware of your feelings and take the next practical step."
        )

    # --------------------------------------------------------
    # STICKER
    # --------------------------------------------------------

    def choose_sticker(self, emotion):
        """
        Select a suitable sticker/emoji.
        """

        stickers = self.emotions.get(
            emotion,
            self.emotions["neutral"]
        )["stickers"]

        return stickers[0]

    # --------------------------------------------------------
    # IMAGE MOOD
    # --------------------------------------------------------

    def get_image_mood(self, emotion, feeling):
        """
        Return a description that can later be passed to
        an image-generation system.
        """

        image_moods = {
            "happy": "bright, joyful, colorful, positive atmosphere",
            "sad": "calm, emotional, soft blue atmosphere",
            "angry": "dramatic, intense atmosphere with controlled energy",
            "fear": "dark but safe, mysterious atmosphere",
            "stressed": "calm environment, peaceful colors, relaxing atmosphere",
            "confused": "thoughtful atmosphere with symbolic question elements",
            "excited": "energetic, vibrant, dynamic atmosphere",
            "love": "warm, soft, romantic and caring atmosphere",
            "neutral": "balanced, clean and peaceful atmosphere",
        }

        return image_moods.get(
            emotion,
            image_moods["neutral"]
        )

    # --------------------------------------------------------
    # MAIN ANALYSIS
    # --------------------------------------------------------

    def analyze(self, text):
        """
        Main emotion analysis function.

        Returns a dictionary containing complete emotion data.
        """

        original_text = text

        text = self.clean_text(text)

        if not text:
            return {
                "success": False,
                "message": "No text provided.",
            }

        scores = self._calculate_emotion_scores(text)

        # Remove neutral from competition initially.
        non_neutral_scores = {
            emotion: score
            for emotion, score in scores.items()
            if emotion != "neutral"
        }

        best_emotion = max(
            non_neutral_scores,
            key=non_neutral_scores.get
        )

        best_score = non_neutral_scores[best_emotion]

        total_score = sum(non_neutral_scores.values())

        # No meaningful emotion found.
        if best_score <= 0:
            emotion = "neutral"
            confidence = 0.35
        else:
            emotion = best_emotion
            confidence = self.calculate_confidence(
                best_score,
                total_score
            )

        feeling = self.detect_feeling(
            emotion,
            text
        )

        intensity = self.detect_intensity(
            text,
            best_score
        )

        response = self.generate_response(
            emotion,
            feeling,
            intensity
        )

        guidance = self.generate_guidance(
            emotion,
            feeling,
            intensity
        )

        sticker = self.choose_sticker(
            emotion
        )

        image_mood = self.get_image_mood(
            emotion,
            feeling
        )

        return {
            "success": True,
            "timestamp": datetime.now().isoformat(
                timespec="seconds"
            ),

            "input": original_text,

            "emotion": emotion,
            "feeling": feeling,
            "intensity": intensity,
            "confidence": confidence,

            "sticker": sticker,

            "response": response,
            "guidance": guidance,

            "image_mood": image_mood,

            "emotion_scores": scores,
        }

    # --------------------------------------------------------
    # PRETTY OUTPUT
    # --------------------------------------------------------

    def print_analysis(self, result):
        """
        Print emotion result in a readable format.
        """

        if not result.get("success"):
            print("\n[EMOTION ERROR]")
            print(result.get("message"))
            return

        print("\n" + "=" * 60)
        print("SPIDY EMOTION ANALYSIS")
        print("=" * 60)

        print(f"Input       : {result['input']}")
        print(f"Emotion     : {result['emotion']}")
        print(f"Feeling     : {result['feeling']}")
        print(f"Intensity   : {result['intensity']}")
        print(f"Confidence  : {result['confidence']}")
        print(f"Sticker     : {result['sticker']}")

        print("\nSuggested Response:")
        print(result["response"])

        print("\nGuidance:")
        print(result["guidance"])

        print("\nImage Mood:")
        print(result["image_mood"])

        print("\nEmotion Scores:")
        for emotion, score in result["emotion_scores"].items():
            print(f"  {emotion:<10} : {score}")

        print("=" * 60)


# ============================================================
# GLOBAL ENGINE
# ============================================================

emotion_engine = EmotionEngine()


# ============================================================
# EASY FUNCTION FOR OTHER SPIDY FILES
# ============================================================

def analyze_emotion(text):
    """
    Simple function that other Spidy files can import.

    Example:

        from emotion_engine import analyze_emotion

        result = analyze_emotion("I am feeling very sad today.")
    """

    return emotion_engine.analyze(text)


# ============================================================
# STANDALONE TEST
# ============================================================

def run_tests():
    """
    Test several different emotions.
    """

    test_messages = [
        "I am very happy today because my project is complete.",
        "Mujhe aaj bahut akela feel ho raha hai.",
        "Mujhe bahut gussa aa raha hai.",
        "I am worried about my exam.",
        "Mera exam ka bahut stress hai.",
        "I don't understand this question.",
        "I am super excited about my new project.",
        "Mujhe usse bahut pyaar hai.",
        "Today is a normal day.",
    ]

    print("\n")
    print("=" * 60)
    print("SPIDY EMOTION ENGINE TEST")
    print("=" * 60)

    for message in test_messages:

        result = emotion_engine.analyze(message)

        emotion_engine.print_analysis(result)


# ============================================================
# INTERACTIVE MODE
# ============================================================

def interactive_mode():
    """
    Allows you to manually test emotions.
    """

    print("\n")
    print("=" * 60)
    print("SPIDY EMOTION ENGINE")
    print("=" * 60)

    print("Type a sentence to analyze its emotion.")
    print("Type 'exit' to close.\n")

    while True:

        try:
            user_text = input("You: ").strip()

        except (KeyboardInterrupt, EOFError):
            print("\nExiting Emotion Engine.")
            break

        if user_text.lower() == "exit":
            print("Emotion Engine stopped.")
            break

        result = emotion_engine.analyze(
            user_text
        )

        emotion_engine.print_analysis(
            result
        )


# ============================================================
# PROGRAM ENTRY POINT
# ============================================================

if __name__ == "__main__":

    run_tests()

    print("\n")
    print("Interactive Emotion Mode")
    print("-" * 60)

    interactive_mode()