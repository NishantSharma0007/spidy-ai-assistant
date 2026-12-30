"""Fullscreen hand-controlled cinematic battle scene used by the Solar View button."""
from __future__ import annotations

import math
import random
import threading
import time
import tkinter as tk
from pathlib import Path

try:
    from PIL import Image, ImageEnhance, ImageTk
except ImportError:  # The scene still opens, but character images need Pillow.
    Image = ImageEnhance = ImageTk = None


class SolarHologramWindow:
    """A photo-based 2.5D battle stage controlled by the existing camera gestures."""

    FIGHTERS = ("thor", "rival")
    LABELS = {"thor": "THOR", "rival": "ARMORED RIVAL"}
    COLORS = {"thor": "#68DFFF", "rival": "#FF813F"}

    def __init__(self, root, on_close):
        self.root = root
        self.on_close_callback = on_close
        self.window = tk.Toplevel(root)
        self.window.configure(bg="#05080E")
        self.window.attributes("-fullscreen", True)
        self.window.attributes("-topmost", True)
        self.window.focus_force()
        self.canvas = tk.Canvas(self.window, bg="#05080E", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)

        self.width = max(800, self.window.winfo_screenwidth())
        self.height = max(600, self.window.winfo_screenheight())
        self.center = (self.width / 2, self.height / 2)
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.fighters = {"thor": [0.355, 0.555], "rival": [0.655, 0.555]}
        self.selected_fighter = None
        self.drag_offset = (0.0, 0.0)
        self.hand_grabbed = False
        self.pointer = None
        self.pinching = False
        self.previous_pinching = False
        self.left_aim = None
        self.both_hands = None
        self.combined_active = False
        self.energy_charge = 0.0
        self.next_blast_time = 0.0
        self.explosions = []
        self.scene_shake = (0.0, 0.0)
        self.dual_center = (self.width * 0.5, self.height * 0.52)
        self.tracking_hint = "SHOW ONE HAND"
        self.camera_status = "CAMERA STARTING · SHOW ONE HAND"
        self.status_lock = threading.Lock()
        self.pending = {"dx": 0.0, "dy": 0.0, "zoom": 1.0, "pointer": None, "pinching": False, "status": "SHOW ONE HAND", "left_aim": None, "both_hands": None}
        self.closed = False
        self.frame = 0
        self.last_frame_time = time.monotonic()
        self.fight_epoch = self.last_frame_time
        self.mouse_dragging = False
        self.mouse_fighter = None
        self.mouse_last = None
        self._photo_cache = {}
        self._fighter_images = {}
        self._fighter_photo_sizes = {}
        self._background_photo = None
        self._background_id = None

        asset_dir = Path(__file__).resolve().parent
        self.background = None
        self.fighter_source = {}
        if Image is not None:
            try:
                self.background = Image.open(asset_dir / "battle_arena.png").convert("RGB")
                self.fighter_source = {
                    "thor": Image.open(asset_dir / "thor_sprite.png").convert("RGBA"),
                    "rival": Image.open(asset_dir / "villain_sprite.png").convert("RGBA"),
                }
            except (OSError, ValueError):
                self.background = None
                self.fighter_source = {}

        # Warm sparks drift across the defocused battle stage.
        rng = random.Random(5082)
        self.embers = [
            [rng.random(), rng.uniform(0.12, 1.0), rng.uniform(0.000035, 0.00012), rng.choice(("#FFB466", "#FF7C43", "#87DFFF"))]
            for _ in range(58)
        ]

        self.window.bind("<Escape>", self.close)
        self.window.bind("<F11>", self.close)
        self.window.bind("<Left>", lambda _event: self._keyboard_pan(-35, 0))
        self.window.bind("<Right>", lambda _event: self._keyboard_pan(35, 0))
        self.window.bind("<Up>", lambda _event: self._keyboard_pan(0, -30))
        self.window.bind("<Down>", lambda _event: self._keyboard_pan(0, 30))
        self.window.bind("<plus>", lambda _event: self._keyboard_zoom(1.08))
        self.window.bind("<minus>", lambda _event: self._keyboard_zoom(0.92))
        self.window.bind("r", lambda _event: self._reset_view())
        self.window.bind("<Button-1>", self._mouse_down)
        self.window.bind("<B1-Motion>", self._mouse_move)
        self.window.bind("<ButtonRelease-1>", self._mouse_up)
        self.window.bind("<MouseWheel>", self._mouse_wheel)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Configure>", self._resize)
        self.window.update_idletasks()
        self.width = max(800, self.canvas.winfo_width())
        self.height = max(600, self.canvas.winfo_height())
        self.center = (self.width / 2, self.height / 2)
        self._draw_background()
        self.animate()

    def set_camera_status(self, status):
        with self.status_lock:
            self.camera_status = str(status)

    def set_hand_state(self, dx, dy, zoom_factor, status, pointer, pinching, left_aim=None, both_hands=None):
        with self.status_lock:
            self.pending["dx"] += float(dx)
            self.pending["dy"] += float(dy)
            self.pending["zoom"] *= float(zoom_factor)
            self.pending["pointer"] = pointer
            self.pending["pinching"] = bool(pinching)
            self.pending["status"] = str(status)
            self.pending["left_aim"] = left_aim
            self.pending["both_hands"] = both_hands
            if not self.camera_status.startswith("CAMERA ERROR"):
                self.camera_status = f"CAMERA ON · {status}"

    def _resize(self, _event=None):
        if self.closed:
            return
        try:
            width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
            if width > 1 and height > 1 and (width, height) != (self.width, self.height):
                self.width, self.height = width, height
                self.center = (width / 2, height / 2)
                self._draw_background()
        except tk.TclError:
            pass

    def _draw_background(self):
        if self.background is None or ImageTk is None:
            self.canvas.configure(bg="#05080E")
            return
        w, h = self.width, self.height
        source_w, source_h = self.background.size
        scale = max(w / source_w, h / source_h)
        resized = self.background.resize((int(source_w * scale), int(source_h * scale)), Image.Resampling.LANCZOS)
        x0 = (resized.width - w) // 2
        y0 = (resized.height - h) // 2
        frame = resized.crop((x0, y0, x0 + w, y0 + h))
        # Soft dark edge vignette keeps the fighters clear against the image plate.
        shade = Image.new("RGB", frame.size, "#03070D")
        alpha = Image.new("L", frame.size, 72)
        self._background_photo = ImageTk.PhotoImage(Image.blend(frame, shade, 0.15))
        if self._background_id is None:
            self._background_id = self.canvas.create_image(w / 2, h / 2, image=self._background_photo, tags="background")
            self.canvas.tag_lower(self._background_id)
        else:
            self.canvas.coords(self._background_id, w / 2, h / 2)
            self.canvas.itemconfigure(self._background_id, image=self._background_photo)
        self.canvas.tag_lower(self._background_id)

    def _keyboard_pan(self, dx, dy):
        self.pan_x = max(-self.width * 0.35, min(self.width * 0.35, self.pan_x + dx))
        self.pan_y = max(-self.height * 0.30, min(self.height * 0.30, self.pan_y + dy))

    def _keyboard_zoom(self, amount):
        self.zoom = max(0.35, min(2.8, self.zoom * amount))

    def _reset_view(self):
        self.zoom = 1.0
        self.pan_x = self.pan_y = 0.0
        self.fighters = {"thor": [0.355, 0.555], "rival": [0.655, 0.555]}
        self.selected_fighter = None

    def _mouse_wheel(self, event):
        self._keyboard_zoom(1.08 if event.delta > 0 else 0.92)

    def _fighter_screen(self, name, now=None):
        if now is None:
            now = time.monotonic()
        x, y = self.fighters[name]
        # Gentle levitation and a short forward sweep during alternating attacks.
        bob = math.sin(now * 1.65 + (0.0 if name == "thor" else 1.3)) * self.height * 0.012
        cycle = (now - self.fight_epoch) % 4.6
        lunge = 0.0
        if not self.hand_grabbed and not self.mouse_dragging:
            if 1.48 <= cycle <= 2.08:
                progress = (cycle - 1.48) / 0.60
                lunge = math.sin(progress * math.pi) * self.width * 0.052
            elif 3.28 <= cycle <= 3.88:
                progress = (cycle - 3.28) / 0.60
                lunge = -math.sin(progress * math.pi) * self.width * 0.052
        direction = 1 if name == "thor" else -1
        sx = self.width / 2 + (x - 0.5) * self.width * self.zoom + self.pan_x + lunge * direction
        sy = self.height / 2 + (y - 0.5) * self.height * self.zoom + self.pan_y + bob * self.zoom
        sx += self.scene_shake[0]
        sy += self.scene_shake[1]
        source = self.fighter_source.get(name)
        if source is None:
            return sx, sy, self.height * 0.34 * self.zoom, self.width * 0.18 * self.zoom
        target_h = max(90, int(min(self.width, self.height) * 0.51 * self.zoom))
        key = (name, target_h)
        if key not in self._photo_cache:
            w = max(1, round(source.width * target_h / source.height))
            fitted = source.resize((w, target_h), Image.Resampling.LANCZOS)
            self._photo_cache[key] = ImageTk.PhotoImage(fitted)
            # Bound memory while allowing small two-hand zoom changes to feel smooth.
            while len(self._photo_cache) > 12:
                self._photo_cache.pop(next(iter(self._photo_cache)))
        self._fighter_images[name] = self._photo_cache[key]
        return sx, sy, target_h, round(source.width * target_h / source.height)

    def _pick_fighter(self, sx, sy):
        now = time.monotonic()
        candidates = []
        for name in self.FIGHTERS:
            x, y, h, w = self._fighter_screen(name, now)
            margin = max(28, h * 0.06)
            if abs(sx - x) <= w * 0.54 + margin and abs(sy - y) <= h * 0.52 + margin:
                candidates.append((math.hypot((sx - x) / max(1, w), (sy - y) / max(1, h)), name, x, y))
        if not candidates:
            return None
        _distance, name, x, y = min(candidates)
        self.selected_fighter = name
        self.drag_offset = ((x - sx) / max(1.0, self.width * self.zoom), (y - sy) / max(1.0, self.height * self.zoom))
        return name

    def _move_fighter_to_pointer(self, sx, sy):
        name = self.selected_fighter
        if not name:
            return
        x = 0.5 + (sx - self.width / 2 - self.pan_x) / max(1.0, self.width * self.zoom) + self.drag_offset[0]
        y = 0.5 + (sy - self.height / 2 - self.pan_y) / max(1.0, self.height * self.zoom) + self.drag_offset[1]
        self.fighters[name] = [max(0.04, min(0.96, x)), max(0.12, min(0.86, y))]

    def _mouse_down(self, event):
        if event.x > self.width - 215 and event.y < 78:
            self.close()
            return
        self.mouse_last = (event.x, event.y)
        self.mouse_fighter = self._pick_fighter(event.x, event.y)
        self.mouse_dragging = True
        if self.mouse_fighter:
            self.selected_fighter = self.mouse_fighter
        else:
            self.selected_fighter = None

    def _mouse_move(self, event):
        if not self.mouse_dragging:
            return
        if self.mouse_fighter:
            self._move_fighter_to_pointer(event.x, event.y)
        elif self.mouse_last:
            dx, dy = event.x - self.mouse_last[0], event.y - self.mouse_last[1]
            self._keyboard_pan(dx, dy)
        self.mouse_last = (event.x, event.y)

    def _mouse_up(self, _event=None):
        self.mouse_dragging = False
        self.mouse_fighter = None
        self.mouse_last = None

    def _consume_input(self, dt, now):
        with self.status_lock:
            data = self.pending.copy()
            self.pending.update({"dx": 0.0, "dy": 0.0, "zoom": 1.0})
        self.zoom = max(0.35, min(2.8, self.zoom * data["zoom"]))
        # An open palm shifts the camera; pinching with both hands changes zoom.
        if abs(data["dx"]) + abs(data["dy"]) > 0:
            self.pan_x = max(-self.width * 0.35, min(self.width * 0.35, self.pan_x - data["dx"] * self.width * 1.8))
            self.pan_y = max(-self.height * 0.30, min(self.height * 0.30, self.pan_y - data["dy"] * self.height * 1.6))
        pointer = data["pointer"]
        self.pointer = (pointer[0] * self.width, pointer[1] * self.height) if pointer is not None else None
        self.pinching = data["pinching"]
        self.tracking_hint = data["status"]
        self.left_aim = (
            (float(data["left_aim"][0]) * self.width, float(data["left_aim"][1]) * self.height)
            if data["left_aim"] is not None else None
        )
        raw_hands = data["both_hands"]
        self.both_hands = (
            tuple((float(point[0]) * self.width, float(point[1]) * self.height) for point in raw_hands)
            if raw_hands and len(raw_hands) == 2 else None
        )
        self.combined_active = self.both_hands is not None
        if self.combined_active:
            midpoint_x = sum(point[0] for point in self.both_hands) * 0.5
            midpoint_y = sum(point[1] for point in self.both_hands) * 0.5
            target = (
                max(self.width * 0.39, min(self.width * 0.61, midpoint_x)),
                max(self.height * 0.24, min(self.height * 0.76, midpoint_y)),
            )
            self.dual_center = (
                self.dual_center[0] * 0.72 + target[0] * 0.28,
                self.dual_center[1] * 0.72 + target[1] * 0.28,
            )
            self.energy_charge = min(1.25, self.energy_charge + dt)
            if self.energy_charge >= 1.15 and now >= self.next_blast_time:
                self._trigger_blast(now, self.dual_center)
                self.next_blast_time = now + 3.0
                self.energy_charge = 0.0
        else:
            self.energy_charge = max(0.0, self.energy_charge - dt * 1.8)
        if self.pinching and not self.previous_pinching and self.pointer:
            self.hand_grabbed = self._pick_fighter(*self.pointer) is not None
        if self.pinching and self.hand_grabbed and self.pointer:
            self._move_fighter_to_pointer(*self.pointer)
        if not self.pinching:
            self.hand_grabbed = False
        self.previous_pinching = self.pinching

    def _trigger_blast(self, now, center):
        rng = random.Random(int(now * 100000) & 0xFFFFFFFF)
        particles = []
        colors = ("#FFF5D9", "#FFD16A", "#FF873C", "#78DDFF", "#FF563D")
        for _ in range(150):
            angle = rng.random() * math.tau
            speed = rng.uniform(self.height * 0.20, self.height * 0.90)
            particles.append((angle, speed, rng.uniform(1.2, 4.5), rng.choice(colors)))
        self.explosions.append({"start": now, "center": center, "particles": particles})
        self.explosions = self.explosions[-3:]
        self.next_blast_time = now + 3.0

    def _beam_points(self, start, end, now, phase, amplitude):
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = max(1.0, math.hypot(dx, dy))
        perpendicular = (-dy / length, dx / length)
        points = [start]
        for index in range(1, 17):
            fraction = index / 17.0
            jitter = math.sin(now * 47.0 + index * 7.3 + phase) * amplitude
            jitter += math.sin(now * 71.0 + index * 4.1 + phase * 1.7) * amplitude * 0.42
            points.append((
                start[0] + dx * fraction + perpendicular[0] * jitter,
                start[1] + dy * fraction + perpendicular[1] * jitter,
            ))
        points.append(end)
        return [coordinate for point in points for coordinate in point]

    def _draw_energy_beam(self, start, end, color, middle, phase, now, power=1.0):
        if math.hypot(end[0] - start[0], end[1] - start[1]) < 6:
            return
        wobble = min(self.height * 0.035, 30) * (0.35 + power * 0.65)
        for layer, shade, width in ((1.0, "#102136", 22), (0.68, middle, 12), (0.34, color, 6), (0.0, "#F9FFFF", 2)):
            points = self._beam_points(start, end, now, phase + layer * 9, wobble * (1.0 + layer * 0.3))
            self.canvas.create_line(*points, fill=shade, width=max(1, width * power), smooth=True, tags="scene")
        for index in range(5):
            fraction = (index + 1) / 6.0
            x = start[0] + (end[0] - start[0]) * fraction
            y = start[1] + (end[1] - start[1]) * fraction
            radius = 2 + 3 * abs(math.sin(now * 12 + index * 2.7 + phase)) * power
            self.canvas.create_oval(x-radius, y-radius, x+radius, y+radius, fill="#FFFFFF", outline=color, width=1, tags="scene")
        radius = 9 + 12 * power * (0.55 + 0.45 * math.sin(now * 13 + phase) ** 2)
        self.canvas.create_oval(end[0]-radius, end[1]-radius, end[0]+radius, end[1]+radius, fill=middle, outline=color, width=2, tags="scene")
        self.canvas.create_oval(end[0]-radius*.42, end[1]-radius*.42, end[0]+radius*.42, end[1]+radius*.42, fill="#FFF7E7", outline="", tags="scene")

    def _draw_left_hand_shot(self, now):
        if not self.left_aim or self.combined_active:
            return
        x, y, height, width = self._fighter_screen("thor", now)
        start = (x + width * 0.20, y + height * 0.015)
        target_x = self.left_aim[0]
        target_y = self.left_aim[1]
        end = (
            max(start[0] + self.width * 0.25, min(self.width * 0.96, target_x)),
            max(self.height * 0.15, min(self.height * 0.83, target_y)),
        )
        self._draw_energy_beam(start, end, "#78E6FF", "#2DA8FF", 0.3, now, 1.0)

    def _draw_combined_energy(self, now):
        if not self.combined_active:
            return
        thor = self._fighter_screen("thor", now)
        rival = self._fighter_screen("rival", now)
        start_blue = (thor[0] + thor[3] * 0.19, thor[1] + thor[2] * 0.025)
        start_fire = (rival[0] - rival[3] * 0.20, rival[1] + rival[2] * 0.025)
        center = (self.dual_center[0] + self.scene_shake[0], self.dual_center[1] + self.scene_shake[1])
        power = 0.55 + min(1.0, self.energy_charge / 1.15) * 0.75
        self._draw_energy_beam(start_blue, center, "#9BF2FF", "#258BFF", 0.2, now, power)
        self._draw_energy_beam(start_fire, center, "#FFE0A3", "#FF552A", 2.4, now, power)
        charge = min(1.0, self.energy_charge / 1.15)
        radius = 18 + charge * 46 + 7 * math.sin(now * 9) ** 2
        for scale, color, line_width in ((1.0, "#FF9A57", 4), (0.72, "#74DFFF", 3), (0.42, "#FFF0C8", 2)):
            r = radius * scale
            self.canvas.create_oval(center[0]-r, center[1]-r, center[0]+r, center[1]+r, outline=color, width=line_width, tags="scene")
        self.canvas.create_oval(center[0]-radius*.20, center[1]-radius*.20, center[0]+radius*.20, center[1]+radius*.20, fill="#FFFFFF", outline="#A9EFFF", width=2, tags="scene")
        for index in range(8):
            angle = now * 2.2 + index * math.tau / 8
            inner = radius * 0.62
            outer = radius * (1.12 + 0.16 * math.sin(now * 6 + index))
            self.canvas.create_line(
                center[0] + math.cos(angle)*inner, center[1] + math.sin(angle)*inner,
                center[0] + math.cos(angle)*outer, center[1] + math.sin(angle)*outer,
                fill="#FFCE89" if index % 2 else "#83E9FF", width=2, tags="scene",
            )

    def _draw_explosions(self, now):
        keep = []
        for blast in self.explosions:
            age = now - blast["start"]
            if age > 1.65:
                continue
            keep.append(blast)
            x, y = blast["center"]
            x += self.scene_shake[0]
            y += self.scene_shake[1]
            progress = min(1.0, age / 1.25)
            ease = 1.0 - (1.0 - progress) ** 3
            radius = self.height * 0.53 * ease
            if age < 1.28:
                for scale, color, width in ((1.0, "#FFF0CE", 5), (0.74, "#FF9D4E", 7), (0.48, "#83DFFF", 3)):
                    ring = radius * scale
                    self.canvas.create_oval(x-ring, y-ring, x+ring, y+ring, outline=color, width=max(1, int(width*(1-progress))), tags="scene")
            core_fade = max(0.0, 1.0 - age / 0.62)
            if core_fade > 0:
                core = self.height * (0.25 * core_fade + 0.035)
                self.canvas.create_oval(x-core*1.3, y-core*1.3, x+core*1.3, y+core*1.3, fill="#FF7138", outline="#FFD28C", width=3, stipple="gray50", tags="scene")
                self.canvas.create_oval(x-core*.72, y-core*.72, x+core*.72, y+core*.72, fill="#FFF3D2", outline="#FFFFFF", width=2, stipple="gray25", tags="scene")
            for angle, speed, size, color in blast["particles"]:
                distance = speed * age
                px = x + math.cos(angle) * distance
                py = y + math.sin(angle) * distance + 0.5 * self.height * age * age * 0.24
                tail = max(5.0, speed * 0.045 * (1.0 - age / 1.8))
                self.canvas.create_line(px-math.cos(angle)*tail, py-math.sin(angle)*tail, px, py, fill=color, width=max(1, size*(1-age/1.8)), tags="scene")
            if age < 0.105:
                self.canvas.create_rectangle(0, 0, self.width, self.height, fill="#FFF3DD", outline="", stipple="gray75", tags="scene")
        self.explosions = keep

    def _update_scene_shake(self, now):
        strength = max((max(0.0, 1.0 - (now - blast["start"]) / 0.72) for blast in self.explosions), default=0.0)
        amount = min(self.height * 0.022, 22) * strength
        self.scene_shake = (math.sin(now * 96) * amount, math.cos(now * 83) * amount * 0.65)

    def _draw_embers(self, dt, now):
        self.canvas.delete("embers")
        for index, ember in enumerate(self.embers):
            ember[1] -= ember[2] * dt * 30
            if ember[1] < 0.06:
                ember[1] = 1.02
                ember[0] = (ember[0] + 0.137 + index * 0.0007) % 1.0
            x = ember[0] * self.width + math.sin(now * 0.55 + index) * 13
            y = ember[1] * self.height
            radius = 1.1 + (index % 4) * 0.42
            self.canvas.create_oval(x-radius, y-radius, x+radius, y+radius, fill=ember[3], outline="", tags="embers")

    def _draw_flight_glow(self, name, x, y, h, w, now):
        color = self.COLORS[name]
        glow_y = y + h * 0.43
        spread = max(w * 0.27, 38) * (1.0 + 0.08 * math.sin(now * 3.0))
        for factor, shade in ((1.0, "#101C25"), (0.70, "#152B34"), (0.32, "#1B4853")):
            rx, ry = spread * factor, max(5, h * 0.018 * factor)
            self.canvas.create_oval(x-rx, glow_y-ry, x+rx, glow_y+ry, fill=shade, outline=color if factor == 0.32 else "", width=1, tags="scene")

    def _draw_lightning(self, now):
        if self.combined_active or self.left_aim:
            return
        cycle = (now - self.fight_epoch) % 4.6
        active = 1.48 <= cycle <= 2.08 or 3.28 <= cycle <= 3.88
        centers = {name: self._fighter_screen(name, now) for name in self.FIGHTERS}
        if not active:
            # Small arcs sit close to each hand/weapon and keep the scene alive.
            for name, (x, y, h, w) in centers.items():
                phase = now * 6.0 + (0 if name == "thor" else 2)
                cx = x + (w * 0.15 if name == "thor" else -w * 0.10)
                cy = y + h * 0.03
                radius = 7 + 4 * abs(math.sin(phase))
                self.canvas.create_oval(cx-radius, cy-radius, cx+radius, cy+radius, fill=self.COLORS[name], outline="", tags="scene")
            return
        thor = centers["thor"]
        rival = centers["rival"]
        start = (thor[0] + thor[3] * 0.18, thor[1] - thor[2] * 0.05)
        end = (rival[0] - rival[3] * 0.18, rival[1] - rival[2] * 0.05)
        pulse = math.sin((cycle - (1.48 if cycle < 2.08 else 3.28)) / 0.60 * math.pi)
        segments = 12
        points = [start]
        for step in range(1, segments):
            t = step / segments
            jitter = math.sin(now * 49 + step * 7.7) * min(self.height * 0.045, 42) * pulse
            points.append((start[0] + (end[0]-start[0])*t, start[1] + (end[1]-start[1])*t + jitter))
        points.append(end)
        flat = [coord for point in points for coord in point]
        is_counter = cycle >= 3.28
        color = "#73FFB8" if is_counter else "#64D9FF"
        self.canvas.create_line(*flat, fill="#102B35", width=18 + 9*pulse, smooth=True, tags="scene")
        self.canvas.create_line(*flat, fill=color, width=7 + 5*pulse, smooth=True, tags="scene")
        self.canvas.create_line(*flat, fill="#F4FFFF", width=2, smooth=True, tags="scene")
        ex, ey = points[len(points)//2]
        radius = 20 + 23*pulse
        self.canvas.create_oval(ex-radius, ey-radius, ex+radius, ey+radius, outline=color, width=3, tags="scene")
        self.canvas.create_oval(ex-5, ey-5, ex+5, ey+5, fill="#FFFFFF", outline="", tags="scene")

    def _draw_fighter(self, name, now):
        x, y, h, w = self._fighter_screen(name, now)
        self._draw_flight_glow(name, x, y, h, w, now)
        photo = self._fighter_images.get(name)
        if photo is not None:
            self.canvas.create_image(x, y, image=photo, tags="scene")
        else:
            color = self.COLORS[name]
            self.canvas.create_oval(x-w*0.22, y-h*0.48, x+w*0.22, y+h*0.48, fill="#26333B", outline=color, width=3, tags="scene")
            self.canvas.create_text(x, y, text=self.LABELS[name], fill="#FFFFFF", font=("Segoe UI", 18, "bold"), tags="scene")
        label_y = y - h * 0.54
        self.canvas.create_text(x, label_y, text=self.LABELS[name], fill="#E7F5FF", font=("Segoe UI", 12, "bold"), tags="scene")
        if self.selected_fighter == name and (self.hand_grabbed or self.mouse_fighter == name):
            radius = max(17, min(w, h) * 0.055)
            self.canvas.create_oval(x-radius, y-h*0.12-radius, x+radius, y-h*0.12+radius, outline=self.COLORS[name], width=2, tags="scene")
            self.canvas.create_line(x-radius-7, y-h*0.12, x+radius+7, y-h*0.12, fill=self.COLORS[name], width=1, tags="scene")
            self.canvas.create_line(x, y-h*0.12-radius-7, x, y-h*0.12+radius+7, fill=self.COLORS[name], width=1, tags="scene")

    def _draw_hud(self):
        self.canvas.create_text(30, 26, anchor="nw", text="SPIDY  /  ENERGY CLASH", fill="#C8EFFF", font=("Segoe UI", 17, "bold"), tags="scene")
        with self.status_lock:
            camera_status = self.camera_status
        status_color = "#86F3C2" if "ERROR" not in camera_status else "#FF9B89"
        self.canvas.create_text(32, 58, anchor="nw", text=camera_status, fill=status_color, font=("Segoe UI", 9, "bold"), tags="scene")
        self.canvas.create_text(self.width-28, 30, anchor="ne", text=f"ZOOM {self.zoom:.2f}×   ·   ESC  EXIT", fill="#D4E3EF", font=("Segoe UI", 10, "bold"), tags="scene")
        hint = "LEFT HAND: AIM + BLUE FIRE     ·     BOTH HANDS: COMBINE + BLAST     ·     PINCH: GRAB / MOVE     ·     WHEEL: ZOOM"
        self.canvas.create_text(self.width/2, self.height-28, text=hint, fill="#D2E4F1", font=("Segoe UI", 10, "bold"), tags="scene")
        self.canvas.create_text(self.width/2, self.height-52, text="RIGHT HAND: PAN VIEW    ·    TWO-HAND PINCH: ZOOM    ·    MOUSE DRAG ALSO WORKS    ·    R RESET", fill="#9CB5C7", font=("Segoe UI", 9), tags="scene")
        if self.combined_active:
            charge_percent = min(100, int(self.energy_charge / 1.15 * 100))
            self.canvas.create_text(self.width/2, 91, text=f"DUAL POWER CHARGE  {charge_percent:02d}%", fill="#FFE3BB", font=("Segoe UI", 11, "bold"), tags="scene")
            bar_width = min(340, self.width * 0.28)
            x0, x1, y = self.width/2-bar_width/2, self.width/2+bar_width/2, 111
            self.canvas.create_line(x0, y, x1, y, fill="#3C5363", width=6, capstyle="round", tags="scene")
            self.canvas.create_line(x0, y, x0+bar_width*charge_percent/100, y, fill="#8EEBFF", width=5, capstyle="round", tags="scene")
        if self.pointer:
            px, py = self.pointer
            size = 14 if self.pinching else 8
            color = "#FFFFFF" if self.hand_grabbed else ("#82E8FF" if self.pinching else "#A4D3FF")
            self.canvas.create_oval(px-size, py-size, px+size, py+size, outline=color, width=2, tags="scene")
            self.canvas.create_line(px-size-5, py, px+size+5, py, fill=color, tags="scene")
            self.canvas.create_line(px, py-size-5, px, py+size+5, fill=color, tags="scene")
        elif camera_status.startswith("CAMERA ERROR"):
            self.canvas.create_text(self.width/2, 88, text="Camera controls unavailable · use mouse drag and wheel", fill="#FFAE9B", font=("Segoe UI", 11, "bold"), tags="scene")

    def animate(self):
        if self.closed:
            return
        try:
            now = time.monotonic()
            dt = max(0.0, min(0.10, now - self.last_frame_time))
            self.last_frame_time = now
            self._consume_input(dt, now)
            self._update_scene_shake(now)
            self.frame += 1
            self.canvas.delete("scene")
            self.canvas.delete("embers")
            self._draw_embers(dt, now)
            self._draw_lightning(now)
            self._draw_left_hand_shot(now)
            self._draw_combined_energy(now)
            self._draw_fighter("thor", now)
            self._draw_fighter("rival", now)
            self._draw_explosions(now)
            self._draw_hud()
            self.window.after(33, self.animate)
        except tk.TclError:
            self.close()

    def close(self, _event=None):
        if self.closed:
            return "break"
        self.closed = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass
        self.on_close_callback()
        return "break"
