"""Flappy VDTG — Python Desktop Edition (Pygame).

Chạy trực tiếp:
    pip install -r requirements.txt
    python main.py
"""

from __future__ import annotations

import array
import json
import math
import os
import random
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pygame

from game_logic import (
    BASE_GAP,
    BOMB_EFFECT_LABEL,
    CA_TRA_EFFECT_LABEL,
    FlappyGameState,
    GROUND_HEIGHT,
    ITEM_UNLOCK_SCORE,
    LOGO_EFFECT_LABEL,
    MASCOT_DRAW_H,
    MASCOT_DRAW_W,
    MASCOT_X,
    MAX_GAP,
    MIN_GAP,
    PLAYFIELD_HEIGHT,
    WORLD_HEIGHT,
    WORLD_WIDTH,
)

ROOT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = ROOT_DIR / "assets"
HIGHSCORE_FILE = ROOT_DIR / "highscore.json"

VDTG_BLUE = (12, 86, 150)
VDTG_SKY = (36, 169, 224)
VDTG_ORANGE = (216, 81, 47)
CREAM = (255, 250, 240)
NAVY_DARK = (10, 31, 56)


def load_best_score() -> int:
    try:
        if HIGHSCORE_FILE.exists():
            data = json.loads(HIGHSCORE_FILE.read_text(encoding="utf-8"))
            return int(data.get("best_score", 0))
    except (OSError, ValueError, TypeError):
        pass
    return 0


def save_best_score(best_score: int) -> None:
    try:
        HIGHSCORE_FILE.write_text(
            json.dumps({"best_score": int(best_score)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def load_vietnamese_font(size: int, bold: bool = False) -> pygame.font.Font:
    candidates = [
        "Segoe UI",
        "DejaVu Sans",
        "Arial",
        "Noto Sans",
        "Liberation Sans",
        "Helvetica",
    ]
    for name in candidates:
        path = pygame.font.match_font(name, bold=bold)
        if path:
            try:
                return pygame.font.Font(path, size)
            except OSError:
                continue
    return pygame.font.SysFont(None, size, bold=bold)


def synth_tone(freq_start: float, freq_end: float, duration: float, volume: float = 0.22) -> pygame.mixer.Sound:
    sample_rate = 22050
    num_samples = int(sample_rate * duration)
    buf = array.array("h")
    phase = 0.0
    for i in range(num_samples):
        t = i / max(1, num_samples - 1)
        freq = freq_start + (freq_end - freq_start) * t
        phase += 2.0 * math.pi * freq / sample_rate
        env = math.sin(math.pi * min(1.0, t * 8.0)) if t < 0.125 else (1.0 - t)
        val = int(math.sin(phase) * env * volume * 32767.0)
        buf.append(max(-32767, min(32767, val)))
    return pygame.mixer.Sound(buffer=buf.tobytes())


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "radius", "color")

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        life: float,
        radius: float,
        color: Tuple[int, int, int],
    ) -> None:
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = life
        self.radius = radius
        self.color = color


class FlappyVDTGApp:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Flappy VDTG")

        self.sound_enabled = True
        self.sounds: Dict[str, pygame.mixer.Sound] = {}
        try:
            pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.sounds = {
                "flap": synth_tone(340, 620, 0.09, 0.18),
                "score": synth_tone(587, 880, 0.11, 0.18),
                "logo": synth_tone(523, 1046, 0.24, 0.24),
                "ca_tra": synth_tone(440, 740, 0.20, 0.22),
                "bomb": synth_tone(210, 75, 0.28, 0.28),
                "hit": synth_tone(180, 58, 0.30, 0.30),
                "unlock": synth_tone(523, 987, 0.35, 0.24),
            }
        except pygame.error:
            self.sound_enabled = False

        self.screen = pygame.display.set_mode((WORLD_WIDTH, WORLD_HEIGHT))
        self.clock = pygame.time.Clock()
        self.running = True
        self.test_mode_start_48 = False
        self.shake_trauma = 0.0
        self.particles: List[Particle] = []
        self.smoke_timer = 0.0

        self.font_title = load_vietnamese_font(44, bold=True)
        self.font_score = load_vietnamese_font(54, bold=True)
        self.font_hud = load_vietnamese_font(18, bold=True)
        self.font_body = load_vietnamese_font(16, bold=False)
        self.font_small = load_vietnamese_font(13, bold=True)

        self.sprites = self._load_assets()
        self.state = FlappyGameState(best_score=load_best_score())
        self.state.reset_run(start_score=0, phase="title")

    def _load_image(self, filename: str, size: Optional[Tuple[int, int]] = None, alpha: bool = True) -> pygame.Surface:
        path = ASSETS_DIR / filename
        surface = pygame.image.load(str(path))
        surface = surface.convert_alpha() if alpha else surface.convert()
        if size is not None:
            surface = pygame.transform.smoothscale(surface, size)
        return surface

    def _load_assets(self) -> Dict[str, pygame.Surface]:
        bg = self._load_image("title_bg.jpg", alpha=False)
        scale_h = WORLD_HEIGHT
        scale_w = int(bg.get_width() * (scale_h / bg.get_height()))
        bg_scaled = pygame.transform.smoothscale(bg, (scale_w, scale_h))

        return {
            "bg": bg_scaled,
            "bg_flipped": pygame.transform.flip(bg_scaled, True, False),
            "mascot": self._load_image("mascot_merch.png", (MASCOT_DRAW_W, MASCOT_DRAW_H)),
            "logo_item": self._load_image("vdtg_logo.png", (52, 34)),
            "logo_big": self._load_image("vdtg_logo.png", (126, 81)),
            "ca_tra": self._load_image("item_ca_tra.png", (52, 42)),
            "bomb": self._load_image("item_bomb.png", (44, 48)),
        }

    def play_sound(self, key: str) -> None:
        if self.sound_enabled and key in self.sounds:
            self.sounds[key].play()

    def spawn_burst(self, x: float, y: float, color: Tuple[int, int, int], count: int = 12, speed: float = 150.0) -> None:
        for _ in range(count):
            ang = random.uniform(0.0, math.tau)
            mag = random.uniform(speed * 0.3, speed)
            self.particles.append(
                Particle(
                    x=x,
                    y=y,
                    vx=math.cos(ang) * mag,
                    vy=math.sin(ang) * mag - 25.0,
                    life=random.uniform(0.32, 0.68),
                    radius=random.uniform(3.0, 6.5),
                    color=color,
                )
            )

    def start_game(self) -> None:
        start_score = 48 if self.test_mode_start_48 else 0
        self.particles.clear()
        self.shake_trauma = 0.0
        self.state.reset_run(start_score=start_score, phase="playing")
        self.play_sound("flap")

    def run(self) -> None:
        while self.running:
            dt = min(self.clock.tick(60) / 1000.0, 0.05)
            self._handle_events()
            self._update(dt)
            self._render()
            pygame.display.flip()
        pygame.quit()

    def _handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_p):
                    if self.state.phase == "playing":
                        self.state.phase = "paused"
                    elif self.state.phase == "paused":
                        self.state.phase = "playing"
                elif event.key == pygame.K_m:
                    self.sound_enabled = not self.sound_enabled
                elif event.key == pygame.K_F1 and self.state.phase in ("title", "gameover"):
                    self.test_mode_start_48 = not self.test_mode_start_48
                elif event.key == pygame.K_F2:
                    self.state.mascot_pose = "upright" if self.state.mascot_pose == "horizontal" else "horizontal"
                elif event.key == pygame.K_r and self.state.phase in ("playing", "paused", "gameover"):
                    self.start_game()
                elif event.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w, pygame.K_RETURN):
                    if self.state.phase in ("title", "gameover"):
                        self.start_game()
                    elif self.state.phase == "paused":
                        self.state.phase = "playing"
                    elif self.state.phase == "playing":
                        self.state.flap()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.state.phase in ("title", "gameover"):
                    self.start_game()
                elif self.state.phase == "playing":
                    self.state.flap()
                elif self.state.phase == "paused":
                    self.state.phase = "playing"

    def _update(self, dt: float) -> None:
        prev_best = self.state.best_score
        events = self.state.step(dt)
        if self.state.best_score > prev_best:
            save_best_score(self.state.best_score)

        for ev in events:
            if ev.kind == "flap":
                self.play_sound("flap")
                self.spawn_burst(ev.x - 10, ev.y + 18, (235, 248, 255), count=5, speed=75.0)
            elif ev.kind == "score":
                self.play_sound("score")
            elif ev.kind == "unlock":
                self.play_sound("unlock")
                self.spawn_burst(WORLD_WIDTH / 2, 140, (255, 214, 70), count=18, speed=180.0)
            elif ev.kind == "item" and ev.item_kind:
                self.play_sound(ev.item_kind)
                color = {
                    "logo": (36, 169, 224),
                    "ca_tra": (72, 199, 142),
                    "bomb": (239, 98, 52),
                }[ev.item_kind]
                self.spawn_burst(ev.x, ev.y, color, count=16, speed=175.0)
                if ev.item_kind == "bomb":
                    self.shake_trauma = 0.6
            elif ev.kind in ("hit", "ground"):
                self.play_sound("hit")
                self.shake_trauma = 0.9
                self.spawn_burst(ev.x, ev.y, VDTG_ORANGE, count=20, speed=210.0)

        for p in self.particles:
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.life -= dt
        self.particles = [p for p in self.particles if p.life > 0]
        self.shake_trauma = max(0.0, self.shake_trauma - dt * 2.4)

    def _draw_chimney(self, surface: pygame.Surface, x: float, top: float, width: int, height: float, inverted: bool) -> None:
        if height <= 0:
            return
        ix = int(round(x))
        iy = int(round(top))
        ih = int(round(height))

        body_rect = pygame.Rect(ix + 5, iy, width - 10, ih)
        # Brick terracotta/slate industrial chimney gradient approximation
        pygame.draw.rect(surface, (152, 74, 56), body_rect)
        # Side lighting highlight
        pygame.draw.rect(surface, (186, 98, 76), pygame.Rect(ix + 9, iy, 12, ih))
        pygame.draw.rect(surface, (108, 48, 36), pygame.Rect(ix + width - 18, iy, 13, ih))
        # Subtle mortar courses & stripes
        step_y = 22
        for by in range(iy, iy + ih, step_y):
            pygame.draw.line(surface, (92, 42, 32), (ix + 5, by), (ix + width - 6, by), 2)
        pygame.draw.rect(surface, (42, 26, 24), body_rect, 3)

        # Red-and-white industrial warning bands near mouth
        cap_h = 26
        cap_y = iy + ih - cap_h if inverted else iy
        band_y = cap_y - 22 if inverted else cap_y + cap_h
        if iy <= band_y <= iy + ih - 12:
            pygame.draw.rect(surface, (245, 246, 248), pygame.Rect(ix + 7, band_y, width - 14, 18))
            pygame.draw.rect(surface, VDTG_ORANGE, pygame.Rect(ix + 7, band_y + 5, width - 14, 8))
            pygame.draw.rect(surface, (42, 26, 24), pygame.Rect(ix + 7, band_y, width - 14, 18), 2)

        # Concrete flared chimney crown / flue opening
        cap_rect = pygame.Rect(ix - 2, cap_y, width + 4, cap_h)
        pygame.draw.rect(surface, (112, 124, 136), cap_rect, border_radius=4)
        pygame.draw.rect(surface, (164, 176, 188), pygame.Rect(ix + 4, cap_y + 3, width - 8, 8), border_radius=2)
        pygame.draw.rect(surface, (36, 46, 56), cap_rect, 3, border_radius=4)

        # Dark flue rim
        flue_y = cap_y + cap_h - 6 if inverted else cap_y + 2
        pygame.draw.rect(surface, (28, 34, 42), pygame.Rect(ix + 10, flue_y, width - 20, 4))

    def _draw_background(self, surface: pygame.Surface) -> None:
        bg = self.sprites["bg"]
        bg_flipped = self.sprites["bg_flipped"]
        bw = bg.get_width()
        cycle = bw * 2
        offset = int(self.state.bg_scroll_offset) % cycle
        for tile_idx in range(3):
            draw_x = tile_idx * bw - offset
            if draw_x + bw < -2 or draw_x > WORLD_WIDTH + 2:
                continue
            tile = bg_flipped if (tile_idx % 2 == 1) else bg
            surface.blit(tile, (draw_x, 0))

    def _draw_ground(self, surface: pygame.Surface) -> None:
        gy = PLAYFIELD_HEIGHT
        pygame.draw.rect(surface, (52, 138, 66), pygame.Rect(0, gy, WORLD_WIDTH, 18))
        pygame.draw.rect(surface, (82, 178, 82), pygame.Rect(0, gy + 2, WORLD_WIDTH, 6))
        pygame.draw.rect(surface, (212, 174, 108), pygame.Rect(0, gy + 18, WORLD_WIDTH, GROUND_HEIGHT - 18))
        stripe_w = 34
        offset = int(self.state.scroll_offset) % stripe_w
        for sx in range(-stripe_w, WORLD_WIDTH + stripe_w, stripe_w):
            pygame.draw.polygon(
                surface,
                (192, 152, 88),
                [(sx - offset, gy + 18), (sx - offset + 16, gy + 18), (sx - offset + 6, WORLD_HEIGHT), (sx - offset - 10, WORLD_HEIGHT)],
            )
        pygame.draw.line(surface, (30, 74, 38), (0, gy), (WORLD_WIDTH, gy), 3)

    def _draw_items(self, surface: pygame.Surface) -> None:
        for item in self.state.items:
            if item.collected:
                continue
            ix, iy = int(item.x), int(item.y)
            glow_color = {
                "logo": (36, 169, 224),
                "ca_tra": (68, 204, 146),
                "bomb": (239, 98, 52),
            }[item.kind]
            pygame.draw.circle(surface, (255, 255, 255), (ix, iy), int(item.radius + 5))
            pygame.draw.circle(surface, glow_color, (ix, iy), int(item.radius + 5), 3)

            sprite_key = {"logo": "logo_item", "ca_tra": "ca_tra", "bomb": "bomb"}[item.kind]
            spr = self.sprites[sprite_key]
            surface.blit(spr, (ix - spr.get_width() // 2, iy - spr.get_height() // 2))

    def _draw_text_outline(
        self,
        surface: pygame.Surface,
        text: str,
        font: pygame.font.Font,
        color: Tuple[int, int, int],
        outline: Tuple[int, int, int],
        center: Tuple[int, int],
        thickness: int = 2,
    ) -> None:
        base = font.render(text, True, color)
        edge = font.render(text, True, outline)
        rect = base.get_rect(center=center)
        for ox in range(-thickness, thickness + 1):
            for oy in range(-thickness, thickness + 1):
                if ox or oy:
                    surface.blit(edge, (rect.x + ox, rect.y + oy))
        surface.blit(base, rect)

    def _render(self) -> None:
        frame = pygame.Surface((WORLD_WIDTH, WORLD_HEIGHT))
        self._draw_background(frame)

        # Chimneys
        active_color = {
            "logo": VDTG_BLUE,
            "ca_tra": (22, 163, 74),
            "bomb": VDTG_ORANGE,
        }.get(self.state.last_item_kind) if self.state.last_item_kind else None
        for pair in self.state.chimneys:
            self._draw_chimney(frame, pair.x, 0, pair.width, pair.top_height, inverted=True)
            self._draw_chimney(
                frame,
                pair.x,
                pair.bottom_y,
                pair.width,
                PLAYFIELD_HEIGHT - pair.bottom_y,
                inverted=False,
            )
            if pair.id == self.state.active_gap_chimney_id and active_color is not None:
                pygame.draw.rect(frame, active_color, pygame.Rect(int(pair.x) - 4, int(pair.top_height) - 27, pair.width + 8, 28), 4, border_radius=4)
                pygame.draw.rect(frame, active_color, pygame.Rect(int(pair.x) - 4, int(pair.bottom_y) - 1, pair.width + 8, 28), 4, border_radius=4)

        # Items
        self._draw_items(frame)

        # Particles / smoke
        for p in self.particles:
            ratio = max(0.0, p.life / p.max_life)
            rad = max(1, int(p.radius * (0.4 + 0.6 * ratio)))
            pygame.draw.circle(frame, p.color, (int(p.x), int(p.y)), rad)

        self._draw_ground(frame)

        # Wind lines for horizontal flying pose
        if self.state.mascot_pose == "horizontal" and self.state.phase == "playing":
            wave = math.sin(self.state.elapsed * 18.0) * 3.0
            my_c = self.state.mascot_y
            pygame.draw.line(frame, (245, 252, 255), (int(MASCOT_X - 48), int(my_c - 10 + wave)), (int(MASCOT_X - 24), int(my_c - 10 + wave)), 2)
            pygame.draw.line(frame, (245, 252, 255), (int(MASCOT_X - 56), int(my_c + 2 - wave * 0.7)), (int(MASCOT_X - 26), int(my_c + 2 - wave * 0.7)), 2)
            pygame.draw.line(frame, (245, 252, 255), (int(MASCOT_X - 44), int(my_c + 13 + wave * 0.5)), (int(MASCOT_X - 26), int(my_c + 13 + wave * 0.5)), 2)

        # Mascot sprite
        mascot = pygame.transform.rotozoom(self.sprites["mascot"], -self.state.mascot_rotation, 1.0)
        mx = int(MASCOT_X - mascot.get_width() // 2)
        my = int(self.state.mascot_y - mascot.get_height() // 2)
        frame.blit(mascot, (mx, my))

        # Active HUD
        if self.state.phase in ("playing", "paused"):
            self._draw_text_outline(
                frame,
                str(self.state.score),
                self.font_score,
                (255, 255, 255),
                NAVY_DARK,
                (WORLD_WIDTH // 2, 62),
                thickness=3,
            )
            if self.state.score >= ITEM_UNLOCK_SCORE:
                self._draw_text_outline(
                    frame,
                    f"Item: {self.state.items_collected}",
                    self.font_small,
                    (255, 234, 130),
                    NAVY_DARK,
                    (62, 28),
                    thickness=2,
                )
            if self.state.notice:
                self._draw_text_outline(
                    frame,
                    self.state.notice.text,
                    self.font_hud,
                    (255, 240, 148),
                    NAVY_DARK,
                    (WORLD_WIDTH // 2, 114),
                    thickness=2,
                )

        # Overlays
        if self.state.phase == "title":
            logo_big = self.sprites["logo_big"]
            frame.blit(logo_big, (WORLD_WIDTH // 2 - logo_big.get_width() // 2, 74))
            self._draw_text_outline(
                frame,
                "FLAPPY VDTG",
                self.font_title,
                (255, 255, 255),
                VDTG_BLUE,
                (WORLD_WIDTH // 2, 196),
                thickness=4,
            )
            btn_rect = pygame.Rect(WORLD_WIDTH // 2 - 122, 420, 244, 54)
            pygame.draw.rect(frame, VDTG_ORANGE, btn_rect, border_radius=12)
            pygame.draw.rect(frame, (255, 255, 255), btn_rect, 3, border_radius=12)
            self._draw_text_outline(
                frame,
                "Nhấn SPACE để chơi",
                self.font_hud,
                (255, 255, 255),
                (128, 36, 16),
                btn_rect.center,
                thickness=1,
            )
            mode_txt = "F1: Bắt đầu từ điểm 48 (Thử Item)" if self.test_mode_start_48 else "F1: Bắt đầu từ điểm 0 (Chế độ thường)"
            pose_txt = "F2: Tư thế bay — Bay ngang" if self.state.mascot_pose == "horizontal" else "F2: Tư thế bay — Đứng thẳng"
            self._draw_text_outline(frame, mode_txt, self.font_small, CREAM, NAVY_DARK, (WORLD_WIDTH // 2, 496), 2)
            self._draw_text_outline(frame, pose_txt, self.font_small, (255, 238, 150), NAVY_DARK, (WORLD_WIDTH // 2, 522), 2)
            self._draw_text_outline(
                frame,
                f"Kỷ lục: {self.state.best_score}  ·  M: Âm thanh  ·  P: Tạm dừng",
                self.font_small,
                CREAM,
                NAVY_DARK,
                (WORLD_WIDTH // 2, 550),
                2,
            )
        elif self.state.phase == "paused":
            dim = pygame.Surface((WORLD_WIDTH, WORLD_HEIGHT), pygame.SRCALPHA)
            dim.fill((10, 31, 56, 145))
            frame.blit(dim, (0, 0))
            self._draw_text_outline(frame, "TẠM DỪNG", self.font_title, (255, 255, 255), NAVY_DARK, (WORLD_WIDTH // 2, 310), 3)
            self._draw_text_outline(
                frame,
                "P / SPACE: Tiếp tục  ·  R: Chơi lại",
                self.font_hud,
                CREAM,
                NAVY_DARK,
                (WORLD_WIDTH // 2, 368),
                2,
            )
        elif self.state.phase == "gameover":
            dim = pygame.Surface((WORLD_WIDTH, WORLD_HEIGHT), pygame.SRCALPHA)
            dim.fill((10, 31, 56, 140))
            frame.blit(dim, (0, 0))
            card = pygame.Rect(68, 200, WORLD_WIDTH - 136, 290)
            pygame.draw.rect(frame, CREAM, card, border_radius=16)
            pygame.draw.rect(frame, VDTG_BLUE, card, 4, border_radius=16)
            self._draw_text_outline(frame, "KẾT THÚC", self.font_title, VDTG_ORANGE, NAVY_DARK, (WORLD_WIDTH // 2, 248), 2)
            stats = [
                f"Điểm đạt được: {self.state.score}",
                f"Kỷ lục cao nhất: {self.state.best_score}",
                f"Item đã nhặt: {self.state.items_collected}",
            ]
            for i, line in enumerate(stats):
                txt = self.font_hud.render(line, True, NAVY_DARK)
                frame.blit(txt, txt.get_rect(center=(WORLD_WIDTH // 2, 310 + i * 36)))
            btn_rect = pygame.Rect(WORLD_WIDTH // 2 - 110, 420, 220, 48)
            pygame.draw.rect(frame, VDTG_BLUE, btn_rect, border_radius=10)
            label = self.font_hud.render("SPACE / R để chơi lại", True, (255, 255, 255))
            frame.blit(label, label.get_rect(center=btn_rect.center))

        # Apply camera shake on bomb / crash
        shake_x = 0
        shake_y = 0
        if self.shake_trauma > 0:
            amp = int(self.shake_trauma * self.shake_trauma * 12)
            shake_x = random.randint(-amp, amp)
            shake_y = random.randint(-amp, amp)
        self.screen.fill(VDTG_SKY)
        self.screen.blit(frame, (shake_x, shake_y))


def main() -> None:
    app = FlappyVDTGApp()
    app.run()


if __name__ == "__main__":
    main()
