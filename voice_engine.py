"""Offline Windows voice output for Spidy, using installed OneCore speech voices."""
from __future__ import annotations

import base64
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path


VOICE_SETTINGS_FILE = Path(__file__).resolve().with_name("voice_settings.json")
DEFAULT_VOICE_ID = (
    r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_enUS_MarkM"
)
_PS_SCRIPT = (
    Path(os.environ.get("WINDIR", r"C:\Windows"))
    / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
)
_speech_queue = queue.Queue()
_worker_lock = threading.Lock()
_process_lock = threading.RLock()
_stop_event = threading.Event()
_worker_started = False
_active_process = None
_voice_lock = threading.RLock()
_selected_voice_id = DEFAULT_VOICE_ID


def _powershell_path():
    if _PS_SCRIPT.is_file():
        return str(_PS_SCRIPT)
    return shutil.which("powershell.exe") or shutil.which("powershell") or "powershell.exe"


def _encoded_command(script: str) -> str:
    return base64.b64encode(script.encode("utf-16le")).decode("ascii")


def _run_powershell(script: str, timeout: float = 20.0) -> str:
    result = subprocess.run(
        [_powershell_path(), "-NoProfile", "-NonInteractive", "-EncodedCommand", _encoded_command(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        detail = (result.stderr or result.stdout or "Windows speech command failed.").strip()
        raise RuntimeError(detail[-1200:])
    return (result.stdout or "").strip()


def list_voices():
    """Return installed Windows offline voices without initializing pyttsx3."""
    script = r"""
$ErrorActionPreference = 'Stop'
$voiceType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$items = @(
    foreach ($voice in $voiceType::AllVoices) {
        [pscustomobject]@{
            id = [string]$voice.Id
            name = [string]$voice.DisplayName
            language = [string]$voice.Language
            gender = [string]$voice.Gender
        }
    }
)
ConvertTo-Json -InputObject $items -Compress -Depth 3
"""
    output = _run_powershell(script)
    if not output:
        return []
    parsed = json.loads(output)
    if isinstance(parsed, dict):
        parsed = [parsed]
    return [voice for voice in parsed if voice.get("id") and voice.get("name")]


def get_selected_voice():
    with _voice_lock:
        return _selected_voice_id


def set_voice(voice_id):
    """Select and persist an installed voice by its Windows voice ID."""
    global _selected_voice_id
    voice_id = str(voice_id or "").strip()
    if not voice_id:
        return False
    with _voice_lock:
        previous = _selected_voice_id
        _selected_voice_id = voice_id
        try:
            VOICE_SETTINGS_FILE.write_text(
                json.dumps({"voice_id": voice_id}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as error:
            _selected_voice_id = previous
            print(f"[VOICE SETTINGS ERROR] {error}")
            return False
    print(f"[VOICE] Selected voice: {voice_id.rsplit('\\', 1)[-1]}")
    return True


def _load_saved_voice():
    global _selected_voice_id
    try:
        saved = json.loads(VOICE_SETTINGS_FILE.read_text(encoding="utf-8"))
        voice_id = str(saved.get("voice_id", "")).strip()
        if voice_id:
            _selected_voice_id = voice_id
    except (OSError, ValueError, TypeError):
        pass


_load_saved_voice()


def _build_speech_script(text: str, voice_id: str, wave_path: str) -> str:
    text_b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
    voice_b64 = base64.b64encode(voice_id.encode("utf-8")).decode("ascii")
    wave_b64 = base64.b64encode(wave_path.encode("utf-8")).decode("ascii")
    return rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text_b64}'))
$voiceId = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{voice_b64}'))
$wavePath = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{wave_b64}'))
$voiceType = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$synth = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::new()
try {{
    $voice = $voiceType::AllVoices | Where-Object {{ $_.Id -eq $voiceId }} | Select-Object -First 1
    if ($voice) {{ $synth.Voice = $voice }}
    $operation = $synth.SynthesizeTextToStreamAsync($text)
    $asTaskMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object {{
            $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
            $_.GetGenericArguments().Length -eq 1 -and $_.GetParameters().Length -eq 1
        }} | Select-Object -First 1
    $streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
    $task = $asTaskMethod.MakeGenericMethod($streamType).Invoke($null, [object[]]@($operation))
    $task.Wait()
    $stream = $task.Result
    $inputStream = $stream.GetInputStreamAt(0)
    $readStream = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($inputStream)
    $fileStream = [System.IO.File]::Create($wavePath)
    try {{ $readStream.CopyTo($fileStream) }} finally {{ $fileStream.Dispose(); $readStream.Dispose() }}
    $player = [System.Media.SoundPlayer]::new($wavePath)
    try {{ $player.PlaySync() }} finally {{ $player.Dispose() }}
    $stream.Dispose()
}} finally {{ $synth.Dispose(); if (Test-Path -LiteralPath $wavePath) {{ Remove-Item -LiteralPath $wavePath -Force }}}}
"""


def _run_speech(text: str, voice_id: str):
    global _active_process
    file_descriptor, wave_path = tempfile.mkstemp(prefix="spidy_voice_", suffix=".wav")
    os.close(file_descriptor)
    try:
        try:
            os.remove(wave_path)
        except OSError:
            pass
        process = subprocess.Popen(
            [_powershell_path(), "-NoProfile", "-NonInteractive", "-EncodedCommand", _encoded_command(_build_speech_script(text, voice_id, wave_path))],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        with _process_lock:
            _active_process = process
            if _stop_event.is_set():
                process.terminate()
        _stdout, stderr = process.communicate()
        if process.returncode and not _stop_event.is_set():
            print(f"[VOICE ERROR] {(stderr or 'Speech playback failed.').strip()[-1200:]}")
            return False
        elif process.returncode == 0:
            print("[VOICE] Speech finished.")
            return True
        return False
    except Exception as error:
        print(f"[VOICE ERROR] {error}")
        return False
    finally:
        with _process_lock:
            if _active_process is locals().get("process"):
                _active_process = None
        try:
            os.remove(wave_path)
        except OSError:
            pass


def _speech_worker():
    while True:
        item = _speech_queue.get()
        try:
            if item is None:
                return
            text, voice_id, finished_event, result_holder = item
            try:
                if not _stop_event.is_set():
                    succeeded = _run_speech(text, voice_id or get_selected_voice())
                    if result_holder is not None:
                        result_holder["ok"] = result_holder["ok"] and succeeded
                elif result_holder is not None:
                    result_holder["ok"] = False
            finally:
                if finished_event is not None:
                    finished_event.set()
        finally:
            _speech_queue.task_done()


def _ensure_worker():
    global _worker_started
    with _worker_lock:
        if not _worker_started:
            threading.Thread(target=_speech_worker, name="SpidySpeechWorker", daemon=True).start()
            _worker_started = True


def _split_speech_text(text, limit=420):
    """Keep each Windows synthesis request short and preserve whole phrases."""
    remaining = str(text).strip()
    chunks = []
    sentence_marks = ".!?।;:\n"
    while len(remaining) > limit:
        boundary = max(remaining.rfind(mark, 0, limit + 1) for mark in sentence_marks)
        if boundary < limit * 0.45:
            boundary = remaining.rfind(" ", 0, limit + 1)
        if boundary < limit * 0.45:
            boundary = limit
        else:
            boundary += 1
        chunk = remaining[:boundary].strip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[boundary:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def speak(text, wait=False, voice_id=None):
    """Speak text offline. A voice ID can temporarily override the saved voice."""
    if text is None or not str(text).strip():
        return False
    _ensure_worker()
    _stop_event.clear()
    selected_id = str(voice_id or "").strip() or None
    chunks = _split_speech_text(str(text).strip())
    finished_event = threading.Event() if wait else None
    result_holder = {"ok": True} if wait else None
    for index, chunk in enumerate(chunks):
        _speech_queue.put((
            chunk,
            selected_id,
            finished_event if index == len(chunks) - 1 else None,
            result_holder,
        ))
    if finished_event is not None:
        finished_event.wait()
        return bool(result_holder["ok"])
    return True


def test_voice(voice_id=None):
    return speak(
        "Hello Nishant. This is Spidy speaking with the selected voice.",
        wait=True,
        voice_id=voice_id,
    )


def stop_voice():
    """Stop current speech and discard queued replies."""
    global _active_process
    _stop_event.set()
    while True:
        try:
            item = _speech_queue.get_nowait()
        except queue.Empty:
            break
        try:
            if item is not None:
                _text, _voice_id, finished_event, result_holder = item
                if result_holder is not None:
                    result_holder["ok"] = False
                if finished_event is not None:
                    finished_event.set()
        finally:
            _speech_queue.task_done()
    with _process_lock:
        process = _active_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError as error:
                print(f"[VOICE STOP ERROR] {error}")
