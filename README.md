# SPIDY AI — Multimodal Personal Desktop AI Assistant

**Project Name:** Globex
**Developed by:** Nishant Sharma

Spidy AI is a Python-based personal desktop assistant designed to provide natural conversations, voice interaction, emotion analysis, memory management, computer vision and interactive desktop experiences.

The project combines locally running AI models with Python-based modules to create an extensible personal assistant.

## Project Overview

Traditional desktop assistants often provide limited interaction and lack integration between conversational AI, voice, memory and visual interaction.

Spidy aims to bring these capabilities together in one desktop application, allowing users to communicate naturally and interact with different assistant features through a graphical interface.

## Key Features

### 1. AI Conversations
- Natural-language conversations using Ollama.
- Llama 3.2 as the default conversational model.
- Conversation history and contextual continuity.
- English, Hindi and Hinglish understanding.

### 2. Emotion Detection
- Text-based emotion analysis.
- Detects supported emotional categories.
- Provides feeling, intensity and confidence information.
- Generates suggested responses and guidance.
- Includes emotion-related visual elements.

### 3. Voice Interaction
- Speech recognition for voice input.
- Text-to-speech output.
- Voice selection and microphone configuration.
- Voice interruption support.

### 4. Memory Management
- Stores supported user preferences and facts.
- Conversation history management.
- Relevant conversation retrieval.
- Memory search and management functionality.

### 5. Computer Vision
- Camera-based visual interaction.
- Face detection and optional face recognition.
- Visual analysis capabilities.

### 6. Gesture Recognition
- Hand tracking using MediaPipe.
- Gesture-based interaction.
- Camera-based hand tracking support.

### 7. Desktop System Monitoring
- CPU usage monitoring.
- RAM usage monitoring.
- System information display.

### 8. Solar Hologram Battle Mode
- Interactive fullscreen 2.5D battle environment.
- Animated characters and visual effects.
- Camera-based gesture interaction.
- Mouse and keyboard controls.

## System Architecture

```text
                 SPIDY AI
                    |
             Tkinter GUI
                    |
               Main Controller
                    |
       +------------+------------+
       |            |            |
    AI Brain    Voice Engine  Emotion Engine
       |            |            |
     Ollama     Speech Input   Text Analysis
   Llama 3.2    and Output
       |
 Conversation Store

       Additional Modules
       - Memory Management
       - Computer Vision
       - Face Recognition
       - Gesture Recognition
       - CPU/RAM Monitoring
       - Solar Hologram
```

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Core development |
| Tkinter | Desktop GUI |
| Ollama | Local AI runtime |
| Llama 3.2 | Conversational AI |
| OpenCV | Computer vision |
| MediaPipe | Hand tracking |
| NumPy | Numerical operations |
| Pillow | Image processing |
| SpeechRecognition | Voice input |
| PyAudio | Audio input |
| PyAutoGUI | Desktop interaction |
| psutil | System monitoring |

## Project Structure

```text
Globex/
│
├── main.py
├── gui.py
├── spidy_brain.py
├── emotion_engine.py
├── voice_engine.py
├── memory_manager.py
├── conversation_store.py
├── face_identity.py
├── spidy_face_recognition.py
├── gesture_control.py
├── hologram_gestures.py
├── solar_hologram.py
├── vision.py
│
├── face_detection_model/
├── requirements.txt
├── README.md
│
└── Project Assets/
```

## Installation Guide

### 1. Clone the repository

```powershell
git clone https://github.com/NishantSharma0007/spidy-ai-assistant.git
cd spidy-ai-assistant
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Install Ollama

Download and install Ollama from:

https://ollama.com/

Pull the required model:

```powershell
ollama pull llama3.2
```

For visual analysis, install the additional model if required by your configuration:

```powershell
ollama pull qwen2.5vl:3b
```

## How to Run

Start the graphical desktop application:

```powershell
python gui.py
```

The application uses the configured Ollama service and installed dependencies.

## Privacy and Security

- Local AI inference is supported through Ollama.
- Personal memory and conversation data are stored locally.
- Personal face images and voice settings are not included in the repository.
- Users should keep personal data and configuration files private.
- Camera and microphone features require appropriate device permissions.

## Future Scope

- Improved emotion recognition using trained machine-learning models.
- More advanced contextual memory.
- Enhanced multilingual voice interaction.
- Improved computer vision and gesture control.
- Additional desktop automation capabilities.
- Better cross-platform compatibility.

## Project Status

Spidy AI is an actively developed project. Feature availability may depend on installed models, hardware, permissions and system configuration.

## Author

**Nishant Sharma**

B.Tech — Artificial Intelligence and Machine Learning

GitHub: https://github.com/NishantSharma0007

Repository: https://github.com/NishantSharma0007/spidy-ai-assistant

---

*SPIDY AI — Your Personal Intelligent Desktop Assistant.*