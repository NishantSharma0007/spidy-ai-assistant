# Spidy AI Assistant | Globex

Spidy is a Python-based AI assistant developed as the Globex project. It combines local AI models, computer vision, voice interaction, memory management and a desktop GUI.

## Features

- AI conversations powered by Ollama
- Voice input using SpeechRecognition
- Windows-based voice output
- Face detection and optional face recognition
- Hand gesture recognition using MediaPipe
- Computer vision
- AI memory management
- Interactive desktop GUI
- System information monitoring

## Technologies

- Python
- OpenCV
- MediaPipe
- NumPy
- Pillow
- Ollama
- SpeechRecognition
- PyAudio
- PyAutoGUI
- Tkinter

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/NishantSharma0007/spidy-ai-assistant.git
cd spidy-ai-assistant
```

### 2. Create virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Install Ollama models

Install Ollama separately, start its service and run:

```powershell
ollama pull llama3.2
ollama pull qwen2.5vl:3b
```

## Run the application

Graphical interface:

```powershell
python gui.py
```

Terminal interface:

```powershell
python main.py
```

## Model Requirements

- Ollama models must be installed separately.
- Gesture Control downloads its MediaPipe hand model automatically.
- Face recognition requires the Caffe face detection model.
- Personal face images and local memory data are not included.

## Privacy

Personal photos, face data, voice settings and local memory files should remain on the user's machine.

## Project Status

Spidy is an actively developed project. Some features require additional models, hardware permissions and Windows-specific configuration.

## Author

Nishant Sharma

B.Tech Artificial Intelligence and Machine Learning

GitHub: https://github.com/NishantSharma0007
