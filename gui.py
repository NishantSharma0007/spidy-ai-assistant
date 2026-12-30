
import os
import re
import queue
import threading
import time
import math
import tkinter as tk
from tkinter import messagebox, ttk

import psutil

try:
    from emotion_engine import analyze_emotion
    EMOTION_AVAILABLE = True
    EMOTION_ERROR = ""
except Exception as exc:
    analyze_emotion = None
    EMOTION_AVAILABLE = False
    EMOTION_ERROR = str(exc)


import psutil

try:
    import cv2
except ImportError:
    cv2 = None

try:
    from main import (
        process_command,
        recognize_audio,
        identify_person,
        get_current_identity,
        set_face_control_callback,
        set_conversation_clear_callback,
        get_conversation_history,
        clear_spidy_chat,
        set_vision_enabled,
        analyze_vision_screen,
        test_microphone_input,
        list_microphone_devices,
        get_microphone_device_index,
        set_microphone_device,
        VISION_AVAILABLE,
        VISION_ERROR,
    )
except ImportError as exc:
    raise ImportError(
        "main.py must provide process_command, recognize_audio, "
        "identify_person, get_current_identity, face control and chat history functions."
    ) from exc

try:
    from voice_engine import (
        speak, test_voice, stop_voice,
        list_voices, get_selected_voice, set_voice,
    )
except ImportError as exc:
    raise ImportError(
        "Could not import speak, test_voice and stop_voice from voice_engine.py."
    ) from exc

try:
    from gesture_control import GestureController
    GESTURE_AVAILABLE = True
except Exception:
    GestureController = None
    GESTURE_AVAILABLE = False

try:
    from hologram_gestures import HologramGestureController
    HOLOGRAM_GESTURES_AVAILABLE = True
    HOLOGRAM_GESTURE_ERROR = ""
except Exception as exc:
    HologramGestureController = None
    HOLOGRAM_GESTURES_AVAILABLE = False
    HOLOGRAM_GESTURE_ERROR = f"{type(exc).__name__}: {exc}"

try:
    from solar_hologram import SolarHologramWindow
    SOLAR_HOLOGRAM_AVAILABLE = True
except Exception as exc:
    SolarHologramWindow = None
    SOLAR_HOLOGRAM_AVAILABLE = False
    SOLAR_HOLOGRAM_ERROR = f"{type(exc).__name__}: {exc}"


APP_TITLE = "GLOBEX-AI | SPIDY HOLOGRAPHIC ASSISTANT"

BG = "#020816"
PANEL = "#071321"
PANEL_LIGHT = "#0C2033"
ACCENT = "#52D8FF"
TEXT = "#E7F8FF"
MUTED = "#9AB8C9"
GREEN = "#72F4D6"
RED = "#FF7684"
YELLOW = "#FFD77A"

WAKE_ALIASES = ("spidy", "spidey", "spider", "speedy")


class SpidyGUI:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.window_width = min(1900, max(1500, self.root.winfo_screenwidth() - 20))
        self.root.geometry(f"{self.window_width}x980")
        self.root.minsize(1500, 980)
        self.root.configure(bg=BG)

        self.chat_x = 990
        right_column_width = self.window_width - self.chat_x - 16
        self.chat_area_width = min(444, max(300, right_column_width - 192))
        self.holo_area_width = right_column_width - self.chat_area_width - 12
        self.holo_area_x = self.chat_x + self.chat_area_width + 12
        self.chat_width = self.chat_area_width - 6

        self.events = queue.Queue()
        self.busy = False
        self.listening = False
        self.mic_test_active = False
        self.microphone_devices = [("Windows default microphone", None)]
        self.microphone_device_map = {"Windows default microphone": None}
        self.voice_enabled = True
        self.voice_dialog = None
        self.voice_combo = None
        self.voice_status_label = None
        self.voice_choice_var = None
        self.voice_choice_map = {}
        self.closing = False

        self.wake_word_enabled = False
        self.wake_stop_event = threading.Event()
        self.wake_thread = None

        self.face_requested = True
        self.face_enabled = False
        self.face_scanning = False
        self.current_identity = None
        self.face_thread = None
        self.face_camera = None
        self.face_camera_opening = False
        self.face_lock = threading.Lock()

        self.gesture_enabled = False
        self.gesture_controller = None
        self.gesture_thread = None
        self.resume_face_after_gesture = False

        self.orbit_gesture_enabled = False
        self.orbit_gesture_controller = None
        self.orbit_gesture_thread = None
        self.resume_face_after_orbit = False
        self.solar_hologram_window = None
        self.solar_hologram_active = False
        self.solar_resume_after_vision = False
        self.orbit_motion_lock = threading.Lock()
        self.pending_orbit_motion = [0.0, 0.0, 1.0]
        self.orbit_gesture_status = "SHOW HANDS"
        self.orbit_status_displayed = ""
        self.orb_yaw = 0.0
        self.orb_pitch = 0.0
        self.orb_zoom = 1.0

        self.vision_enabled = False
        self.vision_analysis_active = False
        self.screen_analysis_active = False
        self.resume_face_after_vision = False

        self.rotation = 0
        self.pulse = 0
        self.orb_items = []
        self.orb_points = []
        self.orb_center = (0, 0)
        self.orb_radius = 100
        self.holo_interface_center = (868, 407)
        self.holo_markers = []
        self.holo_platform_items = []

        self.background_photo = None
        self.background_fill_photo = None
        self.background_original = None
        self.panel_art_photos = []
        self.chat_holo_photo = None
        self.chat_holo_items = {}
        self.chat_holo_markers = []
        self.chat_holo_sparks = []
        self.chat_holo_frame = 0
        self.chat_messages = []

        self.canvas = tk.Canvas(
            root,
            bg=BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.load_background()
        self.create_ui()

        try:
            saved_chat = get_conversation_history()[-40:]
            if saved_chat:
                for widget in self.chat_frame.winfo_children():
                    widget.destroy()
                self.chat_messages.clear()
            for item in saved_chat:
                sender = "You" if item.get("role") == "user" else "Spidy"
                self.add_chat(sender, item.get("content", ""))
            set_conversation_clear_callback(
                lambda: self.events.put(("conversation_cleared", None))
            )
        except Exception as exc:
            print("[CHAT HISTORY] Could not restore recent chat:", exc)

        self.root.bind("<Configure>", self.on_resize)
        self.root.bind_all("<MouseWheel>", self.on_mousewheel)
        self.root.bind_all("<Button-4>", lambda e: self.scroll_chat(-1))
        self.root.bind_all("<Button-5>", lambda e: self.scroll_chat(1))
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # Connect voice commands in main.py to GUI face controls.
        try:
            set_face_control_callback(self.face_control_from_command)
        except Exception as exc:
            print("[FACE] Callback setup error:", exc)

        self.root.after(100, self.process_events)
        self.root.after(300, self.start_microphone_device_scan)
        self.update_system_stats()
        self.animate_hud()

    # --------------------------------------------------------
    # BUTTON HELPER
    # --------------------------------------------------------

    def make_button(
        self,
        parent,
        text,
        command,
        color=PANEL_LIGHT,
        fg=TEXT,
        width=None,
    ):
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=color,
            fg=fg,
            activebackground="#153C55",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=("Segoe UI", 8, "bold"),
            padx=6,
            pady=5,
        )
        if width:
            button.configure(width=width)
        return button

    # --------------------------------------------------------
    # GUI
    # --------------------------------------------------------

    def draw_3d_panel(self, x1, y1, x2, y2):
        """Layer a shadow and luminous blue rim for a dimensional HUD panel."""
        self.canvas.create_rectangle(
            x1 + 9, y1 + 10, x2 + 9, y2 + 10,
            fill="#010817", outline="", tags="ui",
        )
        self.canvas.create_rectangle(
            x1, y1, x2, y2,
            fill="", outline="#1D5473", width=2, tags="ui",
        )
        self.canvas.create_rectangle(
            x1 + 6, y1 + 6, x2 - 6, y2 - 6,
            outline="#12364E", width=1, tags="ui",
        )
        corner = 28
        for coords in (
            (x1 + 11, y1 + 2, x1 + 11 + corner, y1 + 2),
            (x1 + 2, y1 + 11, x1 + 2, y1 + 11 + corner),
            (x2 - 11 - corner, y1 + 2, x2 - 11, y1 + 2),
            (x2 - 2, y1 + 11, x2 - 2, y1 + 11 + corner),
        ):
            self.canvas.create_line(
                *coords, fill="#75E8FF", width=2, tags="ui",
            )
        self.canvas.create_line(
            x1 + 14, y1 + 3, x2 - 14, y1 + 3,
            fill="#52D8FF", width=2, tags="ui",
        )
        self.canvas.create_line(
            x1 + 3, y1 + 14, x1 + 3, y2 - 14,
            fill="#174963", width=2, tags="ui",
        )
        self.canvas.create_line(
            x1 + 14, y2 - 3, x2 - 14, y2 - 3,
            fill="#0B1C2B", width=2, tags="ui",
        )
        self.canvas.create_line(
            x2 - 3, y1 + 14, x2 - 3, y2 - 14,
            fill="#0B1C2B", width=2, tags="ui",
        )

    def draw_perspective_grid(self):
        """Draw a faint blue perspective floor behind the central orb."""
        left, right = 350, 970
        horizon_y, floor_y = 700, 930
        center_x = (left + right) // 2
        self.canvas.create_polygon(
            left, horizon_y, right, horizon_y, right + 5, floor_y,
            left - 5, floor_y,
            fill="", outline="#17405A", tags="depth_grid",
        )
        for bottom_x in range(left - 20, right + 30, 28):
            self.canvas.create_line(
                center_x, horizon_y, bottom_x, floor_y,
                fill="#102B40", width=1, tags="depth_grid",
            )
        for step in (0.12, 0.23, 0.36, 0.51, 0.68, 0.86):
            y = horizon_y + (floor_y - horizon_y) * step
            spread = (right - left) * step / 2
            self.canvas.create_line(
                center_x - spread, y, center_x + spread, y,
                fill="#12334A", width=1, tags="depth_grid",
            )

    def create_ui(self):
        self.canvas.create_text(
            24, 16, anchor="nw", text="GLOBEX-AI",
            fill=TEXT, font=("Segoe UI", 25, "bold"), tags="ui",
        )
        self.canvas.create_text(
            27, 53, anchor="nw",
            text="SPIDY HOLOGRAPHIC CONTROL DECK  ·  LOCAL MODE",
            fill=MUTED, font=("Segoe UI", 9, "bold"), tags="ui",
        )
        self.canvas.create_line(20, 87, 1480, 87, fill="#1B3D55", width=1, tags="ui")

        self.status_label = tk.Label(
            self.root, text="● READY", bg="#092638", fg=GREEN,
            font=("Segoe UI", 9, "bold"), padx=14, pady=7,
            highlightthickness=1, highlightbackground="#167FA2",
        )
        self.status_window = self.canvas.create_window(
            1360, 25, anchor="nw", window=self.status_label,
        )

        self.create_panel_artwork()
        self.draw_3d_panel(20, 103, 320, 954)
        self.draw_3d_panel(330, 103, 990, 954)
        self.draw_3d_panel(1000, 103, 1480, 954)
        self.draw_perspective_grid()
        self.create_hologram_interface()

        # Left control column
        self.canvas.create_text(
            42, 124, anchor="nw", text="SYSTEM CONTROLS",
            fill=TEXT, font=("Segoe UI", 12, "bold"), tags="ui",
        )
        self.canvas.create_text(
            42, 149, anchor="nw", text="Voice · vision · device status",
            fill=MUTED, font=("Segoe UI", 9), tags="ui",
        )

        self.face_status_label = tk.Label(
            self.root, text="FACE: STARTING", bg=PANEL_LIGHT, fg=YELLOW,
            font=("Segoe UI", 8, "bold"), padx=8, pady=5,
            anchor="w", width=30,
        )
        self.face_status_window = self.canvas.create_window(
            42, 179, anchor="nw", window=self.face_status_label,
        )
        self.gesture_status_label = tk.Label(
            self.root,
            text="GESTURE: AVAILABLE" if GESTURE_AVAILABLE else "GESTURE: NOT AVAILABLE",
            bg=PANEL_LIGHT, fg=GREEN if GESTURE_AVAILABLE else RED,
            font=("Segoe UI", 8, "bold"), padx=8, pady=5,
            anchor="w", width=30,
        )
        self.gesture_status_window = self.canvas.create_window(
            42, 214, anchor="nw", window=self.gesture_status_label,
        )
        self.vision_status_label = tk.Label(
            self.root, text="VISION: OFF", bg=PANEL_LIGHT, fg=RED,
            font=("Segoe UI", 8, "bold"), padx=8, pady=5,
            anchor="w", width=30,
        )
        self.vision_status_window = self.canvas.create_window(
            42, 249, anchor="nw", window=self.vision_status_label,
        )
        self.canvas.create_text(
            42, 281, anchor="nw", text="MIC INPUT DEVICE",
            fill=MUTED, font=("Segoe UI", 8, "bold"), tags="ui",
        )
        self.microphone_device_var = tk.StringVar(value="Windows default microphone")
        self.microphone_menu = tk.OptionMenu(
            self.root,
            self.microphone_device_var,
            "Windows default microphone",
            command=self.select_microphone_device,
        )
        self.microphone_menu.configure(
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground="#153C55",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground="#1A6484",
            font=("Segoe UI", 8),
            anchor="w",
            width=28,
        )
        self.microphone_menu["menu"].configure(
            bg=PANEL_LIGHT,
            fg=TEXT,
            activebackground="#153C55",
            activeforeground=TEXT,
            font=("Segoe UI", 9),
        )
        self.microphone_menu_window = self.canvas.create_window(
            42, 300, anchor="nw", window=self.microphone_menu, width=238, height=31,
        )
        self.info_label = tk.Label(
            self.root, text="Ready for voice or typed commands.",
            justify="left", anchor="nw", bg=PANEL, fg=MUTED,
            font=("Segoe UI", 9), wraplength=245,
        )
        self.info_window = self.canvas.create_window(
            42, 341, anchor="nw", window=self.info_label, width=246,
        )

        self.cpu_label = tk.Label(
            self.root, text="CPU   0%", bg=PANEL, fg=GREEN,
            font=("Segoe UI", 9, "bold"), anchor="w",
        )
        self.cpu_window = self.canvas.create_window(
            42, 402, anchor="nw", window=self.cpu_label,
        )
        self.system_bar_width = 238
        self.cpu_bar = tk.Canvas(
            self.root, bg="#13251A", height=9, width=self.system_bar_width,
            highlightthickness=0,
        )
        self.cpu_bar_window = self.canvas.create_window(
            42, 426, anchor="nw", window=self.cpu_bar,
        )
        self.ram_label = tk.Label(
            self.root, text="RAM   0%", bg=PANEL, fg=YELLOW,
            font=("Segoe UI", 9, "bold"), anchor="w",
        )
        self.ram_window = self.canvas.create_window(
            42, 445, anchor="nw", window=self.ram_label,
        )
        self.ram_bar = tk.Canvas(
            self.root, bg="#13251A", height=9, width=self.system_bar_width,
            highlightthickness=0,
        )
        self.ram_bar_window = self.canvas.create_window(
            42, 469, anchor="nw", window=self.ram_bar,
        )
        self.canvas.create_text(
            42, 499, anchor="nw", text="QUICK ACTIONS",
            fill=TEXT, font=("Segoe UI", 10, "bold"), tags="ui",
        )

        controls = [
            ("SPEAKER: ON", self.toggle_voice, GREEN),
            ("TEST SPEAKER", self.run_voice_test, YELLOW),
            ("MIC: LISTEN", self.start_listening, ACCENT),
            ("CANCEL MIC", self.stop_listening, RED),
            ("WAKE WORD: OFF", self.toggle_wake_word, "#B9A0FF"),
            ("CLEAR CHAT", self.clear_chat, RED),
            ("GESTURE: OFF", self.toggle_gesture, GREEN if GESTURE_AVAILABLE else RED),
            ("FACE: ON", self.toggle_face_recognition, GREEN),
            ("VISION: OFF", self.toggle_vision, "#71CFEA"),
            ("ANALYZE VIEW", self.analyze_vision_now, "#71CFEA"),
            ("ANALYZE SCREEN", self.analyze_screen_now, "#8DEBFF"),
            ("SOLAR VIEW", self.toggle_solar_hologram, "#83D8FF" if HOLOGRAM_GESTURES_AVAILABLE else RED),
            ("TEST MIC", self.test_microphone, "#9CF2FF"),
            ("VOICE SETUP", self.open_voice_setup, "#C3A7FF"),
        ]
        self.control_buttons = {}
        button_x = (40, 178)
        button_y = (530, 576, 622, 668, 714, 760, 806)
        for index, (label, action, color) in enumerate(controls):
            row, column = divmod(index, 2)
            button = self.make_button(
                self.root, label, action, PANEL_LIGHT, color,
            )
            window = self.canvas.create_window(
                button_x[column], button_y[row], anchor="nw",
                window=button, width=130, height=36,
            )
            self.control_buttons[label] = (button, window)
        self.control_buttons["ANALYZE VIEW"][0].configure(state="disabled")
        self.control_buttons["ANALYZE SCREEN"][0].configure(state="disabled")
        self.control_buttons["CANCEL MIC"][0].configure(state="disabled")

        # Center holographic core
        self.canvas.create_text(
            358, 124, anchor="nw", text="SPIDY CORE",
            fill=TEXT, font=("Segoe UI", 12, "bold"), tags="ui",
        )
        self.canvas.create_text(
            358, 149, anchor="nw", text="Neural activity · live system pulse",
            fill=MUTED, font=("Segoe UI", 9), tags="ui",
        )
        self.canvas.create_text(
            660, 826, text="VOICE CONTROL  ·  MEMORY  ·  LOCAL AI",
            fill="#71CFEA", font=("Segoe UI", 9, "bold"), tags="ui",
        )
        self.canvas.create_text(
            660, 851, text="Say ‘Spidy’ or press MIC: LISTEN",
            fill=MUTED, font=("Segoe UI", 9), tags="ui",
        )
        self.create_orb()

        # Right conversation column
        self.canvas.create_text(
            self.chat_x + 6, 124, anchor="nw", text="CONVERSATION",
            fill=TEXT, font=("Segoe UI", 12, "bold"), tags="ui",
        )
        self.canvas.create_text(
            self.chat_x + 6, 149, anchor="nw", text="Chat history · ask Spidy anything",
            fill=MUTED, font=("Segoe UI", 9), tags="ui",
        )
        self.chat_canvas = tk.Canvas(
            self.root, bg="#061421", highlightthickness=1,
            highlightbackground="#124563",
        )
        self.chat_window = self.canvas.create_window(
            self.chat_x, 178, anchor="nw", window=self.chat_canvas,
            width=self.chat_area_width, height=670,
        )
        self.chat_frame = tk.Frame(self.chat_canvas, bg="#061421")
        self.chat_frame_window = self.chat_canvas.create_window(
            0, 0, anchor="nw", window=self.chat_frame,
            width=self.chat_area_width - 16,
        )
        # Keep the projection beside the conversation in a separate viewport.
        self.chat_holo_canvas = tk.Canvas(
            self.root, bg="#061421", highlightthickness=1,
            highlightbackground="#124563",
        )
        self.chat_holo_window = self.canvas.create_window(
            self.holo_area_x, 178, anchor="nw", window=self.chat_holo_canvas,
            width=self.holo_area_width, height=670,
        )
        self.create_chat_hologram()
        self.chat_frame.bind("<Configure>", self.update_chat_scrollregion)
        self.chat_canvas.bind("<Configure>", self.resize_chat_frame)

        self.command_entry = tk.Entry(
            self.root, font=("Segoe UI", 11), bg="#081C2A", fg=TEXT,
            insertbackground=ACCENT, relief="flat", bd=0,
            highlightthickness=1, highlightbackground="#1A6484",
        )
        self.entry_window = self.canvas.create_window(
            self.chat_x, 875, anchor="nw", window=self.command_entry,
            width=338, height=42,
        )
        self.command_entry.bind("<Return>", self.on_send)
        self.send_button = self.make_button(
            self.root, "SEND  →", self.on_send, ACCENT, "#00121B",
        )
        self.send_window = self.canvas.create_window(
            1365, 875, anchor="nw", window=self.send_button,
            width=97, height=42,
        )

        self.add_chat("Spidy", "Hello Nishant, Spidy is ready.")

    def create_chat_hologram(self):
        """Build the animated Spidy projection beside the conversation."""
        if self.background_original is None or not hasattr(self, "chat_holo_canvas"):
            return

        try:
            from PIL import Image, ImageDraw, ImageFilter, ImageTk

            source = self.background_original
            if source.width < 700 or source.height < 1200:
                return
            mask = Image.new("L", source.size, 0)
            polygon = [
                (385, 294), (426, 309), (456, 333), (474, 371),
                (486, 410), (480, 447), (465, 479), (484, 493),
                (527, 502), (572, 515), (606, 538), (619, 556),
                (608, 575), (587, 583), (563, 572), (542, 558),
                (515, 548), (490, 543), (470, 558), (459, 598),
                (455, 646), (446, 704), (427, 758), (400, 804),
                (373, 850), (350, 877), (326, 876), (322, 860),
                (336, 827), (343, 792), (341, 744), (327, 698),
                (309, 655), (285, 620), (262, 593), (243, 572),
                (224, 567), (204, 576), (185, 590), (166, 591),
                (148, 579), (137, 560), (146, 542), (163, 537),
                (184, 543), (208, 554), (231, 560), (248, 541),
                (257, 511), (260, 477), (254, 448), (261, 413),
                (276, 375), (300, 341), (333, 317),
            ]
            ImageDraw.Draw(mask).polygon(polygon, fill=255)
            mask = mask.filter(ImageFilter.GaussianBlur(4))
            crop_box = (115, 275, 665, 930)
            sprite = source.crop(crop_box).convert("RGBA")
            alpha = mask.crop(crop_box).point(lambda value: int(value * 0.88))
            sprite.putalpha(alpha)

            glow_alpha = alpha.filter(ImageFilter.GaussianBlur(16))
            glow_alpha = glow_alpha.point(lambda value: int(value * 0.48))
            glow = Image.new("RGBA", sprite.size, (52, 196, 255, 0))
            glow.putalpha(glow_alpha)
            sprite = Image.alpha_composite(glow, sprite)

            width = max(self.holo_area_width, self.chat_holo_canvas.winfo_width(), 150)
            avatar_width = max(136, min(300, int(width * 0.64)))
            avatar_height = int(avatar_width * 258 / 216)
            resampling = getattr(Image, "Resampling", Image)
            sprite = sprite.resize((avatar_width, avatar_height), resampling.LANCZOS)
            self.chat_holo_photo = ImageTk.PhotoImage(sprite)

            canvas = self.chat_holo_canvas
            cx = width / 2
            avatar_y = 330
            floor_y = 520
            ring_offset = width * 0.37
            ring_radius = max(17, min(40, width * 0.095))
            ring_defs = (
                ("left_ring", cx-ring_offset, avatar_y-12, ring_radius),
                ("right_ring", cx+ring_offset, avatar_y-42, ring_radius),
            )

            canvas.create_polygon(
                cx-24, floor_y-14,
                cx-width*0.24, avatar_y-avatar_height*0.42,
                cx+width*0.24, avatar_y-avatar_height*0.42,
                cx+24, floor_y-14,
                fill="#0E3851", outline="#237A9E", width=1,
                stipple="gray25", tags=("chat_hologram",),
            )
            floor_specs = (
                ("floor_0", width*0.36, 18, "#236F90", 1),
                ("floor_1", width*0.28, 12, "#65E5FF", 2),
                ("floor_2", width*0.18, 7, "#317DA0", 1),
            )
            for key, rx, ry, color, line_width in floor_specs:
                self.chat_holo_items[key] = canvas.create_oval(
                    cx-rx, floor_y-ry, cx+rx, floor_y+ry,
                    fill="", outline=color, width=line_width,
                    tags=("chat_hologram",),
                )

            for name, ring_x, ring_y, radius in ring_defs:
                self.chat_holo_items[name+"_outer"] = canvas.create_oval(
                    ring_x-radius, ring_y-radius*0.76,
                    ring_x+radius, ring_y+radius*0.76,
                    fill="", outline="#56DFFF", width=2,
                    tags=("chat_hologram",),
                )
                self.chat_holo_items[name+"_inner"] = canvas.create_oval(
                    ring_x-radius*0.68, ring_y-radius*0.52,
                    ring_x+radius*0.68, ring_y+radius*0.52,
                    fill="", outline="#1E7498", width=1, dash=(2, 3),
                    tags=("chat_hologram",),
                )
                self.chat_holo_items[name+"_cross_x"] = canvas.create_line(
                    ring_x-radius*0.48, ring_y,
                    ring_x+radius*0.48, ring_y,
                    fill="#1B6280", width=1, tags=("chat_hologram",),
                )
                self.chat_holo_items[name+"_cross_y"] = canvas.create_line(
                    ring_x, ring_y-radius*0.48,
                    ring_x, ring_y+radius*0.48,
                    fill="#1B6280", width=1, tags=("chat_hologram",),
                )

            self.chat_holo_items["avatar"] = canvas.create_image(
                cx, avatar_y, anchor="center", image=self.chat_holo_photo,
                tags=("chat_hologram",),
            )
            hand_span = avatar_width * 0.40
            self.chat_holo_items["hand_link"] = canvas.create_line(
                cx+hand_span, avatar_y-32,
                cx+ring_offset-ring_radius*0.62, avatar_y-42,
                fill="#78EDFF", width=2, dash=(3, 4),
                tags=("chat_hologram",),
            )
            self.chat_holo_items["hand_link_left"] = canvas.create_line(
                cx-hand_span, avatar_y-12,
                cx-ring_offset+ring_radius*0.62, avatar_y-12,
                fill="#55CDEA", width=1, dash=(2, 4),
                tags=("chat_hologram",),
            )
            scan_half = avatar_width * 0.28
            self.chat_holo_items["scanline"] = canvas.create_line(
                cx-scan_half, avatar_y-avatar_height*0.40,
                cx+scan_half, avatar_y-avatar_height*0.40,
                fill="#B7F8FF", width=2, tags=("chat_hologram",),
            )
            self.chat_holo_items["base_beam"] = canvas.create_line(
                cx, avatar_y+avatar_height*0.38, cx, floor_y-16,
                fill="#42BFE8", width=2, dash=(4, 5),
                tags=("chat_hologram",),
            )
            self.chat_holo_items["caption"] = canvas.create_text(
                cx, floor_y+39, text="SPIDY PROJECTION  /  CONTROL FIELD",
                fill="#74DFF5", font=("Segoe UI", 8, "bold"),
                tags=("chat_hologram",),
            )

            self.chat_holo_markers = []
            for side, speed, phase, size, color in (
                ("right", 1.15, 0.0, 3.0, "#D2FBFF"),
                ("right", -1.5, 2.0, 2.4, "#74E7FF"),
                ("left", 1.35, 4.3, 2.3, "#9A9BFF"),
            ):
                marker = canvas.create_oval(
                    cx, avatar_y, cx+size, avatar_y+size,
                    fill=color, outline="", tags=("chat_hologram",),
                )
                self.chat_holo_markers.append((marker, side, ring_radius*0.78, speed, phase, size))

            self.chat_holo_sparks = []
            for index in range(14):
                spark = canvas.create_oval(
                    cx, avatar_y, cx+3, avatar_y+3,
                    fill="#70E6FF", outline="", tags=("chat_hologram",),
                )
                self.chat_holo_sparks.append((spark, index))

            canvas.tag_lower("chat_hologram")
            self.update_chat_hologram()
        except Exception as exc:
            self.chat_holo_items = {}
            self.chat_holo_markers = []
            self.chat_holo_sparks = []
            try:
                self.chat_holo_canvas.delete("chat_hologram")
            except Exception:
                pass
            print("[GUI] Chat hologram could not be prepared:", exc)

    def update_chat_hologram(self):
        """Animate the avatar, projection beam, scan, and energy markers."""
        required = ("avatar", "base_beam", "scanline", "caption")
        if (
            not hasattr(self, "chat_holo_canvas")
            or any(key not in self.chat_holo_items for key in required)
        ):
            return

        self.chat_holo_frame = (self.chat_holo_frame + 1) % 360
        frame = self.chat_holo_frame
        canvas = self.chat_holo_canvas
        width = max(self.holo_area_width, canvas.winfo_width(), 150)
        cx = width / 2
        avatar_width = max(136, min(300, int(width * 0.64)))
        avatar_height = int(avatar_width * 258 / 216)
        avatar_y = 330 + math.sin(frame * 0.055) * 5
        floor_y = 520
        ring_offset = width * 0.37
        ring_radius = max(17, min(40, width * 0.095))
        hand_span = avatar_width * 0.40
        scan_half = avatar_width * 0.28

        canvas.coords(self.chat_holo_items["avatar"], cx, avatar_y)
        canvas.coords(
            self.chat_holo_items["hand_link"],
            cx+hand_span, avatar_y-32,
            cx+ring_offset-ring_radius*0.62, avatar_y-42,
        )
        canvas.coords(
            self.chat_holo_items["hand_link_left"],
            cx-hand_span, avatar_y-12,
            cx-ring_offset+ring_radius*0.62, avatar_y-12,
        )
        canvas.coords(
            self.chat_holo_items["base_beam"],
            cx, avatar_y+avatar_height*0.38, cx, floor_y-16,
        )

        scan_y = avatar_y - avatar_height*0.40 + (frame % 145) * 1.45
        canvas.coords(
            self.chat_holo_items["scanline"],
            cx-scan_half, scan_y, cx+scan_half, scan_y,
        )
        pulse = 1.0 + 0.05 * math.sin(frame * 0.09)
        for key, rx, ry in (
            ("floor_0", width*0.36, 18),
            ("floor_1", width*0.28, 12),
            ("floor_2", width*0.18, 7),
        ):
            item = self.chat_holo_items.get(key)
            if item:
                canvas.coords(
                    item, cx-rx*pulse, floor_y-ry*pulse,
                    cx+rx*pulse, floor_y+ry*pulse,
                )
        canvas.coords(self.chat_holo_items["caption"], cx, floor_y+39)

        for marker, side, radius, speed, phase, size in self.chat_holo_markers:
            ring_x = cx + (ring_offset if side == "right" else -ring_offset)
            ring_y = avatar_y + (-42 if side == "right" else -12)
            angle = frame * 0.045 * speed + phase
            mx = ring_x + math.cos(angle) * radius
            my = ring_y + math.sin(angle) * radius * 0.72
            canvas.coords(marker, mx-size, my-size, mx+size, my+size)

        for spark, index in self.chat_holo_sparks:
            angle = frame * 0.035 + index * math.tau / len(self.chat_holo_sparks)
            radius_x = width*0.28 + 12 * math.sin(index * 1.7)
            radius_y = avatar_height*0.40 + 34 + 10 * math.cos(index * 0.9)
            sx = cx + math.cos(angle) * radius_x
            sy = avatar_y + math.sin(angle) * radius_y
            spark_size = 1.5 + 1.1 * (0.5 + 0.5 * math.sin(frame * 0.12 + index))
            canvas.coords(
                spark, sx-spark_size, sy-spark_size,
                sx+spark_size, sy+spark_size,
            )

    # --------------------------------------------------------
    # DIMENSIONAL ANIMATED CORE
    # --------------------------------------------------------

    def create_orb(self):
        """Build a shaded core with tilted orbit rings and animated markers."""
        cx, cy, radius = 660, 500, 124
        self.orb_center = (cx, cy)
        self.orb_radius = radius

        self.orb_items = {
            "outer": self.canvas.create_line(
                cx-1, cy-1, cx+1, cy+1,
                fill="#287D9E", width=2, smooth=True, tags="orb",
            ),
            "inner_orbit": self.canvas.create_line(
                cx-1, cy-1, cx+1, cy+1,
                fill="#64E5FF", width=2, smooth=True, tags="orb",
            ),
            "sphere_outer": self.canvas.create_oval(
                cx-radius, cy-radius, cx+radius, cy+radius,
                fill="", outline="#75E8FF", width=2, tags="orb",
            ),
            "sphere_mid": self.canvas.create_oval(
                cx-radius+8, cy-radius+8, cx+radius-7, cy+radius-7,
                fill="", outline="#3AAFD1", width=1, tags="orb",
            ),
            "sphere_light": self.canvas.create_oval(
                cx-radius+17, cy-radius+16, cx+radius-15, cy+radius-13,
                fill="", outline="#246E8D", width=1, tags="orb",
            ),
            "glint": self.canvas.create_oval(
                cx-25, cy-39, cx-8, cy-27,
                fill="#D4FAFF", outline="", tags="orb",
            ),
            "letter": self.canvas.create_text(
                cx, cy+3, text="S", fill="#E0FAFF",
                font=("Segoe UI", 31, "bold"), tags="orb",
            ),
            "marker_a": self.canvas.create_oval(
                cx, cy, cx+8, cy+8, fill=YELLOW, outline="", tags="orb",
            ),
            "marker_b": self.canvas.create_oval(
                cx, cy, cx+7, cy+7, fill="#B7FFF5", outline="", tags="orb",
            ),
            "caption": self.canvas.create_text(
                cx, cy+190, text="SPIDY NEURAL CORE",
                fill=ACCENT, font=("Segoe UI", 10, "bold"), tags="orb",
            ),
        }
        self.orb_points = []
        point_count = 260
        golden_angle = math.pi * (3.0 - math.sqrt(5.0))
        colors = ("#195B78", "#2387A9", "#4BC8E9", "#A4F5FF")
        for index in range(point_count):
            sphere_y = 1.0 - 2.0 * (index + 0.5) / point_count
            ring_radius = math.sqrt(max(0.0, 1.0 - sphere_y * sphere_y))
            angle = index * golden_angle
            sphere_x = math.cos(angle) * ring_radius
            sphere_z = math.sin(angle) * ring_radius
            color = colors[index % len(colors)]
            item = self.canvas.create_oval(
                cx-1, cy-1, cx+1, cy+1,
                fill=color, outline="", tags="orb",
            )
            self.orb_points.append((item, sphere_x, sphere_y, sphere_z, color))
        self.canvas.tag_raise("orb")

    def create_hologram_interface(self):
        """Draw a floating circular hologram and a small projection platform."""
        cx, cy = self.holo_interface_center
        for radius, color, width, dash in (
            (82, "#268BB0", 1, (4, 5)),
            (70, "#63DFFF", 2, ()),
            (56, "#1D6486", 1, (2, 4)),
            (39, "#3CB3D5", 1, ()),
        ):
            self.canvas.create_oval(
                cx-radius, cy-radius, cx+radius, cy+radius,
                fill="", outline=color, width=width, dash=dash,
                tags=("holo_interface",),
            )

        for index in range(32):
            angle = math.tau * index / 32
            inner = 72 if index % 4 == 0 else 77
            outer = 84
            x1 = cx + math.cos(angle) * inner
            y1 = cy + math.sin(angle) * inner
            x2 = cx + math.cos(angle) * outer
            y2 = cy + math.sin(angle) * outer
            self.canvas.create_line(
                x1, y1, x2, y2,
                fill="#52D8FF" if index % 4 == 0 else "#1B5874",
                width=2 if index % 4 == 0 else 1,
                tags=("holo_interface",),
            )

        self.canvas.create_line(
            cx-29, cy, cx+29, cy, fill="#1C6586", width=1,
            tags=("holo_interface",),
        )
        self.canvas.create_line(
            cx, cy-29, cx, cy+29, fill="#1C6586", width=1,
            tags=("holo_interface",),
        )
        self.canvas.create_oval(
            cx-5, cy-5, cx+5, cy+5,
            fill="#C8F8FF", outline="#52D8FF", width=1,
            tags=("holo_interface",),
        )
        self.canvas.create_text(
            cx, cy+99, text="HOLO FIELD  /  ACTIVE",
            fill="#72D9F4", font=("Segoe UI", 7, "bold"),
            tags=("holo_interface",),
        )

        for radius, vertical_radius, color, width in (
            (226, 35, "#1D5473", 1),
            (194, 27, "#52D8FF", 2),
            (151, 19, "#246E8D", 1),
        ):
            item = self.canvas.create_oval(
                660-radius, 748-vertical_radius,
                660+radius, 748+vertical_radius,
                fill="", outline=color, width=width,
                tags=("holo_platform",),
            )
            self.holo_platform_items.append(item)

        for orbit_radius, speed, phase, size, color in (
            (67, 1.0, 0.0, 3.2, "#C8F8FF"),
            (58, -1.35, 2.0, 2.4, "#52D8FF"),
            (79, 0.72, 4.1, 2.0, "#B7A0FF"),
        ):
            marker = self.canvas.create_oval(
                cx, cy, cx+size, cy+size,
                fill=color, outline="", tags=("holo_interface",),
            )
            self.holo_markers.append((marker, orbit_radius, speed, phase, size))

    def update_hologram_interface(self):
        """Move the orbiting hologram markers around the circular HUD."""
        cx, cy = self.holo_interface_center
        for marker, radius, speed, phase, size in self.holo_markers:
            angle = math.radians(self.rotation * speed + phase * 57.2958)
            x = cx + math.cos(angle) * radius
            y = cy + math.sin(angle) * radius * 0.72
            self.canvas.coords(
                marker, x-size, y-size, x+size, y+size,
            )

    def update_orb(self):
        """Animate and perspective-project the orbit rings around the core."""
        cx, cy = self.orb_center
        radius = self.orb_radius * self.orb_zoom
        pulse = 2 * (1 + math.sin(self.pulse / 10))
        yaw = math.radians(self.orb_yaw + self.rotation * 0.45)
        pitch = math.radians(self.orb_pitch)
        cos_yaw, sin_yaw = math.cos(yaw), math.sin(yaw)
        cos_pitch, sin_pitch = math.cos(pitch), math.sin(pitch)
        focal = max(1.0, self.orb_radius * 5.0)

        def projected_ring(plane, ring_radius):
            coords = []
            for step in range(73):
                angle = step * (2 * math.pi / 72)
                if plane == "xy":
                    x3, y3, z3 = ring_radius * math.cos(angle), ring_radius * math.sin(angle), 0.0
                else:
                    x3, y3, z3 = ring_radius * math.cos(angle), 0.0, ring_radius * math.sin(angle)
                x_rot = x3 * cos_yaw + z3 * sin_yaw
                z_rot = -x3 * sin_yaw + z3 * cos_yaw
                y_rot = y3 * cos_pitch - z_rot * sin_pitch
                z_rot = y3 * sin_pitch + z_rot * cos_pitch
                depth_scale = focal / max(focal * 0.5, focal + z_rot * self.orb_zoom)
                coords.extend((
                    cx + x_rot * self.orb_zoom * depth_scale,
                    cy + y_rot * self.orb_zoom * depth_scale,
                ))
            return coords

        self.canvas.coords(
            self.orb_items["outer"],
            *projected_ring("xy", self.orb_radius + 34 + pulse),
        )
        self.canvas.coords(
            self.orb_items["inner_orbit"],
            *projected_ring("xz", self.orb_radius + 22),
        )

        point_colors = ("#153C55", "#1D6586", "#3EA9D0", "#A4F5FF")
        for item, point_x, point_y, point_z, _base_color in self.orb_points:
            x_rot = point_x * cos_yaw + point_z * sin_yaw
            z_rot = -point_x * sin_yaw + point_z * cos_yaw
            y_rot = point_y * cos_pitch - z_rot * sin_pitch
            z_rot = point_y * sin_pitch + z_rot * cos_pitch
            depth_scale = focal / max(
                focal * 0.5,
                focal + z_rot * self.orb_zoom * self.orb_radius * 0.75,
            )
            px = cx + x_rot * radius * depth_scale
            py = cy + y_rot * radius * depth_scale
            dot = 1.0 + 1.5 * ((z_rot + 1.0) * 0.5)
            color_index = min(3, max(0, int((z_rot + 1.0) * 1.9)))
            self.canvas.coords(item, px-dot, py-dot, px+dot, py+dot)
            self.canvas.itemconfigure(item, fill=point_colors[color_index])

        for key, inset in (("sphere_outer", 0), ("sphere_mid", 9), ("sphere_light", 18)):
            sphere_radius = max(4.0, radius - inset * self.orb_zoom)
            self.canvas.coords(
                self.orb_items[key],
                cx-sphere_radius, cy-sphere_radius,
                cx+sphere_radius, cy+sphere_radius,
            )
        self.canvas.coords(
            self.orb_items["glint"],
            cx-25*self.orb_zoom, cy-39*self.orb_zoom,
            cx-8*self.orb_zoom, cy-27*self.orb_zoom,
        )
        self.canvas.coords(self.orb_items["letter"], cx, cy + 3*self.orb_zoom)
        self.canvas.itemconfigure(
            self.orb_items["letter"],
            font=("Segoe UI", max(16, int(31*self.orb_zoom)), "bold"),
        )

        angle = math.radians(self.rotation + self.orb_yaw)
        marker_a_x = cx + (self.orb_radius * self.orb_zoom + 34) * math.cos(angle)
        marker_a_y = cy + (24 * self.orb_zoom) * math.sin(angle) * math.cos(pitch)
        marker_b_x = cx + (self.orb_radius * self.orb_zoom + 18) * math.cos(-angle * 0.72 + 1.2)
        marker_b_y = cy + (38 * self.orb_zoom) * math.sin(-angle * 0.72 + 1.2)
        for key, marker_x, marker_y, size in (
            ("marker_a", marker_a_x, marker_a_y, 4),
            ("marker_b", marker_b_x, marker_b_y, 3.5),
        ):
            self.canvas.coords(
                self.orb_items[key],
                marker_x-size, marker_y-size,
                marker_x+size, marker_y+size,
            )
        self.canvas.coords(
            self.orb_items["caption"],
            cx, cy + self.orb_radius * self.orb_zoom + 46,
        )
        self.canvas.itemconfigure(
            self.orb_items["caption"],
            text=(
                self.orbit_gesture_status
                if self.orbit_gesture_enabled
                else "SPIDY NEURAL CORE"
            ),
        )
        self.canvas.tag_raise("orb")

    # --------------------------------------------------------
    # BACKGROUND
    # --------------------------------------------------------

    def create_panel_artwork(self):
        """Add the supplied artwork only to System Controls and Spidy Core."""
        if self.background_original is None:
            return

        try:
            from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageTk

            resampling = getattr(Image, "Resampling", Image)
            lanczos = resampling.LANCZOS
            panels = (
                # System Controls: a darker portrait crop behind the controls.
                (20, 103, 300, 851, "controls"),
                # Spidy Core: preserve the whole portrait behind the rotating core.
                (330, 103, 660, 851, "core"),
            )

            for x, y, width, height, panel_name in panels:
                fill = ImageOps.fit(
                    self.background_original,
                    (width, height),
                    method=lanczos,
                    centering=(0.5, 0.45),
                )
                fill = fill.filter(ImageFilter.GaussianBlur(10 if panel_name == "core" else 2))
                fill = ImageEnhance.Brightness(fill).enhance(0.22 if panel_name == "core" else 0.30)

                if panel_name == "core":
                    # Keep the full image uncut in the center panel and soften
                    # only the side fill for a layered hologram effect.
                    scale = min(
                        width / self.background_original.width,
                        height / self.background_original.height,
                    )
                    hero_size = (
                        max(1, int(self.background_original.width * scale)),
                        max(1, int(self.background_original.height * scale)),
                    )
                    hero = self.background_original.resize(hero_size, lanczos)
                    hero = ImageEnhance.Brightness(hero).enhance(0.68)
                    hero_x = (width - hero_size[0]) // 2
                    hero_y = (height - hero_size[1]) // 2
                    fill.paste(hero, (hero_x, hero_y))

                photo = ImageTk.PhotoImage(fill)
                self.panel_art_photos.append(photo)
                self.canvas.create_image(
                    x, y, anchor="nw", image=photo, tags=("panel_art", panel_name),
                )
        except Exception as exc:
            print("[GUI] Panel artwork could not be prepared:", exc)

    def load_background(self):
        app_dir = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(app_dir, "spidy_gui_background.png")
        if not os.path.isfile(path):
            # Keep the previous background as a fallback for older installs.
            path = os.path.join(app_dir, "spidy_background.png")
        if not os.path.isfile(path):
            return

        try:
            from PIL import Image
            self.background_original = Image.open(path).convert("RGB")
            self.resize_background()
        except Exception as exc:
            print("[GUI] Background image could not load:", exc)

    def resize_background(self):
        if self.background_original is None:
            return

        try:
            from PIL import Image, ImageEnhance, ImageFilter, ImageOps, ImageTk

            width = max(self.root.winfo_width(), 1380)
            height = max(self.root.winfo_height(), 900)
            resampling = getattr(Image, "Resampling", Image)
            lanczos = resampling.LANCZOS

            # Fill the widescreen area with a softened, darkened version so
            # the original portrait artwork remains readable behind the UI.
            fill = ImageOps.fit(
                self.background_original,
                (width, height),
                method=lanczos,
                centering=(0.5, 0.5),
            )
            fill = fill.filter(ImageFilter.GaussianBlur(max(12, width // 85)))
            fill = ImageEnhance.Brightness(fill).enhance(0.28)

            # Keep the complete source image visible; never crop its top or
            # bottom. It sits over the blurred fill like a holographic poster.
            max_width = int(width * 0.58)
            max_height = int(height * 0.96)
            scale = min(
                max_width / self.background_original.width,
                max_height / self.background_original.height,
            )
            hero_size = (
                max(1, int(self.background_original.width * scale)),
                max(1, int(self.background_original.height * scale)),
            )
            hero = self.background_original.resize(hero_size, lanczos)
            hero = ImageEnhance.Brightness(hero).enhance(0.58)

            self.background_fill_photo = ImageTk.PhotoImage(fill)
            self.background_photo = ImageTk.PhotoImage(hero)

            if hasattr(self, "background_fill_id"):
                self.canvas.itemconfigure(
                    self.background_fill_id,
                    image=self.background_fill_photo,
                )
                self.canvas.coords(self.background_fill_id, 0, 0)
            else:
                self.background_fill_id = self.canvas.create_image(
                    0, 0, anchor="nw", image=self.background_fill_photo,
                )

            hero_x = (width - hero_size[0]) // 2
            hero_y = (height - hero_size[1]) // 2
            if hasattr(self, "background_id"):
                self.canvas.itemconfigure(
                    self.background_id,
                    image=self.background_photo,
                )
                self.canvas.coords(self.background_id, hero_x, hero_y)
            else:
                self.background_id = self.canvas.create_image(
                    hero_x, hero_y, anchor="nw", image=self.background_photo,
                )

        except Exception as exc:
            print("[GUI] Background resize error:", exc)

    def on_resize(self, event=None):
        if event and event.widget != self.root:
            return
        self.resize_background()

    # --------------------------------------------------------
    # CHAT
    # --------------------------------------------------------

    def add_chat(self, sender, message):
        message = str(message)
        self.chat_messages.append((sender, message))

        is_user = sender.lower() in ("you", "user")
        color = "#102B3A" if is_user else "#091927"
        fg = TEXT if is_user else "#C2F3FF"

        card = tk.Frame(
            self.chat_frame,
            bg=color,
            highlightbackground="#1A526A",
            highlightthickness=1,
            bd=0,
        )
        card.pack(fill="x", padx=8, pady=5)

        title = tk.Label(
            card,
            text="YOU" if is_user else "SPIDY",
            bg=color,
            fg=ACCENT if is_user else GREEN,
            font=("Segoe UI", 8, "bold"),
            anchor="w",
        )
        title.pack(fill="x", padx=10, pady=(7, 0))

        body = tk.Label(
            card,
            text=message,
            bg=color,
            fg=fg,
            font=("Segoe UI", 10),
            justify="left",
            anchor="w",
            wraplength=max(250, self.chat_width - 52),
        )
        body.pack(fill="x", padx=10, pady=7)

        if not is_user and ("```" in message or "    " in message):
            copy_button = self.make_button(
                card,
                "COPY CODE",
                lambda text=message: self.copy_code(text),
                "#16301D",
                ACCENT,
            )
            copy_button.pack(anchor="e", padx=8, pady=(0, 8))

        self.root.after(80, self.scroll_to_bottom)

    def copy_code(self, text):
        blocks = re.findall(
            r"```(?:\w+)?\s*\n(.*?)```",
            text,
            re.S,
        )
        result = "\n\n".join(blocks) if blocks else text

        self.root.clipboard_clear()
        self.root.clipboard_append(result)
        self.root.update()
        self.set_status("CODE COPIED", GREEN)

    def clear_chat(self, reset_conversation=True):
        if reset_conversation:
            if self.busy:
                self.set_status("WAIT FOR THE CURRENT RESPONSE", YELLOW)
                return
            clear_spidy_chat()
            return

        for widget in self.chat_frame.winfo_children():
            widget.destroy()

        self.chat_messages.clear()
        self.add_chat("Spidy", "New conversation started. How can I help?")

    def resize_chat_frame(self, event):
        self.chat_canvas.itemconfigure(
            self.chat_frame_window,
            width=event.width,
        )

    def update_chat_scrollregion(self, event=None):
        # Limit scrolling to chat messages; the hologram has a fixed viewport.
        bounds = self.chat_canvas.bbox(self.chat_frame_window)
        if bounds is None:
            bounds = (0, 0, self.chat_width - 10, 1)
        self.chat_canvas.configure(scrollregion=bounds)

    def scroll_to_bottom(self):
        try:
            self.chat_canvas.yview_moveto(1.0)
        except tk.TclError:
            pass

    def on_mousewheel(self, event):
        try:
            self.chat_canvas.yview_scroll(
                int(-1 * (event.delta / 120)),
                "units",
            )
        except (tk.TclError, AttributeError):
            pass

    def scroll_chat(self, amount):
        try:
            self.chat_canvas.yview_scroll(amount, "units")
        except tk.TclError:
            pass

    # --------------------------------------------------------
    # TEXT COMMANDS
    # --------------------------------------------------------

    def on_send(self, event=None):
        command = self.command_entry.get().strip()

        if not command:
            return "break"

        if self.busy:
            self.set_status("BUSY - PLEASE WAIT", YELLOW)
            return "break"

        self.command_entry.delete(0, tk.END)
        self.add_chat("You", command)
        self.run_command(command)
        return "break"

    def run_command(self, command):
        self.busy = True
        self.set_status("PROCESSING", YELLOW)

        if self.vision_enabled and self._is_vision_command(command):
            if self.solar_hologram_active:
                self.solar_resume_after_vision = True
                self.close_solar_hologram()
            elif self.orbit_gesture_enabled:
                self.stop_orbit_gestures()
            if self.gesture_enabled:
                self.toggle_gesture()
            self.begin_vision_analysis()

        threading.Thread(
            target=self.command_worker,
            args=(command,),
            daemon=True,
        ).start()

    def command_worker(self, command):
        try:
            if self.vision_analysis_active:
                deadline = time.monotonic() + 8.0
                camera_busy = True
                while time.monotonic() < deadline:
                    with self.face_lock:
                        camera_busy = (
                            self.face_camera is not None
                            or self.face_camera_opening
                        )
                    orbit_thread = self.orbit_gesture_thread
                    camera_busy = camera_busy or bool(
                        orbit_thread and orbit_thread.is_alive()
                    )
                    gesture_thread = self.gesture_thread
                    camera_busy = camera_busy or bool(
                        gesture_thread and gesture_thread.is_alive()
                    )
                    if not camera_busy:
                        break
                    time.sleep(0.05)
                if camera_busy:
                    raise RuntimeError("Camera abhi hand/face tracker ke use mein hai. Thodi der baad try karo.")

            result = process_command(command)
            if result is None:
                result = "Command completed."

            # Emotion analysis is optional: it must never interrupt Spidy's reply.
            emotion_data = None
            if EMOTION_AVAILABLE and callable(analyze_emotion):
                try:
                    candidate = analyze_emotion(str(command))
                    if isinstance(candidate, dict) and candidate.get("success"):
                        emotion_data = candidate
                except Exception as emotion_exc:
                    print("[EMOTION] Analysis skipped:", emotion_exc)

            self.events.put(("command_done", (str(result), emotion_data)))

        except Exception as exc:
            self.events.put(("command_error", str(exc)))

    # --------------------------------------------------------
    # VOICE
    # --------------------------------------------------------

    def toggle_voice(self):
        self.voice_enabled = not self.voice_enabled

        button = self.control_buttons["SPEAKER: ON"][0]
        button.configure(
            text="SPEAKER: ON" if self.voice_enabled else "SPEAKER: OFF",
            fg=GREEN if self.voice_enabled else RED,
        )

        if not self.voice_enabled:
            try:
                stop_voice()
            except Exception:
                pass

        self.set_status(
            "SPEAKER ENABLED" if self.voice_enabled else "SPEAKER DISABLED"
        )

    def run_voice_test(self):
        if not self.voice_enabled:
            self.set_status("ENABLE SPEAKER FIRST", YELLOW)
            return

        threading.Thread(
            target=self.voice_test_worker,
            daemon=True,
        ).start()

    def voice_test_worker(self):
        try:
            if test_voice():
                self.events.put(("info", "Voice test finished."))
            else:
                self.events.put(("voice_error", "Voice playback did not finish. Check Windows sound output."))
        except Exception as exc:
            self.events.put(("command_error", f"Voice test failed: {exc}"))

    def open_voice_setup(self):
        if self.voice_dialog is not None:
            try:
                if self.voice_dialog.winfo_exists():
                    self.voice_dialog.lift()
                    return
            except tk.TclError:
                pass

        dialog = tk.Toplevel(self.root)
        self.voice_dialog = dialog
        dialog.title("Spidy Voice Setup")
        dialog.configure(bg=PANEL)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.geometry("470x260")
        dialog.protocol("WM_DELETE_WINDOW", self.close_voice_setup)

        tk.Label(
            dialog, text="SPIDY VOICE", bg=PANEL, fg=TEXT,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", padx=22, pady=(18, 2))
        tk.Label(
            dialog, text="Choose one of the offline voices installed in Windows.",
            bg=PANEL, fg=MUTED, font=("Segoe UI", 9),
        ).pack(anchor="w", padx=22, pady=(0, 14))

        self.voice_choice_var = tk.StringVar(master=dialog, value="Loading voices…")
        self.voice_combo = ttk.Combobox(
            dialog, textvariable=self.voice_choice_var, state="disabled",
            font=("Segoe UI", 10), width=42,
        )
        self.voice_combo.pack(fill="x", padx=22, pady=4)
        self.voice_status_label = tk.Label(
            dialog, text="Finding available voices…", bg=PANEL, fg="#A9DDBE",
            font=("Segoe UI", 9), anchor="w",
        )
        self.voice_status_label.pack(fill="x", padx=22, pady=(8, 4))

        buttons = tk.Frame(dialog, bg=PANEL)
        buttons.pack(fill="x", padx=22, pady=(13, 0))
        self.make_button(buttons, "TEST VOICE", self.preview_selected_voice, PANEL_LIGHT, YELLOW).pack(side="left", padx=(0, 8))
        self.make_button(buttons, "USE VOICE", self.apply_selected_voice, PANEL_LIGHT, GREEN).pack(side="left", padx=8)
        self.make_button(buttons, "CLOSE", self.close_voice_setup, PANEL_LIGHT, TEXT).pack(side="right")

        threading.Thread(target=self.voice_choices_worker, daemon=True).start()

    def voice_choices_worker(self):
        try:
            voices = list_voices()
            self.events.put(("voice_choices_loaded", (voices, get_selected_voice(), "")))
        except Exception as exc:
            self.events.put(("voice_choices_loaded", ([], "", str(exc))))

    def on_voice_choices_loaded(self, payload):
        voices, selected_id, error = payload
        try:
            if self.voice_dialog is None or not self.voice_dialog.winfo_exists():
                return
        except tk.TclError:
            return

        if error:
            self.voice_status_label.configure(text=f"Could not load Windows voices: {error[:110]}", fg=RED)
            return
        if not voices:
            self.voice_status_label.configure(text="No installed Windows speech voices were found.", fg=YELLOW)
            return

        self.voice_choice_map = {}
        for voice in voices:
            name = str(voice.get("name", "Windows voice"))
            language = str(voice.get("language", ""))
            gender = str(voice.get("gender", "")).strip()
            details = " · ".join(part for part in (language, gender) if part)
            label = f"{name} ({details})" if details else name
            self.voice_choice_map[label] = voice["id"]

        labels = list(self.voice_choice_map)
        self.voice_combo.configure(values=labels, state="readonly")
        current_label = next(
            (label for label, voice_id in self.voice_choice_map.items() if voice_id == selected_id),
            labels[0],
        )
        self.voice_choice_var.set(current_label)
        self.voice_status_label.configure(
            text=f"{len(voices)} voices ready · Microsoft Mark is the new default.",
            fg="#A9DDBE",
        )

    def selected_voice_option(self):
        if self.voice_choice_var is None:
            return None, None
        label = self.voice_choice_var.get()
        return self.voice_choice_map.get(label), label

    def preview_selected_voice(self):
        if not self.voice_enabled:
            self.voice_status_label.configure(text="Turn SPEAKER ON before previewing a voice.", fg=YELLOW)
            return
        voice_id, label = self.selected_voice_option()
        if not voice_id:
            self.voice_status_label.configure(text="Wait for the voice list to finish loading.", fg=YELLOW)
            return
        self.voice_status_label.configure(text=f"Playing a sample with {label}…", fg="#A9DDBE")
        threading.Thread(
            target=self.voice_preview_worker,
            args=(voice_id, label),
            daemon=True,
        ).start()

    def voice_preview_worker(self, voice_id, label):
        try:
            ok = speak("Hello Nishant. This is Spidy speaking with this voice.", wait=True, voice_id=voice_id)
            self.events.put(("voice_preview_done", (label, "" if ok else "Windows speech playback failed.")))
        except Exception as exc:
            self.events.put(("voice_preview_done", (label, str(exc))))

    def apply_selected_voice(self):
        voice_id, label = self.selected_voice_option()
        if not voice_id:
            self.voice_status_label.configure(text="Select a voice after the list loads.", fg=YELLOW)
            return
        if not set_voice(voice_id):
            self.voice_status_label.configure(text="Could not save this voice selection.", fg=RED)
            return
        self.voice_status_label.configure(text=f"{label} is now Spidy’s voice.", fg=GREEN)
        self.set_status(f"VOICE CHANGED · {label}", GREEN)

    def close_voice_setup(self):
        dialog = self.voice_dialog
        self.voice_dialog = None
        self.voice_combo = None
        self.voice_status_label = None
        self.voice_choice_var = None
        self.voice_choice_map = {}
        if dialog is not None:
            try:
                dialog.destroy()
            except tk.TclError:
                pass

    def start_listening(self):
        if self.busy or self.listening:
            self.set_status("ALREADY LISTENING / BUSY", YELLOW)
            return

        if self.wake_word_enabled:
            self.set_status("TURN OFF WAKE WORD FIRST", YELLOW)
            return

        self.listening = True
        self.busy = True
        self.control_buttons["MIC: LISTEN"][0].configure(
            text="MIC: LISTENING", state="disabled", fg=YELLOW,
        )
        self.control_buttons["CANCEL MIC"][0].configure(state="normal")
        self.set_status("MIC CALIBRATING · WAIT", YELLOW)
        self.info_label.configure(
            text=(
                f"Preparing {self.microphone_device_var.get()}. Wait about one second, "
                "then speak within 10 seconds."
            )
        )

        threading.Thread(
            target=self.listen_worker,
            daemon=True,
        ).start()

    def listen_worker(self):
        try:
            command = recognize_audio(timeout=10, phrase_time_limit=10)
            self.events.put(("listen_done", command))
        except Exception as exc:
            self.events.put(("command_error", f"Microphone error: {exc}"))

    def reset_mic_controls(self):
        if not hasattr(self, "control_buttons"):
            return
        self.control_buttons["MIC: LISTEN"][0].configure(
            text="MIC: LISTEN", state="normal", fg=ACCENT,
        )
        self.control_buttons["CANCEL MIC"][0].configure(state="disabled")

    def test_microphone(self):
        if self.busy or self.listening:
            self.set_status("WAIT FOR THE CURRENT AUDIO TASK", YELLOW)
            return
        self.busy = True
        self.mic_test_active = True
        self.control_buttons["TEST MIC"][0].configure(state="disabled")
        self.set_status("MIC TEST · SPEAK FOR 2 SECONDS", YELLOW)
        threading.Thread(
            target=self.microphone_test_worker,
            daemon=True,
        ).start()

    def microphone_test_worker(self):
        result = test_microphone_input(duration=2.0)
        self.events.put(("mic_test_done", str(result)))

    def start_microphone_device_scan(self):
        if self.closing:
            return
        threading.Thread(
            target=self.microphone_device_scan_worker,
            daemon=True,
        ).start()

    def microphone_device_scan_worker(self):
        devices = list_microphone_devices()
        self.events.put(("microphone_devices", devices))

    def select_microphone_device(self, label):
        device_index = self.microphone_device_map.get(label)
        set_microphone_device(device_index)
        self.info_label.configure(text=f"Microphone input selected: {label}")
        self.set_status("MIC INPUT SELECTED", GREEN)

    def stop_listening(self):
        self.listening = False
        self.wake_stop_event.set()

        try:
            stop_voice()
        except Exception:
            pass

        self.set_status("MIC STOP REQUESTED", YELLOW)

    def toggle_wake_word(self):
        if self.wake_word_enabled:
            self.wake_word_enabled = False
            self.wake_stop_event.set()

            self.control_buttons["WAKE WORD: OFF"][0].configure(
                text="WAKE WORD: OFF",
                fg="#B9A0FF",
            )
            self.set_status("WAKE WORD DISABLED")
            return

        if self.busy or self.listening:
            self.set_status("STOP CURRENT LISTENING FIRST", YELLOW)
            return

        self.wake_word_enabled = True
        self.wake_stop_event.clear()

        self.control_buttons["WAKE WORD: OFF"][0].configure(
            text="WAKE WORD: ON",
            fg=GREEN,
        )

        self.set_status("WAITING FOR SPIDY")

        self.wake_thread = threading.Thread(
            target=self.wake_word_worker,
            daemon=True,
        )
        self.wake_thread.start()

    def wake_word_worker(self):
        while (
            not self.wake_stop_event.is_set()
            and self.wake_word_enabled
            and not self.closing
        ):
            try:
                phrase = recognize_audio(timeout=2, phrase_time_limit=4)
            except TypeError:
                try:
                    phrase = recognize_audio()
                except Exception as exc:
                    self.events.put(("command_error", f"Wake microphone error: {exc}"))
                    break
            except Exception as exc:
                self.events.put(("command_error", f"Wake microphone error: {exc}"))
                break

            if not phrase:
                continue

            normalized = str(phrase).lower().strip()
            words = normalized.split()

            if not any(alias in words for alias in WAKE_ALIASES):
                continue

            remaining = normalized
            for alias in WAKE_ALIASES:
                remaining = re.sub(
                    rf"\b{re.escape(alias)}\b",
                    "",
                    remaining,
                )

            remaining = remaining.strip(" ,.!?")
            self.events.put(("wake_prompt", None))

            if remaining:
                self.events.put(("wake_command", remaining))
                break

            try:
                command = recognize_audio(timeout=10, phrase_time_limit=10)
            except TypeError:
                try:
                    command = recognize_audio()
                except Exception:
                    command = None
            except Exception:
                command = None

            if command:
                self.events.put(("wake_command", str(command)))
                break

        self.events.put(("wake_stopped", None))

    # --------------------------------------------------------
    # FACE RECOGNITION
    # --------------------------------------------------------

    def face_control_from_command(self, action):
        """Called by main.py when a voice command requests face control."""
        normalized = str(action).lower().strip()

        if normalized in ("start", "on", "enable"):
            self.events.put(("face_toggle_request", True))
        elif normalized in ("stop", "off", "disable"):
            self.events.put(("face_toggle_request", False))

    def toggle_face_recognition(self):
        self.set_face_requested(not self.face_requested)

    def set_face_requested(self, enabled):
        if enabled and self.orbit_gesture_enabled:
            self.set_status("TURN ORBIT CONTROL OFF TO USE FACE CAMERA", YELLOW)
            return

        self.face_requested = bool(enabled)
        self.face_enabled = self.face_requested

        button = self.control_buttons["FACE: ON"][0]
        button.configure(
            text="FACE: ON" if self.face_requested else "FACE: OFF",
            fg=GREEN if self.face_requested else RED,
        )

        if not self.face_requested:
            self.face_status_label.configure(text="FACE: OFF", fg=RED)
            self.release_face_camera()
            self.set_status("FACE RECOGNITION DISABLED")
        else:
            self.face_status_label.configure(
                text="FACE: STARTING",
                fg=YELLOW,
            )
            self.start_face_recognition()

    def start_face_recognition(self):
        if (
            not self.face_requested
            or self.closing
            or self.vision_analysis_active
            or self.orbit_gesture_enabled
        ):
            return

        if cv2 is None:
            self.face_status_label.configure(
                text="FACE: OPENCV MISSING",
                fg=RED,
            )
            return

        if self.face_thread and self.face_thread.is_alive():
            return

        with self.face_lock:
            self.face_camera_opening = True
        self.face_thread = threading.Thread(
            target=self.face_worker,
            daemon=True,
        )
        self.face_thread.start()

    def face_worker(self):
        """
        Capture frames and pass them to identify_person(frame).
        Camera index 0 is the default webcam.
        """
        camera = None

        try:
            if not self.face_requested or self.vision_analysis_active:
                return

            camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            if not camera.isOpened():
                camera.release()
                camera = cv2.VideoCapture(0)

            if not camera.isOpened():
                self.events.put(("face_status", "FACE: CAMERA UNAVAILABLE"))
                return

            if not self.face_requested or self.vision_analysis_active:
                return

            with self.face_lock:
                self.face_camera = camera

            self.events.put(("face_status", "FACE: SCANNING"))

            while self.face_requested and not self.closing:
                ok, frame = camera.read()

                if not ok or frame is None:
                    self.events.put(("face_status", "FACE: CAMERA READ ERROR"))
                    break

                try:
                    result = identify_person(frame)
                except Exception as exc:
                    self.events.put(("face_status", f"FACE ERROR: {exc}"))
                    break

                identity = None

                if isinstance(result, dict):
                    if result.get("recognized"):
                        identity = result.get("name")
                    elif result.get("name"):
                        identity = result.get("name")
                elif isinstance(result, str) and result.strip():
                    identity = result.strip()

                if not identity:
                    try:
                        identity = get_current_identity()
                    except Exception:
                        identity = None

                if identity:
                    self.current_identity = identity
                    self.events.put(("face_status", f"FACE: {identity}"))
                else:
                    self.events.put(("face_status", "FACE: SCANNING"))

                # Keep the scanning loop from consuming excessive CPU.
                threading.Event().wait(0.15)

        except Exception as exc:
            self.events.put(("face_status", f"FACE ERROR: {exc}"))

        finally:
            if camera is not None:
                try:
                    camera.release()
                except Exception:
                    pass

            with self.face_lock:
                if self.face_camera is camera:
                    self.face_camera = None
                self.face_camera_opening = False

            self.face_scanning = False

            if not self.closing and not self.face_requested:
                self.events.put(("face_status", "FACE: OFF"))

    def release_face_camera(self):
        # The worker releases its own camera in its finally block.
        # Avoid using the camera from two threads at once.
        self.face_scanning = False

    # --------------------------------------------------------
    # VISION
    # --------------------------------------------------------

    @staticmethod
    def _is_vision_command(command):
        normalized = " ".join(str(command).casefold().split()).rstrip(" ?.! ")
        prefixes = (
            "vision", "analyze vision", "analyse vision", "analyze camera",
            "analyse camera", "look at camera", "look at the camera",
            "describe the scene", "what do you see",
        )
        return any(
            normalized == item
            or normalized.startswith(item + " ")
            or normalized.startswith(item + ":")
            or normalized.startswith(item + ",")
            for item in prefixes
        )

    def toggle_vision(self):
        if not VISION_AVAILABLE:
            reason = VISION_ERROR or "Vision module import nahi ho paya."
            if "no module named 'vision'" in reason.casefold():
                fix = "\n\nvision.py ko main.py aur gui.py ke saath ek hi folder mein rakho."
            elif "no module named 'cv2'" in reason.casefold():
                fix = (
                    "\n\nProject ke .venv mein OpenCV install karke GUI ko usi .venv se chalao."
                    "\nCommand: .venv\\Scripts\\python.exe -m pip install opencv-python"
                )
            else:
                fix = "\n\nProject ke original .venv se gui.py chalao aur teeno files same folder mein rakho."
            messagebox.showwarning(
                "Vision unavailable",
                f"Vision load nahi hui.\n\nReason: {reason}{fix}",
            )
            return
        if self.vision_analysis_active or self.screen_analysis_active:
            return

        enabled = not self.vision_enabled
        self.vision_enabled = bool(set_vision_enabled(enabled))
        button = self.control_buttons["VISION: OFF"][0]
        button.configure(
            text="VISION: ON" if self.vision_enabled else "VISION: OFF",
            fg="#71CFEA" if self.vision_enabled else RED,
        )
        self.control_buttons["ANALYZE VIEW"][0].configure(
            state="normal" if self.vision_enabled else "disabled"
        )
        self.control_buttons["ANALYZE SCREEN"][0].configure(
            state="normal" if self.vision_enabled else "disabled"
        )
        self.vision_status_label.configure(
            text="VISION: ON · MANUAL SNAPSHOTS" if self.vision_enabled else "VISION: OFF",
            fg="#71CFEA" if self.vision_enabled else RED,
        )
        self.info_label.configure(
            text=(
                "Vision ready. Analyze the camera view or take a one-time screen snapshot."
                if self.vision_enabled
                else "Vision is off. Turn it on to analyze a camera image."
            )
        )
        self.set_status(
            "VISION ENABLED" if self.vision_enabled else "VISION DISABLED",
            ACCENT if self.vision_enabled else MUTED,
        )

    def analyze_vision_now(self):
        if not self.vision_enabled:
            self.set_status("TURN VISION ON FIRST", YELLOW)
            return
        if self.busy:
            self.set_status("WAIT FOR THE CURRENT RESPONSE", YELLOW)
            return

        command = "vision: Describe the scene and prominent visible objects. Reply in Hinglish."
        self.add_chat("You", "Analyze the current camera view")
        self.run_command(command)

    def analyze_screen_now(self):
        if not self.vision_enabled:
            self.set_status("TURN VISION ON FIRST", YELLOW)
            return
        if self.busy or self.vision_analysis_active:
            self.set_status("WAIT FOR THE CURRENT RESPONSE", YELLOW)
            return

        self.busy = True
        self.screen_analysis_active = True
        self.control_buttons["ANALYZE SCREEN"][0].configure(state="disabled")
        self.add_chat("You", "Analyze what is visible on my screen")
        self.set_status("CAPTURING SCREEN SNAPSHOT", YELLOW)
        threading.Thread(
            target=self.screen_analysis_worker,
            daemon=True,
        ).start()

    def screen_analysis_worker(self):
        try:
            result = analyze_vision_screen(
                "Describe the visible desktop, active application, and readable text. "
                "Only report what is visibly shown; reply naturally in Hinglish."
            )
            self.events.put(("screen_analysis_done", str(result)))
        except Exception as exc:
            self.events.put(("screen_analysis_done", f"Screen analysis error: {exc}"))

    def begin_vision_analysis(self):
        if self.vision_analysis_active:
            return
        self.vision_analysis_active = True
        self.resume_face_after_vision = (
            self.face_requested
            or self.resume_face_after_orbit
            or self.resume_face_after_gesture
        )
        if self.face_requested:
            self.set_face_requested(False)
            self.face_status_label.configure(
                text="FACE: PAUSED FOR VISION",
                fg=YELLOW,
            )

        self.control_buttons["VISION: OFF"][0].configure(state="disabled")
        self.control_buttons["ANALYZE VIEW"][0].configure(state="disabled")
        self.control_buttons["ANALYZE SCREEN"][0].configure(state="disabled")
        self.control_buttons["FACE: ON"][0].configure(state="disabled")
        self.vision_status_label.configure(text="VISION: CAPTURING", fg=YELLOW)
        self.set_status("CAPTURING CAMERA IMAGE", YELLOW)

    def finish_vision_analysis(self):
        if not self.vision_analysis_active:
            return

        restore_face = (
            self.resume_face_after_vision
            or self.resume_face_after_orbit
            or self.resume_face_after_gesture
        )
        self.resume_face_after_vision = False
        self.vision_analysis_active = False
        self.control_buttons["VISION: OFF"][0].configure(state="normal")
        self.control_buttons["FACE: ON"][0].configure(state="normal")
        self.control_buttons["ANALYZE VIEW"][0].configure(
            state="normal" if self.vision_enabled else "disabled"
        )
        self.control_buttons["ANALYZE SCREEN"][0].configure(
            state="normal" if self.vision_enabled else "disabled"
        )
        self.vision_status_label.configure(
            text="VISION: ON · MANUAL SNAPSHOTS" if self.vision_enabled else "VISION: OFF",
            fg="#71CFEA" if self.vision_enabled else RED,
        )

        resume_solar = self.solar_resume_after_vision
        if resume_solar:
            self.resume_face_after_gesture = False
            self.root.after(
                450,
                lambda restore=restore_face: self.reopen_solar_after_vision(restore),
            )
            restore_face = False

        orbit_thread = self.orbit_gesture_thread
        if resume_solar:
            self.resume_face_after_gesture = False
        elif orbit_thread and orbit_thread.is_alive():
            self.resume_face_after_orbit = restore_face
            self.resume_face_after_gesture = False
            restore_face = False
        else:
            gesture_thread = self.gesture_thread
            if gesture_thread and gesture_thread.is_alive():
                self.resume_face_after_gesture = restore_face
                self.resume_face_after_orbit = False
                restore_face = False
            else:
                self.resume_face_after_gesture = False
                self.resume_face_after_orbit = False

        if restore_face and not self.closing:
            self.face_requested = True
            self.face_enabled = True
            self.control_buttons["FACE: ON"][0].configure(
                text="FACE: ON",
                fg=GREEN,
            )
            self.face_status_label.configure(
                text="FACE: STARTING",
                fg=YELLOW,
            )
            self.root.after(250, self.start_face_recognition)

    # --------------------------------------------------------
    # GESTURE CONTROL
    # --------------------------------------------------------

    def toggle_gesture(self):
        if self.orbit_gesture_enabled:
            messagebox.showinfo(
                "Camera already in use",
                "Pehle ORBIT control OFF karo, phir GESTURE control chalao.",
            )
            return
        if not GESTURE_AVAILABLE:
            messagebox.showwarning(
                "Gesture control",
                "gesture_control.py is not available.",
            )
            return

        self.gesture_enabled = not self.gesture_enabled

        self.control_buttons["GESTURE: OFF"][0].configure(
            text="GESTURE: ON" if self.gesture_enabled else "GESTURE: OFF",
            fg=GREEN if self.gesture_enabled else RED,
        )

        self.gesture_status_label.configure(
            text="GESTURE: ON" if self.gesture_enabled else "GESTURE: OFF",
            fg=GREEN if self.gesture_enabled else RED,
        )

        if self.gesture_enabled:
            self.resume_face_after_gesture = self.face_requested
            if self.face_requested:
                self.set_face_requested(False)
            self.start_gesture_control()
        else:
            try:
                if self.gesture_controller:
                    stop = getattr(self.gesture_controller, "stop", None)
                    close = getattr(self.gesture_controller, "close", None)
                    if callable(stop):
                        stop()
                    elif callable(close):
                        close()
            except Exception:
                pass

    def start_gesture_control(self):
        if not GESTURE_AVAILABLE or not self.gesture_enabled:
            return

        if self.gesture_thread and self.gesture_thread.is_alive():
            return

        self.gesture_thread = threading.Thread(
            target=self.gesture_worker,
            daemon=True,
        )
        self.gesture_thread.start()

    def gesture_worker(self):
        try:
            controller = GestureController()
            self.gesture_controller = controller

            if hasattr(controller, "run"):
                controller.run()
            elif hasattr(controller, "start"):
                controller.start()
            else:
                self.events.put((
                    "info",
                    "GestureController has no run() or start() method.",
                ))
        except Exception as exc:
            self.events.put(("command_error", f"Gesture error: {exc}"))
        finally:
            self.events.put(("gesture_stopped", None))

    def toggle_solar_hologram(self):
        if self.solar_hologram_active:
            self.close_solar_hologram()
        else:
            self.open_solar_hologram()

    def stop_orbit_gestures(self):
        self.orbit_gesture_enabled = False
        controller = self.orbit_gesture_controller
        if controller is not None:
            controller.stop()

    def open_solar_hologram(self, restore_face_after_close=None):
        if self.closing or self.vision_analysis_active:
            return
        if not SOLAR_HOLOGRAM_AVAILABLE:
            messagebox.showwarning(
                "Solar hologram unavailable",
                f"3D solar view load nahi hui.\n\nReason: {SOLAR_HOLOGRAM_ERROR}",
            )
            return
        if self.solar_hologram_active and self.solar_hologram_window:
            try:
                self.solar_hologram_window.window.lift()
                return
            except tk.TclError:
                self.solar_hologram_active = False
        if self.orbit_gesture_thread and self.orbit_gesture_thread.is_alive():
            self.set_status("CAMERA TRACKER IS CLOSING", YELLOW)
            return

        self.resume_face_after_orbit = (
            self.face_requested
            if restore_face_after_close is None
            else bool(restore_face_after_close)
        )
        if self.face_requested:
            self.set_face_requested(False)
        self.solar_hologram_active = True
        try:
            self.solar_hologram_window = SolarHologramWindow(
                self.root,
                self.on_solar_hologram_closed,
            )
            self.root.withdraw()
        except Exception as exc:
            self.solar_hologram_active = False
            self.solar_hologram_window = None
            if self.resume_face_after_orbit and not self.closing:
                self.resume_face_after_orbit = False
                self.set_face_requested(True)
            messagebox.showerror("Solar hologram", f"3D view open nahi hui:\n{exc}")
            return

        self.control_buttons["SOLAR VIEW"][0].configure(
            text="SOLAR: ON", fg="#83D8FF"
        )
        if not HOLOGRAM_GESTURES_AVAILABLE or cv2 is None:
            reason = HOLOGRAM_GESTURE_ERROR or "OpenCV available nahi hai."
            self.solar_hologram_window.set_camera_status(f"CAMERA ERROR · {reason}")
            self.events.put(("orbit_stopped", None))
            return

        self.orbit_gesture_enabled = True
        self.orbit_gesture_thread = threading.Thread(
            target=self.orbit_gesture_worker,
            daemon=True,
        )
        self.orbit_gesture_thread.start()

    def close_solar_hologram(self):
        window = self.solar_hologram_window
        if window is not None:
            window.close()
        else:
            self.on_solar_hologram_closed()

    def reopen_solar_after_vision(self, restore_face):
        self.solar_resume_after_vision = False
        self.open_solar_hologram(restore_face)

    def on_solar_hologram_closed(self):
        self.solar_hologram_active = False
        self.orbit_gesture_enabled = False
        controller = self.orbit_gesture_controller
        if controller is not None:
            controller.stop()
        self.solar_hologram_window = None
        try:
            self.control_buttons["SOLAR VIEW"][0].configure(
                text="SOLAR VIEW", fg="#83D8FF"
            )
        except (KeyError, tk.TclError):
            pass
        if not self.closing:
            self.root.deiconify()
            self.root.lift()
            self.set_status("SOLAR HOLOGRAM CLOSED", MUTED)

    def orbit_gesture_worker(self):
        try:
            deadline = time.monotonic() + 5.0
            while not self.closing and self.orbit_gesture_enabled:
                with self.face_lock:
                    camera_busy = (
                        self.face_camera is not None
                        or self.face_camera_opening
                    )
                if not camera_busy:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Face camera close nahi hua. FACE control OFF karke dobara try karo.")
                time.sleep(0.05)

            if self.closing or not self.orbit_gesture_enabled:
                return

            controller = HologramGestureController(self.report_orbit_motion)
            self.orbit_gesture_controller = controller
            controller.run()
        except Exception as exc:
            self.events.put(("orbit_error", str(exc)))
        finally:
            self.events.put(("orbit_stopped", None))

    def report_orbit_motion(
        self, dx, dy, zoom_factor, status, pointer, pinching,
        left_aim=None, both_hands=None,
    ):
        with self.orbit_motion_lock:
            self.pending_orbit_motion[0] += dx
            self.pending_orbit_motion[1] += dy
            self.pending_orbit_motion[2] *= zoom_factor
            self.orbit_gesture_status = status
        window = self.solar_hologram_window
        if window is not None and not window.closed:
            window.set_hand_state(
                dx, dy, zoom_factor, status, pointer, pinching,
                left_aim, both_hands,
            )

    # --------------------------------------------------------
    # SYSTEM MONITOR
    # --------------------------------------------------------

    def update_system_stats(self):
        if self.closing:
            return

        try:
            cpu = psutil.cpu_percent(interval=None)
            ram = psutil.virtual_memory().percent

            self.cpu_label.configure(text=f"CPU   {cpu:.1f}%")
            self.ram_label.configure(text=f"RAM   {ram:.1f}%")

            self.cpu_bar.delete("all")
            self.ram_bar.delete("all")

            self.cpu_bar.create_rectangle(
                0, 0,
                max(0, min(self.system_bar_width, int(self.system_bar_width * cpu / 100))), 9,
                fill=ACCENT,
                outline="",
            )
            self.ram_bar.create_rectangle(
                0, 0,
                max(0, min(self.system_bar_width, int(self.system_bar_width * ram / 100))), 9,
                fill=YELLOW,
                outline="",
            )

        except Exception as exc:
            print("[SYSTEM] Stats error:", exc)

        self.root.after(1200, self.update_system_stats)

    # --------------------------------------------------------
    # HUD ANIMATION
    # --------------------------------------------------------

    def animate_hud(self):
        if self.closing:
            return

        self.rotation = (self.rotation + 4) % 360
        self.pulse = (self.pulse + 1) % 100

        if self.orbit_gesture_enabled:
            with self.orbit_motion_lock:
                dx, dy, zoom_factor = self.pending_orbit_motion
                self.pending_orbit_motion[:] = [0.0, 0.0, 1.0]
            self.orb_yaw = (self.orb_yaw + dx * 380.0) % 360.0
            self.orb_pitch = max(-78.0, min(78.0, self.orb_pitch - dy * 320.0))
            self.orb_zoom = max(0.72, min(1.52, self.orb_zoom * zoom_factor))

        try:
            self.update_orb()
            self.update_hologram_interface()
            self.update_chat_hologram()
        except tk.TclError:
            return

        self.root.after(60, self.animate_hud)

    # --------------------------------------------------------
    # EVENT QUEUE
    # --------------------------------------------------------

    def process_events(self):
        if self.closing:
            return

        try:
            while True:
                event, payload = self.events.get_nowait()

                if event == "conversation_cleared":
                    self.clear_chat(reset_conversation=False)

                elif event == "command_done":
                    self.busy = False

                    # Accept the older string payload too, for compatibility.
                    if isinstance(payload, tuple) and len(payload) == 2:
                        response, emotion_data = payload
                    else:
                        response, emotion_data = str(payload), None

                    response = str(response)
                    self.add_chat("Spidy", response)
                    self.set_status("READY")
                    self.finish_vision_analysis()

                    if isinstance(emotion_data, dict) and emotion_data.get("success"):
                        emotion = str(emotion_data.get("emotion", "neutral")).upper()
                        sticker = str(emotion_data.get("sticker", ""))
                        intensity = str(emotion_data.get("intensity", "unknown")).upper()
                        confidence = emotion_data.get("confidence")
                        try:
                            confidence_text = f"{float(confidence):.0%}"
                        except (TypeError, ValueError):
                            confidence_text = "N/A"
                        self.info_label.configure(
                            text=(
                                f"EMOTION: {emotion} {sticker}\n"
                                f"INTENSITY: {intensity}  ·  CONFIDENCE: {confidence_text}"
                            ),
                            fg=ACCENT,
                        )

                    if self.voice_enabled and response:
                        threading.Thread(
                            target=self.safe_speak,
                            args=(response,),
                            daemon=True,
                        ).start()

                elif event == "command_error":
                    self.busy = False
                    self.listening = False
                    self.reset_mic_controls()
                    self.add_chat("Spidy", f"Error: {payload}")
                    self.set_status("ERROR", RED)
                    self.finish_vision_analysis()

                elif event == "screen_analysis_done":
                    self.busy = False
                    self.screen_analysis_active = False
                    self.control_buttons["ANALYZE SCREEN"][0].configure(
                        state="normal" if self.vision_enabled else "disabled"
                    )
                    self.add_chat("Spidy", payload)
                    self.set_status("READY")
                    if self.voice_enabled and payload:
                        threading.Thread(
                            target=self.safe_speak,
                            args=(payload,),
                            daemon=True,
                        ).start()

                elif event == "mic_test_done":
                    self.busy = False
                    self.mic_test_active = False
                    self.control_buttons["TEST MIC"][0].configure(state="normal")
                    self.add_chat("Spidy", payload)
                    signal_ok = "mic signal aa raha hai" in str(payload).casefold()
                    self.set_status(
                        "MIC SIGNAL OK" if signal_ok else "CHECK MIC INPUT",
                        GREEN if signal_ok else YELLOW,
                    )
                    self.info_label.configure(text=str(payload))

                elif event == "microphone_devices":
                    devices = list(payload or []) or [("Windows default microphone", None)]
                    self.microphone_devices = devices
                    self.microphone_device_map = dict(devices)
                    menu = self.microphone_menu["menu"]
                    menu.delete(0, "end")
                    for label, device_index in devices:
                        menu.add_command(
                            label=label,
                            command=lambda selected=label: self.select_microphone_device(selected),
                        )
                    current_index = get_microphone_device_index()
                    selected_label = next(
                        (label for label, index in devices if index == current_index),
                        devices[0][0],
                    )
                    self.microphone_device_var.set(selected_label)

                elif event == "listen_done":
                    was_listening = self.listening
                    self.listening = False
                    self.busy = False
                    self.reset_mic_controls()

                    if not was_listening:
                        self.set_status("LISTENING CANCELLED", MUTED)
                    elif payload:
                        command = str(payload).strip()
                        self.add_chat("You", command)
                        self.run_command(command)
                    else:
                        self.set_status("DIDN'T HEAR SPEECH · TRY AGAIN", YELLOW)
                        self.info_label.configure(
                            text=(
                                "No voice reached the listener. Check the selected mic and its input level, "
                                "then press MIC: LISTEN and wait for calibration to finish before speaking."
                            )
                        )

                elif event == "listen_reset":
                    self.listening = False
                    self.busy = False
                    self.reset_mic_controls()
                    self.set_status("READY")

                elif event == "wake_prompt":
                    self.set_status("WAKE WORD DETECTED", GREEN)

                elif event == "wake_command":
                    self.wake_word_enabled = False
                    self.control_buttons["WAKE WORD: OFF"][0].configure(
                        text="WAKE WORD: OFF",
                        fg="#B9A0FF",
                    )
                    self.add_chat("You", payload)
                    self.run_command(payload)

                elif event == "wake_stopped":
                    self.wake_word_enabled = False
                    self.control_buttons["WAKE WORD: OFF"][0].configure(
                        text="WAKE WORD: OFF",
                        fg="#B9A0FF",
                    )
                    if not self.closing and not self.busy:
                        self.set_status("READY")

                elif event == "face_status":
                    self.face_status_label.configure(text=payload)

                elif event == "face_toggle_request":
                    self.set_face_requested(bool(payload))

                elif event == "gesture_stopped":
                    self.gesture_controller = None
                    if (
                        self.resume_face_after_gesture
                        and not self.vision_analysis_active
                        and not self.orbit_gesture_enabled
                        and not self.closing
                    ):
                        self.resume_face_after_gesture = False
                        self.set_face_requested(True)

                elif event == "orbit_error":
                    if self.solar_hologram_window is not None:
                        self.solar_hologram_window.set_camera_status(
                            f"CAMERA ERROR · {payload}"
                        )
                    print("[SOLAR HOLOGRAM CAMERA]", payload)
                    if not self.solar_hologram_active:
                        self.add_chat("Spidy", f"3D hand control error: {payload}")
                        self.set_status("3D HAND CONTROL ERROR", RED)

                elif event == "orbit_stopped":
                    self.orbit_gesture_enabled = False
                    self.orbit_gesture_controller = None
                    self.control_buttons["SOLAR VIEW"][0].configure(
                        text="SOLAR: ON" if self.solar_hologram_active else "SOLAR VIEW",
                        fg="#83D8FF",
                    )
                    if (
                        self.resume_face_after_orbit
                        and not self.vision_analysis_active
                        and not self.solar_resume_after_vision
                        and not self.closing
                    ):
                        self.resume_face_after_orbit = False
                        self.set_face_requested(True)

                elif event == "voice_choices_loaded":
                    self.on_voice_choices_loaded(payload)

                elif event == "voice_preview_done":
                    label, error = payload
                    if self.voice_status_label is not None:
                        self.voice_status_label.configure(
                            text=f"Voice preview failed: {error[:100]}" if error else f"Preview finished: {label}",
                            fg=RED if error else GREEN,
                        )

                elif event == "voice_error":
                    print("[VOICE PLAYBACK]", payload)
                    self.set_status("VOICE PLAYBACK ERROR · CHECK TEST SPEAKER", RED)

                elif event == "info":
                    self.add_chat("Spidy", payload)

        except queue.Empty:
            pass

        self.root.after(100, self.process_events)

    def safe_speak(self, text):
        try:
            if not speak(str(text), wait=True):
                self.events.put(("voice_error", "Windows could not play Spidy's reply. Check the selected voice and sound output."))
        except Exception as exc:
            print("[VOICE] Speech error:", exc)
            self.events.put(("voice_error", str(exc)))

    def set_status(self, text, color=GREEN):
        try:
            self.status_label.configure(text=f"● {text}", fg=color)
            self.info_label.configure(text=str(text))
        except tk.TclError:
            pass

    # --------------------------------------------------------
    # SHUTDOWN
    # --------------------------------------------------------

    def on_close(self):
        self.closing = True
        self.wake_word_enabled = False
        self.wake_stop_event.set()
        self.face_requested = False
        self.gesture_enabled = False
        self.orbit_gesture_enabled = False
        if self.orbit_gesture_controller is not None:
            try:
                self.orbit_gesture_controller.stop()
            except Exception:
                pass
        if self.solar_hologram_window is not None:
            try:
                self.solar_hologram_window.close()
            except Exception:
                pass

        try:
            stop_voice()
        except Exception:
            pass

        try:
            if self.gesture_controller and hasattr(
                self.gesture_controller, "stop"
            ):
                self.gesture_controller.stop()
        except Exception:
            pass

        self.root.destroy()


def main():
    root = tk.Tk()
    app = SpidyGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
