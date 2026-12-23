"""Pure game logic for Flappy VDTG desktop app (pygame-independent for unit testing)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import random
from typing import Callable, List, Literal, Optional

ItemKind = Literal["logo", "ca_tra", "bomb"]
GamePhase = Literal["title", "playing", "paused", "gameover"]
MascotPose = Literal["horizontal", "upright"]

WORLD_WIDTH = 480
WORLD_HEIGHT = 720
GROUND_HEIGHT = 96
PLAYFIELD_HEIGHT = WORLD_HEIGHT - GROUND_HEIGHT

MASCOT_X = 128.0
MASCOT_DRAW_W = 54
MASCOT_DRAW_H = 72
MASCOT_HIT_RX = 18.0
MASCOT_HIT_RY = 22.0

GRAVITY = 1280.0
FLAP_VELOCITY = -415.0
MAX_FALL_SPEED = 660.0

CHIMNEY_WIDTH = 78
CHIMNEY_SPACING = 268.0
BASE_SPEED = 188.0
MAX_SPEED = 248.0

BASE_GAP = 188.0
MAX_GAP = 320.0
MIN_GAP = 108.0
GAP_LERP_RATE = 6.5

ITEM_UNLOCK_SCORE = 50
ITEM_RADIUS = 24.0
ITEM_LOGO_CHANCE = 0.01     # 1%
ITEM_CA_TRA_CHANCE = 0.06   # 6%
ITEM_BOMB_CHANCE = 0.005    # 0.5%
ITEM_EFFECT_DURATION = 10.0

HORIZONTAL_BASE_ROT = 56.0
HORIZONTAL_FLAP_ROT = 34.0
HORIZONTAL_MIN_ROT = 32.0
HORIZONTAL_MAX_ROT = 92.0
GROUND_STRIPE_PERIOD = 36.0

LOGO_EFFECT_LABEL = "Logo VDTG · Mở khe hở tối đa"
CA_TRA_EFFECT_LABEL = "Cá tra · Mở rộng +50%"
BOMB_EFFECT_LABEL = "Quả boom · Thu hẹp -25%"


def compute_gap_for_item(current_gap: float, kind: ItemKind) -> float:
    """Apply the item's gap rule and clamp to playable bounds."""
    if kind == "logo":
        return MAX_GAP
    if kind == "ca_tra":
        return min(MAX_GAP, round(current_gap * 1.5, 2))
    if kind == "bomb":
        return max(MIN_GAP, round(current_gap * 0.75, 2))
    raise ValueError(f"Unknown item kind: {kind}")


def compute_scroll_speed(score: int) -> float:
    """Gradual, fair horizontal speed ramp."""
    return min(MAX_SPEED, BASE_SPEED + max(0, score) * 0.85)


def roll_item_spawn(
    score_at_spawn: int,
    rng: Callable[[], float] = random.random,
) -> Optional[ItemKind]:
    """Return an item kind using exact probabilities when score >= 50:
    logo: 1%, ca_tra: 6%, bomb: 0.5%.
    """
    if score_at_spawn < ITEM_UNLOCK_SCORE:
        return None
    roll = rng()
    if roll < ITEM_LOGO_CHANCE:
        return "logo"
    if roll < ITEM_LOGO_CHANCE + ITEM_CA_TRA_CHANCE:
        return "ca_tra"
    if roll < ITEM_LOGO_CHANCE + ITEM_CA_TRA_CHANCE + ITEM_BOMB_CHANCE:
        return "bomb"
    return None


def compute_open_sky_item_x(chimney_x: float) -> float:
    """Position items strictly outside chimney pairs, centered in open sky gap."""
    open_space = CHIMNEY_SPACING - CHIMNEY_WIDTH
    return chimney_x + CHIMNEY_WIDTH + open_space / 2.0


def ellipse_intersects_rect(
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    left: float,
    top: float,
    width: float,
    height: float,
) -> bool:
    """Check if an axis-aligned ellipse overlaps a rectangle."""
    closest_x = max(left, min(cx, left + width))
    closest_y = max(top, min(cy, top + height))
    dx = (cx - closest_x) / rx
    dy = (cy - closest_y) / ry
    return (dx * dx + dy * dy) < 1.0


@dataclass
class ChimneyPair:
    id: int
    x: float
    gap_center_y: float
    gap: float
    target_gap: float
    width: int = CHIMNEY_WIDTH
    scored: bool = False

    @property
    def top_height(self) -> float:
        return max(26.0, self.gap_center_y - self.gap / 2.0)

    @property
    def bottom_y(self) -> float:
        return min(PLAYFIELD_HEIGHT - 26.0, self.gap_center_y + self.gap / 2.0)


@dataclass
class PickupItem:
    id: int
    kind: ItemKind
    x: float
    base_y: float
    y: float
    phase: float
    radius: float = ITEM_RADIUS
    collected: bool = False


@dataclass
class EffectNotice:
    text: str
    kind: ItemKind
    timer: float = 2.2
    duration: float = 2.2


@dataclass
class GameEvent:
    kind: Literal["flap", "score", "item", "hit", "ground", "unlock"]
    item_kind: Optional[ItemKind] = None
    x: float = 0.0
    y: float = 0.0
    label: str = ""


@dataclass
class FlappyGameState:
    phase: GamePhase = "title"
    mascot_y: float = PLAYFIELD_HEIGHT * 0.44
    mascot_vy: float = 0.0
    mascot_rotation: float = 0.0
    score: int = 0
    best_score: int = 0
    items_collected: int = 0
    current_gap: float = BASE_GAP
    target_gap: float = BASE_GAP
    active_gap_chimney_id: Optional[int] = None
    last_item_kind: Optional[ItemKind] = None
    chimneys: List[ChimneyPair] = field(default_factory=list)
    items: List[PickupItem] = field(default_factory=list)
    next_id: int = 1
    scroll_offset: float = 0.0
    bg_scroll_offset: float = 0.0
    mascot_pose: MascotPose = "horizontal"
    elapsed: float = 0.0
    hitstop_timer: float = 0.0
    notice: Optional[EffectNotice] = None
    unlocked_banner_shown: bool = False
    is_test_run: bool = False
    pending_events: List[GameEvent] = field(default_factory=list)

    def reset_run(self, start_score: int = 0, phase: GamePhase = "playing") -> None:
        self.phase = phase
        self.mascot_y = PLAYFIELD_HEIGHT * 0.42
        self.mascot_vy = -120.0 if phase == "playing" else 0.0
        self.mascot_rotation = HORIZONTAL_BASE_ROT if self.mascot_pose == "horizontal" else 0.0
        self.score = max(0, start_score)
        self.items_collected = 0
        self.current_gap = BASE_GAP
        self.target_gap = BASE_GAP
        self.active_gap_chimney_id = None
        self.last_item_kind = None
        self.chimneys = []
        self.items = []
        self.hitstop_timer = 0.0
        self.notice = None
        self.unlocked_banner_shown = self.score >= ITEM_UNLOCK_SCORE
        self.is_test_run = self.score > 0
        self.pending_events = []

        # Spawn opening chimney comfortably far ahead so player survives idle first moments
        first_x = WORLD_WIDTH + 190.0
        for i in range(3):
            spawn_x = first_x + i * CHIMNEY_SPACING
            self._spawn_chimney(spawn_x)

    def _spawn_chimney(
        self,
        x: float,
        rng: Callable[[], float] = random.random,
    ) -> ChimneyPair:
        margin_top = 86.0
        margin_bottom = 86.0
        gap_val = BASE_GAP
        min_center = margin_top + gap_val / 2.0
        max_center = PLAYFIELD_HEIGHT - margin_bottom - gap_val / 2.0
        if min_center >= max_center:
            center_y = PLAYFIELD_HEIGHT / 2.0
        else:
            center_y = min_center + rng() * (max_center - min_center)

        pair = ChimneyPair(
            id=self.next_id,
            x=x,
            gap_center_y=center_y,
            gap=BASE_GAP,
            target_gap=BASE_GAP,
        )
        self.next_id += 1
        self.chimneys.append(pair)

        projected_score = self.score + max(0, len(self.chimneys) - 1)
        kind = roll_item_spawn(projected_score, rng)
        if kind is not None:
            item_x = compute_open_sky_item_x(x)
            item_y = 104.0 + rng() * (PLAYFIELD_HEIGHT - 220.0)
            self.items.append(
                PickupItem(
                    id=self.next_id,
                    kind=kind,
                    x=item_x,
                    base_y=item_y,
                    y=item_y,
                    phase=rng() * math.tau,
                )
            )
            self.next_id += 1

        return pair

    def flap(self) -> None:
        if self.phase != "playing":
            return
        self.mascot_vy = FLAP_VELOCITY
        self.mascot_rotation = HORIZONTAL_FLAP_ROT if self.mascot_pose == "horizontal" else -26.0
        self.pending_events.append(GameEvent("flap", x=MASCOT_X, y=self.mascot_y))

    def apply_item(self, kind: ItemKind, x: float, y: float) -> None:
        hit_rx = MASCOT_HIT_RY if self.mascot_pose == "horizontal" else MASCOT_HIT_RX
        upcoming = sorted(
            [c for c in self.chimneys if not c.scored and c.x + c.width > MASCOT_X - hit_rx],
            key=lambda c: c.x,
        )
        target_pair = upcoming[0] if upcoming else None
        base_for_calc = target_pair.target_gap if target_pair else BASE_GAP
        new_gap = compute_gap_for_item(base_for_calc, kind)

        self.items_collected += 1
        self.last_item_kind = kind

        if target_pair is not None:
            target_pair.target_gap = new_gap
            half = new_gap / 2.0
            min_c = 54.0 + half
            max_c = PLAYFIELD_HEIGHT - 54.0 - half
            if min_c < max_c:
                target_pair.gap_center_y = max(min_c, min(max_c, target_pair.gap_center_y))
            else:
                target_pair.gap_center_y = PLAYFIELD_HEIGHT / 2.0
            self.active_gap_chimney_id = target_pair.id
            self.target_gap = new_gap
        else:
            self.active_gap_chimney_id = None
            self.target_gap = BASE_GAP

        label = {
            "logo": f"{LOGO_EFFECT_LABEL} (1 cặp kế tiếp)",
            "ca_tra": f"{CA_TRA_EFFECT_LABEL} (1 cặp kế tiếp)",
            "bomb": f"{BOMB_EFFECT_LABEL} (1 cặp kế tiếp)",
        }[kind]
        self.notice = EffectNotice(text=label, kind=kind)
        self.pending_events.append(GameEvent("item", item_kind=kind, x=x, y=y, label=label))

    def step(self, raw_dt: float, rng: Callable[[], float] = random.random) -> List[GameEvent]:
        dt = min(max(raw_dt, 0.0), 0.05)
        self.elapsed += dt
        self.pending_events = []

        if self.phase == "title":
            self.scroll_offset = (self.scroll_offset + BASE_SPEED * 0.45 * dt) % GROUND_STRIPE_PERIOD
            self.bg_scroll_offset += BASE_SPEED * 0.28 * dt
            self.mascot_y = PLAYFIELD_HEIGHT * 0.46 + math.sin(self.elapsed * 3.1) * 14.0
            base_rot = HORIZONTAL_BASE_ROT if self.mascot_pose == "horizontal" else 0.0
            self.mascot_rotation = base_rot + math.sin(self.elapsed * 3.1) * 5.0
            return self.pending_events

        if self.phase in ("paused", "gameover"):
            return self.pending_events

        if self.hitstop_timer > 0.0:
            self.hitstop_timer = max(0.0, self.hitstop_timer - dt)
            return self.pending_events

        if self.notice is not None:
            self.notice.timer -= dt
            if self.notice.timer <= 0.0:
                self.notice = None

        gap_alpha = min(1.0, dt * GAP_LERP_RATE)
        # Keep HUD gap synced strictly to the affected upcoming pair (or BASE_GAP)
        active_pair = next((c for c in self.chimneys if c.id == self.active_gap_chimney_id and not c.scored), None)
        if active_pair is not None:
            self.target_gap = active_pair.target_gap
            self.current_gap += (active_pair.target_gap - self.current_gap) * gap_alpha
        else:
            self.active_gap_chimney_id = None
            self.last_item_kind = None
            self.target_gap = BASE_GAP
            self.current_gap += (BASE_GAP - self.current_gap) * gap_alpha

        speed = compute_scroll_speed(self.score)
        self.scroll_offset = (self.scroll_offset + speed * dt) % GROUND_STRIPE_PERIOD
        self.bg_scroll_offset += speed * 0.30 * dt

        # Mascot physics
        self.mascot_vy = min(MAX_FALL_SPEED, self.mascot_vy + GRAVITY * dt)
        self.mascot_y += self.mascot_vy * dt
        if self.mascot_pose == "horizontal":
            target_rot = max(HORIZONTAL_MIN_ROT, min(HORIZONTAL_MAX_ROT, HORIZONTAL_BASE_ROT + self.mascot_vy * 0.075))
        else:
            target_rot = max(-28.0, min(72.0, self.mascot_vy * 0.12))
        self.mascot_rotation += (target_rot - self.mascot_rotation) * min(1.0, dt * 11.0)

        hit_rx = MASCOT_HIT_RY if self.mascot_pose == "horizontal" else MASCOT_HIT_RX
        hit_ry = MASCOT_HIT_RX if self.mascot_pose == "horizontal" else MASCOT_HIT_RY

        # Ceiling clamp
        if self.mascot_y - hit_ry < 0.0:
            self.mascot_y = hit_ry
            if self.mascot_vy < 0.0:
                self.mascot_vy = 0.0

        # Ground collision
        if self.mascot_y + hit_ry >= PLAYFIELD_HEIGHT:
            self.mascot_y = PLAYFIELD_HEIGHT - hit_ry
            self._trigger_gameover("ground")
            return self.pending_events

        # Move chimneys and score
        for pair in self.chimneys:
            pair.x -= speed * dt
            pair.gap += (pair.target_gap - pair.gap) * gap_alpha

            if not pair.scored and pair.x + pair.width < MASCOT_X - hit_rx:
                pair.scored = True
                if pair.id == self.active_gap_chimney_id:
                    self.active_gap_chimney_id = None
                    self.last_item_kind = None
                    self.target_gap = BASE_GAP
                self.score += 1
                if not self.is_test_run and self.score > self.best_score:
                    self.best_score = self.score
                self.pending_events.append(GameEvent("score", x=MASCOT_X, y=self.mascot_y - 36.0))
                if self.score == ITEM_UNLOCK_SCORE and not self.unlocked_banner_shown:
                    self.unlocked_banner_shown = True
                    self.pending_events.append(
                        GameEvent("unlock", x=WORLD_WIDTH / 2.0, y=130.0, label="Đã mở khóa Item!")
                    )

            # Check collision against top and bottom chimney rects
            top_hit = ellipse_intersects_rect(
                MASCOT_X, self.mascot_y, hit_rx, hit_ry,
                pair.x + 4.0, 0.0, pair.width - 8.0, pair.top_height,
            )
            bottom_hit = ellipse_intersects_rect(
                MASCOT_X, self.mascot_y, hit_rx, hit_ry,
                pair.x + 4.0, pair.bottom_y, pair.width - 8.0, PLAYFIELD_HEIGHT - pair.bottom_y,
            )
            if top_hit or bottom_hit:
                self._trigger_gameover("hit")
                return self.pending_events

        # Recycle chimneys
        self.chimneys = [c for c in self.chimneys if c.x + c.width > -40.0]
        if self.chimneys:
            rightmost = max(c.x for c in self.chimneys)
            while rightmost < WORLD_WIDTH + CHIMNEY_SPACING:
                rightmost += CHIMNEY_SPACING
                self._spawn_chimney(rightmost, rng)
        else:
            self._spawn_chimney(WORLD_WIDTH + 120.0, rng)

        # Update pickup items
        for item in self.items:
            if item.collected:
                continue
            item.x -= speed * dt
            item.phase += dt * 4.2
            item.y = item.base_y + math.sin(item.phase) * 9.0
            dx = MASCOT_X - item.x
            dy = self.mascot_y - item.y
            hit_dist = item.radius + hit_rx
            if (dx * dx + dy * dy) <= (hit_dist * hit_dist):
                item.collected = True
                self.apply_item(item.kind, item.x, item.y)

        self.items = [it for it in self.items if not it.collected and it.x + it.radius > -40.0]
        return self.pending_events

    def _trigger_gameover(self, reason: Literal["hit", "ground"]) -> None:
        self.phase = "gameover"
        if not self.is_test_run and self.score > self.best_score:
            self.best_score = self.score
        self.hitstop_timer = 0.05
        self.pending_events.append(GameEvent(reason, x=MASCOT_X, y=self.mascot_y))
