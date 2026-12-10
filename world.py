"""World generation (5 floors + vertical chunks + breakables), 1.35x Dead Cells camera zoom, Eclipse-Iris wipe, Feat banners & Run Card PNG export."""
import math
import os
import random
import time
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, CAMERA_ZOOM, TOTAL_FLOORS, VERSION,
    FLOOR_CURSES, STORY_DIALOGUE, FLOOR_BIOMES, BIOME_DEFS,
    BOSS_INTRO_TITLE, BOSS_INTRO_SUBTITLE, TRUE_BOSS_TITLE, TRUE_BOSS_SUBTITLE,
    VAELOR_INTRO_TITLE, VAELOR_INTRO_SUBTITLE,
    RELIC_DEFS, SYNERGY_DEFS, LORE_FRAGMENTS, get_run_cards_dir,
    C_CYAN, C_TEAL, C_RED, C_CRIMSON, C_ORANGE, C_GOLD, C_TARNISH, C_BRONZE,
    C_RUNEGLOW, C_BLOOD, C_WHITE, C_PARCH, C_PARCH2, C_GREY, C_STONE, C_STONE2,
    C_HOLY, C_PURPLE, C_PLAGUE, C_SILVER,
)
from assets import assets, glow, draw_text, draw_gothic_frame, draw_bladed_bar, draw_btn
from audio import audio
from state import gs, format_speedrun_time
from input_handler import get_action_prompt
from vfx import (
    clear_vfx, motes, void_tears, abyssal_tears, refresh_motes_for_biome,
    draw_particles, draw_blade_trails, draw_parry_vfx, draw_shockwaves,
    draw_decals, draw_dmg_numbers, draw_offscreen_threats,
    draw_ground_mist, draw_foreground_parallax,
)
from interactables import (
    Torch, Door, TreasureChest, Merchant, RestShrine, TalismanStone,
    CursedBloodAltar, LoreStatue, SanctumCat, BreakableProp,
    BossRematchPortal, AscensionMonolith, SideRoomArchway,
    EssenceDrop, RelicPickup,
    SpikeTrap, FireBrazier, CursedWater, VoidRift,
)
from enemies import (
    Grunt, Bulwark, Wraith, Seraph, AshStalker,
    OrderChampion, WardenVaelor, Boss, TrainingDummy,
)
from player import Player, CatCompanion

_PROC_BG = None
_PROC_MG = None
_BG_CACHE = {}
_BIOME_WASH_CACHE = {}
_LIGHT_SHAFT_CACHE = {}
_SIDE_INTERIOR_CACHE = {}

_BIOME_ATMOS = {
    "outer_keep": {
        "wash_top": (14, 20, 64, 38),
        "wash_bot": (26, 22, 78, 46),
        "shaft_col": (132, 152, 232),
        "shaft_alpha": 16,
    },
    "crimson_nave": {
        "wash_top": (68, 8, 18, 42),
        "wash_bot": (108, 14, 26, 52),
        "shaft_col": (225, 78, 72),
        "shaft_alpha": 15,
    },
    "sunken_ossuary": {
        "wash_top": (6, 44, 52, 46),
        "wash_bot": (18, 86, 86, 58),
        "shaft_col": (96, 220, 205),
        "shaft_alpha": 17,
    },
    "astral_spire": {
        "wash_top": (32, 14, 80, 44),
        "wash_bot": (16, 66, 114, 52),
        "shaft_col": (132, 186, 255),
        "shaft_alpha": 17,
    },
    "eclipse_throne": {
        "wash_top": (60, 14, 20, 40),
        "wash_bot": (112, 56, 18, 52),
        "shaft_col": (248, 192, 86),
        "shaft_alpha": 18,
    },
    "sanctum_dawn": {
        "wash_top": (56, 28, 54, 34),
        "wash_bot": (124, 78, 48, 46),
        "shaft_col": (255, 220, 155),
        "shaft_alpha": 16,
    },
}

_WEATHER_PARTICLES = []
_WEATHER_RIPPLES = []
_WEATHER_BIOME = None
_DRESSING_CACHE = {}

SAFE_ZONE_RADIUS = 180
_WORLD_SURF = None
_LIGHT_LAYER = None
_ZOOM_BUF = None
_FLASH_SURF = None
_IRIS_SURF = None
_TITLE_BAND_SURF = None
_SUMMARY_OV_SURF = None
_DIALOGUE_BG_SURF = None
_NPC_FALLBACK_SURF = None
_TUTORIAL_CACHE = {}


def make_bg(rng, biome_id="outer_keep", W=6000):
    b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
    surf = pygame.Surface((W, HEIGHT))
    top_c = b["sky_top"]
    bot_c = b["sky_bot"]
    for row in range(HEIGHT):
        t = row / HEIGHT
        col = (
            int(top_c[0] + (bot_c[0] - top_c[0]) * t),
            int(top_c[1] + (bot_c[1] - top_c[1]) * t),
            int(top_c[2] + (bot_c[2] - top_c[2]) * t),
        )
        pygame.draw.line(surf, col, (0, row), (W, row))

    celestial = b["celestial"]
    if celestial == "moon":
        for _ in range(220):
            sx, sy = rng.randint(0, W - 1), rng.randint(20, HEIGHT // 2 + 80)
            br = rng.randint(90, 210)
            surf.set_at((sx, sy), (br, br, min(255, br + 35)))
        moon_x, moon_y = W // 4, HEIGHT // 3
        glow(surf, (105, 115, 225), moon_x, moon_y, 280, 32)
        pygame.draw.circle(surf, (215, 222, 255), (moon_x, moon_y), 146)
        pygame.draw.circle(surf, top_c, (moon_x - 22, moon_y - 12), 140)
    elif celestial == "blood_moon":
        for _ in range(12):
            bx = rng.randint(0, W)
            by = rng.randint(80, HEIGHT // 2)
            pygame.draw.ellipse(surf, (58, 12, 22), (bx - 240, by - 28, 480, 56))
        moon_x, moon_y = W // 4, HEIGHT // 3 - 15
        glow(surf, (185, 22, 36), moon_x, moon_y, 310, 44)
        pygame.draw.circle(surf, (175, 24, 38), (moon_x, moon_y), 152)
        pygame.draw.circle(surf, (120, 14, 24), (moon_x - 24, moon_y + 18), 46)
        pygame.draw.circle(surf, (135, 18, 28), (moon_x + 42, moon_y - 26), 28)
    elif celestial == "ossuary_vault":
        # Flooded subterranean catacombs: cavernous stone ribs, pale teal ceiling vents & eerie fog
        for vx in range(0, W, 380):
            pygame.draw.arc(surf, (16, 44, 50), (vx - 60, -90, 440, 460), 0.15, math.pi - 0.15, 16)
            pygame.draw.arc(surf, (26, 72, 76), (vx - 54, -84, 428, 448), 0.18, math.pi - 0.18, 2)
            # Pale teal aqueduct shafts
            gx = vx + 160
            glow(surf, C_TEAL, gx, 165, 150, 26)
            pygame.draw.rect(surf, (46, 155, 142), (gx - 12, 0, 24, 155))
            pygame.draw.rect(surf, (145, 240, 226), (gx - 4, 0, 8, 140))
        for _ in range(90):
            sx, sy = rng.randint(0, W - 1), rng.randint(40, HEIGHT - 320)
            pygame.draw.circle(surf, C_TEAL, (sx, sy), 1 if rng.random() < 0.7 else 2)
    elif celestial == "sky_rifts":
        for _ in range(320):
            sx, sy = rng.randint(0, W - 1), rng.randint(15, HEIGHT - 240)
            c = C_CYAN if rng.random() < 0.3 else (180, 215, 255)
            pygame.draw.circle(surf, c, (sx, sy), 1 if rng.random() < 0.8 else 2)
        for rx_base in range(420, W - 300, 880):
            rx = rx_base + rng.randint(-120, 120)
            ry = rng.randint(70, 210)
            pts = []
            cur_x, cur_y = rx, ry
            segs = rng.randint(5, 7)
            for _si in range(segs):
                pts.append((cur_x, cur_y))
                cur_x += rng.randint(-45, 55)
                cur_y += rng.randint(38, 66)
            for px_r, py_r in pts:
                glow(surf, C_CYAN, px_r, py_r, 85, 28)
            if len(pts) >= 2:
                pygame.draw.lines(surf, C_CYAN, False, pts, 7)
                pygame.draw.lines(surf, C_WHITE, False, pts, 2)
    elif celestial == "eclipse":
        ex, ey = 1060, HEIGHT // 3 - 40
        glow(surf, C_ORANGE, ex, ey, 360, 46)
        glow(surf, C_GOLD, ex, ey, 240, 58)
        for ray_i in range(10):
            ang = ray_i * (math.pi * 2 / 10) + 0.18
            r_len = 250 if ray_i % 2 == 0 else 190
            pygame.draw.line(
                surf, (195, 130, 35),
                (ex + int(math.cos(ang) * 145), ey + int(math.sin(ang) * 145)),
                (ex + int(math.cos(ang) * r_len), ey + int(math.sin(ang) * r_len)),
                3,
            )
        pygame.draw.circle(surf, C_HOLY, (ex, ey), 154)
        pygame.draw.circle(surf, C_GOLD, (ex, ey), 151, 4)
        pygame.draw.circle(surf, (6, 3, 8), (ex, ey), 146)
    elif celestial == "dawn":
        # Post-victory Sanctum dawn atmosphere
        for _ in range(160):
            sx, sy = rng.randint(0, W - 1), rng.randint(20, HEIGHT // 2)
            br = rng.randint(130, 235)
            surf.set_at((sx, sy), (br, min(255, br + 10), min(255, br + 25)))
        sun_x, sun_y = W // 5, HEIGHT // 2 - 40
        glow(surf, C_GOLD, sun_x, sun_y, 380, 52)
        glow(surf, (255, 155, 130), sun_x, sun_y, 260, 44)
        pygame.draw.circle(surf, C_HOLY, (sun_x, sun_y), 118)
        pygame.draw.circle(surf, C_WHITE, (sun_x, sun_y), 96)

    t_col = b["tower_col"]
    w_col = b["tower_win"]
    i = 0
    while i < W:
        step = rng.randint(90, 180)
        ph = rng.randint(210, HEIGHT - 150)
        pw = rng.randint(44, 88)
        top_y = HEIGHT - ph
        pygame.draw.rect(surf, t_col, (i, top_y, pw, ph))
        spire_h = 95 if biome_id == "astral_spire" else (48 if biome_id == "sunken_ossuary" else 70)
        pygame.draw.polygon(surf, t_col, [(i, top_y), (i + pw // 2, top_y - spire_h), (i + pw, top_y)])
        if biome_id == "crimson_nave":
            wx = i + pw // 2 - 7
            pygame.draw.rect(surf, w_col, (wx, top_y + 34, 14, 42), border_radius=6)
            pygame.draw.circle(surf, (255, 95, 70), (i + pw // 2, top_y + 18), 5)
        elif biome_id == "sunken_ossuary":
            pygame.draw.circle(surf, w_col, (i + pw // 2, top_y + 32), 6, 2)
            pygame.draw.line(surf, (38, 120, 112), (i + pw // 2, top_y + 42), (i + pw // 2, top_y + 115), 2)
        elif biome_id == "astral_spire":
            pygame.draw.line(surf, w_col, (i + pw // 2, top_y + 16), (i + pw // 2, top_y + 110), 2)
        elif biome_id in ("eclipse_throne", "sanctum_dawn"):
            pygame.draw.line(surf, w_col, (i, top_y), (i + pw, top_y), 2)
        else:
            pygame.draw.rect(surf, (w_col[0] // 2, w_col[1] // 2, w_col[2] // 2), (i + pw // 2 - 4, top_y + 28, 8, 28), border_radius=3)
        i += step
    return surf


def make_midground(rng, biome_id="outer_keep", W=6000):
    b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
    surf = pygame.Surface((W, HEIGHT), pygame.SRCALPHA)
    rc = b["ruin_col"]
    win_c = b["tower_win"]
    i = 0
    while i < W:
        step = rng.randint(150, 280)
        ph = rng.randint(130, 320)
        pw = rng.randint(84, 148)
        top_y = HEIGHT - ph
        pygame.draw.rect(surf, (*rc, 255), (i, top_y, pw, ph))
        if biome_id == "crimson_nave":
            pygame.draw.ellipse(surf, (0, 0, 0, 0), (i + pw // 4, top_y + 36, pw // 2, ph))
            pygame.draw.ellipse(surf, (*win_c, 95), (i + pw // 2 - 10, top_y + 12, 20, 20), 2)
        elif biome_id == "sunken_ossuary":
            pygame.draw.ellipse(surf, (0, 0, 0, 0), (i + pw // 4, top_y + 42, pw // 2, ph))
            pygame.draw.rect(surf, (*win_c, 90), (i + pw // 2 - 8, top_y + 18, 16, 12), border_radius=3)
        elif biome_id == "astral_spire":
            pygame.draw.line(surf, (*win_c, 130), (i + 4, top_y), (i + 4, HEIGHT), 2)
            if rng.random() < 0.5:
                fy = top_y - rng.randint(45, 95)
                pygame.draw.polygon(surf, (*rc, 235), [(i + pw // 2, fy - 24), (i + pw // 2 + 16, fy), (i + pw // 2, fy + 24), (i + pw // 2 - 16, fy)])
        elif biome_id in ("eclipse_throne", "sanctum_dawn"):
            pygame.draw.rect(surf, (*win_c, 90), (i, top_y, pw, 4))
            if rng.random() > 0.35:
                pygame.draw.ellipse(surf, (0, 0, 0, 0), (i + pw // 4, top_y + 28, pw // 2, ph))
        else:
            if rng.random() > 0.3:
                pygame.draw.ellipse(surf, (0, 0, 0, 0), (i + pw // 4, top_y + 30, pw // 2, ph))
        i += step
    return surf


def refresh_bg(seed, biome_id=None):
    global _PROC_BG, _PROC_MG
    if biome_id is None:
        biome_id = gs.current_biome
    key = (seed, biome_id)
    if key in _BG_CACHE:
        _PROC_BG, _PROC_MG = _BG_CACHE[key]
        return
    if len(_BG_CACHE) >= 8:
        _BG_CACHE.clear()
    bg = None
    mg = None
    # Always preserve pixel-art sky/castles/ruins when loaded, layering per-biome atmospheric washes & light shafts on top
    if not (assets.SKY_IMG or assets.MOON_IMG or assets.CASTLES_IMG):
        bg = make_bg(random.Random(seed), biome_id=biome_id)
    if not assets.RUINS_IMG:
        mg = make_midground(random.Random(seed + 1), biome_id=biome_id)
    _PROC_BG, _PROC_MG = bg, mg
    _BG_CACHE[key] = (bg, mg)


def init_world_surfaces():
    global _WORLD_SURF, _LIGHT_LAYER, _ZOOM_BUF, _FLASH_SURF, _IRIS_SURF
    global _TITLE_BAND_SURF, _SUMMARY_OV_SURF, _DIALOGUE_BG_SURF, _NPC_FALLBACK_SURF
    _WORLD_SURF = pygame.Surface((WIDTH, HEIGHT))
    _LIGHT_LAYER = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    _ZOOM_BUF = pygame.Surface((WIDTH, HEIGHT))
    _FLASH_SURF = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    _IRIS_SURF = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    _TITLE_BAND_SURF = pygame.Surface((WIDTH, 165), pygame.SRCALPHA)
    _SUMMARY_OV_SURF = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    _SUMMARY_OV_SURF.fill((0, 0, 0, 212))
    _DIALOGUE_BG_SURF = pygame.Surface((1080, 192), pygame.SRCALPHA)
    _NPC_FALLBACK_SURF = pygame.Surface((80, 100), pygame.SRCALPHA)
    pygame.draw.ellipse(_NPC_FALLBACK_SURF, (*C_RUNEGLOW, 180), (15, 15, 50, 70))
    pygame.draw.circle(_NPC_FALLBACK_SURF, (*C_RUNEGLOW, 220), (40, 14), 12)
    refresh_bg(0, gs.current_biome)


def draw_bg(surf, cx):
    overlap = 2
    if _PROC_BG is not None:
        W = _PROC_BG.get_width()
        ox = int(cx * 0.15) % W
        surf.blit(_PROC_BG, (-ox, 0))
        if -ox + W < WIDTH:
            surf.blit(_PROC_BG, (-ox + W, 0))
        return
    if assets.SKY_IMG or assets.MOON_IMG or assets.CASTLES_IMG:
        if assets.SKY_IMG:
            w = assets.SKY_IMG.get_width()
            ox = int(cx * 0.05) % w
            surf.blit(assets.SKY_IMG, (-ox, 0))
            if -ox + w < WIDTH + overlap:
                surf.blit(assets.SKY_IMG, (-ox + w - overlap, 0))
            if -ox + w * 2 < WIDTH + overlap:
                surf.blit(assets.SKY_IMG, (-ox + w * 2 - overlap * 2, 0))
        else:
            surf.fill((10, 5, 20))
        if assets.MOON_IMG:
            surf.blit(assets.MOON_IMG, ((WIDTH // 4) - int(cx * 0.02), HEIGHT // 3 - assets.MOON_IMG.get_height() // 2))
        if assets.CASTLES_IMG:
            w = assets.CASTLES_IMG.get_width()
            ox = int(cx * 0.15) % w
            surf.blit(assets.CASTLES_IMG, (-ox, 0))
            if -ox + w < WIDTH + overlap:
                surf.blit(assets.CASTLES_IMG, (-ox + w - overlap, 0))
            if -ox + w * 2 < WIDTH + overlap:
                surf.blit(assets.CASTLES_IMG, (-ox + w * 2 - overlap * 2, 0))


def _get_biome_wash(biome_id):
    cached = _BIOME_WASH_CACHE.get(biome_id)
    if cached is not None:
        return cached
    spec = _BIOME_ATMOS.get(biome_id, _BIOME_ATMOS["outer_keep"])
    wt = spec["wash_top"]
    wb = spec["wash_bot"]
    s = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    for row in range(0, HEIGHT, 4):
        t = row / max(1, HEIGHT)
        col = (
            int(wt[0] + (wb[0] - wt[0]) * t),
            int(wt[1] + (wb[1] - wt[1]) * t),
            int(wt[2] + (wb[2] - wt[2]) * t),
            int(wt[3] + (wb[3] - wt[3]) * t),
        )
        pygame.draw.rect(s, col, (0, row, WIDTH, 4))
    _BIOME_WASH_CACHE[biome_id] = s.convert_alpha()
    return _BIOME_WASH_CACHE[biome_id]


def _get_light_shafts(biome_id):
    """Soft, feathered cathedral light rays with vertical fade-out (zero harsh hard-edged stripes)."""
    cached = _LIGHT_SHAFT_CACHE.get(biome_id)
    if cached is not None:
        return cached
    spec = _BIOME_ATMOS.get(biome_id, _BIOME_ATMOS["outer_keep"])
    scol = spec["shaft_col"]
    sa = spec["shaft_alpha"]
    sw = 2400
    s = pygame.Surface((sw, HEIGHT), pygame.SRCALPHA)
    beams = [
        (260, 175, 250, 0.95),
        (980, 140, 220, 0.72),
        (1680, 195, 270, 0.85),
    ]
    # Build soft Gaussian-feathered vertical strips that fade smoothly near floor level
    max_y = min(HEIGHT, GROUND_Y + 20)
    y_bands = 10
    band_h = max_y / y_bands
    for bx, bw, slant, strength in beams:
        for bi in range(y_bands):
            y0 = int(bi * band_h)
            y1 = int((bi + 1) * band_h) + 1
            v_fade = (1.0 - (bi / y_bands) ** 1.45) * (0.55 + 0.45 * min(1.0, bi / 2.0))
            if v_fade <= 0.04:
                continue
            x0_top = bx + slant * (y0 / max_y)
            x0_bot = bx + slant * (y1 / max_y)
            # 7 overlapping feathered ribbons across beam width
            for step in range(7):
                u = (step + 0.5) / 7.0
                h_fade = math.sin(u * math.pi) ** 1.6
                a = max(1, int(sa * strength * v_fade * h_fade))
                seg_l = bw * (step / 7.0)
                seg_r = bw * ((step + 1) / 7.0)
                pts = [
                    (int(x0_top + seg_l), y0),
                    (int(x0_top + seg_r), y0),
                    (int(x0_bot + seg_r), y1),
                    (int(x0_bot + seg_l), y1),
                ]
                pygame.draw.polygon(s, (*scol, a), pts)
    _LIGHT_SHAFT_CACHE[biome_id] = s.convert_alpha()
    return _LIGHT_SHAFT_CACHE[biome_id]


def draw_biome_atmosphere(surf, cx):
    """Layer gentle per-biome color washes and soft feathered cathedral light shafts over parallax art."""
    biome_id = gs.current_biome
    surf.blit(_get_biome_wash(biome_id), (0, 0))
    shafts = _get_light_shafts(biome_id)
    sw = shafts.get_width()
    ox = int(cx * 0.24) % sw
    surf.blit(shafts, (-ox, 0))
    if -ox + sw < WIDTH:
        surf.blit(shafts, (-ox + sw, 0))


# ── 4A: Gothic Cathedral Set Dressing (Swaying Banners, Iron Cages, Gargoyles) ──
def _get_cathedral_dressing(floor_w, biome_id, seed):
    key = (floor_w, biome_id, seed)
    cached = _DRESSING_CACHE.get(key)
    if cached is not None:
        return cached
    if len(_DRESSING_CACHE) >= 12:
        _DRESSING_CACHE.clear()
    rng = random.Random(seed * 41 + floor_w + sum(ord(c) for c in biome_id))
    items = []
    # Space banners, cages, and perched gargoyles rhythmically across the hall
    for x in range(340, max(500, floor_w - 640), 340):
        jitter = rng.randint(-45, 45)
        px = x + jitter
        roll = rng.random()
        if roll < 0.48:
            items.append(("banner", px, rng.randint(155, 245), rng.randint(135, 190), rng.uniform(0.0, 6.28)))
        elif roll < 0.78:
            items.append(("cage", px, rng.randint(165, 255), rng.randint(42, 54), rng.uniform(0.0, 6.28)))
        else:
            items.append(("gargoyle", px, rng.randint(240, 340), rng.choice((-1, 1)), 0.0))
    _DRESSING_CACHE[key] = items
    return items


def _draw_cathedral_dressing(surf, cx):
    if gs.in_side_room:
        return
    biome_id = gs.current_biome
    items = _get_cathedral_dressing(gs.floor_w, biome_id, gs.run_seed)
    ticks = pygame.time.get_ticks() * 0.0022
    icx = int(cx)

    banner_palettes = {
        "outer_keep":     ((44, 34, 82),  C_SILVER),
        "crimson_nave":   ((112, 18, 28), C_TARNISH),
        "sunken_ossuary": ((22, 68, 68),  C_TEAL),
        "astral_spire":   ((54, 28, 96),  C_CYAN),
        "eclipse_throne": ((104, 22, 26), C_GOLD),
        "sanctum_dawn":   ((86, 44, 62),  C_GOLD),
    }
    cloth_col, trim_col = banner_palettes.get(biome_id, ((58, 26, 44), C_TARNISH))
    cloth_dk = tuple(max(8, int(c * 0.62)) for c in cloth_col)

    for kind, wx, top_y, param, ph in items:
        sx = wx - icx
        if sx < -120 or sx > WIDTH + 120:
            continue
        if kind == "banner":
            bh = param
            bw = 42
            sway1 = math.sin(ticks + ph) * 6.0
            sway2 = math.sin(ticks * 1.15 + ph + 0.9) * 11.0
            # Mounting chain & wrought-iron crossbar
            pygame.draw.line(surf, (24, 22, 32), (sx, 0), (sx, top_y), 2)
            pygame.draw.line(surf, C_STONE2, (sx - bw // 2 - 6, top_y), (sx + bw // 2 + 6, top_y), 4)
            pygame.draw.circle(surf, trim_col, (sx - bw // 2 - 6, top_y), 3)
            pygame.draw.circle(surf, trim_col, (sx + bw // 2 + 6, top_y), 3)
            # Swaying tattered swallowtail banner cloth
            pts = [
                (sx - bw // 2, top_y + 2),
                (sx + bw // 2, top_y + 2),
                (sx + bw // 2 + int(sway1), top_y + bh // 2),
                (sx + bw // 2 + int(sway2), top_y + bh),
                (sx + int(sway2 * 0.85), top_y + bh - 26),
                (sx - bw // 2 + int(sway2), top_y + bh - 6),
                (sx - bw // 2 + int(sway1), top_y + bh // 2),
            ]
            pygame.draw.polygon(surf, cloth_col, pts)
            # Shadow fold & tarnished gothic emblem stripe
            pygame.draw.line(surf, cloth_dk, (sx + int(sway1 * 0.4), top_y + 6), (sx + int(sway2 * 0.7), top_y + bh - 28), 3)
            pygame.draw.polygon(surf, trim_col, pts, 1)
            cy_e = top_y + bh // 3
            cx_e = sx + int(sway1 * 0.55)
            pygame.draw.circle(surf, trim_col, (cx_e, cy_e), 7, 1)
            pygame.draw.circle(surf, cloth_dk, (cx_e + 2, cy_e), 5)
        elif kind == "cage":
            cw = param
            ch = int(cw * 1.38)
            sway = int(math.sin(ticks * 0.72 + ph) * 8.0)
            cx_c = sx + sway
            # Ceiling suspension chain
            pygame.draw.line(surf, (24, 22, 32), (sx, 0), (cx_c, top_y), 3)
            pygame.draw.circle(surf, C_STONE2, (cx_c, top_y), 5, 2)
            # Iron gibbet cage ribs
            c_rect = pygame.Rect(cx_c - cw // 2, top_y + 4, cw, ch)
            pygame.draw.rect(surf, (14, 12, 20), c_rect, border_radius=6)
            pygame.draw.rect(surf, (46, 44, 58), c_rect, 2, border_radius=6)
            for bar_f in (0.28, 0.50, 0.72):
                bx = int(c_rect.x + cw * bar_f)
                pygame.draw.line(surf, (56, 54, 70), (bx, c_rect.y + 4), (bx, c_rect.bottom - 4), 2)
            pygame.draw.line(surf, (56, 54, 70), (c_rect.x + 2, c_rect.centery), (c_rect.right - 2, c_rect.centery), 2)
        else:
            # Perched dark-stone gothic gargoyle on a projecting wall corbel
            d = param
            gy_p = top_y
            pygame.draw.rect(surf, (28, 24, 38), (sx - 24, gy_p, 48, 12), border_radius=2)
            pygame.draw.polygon(surf, (22, 18, 30), [(sx - 18, gy_p + 12), (sx + 18, gy_p + 12), (sx, gy_p + 32)])
            pygame.draw.rect(surf, C_STONE2, (sx - 24, gy_p, 48, 12), 1)
            # Gargoyle silhouette (crouched body + folded angular wings + horned head)
            wing = [(sx - d * 4, gy_p - 12), (sx - d * 24, gy_p - 38), (sx - d * 18, gy_p - 6)]
            body = [(sx - d * 12, gy_p), (sx - d * 10, gy_p - 22), (sx + d * 8, gy_p - 24), (sx + d * 12, gy_p)]
            pygame.draw.polygon(surf, (32, 28, 42), wing)
            pygame.draw.polygon(surf, C_STONE2, wing, 1)
            pygame.draw.polygon(surf, (36, 32, 46), body)
            pygame.draw.circle(surf, (36, 32, 46), (sx + d * 10, gy_p - 28), 7)
            pygame.draw.polygon(surf, (36, 32, 46), [(sx + d * 8, gy_p - 33), (sx + d * 4, gy_p - 42), (sx + d * 11, gy_p - 35)])
            pygame.draw.circle(surf, trim_col, (sx + d * 13, gy_p - 29), 1)


# ── 4B: Per-Biome Dynamic Weather ────────────────────────────────────────────
def init_weather(biome_id=None):
    global _WEATHER_BIOME
    bid = biome_id or gs.current_biome
    _WEATHER_BIOME = bid
    _WEATHER_PARTICLES.clear()
    _WEATHER_RIPPLES.clear()
    count = {"outer_keep": 85, "crimson_nave": 65, "sunken_ossuary": 42, "astral_spire": 52, "eclipse_throne": 65, "sanctum_dawn": 48}.get(bid, 55)
    for _ in range(count):
        _WEATHER_PARTICLES.append(_spawn_weather_particle(bid, initial=True))


def _spawn_weather_particle(bid, initial=False):
    x = random.uniform(0.0, float(WIDTH))
    if bid == "outer_keep":
        return {
            "x": x, "y": random.uniform(0.0, HEIGHT) if initial else random.uniform(-90.0, -10.0),
            "vx": random.uniform(-2.6, -1.8), "vy": random.uniform(14.5, 19.5),
            "len": random.randint(14, 24), "col": (148, 168, 224),
        }
    if bid == "crimson_nave":
        return {
            "x": x, "y": random.uniform(80.0, HEIGHT) if initial else random.uniform(HEIGHT - 40.0, HEIGHT + 40.0),
            "vx": random.uniform(-0.8, 1.4), "vy": random.uniform(-2.6, -1.0),
            "sz": random.randint(2, 4), "ph": random.uniform(0.0, 6.28),
            "col": random.choice((C_GOLD, C_ORANGE, C_RED)),
        }
    if bid == "sunken_ossuary":
        return {
            "x": x, "y": random.uniform(0.0, GROUND_Y) if initial else random.uniform(-60.0, 20.0),
            "vx": random.uniform(-0.15, 0.15), "vy": random.uniform(7.5, 11.5),
            "len": random.randint(8, 14), "col": C_TEAL,
        }
    if bid == "astral_spire":
        return {
            "x": x, "y": random.uniform(40.0, HEIGHT - 120) if initial else random.uniform(HEIGHT - 40, HEIGHT + 30),
            "vx": random.uniform(-0.5, 0.5), "vy": random.uniform(-1.1, -0.35),
            "sz": random.randint(3, 6), "ph": random.uniform(0.0, 6.28),
            "col": random.choice((C_CYAN, C_RUNEGLOW, C_WHITE)),
        }
    if bid == "eclipse_throne":
        return {
            "x": x, "y": random.uniform(40.0, HEIGHT - 80) if initial else random.uniform(-20.0, HEIGHT - 140),
            "vx": random.uniform(-2.8, -1.2), "vy": random.uniform(-0.4, 0.9),
            "sz": random.randint(2, 4), "ph": random.uniform(0.0, 6.28),
            "col": random.choice((C_GOLD, C_ORANGE, C_CRIMSON)),
        }
    return {
        "x": x, "y": random.uniform(40.0, HEIGHT - 80) if initial else random.uniform(HEIGHT - 20, HEIGHT + 30),
        "vx": random.uniform(-0.35, 0.45), "vy": random.uniform(-0.8, -0.25),
        "sz": random.randint(2, 4), "ph": random.uniform(0.0, 6.28),
        "col": random.choice((C_GOLD, C_HOLY, (255, 205, 195))),
    }


def update_weather(dt):
    if gs.in_side_room:
        return
    bid = gs.current_biome
    if _WEATHER_BIOME != bid or not _WEATHER_PARTICLES:
        init_weather(bid)
    cam_x = gs.camera_x
    for idx, p in enumerate(_WEATHER_PARTICLES):
        if "ph" in p:
            p["ph"] += 0.055 * dt
            p["x"] += (p["vx"] + math.sin(p["ph"]) * 0.35) * dt
        else:
            p["x"] += p["vx"] * dt
        p["y"] += p["vy"] * dt

        if bid in ("outer_keep", "sunken_ossuary"):
            gy = gs.get_ground_y(cam_x + p["x"])
            if p["y"] >= gy:
                if len(_WEATHER_RIPPLES) < 28:
                    _WEATHER_RIPPLES.append({
                        "wx": cam_x + p["x"], "y": float(gy),
                        "r": 2.0, "max_r": 16.0 if bid == "sunken_ossuary" else 9.0,
                        "life": 18.0 if bid == "sunken_ossuary" else 10.0,
                        "ml": 18.0 if bid == "sunken_ossuary" else 10.0,
                        "col": C_TEAL if bid == "sunken_ossuary" else (155, 175, 228),
                    })
                _WEATHER_PARTICLES[idx] = _spawn_weather_particle(bid, initial=False)
        else:
            if p["y"] < -30 or p["y"] > HEIGHT + 40 or p["x"] < -30 or p["x"] > WIDTH + 30:
                np = _spawn_weather_particle(bid, initial=False)
                if bid == "eclipse_throne":
                    np["x"] = float(WIDTH + random.uniform(0, 40))
                _WEATHER_PARTICLES[idx] = np

    for rp in _WEATHER_RIPPLES:
        rp["life"] -= dt
        prog = 1.0 - max(0.0, rp["life"] / rp["ml"])
        rp["r"] = 2.0 + (rp["max_r"] - 2.0) * prog
    _WEATHER_RIPPLES[:] = [rp for rp in _WEATHER_RIPPLES if rp["life"] > 0]


def _draw_weather(surf, cx):
    if gs.in_side_room:
        return
    bid = gs.current_biome
    if _WEATHER_BIOME != bid or not _WEATHER_PARTICLES:
        init_weather(bid)
    for p in _WEATHER_PARTICLES:
        sx, sy = int(p["x"]), int(p["y"])
        if bid in ("outer_keep", "sunken_ossuary"):
            ex = sx - int(p.get("vx", -2.0) * 1.1)
            ey = sy - int(p.get("len", 14))
            pygame.draw.line(surf, p["col"], (sx, sy), (ex, ey), 1 if bid == "outer_keep" else 2)
        elif bid == "astral_spire":
            r = p.get("sz", 4)
            ang = p.get("ph", 0.0)
            pts = [
                (sx + int(math.cos(ang) * r), sy + int(math.sin(ang) * r)),
                (sx + int(math.cos(ang + 1.57) * r * 0.6), sy + int(math.sin(ang + 1.57) * r * 0.6)),
                (sx - int(math.cos(ang) * r), sy - int(math.sin(ang) * r)),
                (sx + int(math.cos(ang + 4.71) * r * 0.6), sy + int(math.sin(ang + 4.71) * r * 0.6)),
            ]
            pygame.draw.polygon(surf, p["col"], pts)
        else:
            pygame.draw.circle(surf, p["col"], (sx, sy), p.get("sz", 3))

    icx = int(cx)
    for rp in _WEATHER_RIPPLES:
        sx = int(rp["wx"]) - icx
        sy = int(rp["y"])
        if -30 <= sx <= WIDTH + 30:
            ratio = max(0.0, min(1.0, rp["life"] / rp["ml"]))
            col = tuple(int(c * ratio) for c in rp["col"])
            rx = max(2, int(rp["r"]))
            ry = max(1, int(rx * 0.28))
            pygame.draw.ellipse(surf, col, (sx - rx, sy - ry, rx * 2, ry * 2), 1)


def draw_mg(surf, cx):
    overlap = 2
    if _PROC_MG is not None:
        W = _PROC_MG.get_width()
        ox = int(cx * 0.35) % W
        surf.blit(_PROC_MG, (-ox, 0))
        if -ox + W < WIDTH:
            surf.blit(_PROC_MG, (-ox + W, 0))
        draw_biome_atmosphere(surf, cx)
        return
    if assets.RUINS_IMG:
        w = assets.RUINS_IMG.get_width()
        ox = int(cx * 0.35) % w
        surf.blit(assets.RUINS_IMG, (-ox, 0))
        if -ox + w < WIDTH + overlap:
            surf.blit(assets.RUINS_IMG, (-ox + w - overlap, 0))
        if -ox + w * 2 < WIDTH + overlap:
            surf.blit(assets.RUINS_IMG, (-ox + w * 2 - overlap * 2, 0))
    draw_biome_atmosphere(surf, cx)


# ── Handcrafted Vertical Multi-Tiered Room Chunks (Stitched 3 per Floor) ─────
_CHUNK_TEMPLATES = {
    "catwalks": [
        (60,  -125, 240), (360, -230, 260), (690, -130, 230),
        (980, -255, 250), (520, -345, 220),
    ],
    "belfry_climb": [
        (80,  -115, 210), (320, -220, 220), (570, -330, 240),
        (860, -235, 230), (1120, -125, 210),
    ],
    "plunge_shaft": [
        (70,  -135, 220), (330, -265, 250), (630, -370, 210),
        (910, -250, 230), (1140, -135, 210),
    ],
    "overpass": [
        (90,  -125, 260), (420, -125, 260), (240, -245, 340),
        (760, -240, 280), (1090, -130, 230),
    ],
    "sunken_galleries": [
        (60,  -110, 250), (360, -210, 280), (700, -110, 250),
        (1000, -220, 260), (540, -325, 230),
    ],
}


def gen_terrain(rng, floor_num):
    """Build stepped multi-level castle terrain: stone stairs, raised naves, and sunken crypt pits.
    Keeps start (0..720) and exit/boss arena zone (4480..floor_w) flat at GROUND_Y."""
    segs = [(0, 720, GROUND_Y)]
    zone_types = ["raised_nave", "crypt_pit", "cloister_terrace"]
    rng.shuffle(zone_types)

    cursor = 720
    zone_len = 1240
    for zt in zone_types:
        z_end = min(4440, cursor + zone_len)
        if zt == "raised_nave":
            # Flat lead-in -> 4 stone stairs up -> Raised Nave (-76px) -> 4 stone stairs down -> flat
            lead = cursor + 110
            segs.append((cursor, lead, GROUND_Y))
            sx = lead
            for step_i in range(1, 4):
                segs.append((sx, sx + 34, GROUND_Y - step_i * 19))
                sx += 34
            nave_end = z_end - 220
            segs.append((sx, nave_end, GROUND_Y - 76))
            sx = nave_end
            for step_i in (3, 2, 1):
                segs.append((sx, sx + 34, GROUND_Y - step_i * 19))
                sx += 34
            segs.append((sx, z_end, GROUND_Y))
        elif zt == "crypt_pit":
            # Flat rim -> stepped drop into Sunken Spike-Trap Crypt Pit (+66px) -> stepped climb out
            lead = cursor + 150
            segs.append((cursor, lead, GROUND_Y))
            sx = lead
            segs.append((sx, sx + 38, GROUND_Y + 22)); sx += 38
            segs.append((sx, sx + 38, GROUND_Y + 44)); sx += 38
            pit_end = z_end - 226
            segs.append((sx, pit_end, GROUND_Y + 66))
            sx = pit_end
            segs.append((sx, sx + 38, GROUND_Y + 44)); sx += 38
            segs.append((sx, sx + 38, GROUND_Y + 22)); sx += 38
            segs.append((sx, z_end, GROUND_Y))
        else:
            # Cloister Terrace (-38px) with 2 crisp stone stairs each side
            lead = cursor + 140
            segs.append((cursor, lead, GROUND_Y))
            sx = lead
            segs.append((sx, sx + 36, GROUND_Y - 19)); sx += 36
            terrace_end = z_end - 180
            segs.append((sx, terrace_end, GROUND_Y - 38))
            sx = terrace_end
            segs.append((sx, sx + 36, GROUND_Y - 19)); sx += 36
            segs.append((sx, z_end, GROUND_Y))
        cursor = z_end

    # Flat mini-boss / Champion / Vaelor & Exit Gatehouse arena
    segs.append((cursor, gs.floor_w, GROUND_Y))
    gs.set_terrain_segments(segs)
    return segs


def _assign_platform_styles(plats, force_chains=False):
    styles = {}
    for idx, p in enumerate(plats):
        px, py, pw = p
        gy = gs.get_ground_y(px + pw // 2)
        clearance = gy - py
        if force_chains:
            styles[p] = "chains"
        elif clearance <= 195 and pw >= 200:
            styles[p] = "columns"
        elif clearance >= 245 or (idx % 2 == 1):
            styles[p] = "chains"
        else:
            styles[p] = "columns"
    gs.platform_styles = styles


def gen_platforms(rng, floor_num):
    """Stitch 3 vertical room chunks + crypt bridges with strict >=134px full-span ground clearance."""
    plats = [(210, GROUND_Y - 138, 230), (530, GROUND_Y - 245, 220)]
    names = list(_CHUNK_TEMPLATES.keys())
    rng.shuffle(names)
    chosen = names[:3]
    cursor_x = 920
    for cname in chosen:
        for ox, oy, pw in _CHUNK_TEMPLATES[cname]:
            px = cursor_x + ox
            if px + pw >= gs.floor_w - 800:
                continue
            # Check highest ground across the ENTIRE platform span [px, px + pw] so it never blocks raised naves/stairs
            span_gy = gs.get_ground_y_span(px - 16, px + pw + 16)
            py = max(240, min(span_gy - 134, GROUND_Y + oy))
            plats.append((px, py, pw))
        cursor_x += 1440

    # Add an overhead high-route stone bridge cleanly above every sunken crypt pit
    for x0, x1, gy in gs.terrain_segments:
        if gy >= GROUND_Y + 50 and (x1 - x0) >= 340:
            bridge_w = min(360, (x1 - x0) - 48)
            bx = x0 + ((x1 - x0) - bridge_w) // 2
            by = GROUND_Y - 68
            if not any(abs(p[0] - bx) < 130 and abs(p[1] - by) < 60 for p in plats):
                plats.append((bx, by, bridge_w))

    # Final elevated perch near exit/boss approach
    end_x = max(cursor_x, gs.floor_w - 1160)
    if end_x + 250 < gs.floor_w - 660:
        span_gy = gs.get_ground_y_span(end_x, end_x + 240)
        plats.append((end_x, span_gy - 148, 240))

    _assign_platform_styles(plats, force_chains=False)
    return plats


def _clear_platform_headroom(plats, landmark_xs):
    """Lift or remove any low platform that overlaps doorway, shrine, or monolith headroom."""
    cleaned = []
    for px, py, pw in plats:
        conflict = False
        for lx in landmark_xs:
            # Horizontal overlap with a ±138px landmark clearance zone
            if px < lx + 138 and (px + pw) > lx - 138:
                lgy = gs.get_ground_y(lx)
                if py > lgy - 238:
                    conflict = True
                    break
        if conflict:
            # Lift high balcony cleanly above the doorway cornice if room exists, else prune
            span_gy = gs.get_ground_y_span(px, px + pw)
            lifted_y = span_gy - 255
            if lifted_y >= 245 and not any(abs(p[0] - px) < 160 and abs(p[1] - lifted_y) < 70 for p in cleaned):
                cleaned.append((px, lifted_y, pw))
        else:
            cleaned.append((px, py, pw))
    _assign_platform_styles(cleaned, force_chains=False)
    return cleaned


def gen_enemies(rng, floor_num, plat_list, vault_mode=False):
    """Generate clean, readable encounter pockets (fewer mobs, higher tactical quality)."""
    specs = []
    asc_elites = gs.ascension_active("asc_elites")
    base_cap = {1: 8, 2: 10, 3: 9, 4: 11}.get(floor_num, 10)
    max_ents = base_cap + (2 if vault_mode else 0) + (2 if asc_elites else 0)
    max_seraphs = 0 if floor_num == 1 else (1 if floor_num == 2 else (2 if floor_num == 3 else 3))
    seraphs_spawned = 0

    # Space ground encounter pockets cleanly across the floor (zero mosh pits)
    span_start = 820
    span_end = gs.floor_w - (1180 if floor_num in (2, 3, 4) else 760)
    pocket_count = max(4, min(max_ents - max_seraphs, 8 if not vault_mode else 10))
    step = max(320, (span_end - span_start) // max(1, pocket_count))

    for i in range(pocket_count):
        if len(specs) >= max_ents:
            break
        ex = int(span_start + i * step + rng.randint(-60, 60))
        if gs.curse_active("bulwark_tide"):
            etype = "bulwark"
        elif gs.curse_active("wraith_storm") and rng.random() < 0.55:
            etype = "wraith"
        elif floor_num == 1:
            etype = "bulwark" if (i % 3 == 2 or vault_mode and i % 2 == 1) else "grunt"
        elif floor_num == 2:
            etype = rng.choice(("grunt", "ash_stalker", "bulwark", "ash_stalker"))
        elif floor_num == 3:
            etype = rng.choice(("ash_stalker", "wraith", "bulwark", "grunt"))
        else:
            etype = rng.choice(("ash_stalker", "wraith", "bulwark"))

        # Promote selected pocket leaders to Elites
        is_elite_slot = (vault_mode and i % 3 == 1) or (asc_elites and i % 2 == 1) or (floor_num >= 3 and i == pocket_count // 2)
        if is_elite_slot and etype in ("ash_stalker", "bulwark"):
            etype = etype + "_elite"

        local_gy = gs.get_ground_y(ex)
        specs.append({
            "type": etype,
            "x": ex,
            "y": local_gy - 70,
            "pl": max(200, ex - 160),
            "pr": min(gs.floor_w - 500, ex + 160),
        })

    # Aerial Seraphs perched over elevated chunks (F2+)
    high_plats = [p for p in plat_list if 1000 < p[0] < gs.floor_w - 1150]
    rng.shuffle(high_plats)
    for px, py, pw in high_plats:
        if seraphs_spawned >= max_seraphs or len(specs) >= max_ents:
            break
        stype = "seraph_elite" if (vault_mode or asc_elites) and seraphs_spawned == 0 and floor_num >= 3 else "seraph"
        specs.append({"type": stype, "x": px + pw // 2, "y": max(150, py - 125)})
        seraphs_spawned += 1

    # Oathbound Champion mini-boss guarding the exit gate of Floor 2 & Floor 4!
    if floor_num in (2, 4):
        cx_champ = gs.floor_w - 860
        specs.append({"type": "order_champion", "x": cx_champ, "y": GROUND_Y - 96, "pl": cx_champ - 210, "pr": cx_champ + 210})

    return specs


def spawn_enemies_for_floor(rng, floor_num, vault_mode=False):
    gs.enemies.clear()
    for sp in gen_enemies(rng, floor_num, gs.platforms, vault_mode=vault_mode):
        t = sp["type"]
        if t == "grunt": gs.enemies.append(Grunt(sp["x"], sp["y"], sp["pl"], sp["pr"]))
        elif t == "bulwark": gs.enemies.append(Bulwark(sp["x"], sp["y"], sp["pl"], sp["pr"]))
        elif t == "wraith": gs.enemies.append(Wraith(sp["x"], sp["y"]))
        elif t == "ash_stalker": gs.enemies.append(AshStalker(sp["x"], sp["y"], sp["pl"], sp["pr"], elite=False))
        elif t == "ash_stalker_elite":
            s = AshStalker(sp["x"], sp["y"], sp["pl"], sp["pr"], elite=True)
            s.make_elite(rng=rng)
            gs.enemies.append(s)
        elif t == "seraph": gs.enemies.append(Seraph(sp["x"], sp["y"], elite=False))
        elif t == "seraph_elite":
            se = Seraph(sp["x"], sp["y"], elite=True)
            se.make_elite(rng=rng)
            gs.enemies.append(se)
        elif t == "bulwark_elite":
            b = Bulwark(sp["x"], sp["y"], sp["pl"], sp["pr"])
            b.HP = max(6, int(8 * gs.get_diff()))
            b.hp = b.HP
            b.make_elite(rng=rng)
            gs.enemies.append(b)
        elif t == "order_champion":
            ch = OrderChampion(sp["x"], sp["y"], sp["pl"], sp["pr"], elite=True)
            ch.make_elite(rng=rng)
            gs.enemies.append(ch)
    if vault_mode:
        for e in gs.enemies:
            if hasattr(e, "HP"):
                e.HP += 1
            if hasattr(e, "MAX_HP"):
                e.MAX_HP += 1
            e.hp += 1


def _is_flat_span(x, half_w):
    gy = gs.get_ground_y(x)
    return gs.get_ground_y(x - half_w) == gy and gs.get_ground_y(x + half_w) == gy


def _find_flat_anchor_x(preferred_x, avoid_xs, min_sep=180, half_w=64, x_min=640, x_max=None):
    """Find a clean flat terrain anchor near preferred_x respecting min_sep from avoid_xs."""
    hi = (gs.floor_w - 920) if x_max is None else x_max
    for delta in (0, 90, -90, 180, -180, 270, -270, 360, -360, 480, -480):
        cand = int(max(x_min, min(hi, preferred_x + delta)))
        if not _is_flat_span(cand, half_w):
            continue
        if any(abs(cand - ax) < min_sep for ax in avoid_xs):
            continue
        return cand
    return None


def _spawn_floor_hazards(rng, floor_num, avoid_xs):
    """Spawn biome-themed friendly-fire hazards with a strict ±180px safe-zone around all key objects."""
    biome = gs.current_biome
    placed_hazards = []

    def _can_place(hx, half_w):
        if not _is_flat_span(hx, half_w + 10):
            return False
        if any(abs(hx - ax) < (SAFE_ZONE_RADIUS + half_w) for ax in avoid_xs):
            return False
        if any(abs(hx - ox) < (210 + half_w) for ox in placed_hazards):
            return False
        return True

    # 1. Populate sunken crypt pits with spike traps (or cursed water on F3) when clear of safe-zones
    for x0, x1, gy in gs.terrain_segments:
        if gy >= GROUND_Y + 50 and (x1 - x0) >= 240:
            pit_cx = (x0 + x1) // 2
            for cand in (pit_cx, pit_cx - 90, pit_cx + 90):
                if biome == "sunken_ossuary":
                    w_w = min(230, (x1 - x0) - 40)
                    if _can_place(cand, w_w // 2):
                        gs.env_objects.append(CursedWater(cand, gy, width=w_w))
                        placed_hazards.append(cand)
                        break
                else:
                    if _can_place(cand, 48):
                        gs.env_objects.append(SpikeTrap(cand, gy, width=96))
                        placed_hazards.append(cand)
                        break

    # 2. Additional biome hazards spaced cleanly across the floor
    target_count = 4 if floor_num <= 2 else 5
    span_start = 760
    span_end = gs.floor_w - (1180 if floor_num in (2, 3, 4) else 760)
    if span_end <= span_start + 260:
        return
    step = (span_end - span_start) / max(1, target_count)
    for i in range(target_count):
        if len(placed_hazards) >= target_count:
            break
        base_hx = int(span_start + (i + 0.5) * step + rng.randint(-70, 70))
        chosen_hx = None
        w_water = rng.randint(190, 240)
        half_w = (w_water // 2) if biome == "sunken_ossuary" else (64 if biome == "astral_spire" else 44)
        for off in (0, 65, -65, 130, -130):
            cand = base_hx + off
            if span_start <= cand <= span_end and _can_place(cand, half_w):
                chosen_hx = cand
                break
        if chosen_hx is None:
            continue
        gy = gs.get_ground_y(chosen_hx)
        if biome == "outer_keep":
            gs.env_objects.append(SpikeTrap(chosen_hx, gy))
        elif biome == "crimson_nave":
            gs.env_objects.append(FireBrazier(chosen_hx, gy) if i % 2 == 0 else SpikeTrap(chosen_hx, gy))
        elif biome == "sunken_ossuary":
            gs.env_objects.append(CursedWater(chosen_hx, gy, width=w_water))
        else:
            gs.env_objects.append(VoidRift(chosen_hx, gy - rng.randint(68, 124)))
        placed_hazards.append(chosen_hx)


def _spawn_floor_breakables(rng, floor_num, avoid_xs):
    """Populate smashable dungeon urns, crates & ossuary bone piles on stepped floors and catwalks."""
    gs.breakables.clear()
    gs.soul_orbs.clear()
    biome = gs.current_biome
    if biome == "sunken_ossuary":
        kinds = ("bone_pile", "bone_pile", "urn")
    elif biome == "crimson_nave":
        kinds = ("urn", "urn", "crate")
    else:
        kinds = ("urn", "crate")

    # Ground breakables on flat terrain stretches
    for gx in range(520, gs.floor_w - 780, 560):
        bx = gx + rng.randint(-90, 90)
        if not _is_flat_span(bx, 30) or any(abs(bx - ax) < 110 for ax in avoid_xs):
            continue
        gy = gs.get_ground_y(bx)
        gs.breakables.append(BreakableProp(bx, gy, kind=rng.choice(kinds)))
        if rng.random() < 0.45 and _is_flat_span(bx + 36, 20):
            gs.breakables.append(BreakableProp(bx + 36, gs.get_ground_y(bx + 36), kind=rng.choice(kinds)))

    # Elevated catwalk breakables
    for px, py, pw in gs.platforms:
        if pw >= 210 and rng.random() < 0.35:
            gs.breakables.append(BreakableProp(px + pw // 2, py, kind=rng.choice(kinds)))


def _interact_key():
    return get_action_prompt("interact")


def build_floor(floor_num, path_type="normal"):
    gs.floor_w = 5600
    gs.current_biome = FLOOR_BIOMES.get(floor_num, "outer_keep")
    gs.run["path_type"] = path_type
    gs.run["floor_vows"] = []
    gs.in_side_room = False
    gs.side_room_type = None
    gs.side_room_id = None
    gs.side_room_title = ""
    gs.side_room_return_snapshot = None
    gs.pending_side_room_action = None
    gs.gatehouse_x = gs.floor_w - 580
    gs.boss_intro_active = False
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()
    gs.essence_drops.clear()
    gs.player_projs.clear()
    gs.relic_pickups.clear()
    gs.env_objects.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()

    rng = random.Random(gs.run_seed + floor_num * 17)
    gs.pick_floor_curse(floor_num, rng)
    refresh_bg(gs.run_seed + floor_num, gs.current_biome)
    refresh_motes_for_biome()

    # 1. Stepped multi-level terrain + anchored gothic platforms
    gen_terrain(rng, floor_num)
    gs.platforms[:] = gen_platforms(rng, floor_num)

    gs.torches.clear()
    for x in range(300, gs.floor_w - 560, 720):
        gs.torches.append(Torch(x, gs.get_ground_y(x)))
    for px, py, pw in gs.platforms:
        if rng.random() > 0.35:
            gs.torches.append(Torch(px + 22, py))

    vault_mode = (path_type == "vault")
    spawn_enemies_for_floor(rng, floor_num, vault_mode=vault_mode)

    gs.in_vaelor_arena = False
    gs.show_floor_map = False

    # Strict safe-zone registry (every key anchor reserves ±180px free of hazards)
    avoid_xs = [200, gs.floor_w - 460, gs.floor_w - 300, gs.floor_w - 200, gs.gatehouse_x]
    headroom_xs = [gs.floor_w - 460, gs.floor_w - 300, gs.floor_w - 200]
    if floor_num in (2, 4):
        avoid_xs.append(gs.floor_w - 860)

    # Purposeful Recessed Doorway 1: Cursed Trial Arena (enclosed elite combat gauntlet -> guaranteed Relic)
    trial_x = _find_flat_anchor_x(int(gs.floor_w * 0.36), avoid_xs, min_sep=280, half_w=96, x_min=960, x_max=gs.floor_w - 1400)
    if trial_x is not None:
        gs.env_objects.append(SideRoomArchway(
            trial_x, gs.get_ground_y(trial_x),
            "trial_arena", room_id=f"f{floor_num}_trial",
        ))
        avoid_xs.append(trial_x)
        headroom_xs.append(trial_x)

    # Purposeful Recessed Doorway 2: Wayfarer's Sanctuary on F2 & F4 (combined Peddler + Blood Altar refuge)
    if floor_num in (2, 4):
        sanc_x = _find_flat_anchor_x(int(gs.floor_w * 0.64), avoid_xs, min_sep=320, half_w=96, x_min=1100, x_max=gs.floor_w - 1250)
        if sanc_x is not None:
            gs.env_objects.append(SideRoomArchway(
                sanc_x, gs.get_ground_y(sanc_x),
                "wayfarer_sanctuary", room_id=f"f{floor_num}_wayfarer",
            ))
            avoid_xs.append(sanc_x)
            headroom_xs.append(sanc_x)

    # Main-level Treasure Chests (grounded directly on flagstones/balconies — no pointless chest-only doorway!)
    chest_pref = rng.randint(int(gs.floor_w * 0.44), int(gs.floor_w * 0.58))
    chest_x = _find_flat_anchor_x(chest_pref, avoid_xs, min_sep=200, half_w=48) or chest_pref
    gs.treasure_chests.append(TreasureChest(chest_x, gs.get_ground_y(chest_x) - 40, guaranteed_relic=vault_mode))
    avoid_xs.append(chest_x)

    # Bonus exploration chest tucked on a high balcony or raised nave on Vault path / 55% of runs
    if vault_mode or rng.random() < 0.55:
        elev_cands = [p for p in gs.platforms if 1100 < p[0] < gs.floor_w - 1250 and p[2] >= 200]
        if elev_cands:
            epx, epy, epw = rng.choice(elev_cands)
            gs.treasure_chests.append(TreasureChest(epx + epw // 2, epy - 40, guaranteed_relic=False))

    # Pilgrim / Floor 3 Eclipse Vow Shrine on flat ground
    if path_type == "pilgrim" or floor_num == 3:
        shrine_pref = int(gs.floor_w * 0.54)
        shrine_x = _find_flat_anchor_x(shrine_pref, avoid_xs, min_sep=220, half_w=54)
        if shrine_x is not None:
            gs.env_objects.append(RestShrine(shrine_x, gs.get_ground_y(shrine_x) - 90))
            avoid_xs.append(shrine_x)
            headroom_xs.append(shrine_x)

    # Inspectable Lore Monoliths (matched to Floors 1-4)
    frags = LORE_FRAGMENTS.get(floor_num, [])
    if frags:
        anchors = [max(960, int(gs.floor_w * 0.24)), min(gs.floor_w - 1080, int(gs.floor_w * 0.72))]
        for fi, frag in enumerate(frags[:2]):
            lx = _find_flat_anchor_x(anchors[fi % len(anchors)], avoid_xs, min_sep=200, half_w=44, x_min=860, x_max=gs.floor_w - 1020)
            if lx is not None:
                gs.env_objects.append(LoreStatue(lx, gs.get_ground_y(lx), frag["id"], gs.current_biome))
                avoid_xs.append(lx)
                headroom_xs.append(lx)

    # Doors (registered BEFORE hazards & headroom pruning)
    gs.boss_obj = None
    gs.doors.clear()
    ik = _interact_key()
    if floor_num >= 1 and gs.meta["bosses_defeated"] > 0:
        inv_x = _find_flat_anchor_x(gs.floor_w // 2 + 420, avoid_xs, min_sep=220, half_w=64) or (gs.floor_w // 2 + 420)
        inv_door = Door(inv_x, gs.get_ground_y(inv_x) - 170, C_RUNEGLOW, f"THE INEVITABLE [{ik}]", "sanctum_midrun")
        inv_door.locked = True
        gs.doors.append(inv_door)
        avoid_xs.append(inv_x)
        headroom_xs.append(inv_x)

    if floor_num == 3:
        # 2B: Dedicated monumental Boss Gate into Vaelor's Sunken Ossuary Sanctum!
        gs.doors.append(Door(
            gs.floor_w - 300, gs.get_ground_y(gs.floor_w - 300) - 170, C_TEAL,
            f"INQUISITOR'S SANCTUM [{ik}]", "vaelor_room",
            subtitle="MID-BOSS • VAELOR, HOLLOW INQUISITOR",
        ))
    elif floor_num < TOTAL_FLOORS - 1:
        gs.doors.append(Door(
            gs.floor_w - 460, gs.get_ground_y(gs.floor_w - 460) - 170, C_GOLD,
            f"◆ VAULT PATH [{ik}]", f"floor{floor_num + 1}:vault",
            subtitle="HARDER FOES • RELIC CHEST",
        ))
        gs.doors.append(Door(
            gs.floor_w - 200, gs.get_ground_y(gs.floor_w - 200) - 170, C_CYAN,
            f"✦ PILGRIM PATH [{ik}]", f"floor{floor_num + 1}:pilgrim",
            subtitle="STANDARD • SHRINE / SANCTUARY",
        ))
    else:
        gs.doors.append(Door(gs.floor_w - 300, gs.get_ground_y(gs.floor_w - 300) - 170, C_CRIMSON, f"ECLIPSE THRONE [{ik}]", "boss_room"))

    # Guarantee zero platforms clip over doorways, shrines, or monoliths
    gs.platforms[:] = _clear_platform_headroom(gs.platforms, headroom_xs)
    init_weather(gs.current_biome)
    _spawn_floor_hazards(rng, floor_num, avoid_xs)
    _spawn_floor_breakables(rng, floor_num, avoid_xs)

    cd = FLOOR_CURSES[gs.current_floor_curse]
    biome = gs.get_biome()
    alive_count = sum(1 for e in gs.enemies if e.alive)
    path_tag = " [VAULT]" if path_type == "vault" else (" [PILGRIM]" if path_type == "pilgrim" else "")
    if gs.current_floor_curse != "none":
        gs.announce(f"FLOOR {floor_num}{path_tag} CURSE: {cd['name']} — {cd['desc']}", cd["color"], 190)
    else:
        gs.announce(f"FLOOR {floor_num}/5{path_tag}: {biome['name']} — {alive_count} ENTITIES", C_TEAL if floor_num == 3 else (C_CYAN if floor_num == 1 else C_ORANGE), 160)
    audio.bgm("bgm_explore", audio.bgm_vol)


def build_vaelor_room():
    """2B: Dedicated monumental Sunken Ossuary boss arena for Vaelor, The Hollow Inquisitor (Floor 3)."""
    gs.floor_w = 2400
    gs.in_side_room = False
    gs.in_vaelor_arena = True
    gs.show_floor_map = False
    gs.side_room_return_snapshot = None
    gs.gatehouse_x = gs.floor_w - 540
    gs.set_flat_terrain(gs.floor_w, GROUND_Y)
    gs.current_floor_curse = "none"
    gs.current_biome = "sunken_ossuary"
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()
    gs.essence_drops.clear()
    gs.player_projs.clear()
    gs.relic_pickups.clear()
    gs.enemies.clear()
    gs.env_objects.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()
    gs.boss_obj = None

    refresh_bg(gs.run_seed + 303, "sunken_ossuary")
    refresh_motes_for_biome()
    init_weather("sunken_ossuary")
    gs.platforms[:] = [
        (340, GROUND_Y - 150, 230),
        (940, GROUND_Y - 255, 250),
        (1520, GROUND_Y - 150, 230),
    ]
    _assign_platform_styles(gs.platforms, force_chains=True)
    gs.torches.clear()
    for x in range(180, 1900, 380):
        gs.torches.append(Torch(x, GROUND_Y))
    for px, py, pw in gs.platforms:
        gs.torches.append(Torch(px + pw // 2, py))

    vaelor = WardenVaelor(1360, GROUND_Y - 122)
    vaelor.greeted = True
    vaelor.engaged = True
    gs.enemies.append(vaelor)

    # Exit doors to Floor 4 sit sealed inside the far gatehouse until Vaelor falls
    gs.doors.clear()
    ik = _interact_key()
    gs.doors.append(Door(
        gs.floor_w - 430, GROUND_Y - 170, C_GOLD,
        f"◆ VAULT PATH [{ik}]", "floor4:vault",
        subtitle="FLOOR 4 • HARDER FOES • RELIC",
    ))
    gs.doors.append(Door(
        gs.floor_w - 190, GROUND_Y - 170, C_CYAN,
        f"✦ PILGRIM PATH [{ik}]", "floor4:pilgrim",
        subtitle="FLOOR 4 • SHRINE / SANCTUARY",
    ))

    gs.start_boss_intro(
        vaelor.rect.centerx,
        title=VAELOR_INTRO_TITLE,
        subtitle=VAELOR_INTRO_SUBTITLE,
        speaker="vaelor",
        greet_line=STORY_DIALOGUE["vaelor_greet"],
    )
    audio.bgm("bgm_vaelor", audio.bgm_vol)


def build_boss_room():
    gs.floor_w = 3000
    gs.in_side_room = False
    gs.in_vaelor_arena = False
    gs.show_floor_map = False
    gs.side_room_return_snapshot = None
    gs.gatehouse_x = None
    gs.set_flat_terrain(gs.floor_w, GROUND_Y)
    gs.current_floor_curse = "none"
    gs.current_biome = "eclipse_throne"
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()
    gs.essence_drops.clear()
    gs.player_projs.clear()
    gs.relic_pickups.clear()
    gs.enemies.clear()
    gs.env_objects.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()
    refresh_bg(gs.run_seed + 999, "eclipse_throne")
    refresh_motes_for_biome()
    init_weather("eclipse_throne")
    gs.platforms[:] = [
        (300, GROUND_Y - 155, 210), (720, GROUND_Y - 285, 190), (1120, GROUND_Y - 155, 210),
        (1460, GROUND_Y - 325, 190), (1820, GROUND_Y - 155, 210), (2220, GROUND_Y - 285, 190),
        (2560, GROUND_Y - 155, 210),
    ]
    _assign_platform_styles(gs.platforms, force_chains=True)
    gs.torches.clear()
    for px, py, pw in gs.platforms:
        gs.torches.append(Torch(px + pw // 2, py))
    for x in range(120, 3000, 420):
        gs.torches.append(Torch(x, GROUND_Y))
    gs.boss_obj = Boss(1500, GROUND_Y - 180)
    gs.boss_obj._land_on_floor(1.0)
    gs.doors.clear()
    is_true = gs.true_aetheria_unlocked()
    gs.start_boss_intro(
        gs.boss_obj.rect.centerx,
        title=TRUE_BOSS_TITLE if is_true else BOSS_INTRO_TITLE,
        subtitle=TRUE_BOSS_SUBTITLE if is_true else BOSS_INTRO_SUBTITLE,
        speaker="aetheria",
        greet_line=STORY_DIALOGUE["boss_greet"],
    )
    audio.bgm("bgm_boss", audio.bgm_vol)


def start_boss_rematch(target_boss="aetheria"):
    """Launch a standalone Sanctum Boss Rematch against Vaelor or Sovereign Aetheria."""
    gs.rematch_mode = target_boss
    gs.victory_summary_active = False
    if gs.player is None:
        gs.player = Player(260, GROUND_Y - 80)
    gs.player.alive = True
    gs.player.sync()
    gs.player.heal(gs.player.max_hp)
    gs.player.refill_vessel()
    gs.player.pos = pygame.Vector2(260.0, float(GROUND_Y - 80))
    gs.player.rect.topleft = (260, GROUND_Y - 80)
    gs.camera_x = 0.0
    gs.camera_y = 186.0
    if gs.companion is None:
        gs.companion = CatCompanion()

    if target_boss == "vaelor":
        gs.floor_w = 2400
        gs.in_side_room = False
        gs.side_room_return_snapshot = None
        gs.gatehouse_x = None
        gs.set_flat_terrain(gs.floor_w, GROUND_Y)
        gs.current_floor_curse = "none"
        gs.current_biome = "sunken_ossuary"
        gs.close_dialogue(run_callback=False)
        clear_vfx()
        gs.essence_drops.clear()
        gs.player_projs.clear()
        gs.relic_pickups.clear()
        gs.enemies.clear()
        gs.env_objects.clear()
        gs.treasure_chests.clear()
        gs.breakables.clear()
        gs.soul_orbs.clear()
        gs.boss_obj = None
        refresh_bg(707, "sunken_ossuary")
        refresh_motes_for_biome()
        init_weather("sunken_ossuary")
        gs.platforms[:] = [
            (360, GROUND_Y - 150, 240), (960, GROUND_Y - 250, 260), (1640, GROUND_Y - 150, 240),
        ]
        _assign_platform_styles(gs.platforms, force_chains=True)
        gs.torches.clear()
        for x in range(200, 2300, 420):
            gs.torches.append(Torch(x, GROUND_Y))
        vaelor = WardenVaelor(1320, GROUND_Y - 122)
        vaelor.greeted = True
        vaelor.engaged = True
        gs.enemies.append(vaelor)
        gs.doors.clear()
        ik = _interact_key()
        rd = Door(1960, GROUND_Y - 170, C_GOLD, f"RETURN TO SANCTUM [{ik}]", "sanctum_enter")
        rd.locked = True
        gs.doors.append(rd)
        gs.start_boss_intro(
            vaelor.rect.centerx,
            title=VAELOR_INTRO_TITLE,
            subtitle=VAELOR_INTRO_SUBTITLE,
            speaker="vaelor",
            greet_line=STORY_DIALOGUE["vaelor_greet"],
        )
        audio.bgm("bgm_vaelor", audio.bgm_vol)
    else:
        build_boss_room()
    gs.state = "game"


def build_sanctum(midrun=False):
    gs.floor_w = 2300
    gs.in_side_room = False
    gs.side_room_return_snapshot = None
    gs.gatehouse_x = None
    gs.set_flat_terrain(gs.floor_w, GROUND_Y)
    won_before = gs.meta.get("bosses_defeated", 0) > 0
    gs.current_biome = "sanctum_dawn" if won_before else "outer_keep"
    gs.boss_intro_active = False
    gs.sanctum_spoke_this_visit = False
    gs.rematch_mode = None
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()
    gs.essence_drops.clear()
    gs.player_projs.clear()
    gs.relic_pickups.clear()
    gs.enemies.clear()
    gs.boss_obj = None
    gs.env_objects.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()
    gs.current_floor_curse = "none"
    gs.platforms[:] = [(200, GROUND_Y - 150, 300), (800, GROUND_Y - 240, 220), (1400, GROUND_Y - 150, 260)]
    _assign_platform_styles(gs.platforms, force_chains=False)
    gs.torches.clear()
    for px, py, pw in gs.platforms:
        gs.torches.append(Torch(px + 20, py))
        gs.torches.append(Torch(px + pw - 20, py))
    gs.torches.append(Torch(500, GROUND_Y))
    gs.torches.append(Torch(1100, GROUND_Y))
    gs.env_objects.append(RestShrine(1200, GROUND_Y - 90))
    gs.env_objects.append(SanctumCat(665, GROUND_Y, is_champa=True))
    gs.env_objects.append(SanctumCat(1065, GROUND_Y, is_champa=False))
    gs.doors.clear()
    ik = _interact_key()
    if midrun:
        next_f = (gs.run.get("sanctum_return_floor") or 1) + 1
        label = f"PROCEED TO FLOOR {next_f} [{ik}]" if next_f < TOTAL_FLOORS else f"ENTER ECLIPSE THRONE [{ik}]"
        d = Door(1680, GROUND_Y - 170, C_CYAN if next_f < TOTAL_FLOORS else C_CRIMSON, label, "return_to_floor")
        d.locked = False
        gs.doors.append(d)
        txt = STORY_DIALOGUE["sanctum_midrun"].format(next_f=next_f) if next_f < TOTAL_FLOORS else STORY_DIALOGUE["sanctum_boss_ready"]
        gs.start_dialogue("inevitable", txt, blocking=True)
    else:
        gs.env_objects.append(TalismanStone(470, GROUND_Y - 90))
        if won_before or gs.meta.get("vaelor_defeated", 0) > 0:
            gs.env_objects.append(BossRematchPortal(1420, GROUND_Y))
        if won_before:
            gs.env_objects.append(AscensionMonolith(1570, GROUND_Y))
            d = Door(1840, GROUND_Y - 170, C_BLOOD, f"BEGIN NEW CLIMB [{ik}]", "master_loop")
            d.locked = False
            gs.doors.append(d)
            asc_preview = max(1, gs.ascension_count())
            gs.start_dialogue("inevitable", STORY_DIALOGUE["sanctum_master_mode"].format(curse=asc_preview), blocking=True)
        else:
            d = Door(1740, GROUND_Y - 170, C_GOLD, f"NEXT RUN [{ik}]", "new_run")
            d.locked = False
            gs.doors.append(d)
            gs.start_dialogue("inevitable", STORY_DIALOGUE["sanctum_welcome"], blocking=True)
    refresh_bg(42, gs.current_biome)
    refresh_motes_for_biome()
    init_weather(gs.current_biome)
    audio.bgm("bgm_sanctum", audio.bgm_vol)


def build_training_room():
    gs.floor_w = 2000
    gs.in_side_room = False
    gs.side_room_return_snapshot = None
    gs.gatehouse_x = None
    gs.set_flat_terrain(gs.floor_w, GROUND_Y)
    gs.current_floor_curse = "none"
    gs.current_biome = "outer_keep"
    gs.boss_intro_active = False
    gs.rematch_mode = None
    gs.close_dialogue(run_callback=False)
    clear_vfx()
    gs.essence_drops.clear()
    gs.player_projs.clear()
    gs.relic_pickups.clear()
    gs.enemies.clear()
    gs.env_objects.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()
    gs.boss_obj = None
    refresh_bg(42, "outer_keep")
    refresh_motes_for_biome()
    init_weather("outer_keep")
    gs.platforms[:] = [(100, GROUND_Y - 100, 1800)]
    _assign_platform_styles(gs.platforms, force_chains=False)
    gs.torches.clear()
    gs.torches.append(Torch(400, GROUND_Y))
    gs.torches.append(Torch(1200, GROUND_Y))
    gs.enemies.append(TrainingDummy(1000, GROUND_Y - 100))
    gs.doors.clear()
    ik = _interact_key()
    d = Door(200, GROUND_Y - 170, C_CYAN, f"RETURN TO MENU [{ik}]", "return_menu")
    d.locked = False
    gs.doors.append(d)
    gs.active_talismans.clear()
    gs.player = Player(400, GROUND_Y - 80)
    gs.camera_x = 0.0
    gs.camera_y = 186.0
    gs.companion = CatCompanion()
    gs.announce(STORY_DIALOGUE["training_welcome"], C_CYAN, 160)


def start_new_run():
    gs.meta["total_runs"] += 1
    gs.save_meta()
    gs.run_seed = random.randint(1, 99999)
    gs.reset_run(keep_loadout=False)
    gs.player = Player(200, GROUND_Y - 80)
    gs.camera_x = 0.0
    gs.camera_y = 186.0
    gs.companion = CatCompanion()
    build_floor(1)
    if gs.meta.get("bosses_defeated", 0) > 0:
        opening_line = STORY_DIALOGUE["opening_master"]
    elif gs.meta.get("total_runs", 1) <= 1:
        opening_line = STORY_DIALOGUE["opening_first"]
    else:
        opening_line = STORY_DIALOGUE["opening_loop"]
    gs.start_dialogue("inevitable", opening_line, blocking=True)
    gs.state = "game"
    audio.bgm("bgm_explore", audio.bgm_vol)


def enter_side_room(archway):
    """Snapshot main floor state and load a cozy 1-screen torchlit interior chamber."""
    if gs.in_side_room or archway is None:
        return
    gs.side_room_return_snapshot = {
        "floor_w": gs.floor_w,
        "terrain_segments": list(gs.terrain_segments),
        "platforms": list(gs.platforms),
        "platform_styles": dict(gs.platform_styles),
        "gatehouse_x": gs.gatehouse_x,
        "enemies": list(gs.enemies),
        "env_objects": list(gs.env_objects),
        "torches": list(gs.torches),
        "doors": list(gs.doors),
        "treasure_chests": list(gs.treasure_chests),
        "breakables": list(gs.breakables),
        "soul_orbs": list(gs.soul_orbs),
        "essence_drops": list(gs.essence_drops),
        "relic_pickups": list(gs.relic_pickups),
        "player_projs": list(gs.player_projs),
        "return_x": float(archway.x),
        "return_y": float(archway.y),
        "camera_x": float(gs.camera_x),
        "camera_y": float(gs.camera_y),
    }

    gs.in_side_room = True
    gs.side_room_type = archway.room_type
    gs.side_room_id = archway.room_id
    gs.side_room_title = archway.label
    gs.floor_w = 1560
    gs.gatehouse_x = None
    gs.set_flat_terrain(gs.floor_w, GROUND_Y)
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()

    gs.enemies.clear()
    gs.env_objects.clear()
    gs.torches.clear()
    gs.doors.clear()
    gs.treasure_chests.clear()
    gs.breakables.clear()
    gs.soul_orbs.clear()
    gs.essence_drops.clear()
    gs.relic_pickups.clear()
    gs.player_projs.clear()
    gs.platforms[:] = []
    gs.platform_styles = {}

    # Cozy wall torches lighting the stone chamber
    for tx in (140, 460, 780, 1100, 1410):
        gs.torches.append(Torch(tx, GROUND_Y))

    rstate = gs.side_room_states.get(archway.room_id, {})
    spent = bool(rstate.get("spent", False))
    cleared = bool(rstate.get("cleared", False))

    if archway.room_type == "trial_arena":
        # Grounded return archway seals until the elite gauntlet is conquered!
        exit_arch = SideRoomArchway(240, GROUND_Y, "exit", room_id=f"{archway.room_id}_exit", locked=(not cleared))
        gs.env_objects.append(exit_arch)
        gs.platforms[:] = [(540, GROUND_Y - 148, 220), (960, GROUND_Y - 148, 220)]
        _assign_platform_styles(gs.platforms, force_chains=True)
        if not cleared:
            fl = gs.run.get("floor", 1)
            rng_t = random.Random(gs.run_seed + fl * 97 + 13)
            if fl in (2, 4):
                champ = OrderChampion(1060, GROUND_Y - 96, 620, 1380, elite=True)
                champ.make_elite(rng=rng_t)
                gs.enemies.append(champ)
                stalk = AshStalker(820, GROUND_Y - 70, 520, 1280, elite=False)
                gs.enemies.append(stalk)
            else:
                b1 = Bulwark(840, GROUND_Y - 70, 520, 1280)
                b1.make_elite(rng=rng_t)
                gs.enemies.append(b1)
                s1 = AshStalker(1140, GROUND_Y - 70, 620, 1380, elite=True)
                s1.make_elite(rng=rng_t)
                gs.enemies.append(s1)
                if fl >= 3:
                    gs.enemies.append(Wraith(1000, GROUND_Y - 220))
            gs.announce("CURSED TRIAL SEALED — SLAY ALL FOES FOR RELIC!", C_CRIMSON, 150)
        else:
            gs.announce("CONQUERED TRIAL CHAMBER", C_GREY, 90)
    else:
        # Wayfarer's Sanctuary — combined Ash Peddler + Cursed Blood Altar + breakables
        gs.env_objects.append(SideRoomArchway(240, GROUND_Y, "exit", room_id=f"{archway.room_id}_exit"))
        gs.env_objects.append(Merchant(760, GROUND_Y))
        altar = CursedBloodAltar(1160, GROUND_Y)
        altar.used = spent
        gs.env_objects.append(altar)
        gs.breakables.append(BreakableProp(540, GROUND_Y, kind="crate"))
        gs.breakables.append(BreakableProp(1340, GROUND_Y, kind="urn"))
        gs.announce("WAYFARER'S SANCTUARY — PEDDLER & BLOOD ALTAR", C_CYAN, 130)

    if gs.player:
        gs.player.pos.x = 290.0
        gs.player.pos.y = float(GROUND_Y - gs.player.rect.h)
        gs.player.rect.topleft = (int(gs.player.pos.x), int(gs.player.pos.y))
        gs.player.vel = pygame.Vector2(0, 0)
        gs.player.facing_r = True
        gs.player.last_safe_pos = pygame.Vector2(gs.player.pos.x, gs.player.pos.y)
    if gs.companion:
        gs.companion.x = 240.0
        gs.companion.y = float(GROUND_Y)
    gs.camera_x = 0.0
    gs.camera_y = 186.0
    gs.cam_lookahead_x = 0.0


def exit_side_room():
    """Restore the snapshotted main floor and place the player cleanly in front of the archway."""
    snap = gs.side_room_return_snapshot
    if not gs.in_side_room or not snap:
        return
    gs.in_side_room = False
    gs.side_room_type = None
    gs.side_room_id = None
    gs.side_room_title = ""
    gs.side_room_return_snapshot = None
    gs.attack_token_holders.clear()
    gs.close_dialogue(run_callback=False)
    clear_vfx()

    gs.floor_w = snap["floor_w"]
    gs.terrain_segments = snap["terrain_segments"]
    gs.platforms[:] = snap["platforms"]
    gs.platform_styles = snap["platform_styles"]
    gs.gatehouse_x = snap["gatehouse_x"]
    gs.enemies[:] = snap["enemies"]
    gs.env_objects[:] = snap["env_objects"]
    gs.torches[:] = snap["torches"]
    gs.doors[:] = snap["doors"]
    gs.treasure_chests[:] = snap["treasure_chests"]
    gs.breakables[:] = snap["breakables"]
    gs.soul_orbs[:] = snap["soul_orbs"]
    gs.essence_drops[:] = snap["essence_drops"]
    gs.relic_pickups[:] = snap["relic_pickups"]
    gs.player_projs[:] = snap["player_projs"]

    rx = snap["return_x"]
    ry = gs.get_ground_y(rx)
    if gs.player:
        gs.player.pos.x = max(40.0, min(float(gs.floor_w - gs.player.rect.w - 40), rx - gs.player.rect.w * 0.5))
        gs.player.pos.y = float(ry - gs.player.rect.h)
        gs.player.rect.topleft = (int(gs.player.pos.x), int(gs.player.pos.y))
        gs.player.vel = pygame.Vector2(0, 0)
        gs.player.last_safe_pos = pygame.Vector2(gs.player.pos.x, gs.player.pos.y)
    if gs.companion:
        gs.companion.x = rx - 48.0
        gs.companion.y = float(gs.get_ground_y(rx - 48.0))
    gs.camera_x = snap["camera_x"]
    gs.camera_y = snap["camera_y"]
    gs.cam_lookahead_x = 0.0


def _draw_side_room_interior(surf, cx):
    """Render cozy enclosed gothic stone interior walls, vaulted ribs & stained-glass lancet window."""
    icx = int(cx)
    rtype = gs.side_room_type or "wayfarer_sanctuary"
    accent = {"trial_arena": C_CRIMSON, "wayfarer_sanctuary": C_CYAN, "merchant": C_CYAN, "blood_altar": C_BLOOD}.get(rtype, C_TARNISH)

    surf.fill((12, 9, 18))
    # Dressed stone back-wall masonry courses
    brick_h = 40
    brick_w = 96
    for row_i, y in enumerate(range(0, GROUND_Y, brick_h)):
        off = (brick_w // 2) if (row_i % 2) else 0
        for x in range(-brick_w, gs.floor_w + brick_w, brick_w):
            sx = x + off - icx
            if sx + brick_w < -20 or sx > WIDTH + 20:
                continue
            tone = 18 + ((x * 7 + y * 13) % 9)
            pygame.draw.rect(surf, (tone + 2, tone, tone + 7), (sx + 1, y + 1, brick_w - 2, brick_h - 2))

    # Vaulted gothic stone ceiling ribs & vertical wall buttresses
    for bx in range(180, gs.floor_w, 340):
        sbx = bx - icx
        if -180 <= sbx <= WIDTH + 180:
            pygame.draw.rect(surf, (24, 19, 32), (sbx - 16, 120, 32, GROUND_Y - 120))
            pygame.draw.rect(surf, C_STONE, (sbx - 16, 120, 32, GROUND_Y - 120), 2)
            pygame.draw.arc(surf, (32, 26, 44), (sbx - 170, 60, 340, 260), 0.12, math.pi - 0.12, 10)
            pygame.draw.arc(surf, C_STONE2, (sbx - 170, 60, 340, 260), 0.12, math.pi - 0.12, 2)

    # Tall gothic stained-glass lancet window centered behind the room's focal point
    win_x = 950 - icx
    if -140 <= win_x <= WIDTH + 140:
        wy, ww, wh = 260, 124, 310
        glow(surf, accent, win_x, wy + wh // 2, 190, 42)
        pygame.draw.rect(surf, (16, 10, 24), (win_x - ww // 2, wy + 50, ww, wh - 50))
        pygame.draw.ellipse(surf, (16, 10, 24), (win_x - ww // 2, wy, ww, 110))
        glass = pygame.Surface((ww, wh), pygame.SRCALPHA)
        pygame.draw.rect(glass, (*accent, 78), (8, 52, ww - 16, wh - 60))
        pygame.draw.ellipse(glass, (*accent, 95), (8, 8, ww - 16, 98))
        # Lead mullion tracery
        pygame.draw.line(glass, (18, 14, 24, 235), (ww // 2, 8), (ww // 2, wh - 8), 4)
        for ry in range(95, wh - 20, 56):
            pygame.draw.line(glass, (18, 14, 24, 235), (8, ry), (ww - 8, ry), 3)
        pygame.draw.circle(glass, (18, 14, 24, 235), (ww // 2, 62), 26, 4)
        surf.blit(glass, (win_x - ww // 2, wy))
        pygame.draw.rect(surf, C_STONE2, (win_x - ww // 2, wy + 50, ww, wh - 50), 3)
        pygame.draw.arc(surf, C_STONE2, (win_x - ww // 2, wy, ww, 110), 0, math.pi, 3)

    # Heavy enclosed left & right end-walls and vaulted stone ceiling cornice
    pygame.draw.rect(surf, (16, 12, 24), (0, 0, WIDTH, 140))
    pygame.draw.line(surf, C_STONE2, (0, 140), (WIDTH, 140), 3)
    left_w = max(0, 64 - icx)
    if left_w > 0:
        pygame.draw.rect(surf, (16, 12, 24), (0, 0, left_w, GROUND_Y))
        pygame.draw.line(surf, C_STONE2, (left_w, 0), (left_w, GROUND_Y), 3)
    right_sx = gs.floor_w - 64 - icx
    if right_sx < WIDTH:
        pygame.draw.rect(surf, (16, 12, 24), (max(0, right_sx), 0, WIDTH - max(0, right_sx), GROUND_Y))
        pygame.draw.line(surf, C_STONE2, (right_sx, 0), (right_sx, GROUND_Y), 3)


def _draw_platform_anchors(surf, cx):
    """Draw real gothic architecture supporting every elevated platform: stone columns or iron chains."""
    icx = int(cx)
    b = gs.get_biome()
    stone_fill = tuple(max(12, min(68, c + 8)) for c in b["floor_tint"][0])
    stone_hi = b["floor_tint"][3]

    for p in gs.platforms:
        px, py, pw = p
        sx = px - icx
        if sx + pw < -60 or sx > WIDTH + 60:
            continue
        style = gs.platform_styles.get(p)
        if style is None:
            gy_mid = gs.get_ground_y(px + pw // 2)
            style = "columns" if (gy_mid - py) <= 195 else "chains"

        if style == "columns":
            col_w = 22
            xs = [px + 18, px + pw - 18]
            if pw >= 420:
                xs.insert(1, px + pw // 2)
            # Subtle gothic pointed arch corbel beneath the balcony slab
            pygame.draw.rect(surf, (18, 14, 26), (sx + 14, py + 16, pw - 28, 12))
            pygame.draw.line(surf, C_STONE2, (sx + 14, py + 28), (sx + pw - 14, py + 28), 1)
            for wx in xs:
                csx = wx - icx
                bot_y = gs.get_ground_y(wx)
                h = max(8, bot_y - (py + 16))
                # Column shaft behind the player
                pygame.draw.rect(surf, stone_fill, (csx - col_w // 2, py + 16, col_w, h))
                pygame.draw.line(surf, (10, 8, 16), (csx - col_w // 2, py + 16), (csx - col_w // 2, bot_y), 2)
                pygame.draw.line(surf, (10, 8, 16), (csx + col_w // 2, py + 16), (csx + col_w // 2, bot_y), 2)
                # Fluted highlight groove
                pygame.draw.line(surf, stone_hi, (csx - 4, py + 24), (csx - 4, bot_y - 12), 1)
                pygame.draw.line(surf, (14, 10, 20), (csx + 4, py + 24), (csx + 4, bot_y - 12), 2)
                # Carved capital & base plinth
                pygame.draw.rect(surf, C_STONE2, (csx - col_w // 2 - 5, py + 16, col_w + 10, 10), border_radius=2)
                pygame.draw.rect(surf, C_STONE2, (csx - col_w // 2 - 6, bot_y - 12, col_w + 12, 12), border_radius=2)
        else:
            # Suspended catwalk with heavy forged-iron chains rising off-screen
            for wx in (px + 18, px + pw - 18):
                csx = wx - icx
                # Iron mounting bracket bolted to slab edge
                pygame.draw.rect(surf, (32, 30, 40), (csx - 7, py - 6, 14, 14), border_radius=2)
                pygame.draw.rect(surf, C_SILVER, (csx - 7, py - 6, 14, 14), 1, border_radius=2)
                # Repeating chain links rising cleanly off-screen
                link_h = 16
                y_cur = py - 10
                link_idx = 0
                while y_cur > -24:
                    if link_idx % 2 == 0:
                        pygame.draw.ellipse(surf, (24, 22, 30), (csx - 5, y_cur - link_h, 10, link_h + 2), 3)
                        pygame.draw.ellipse(surf, C_STONE2, (csx - 5, y_cur - link_h, 10, link_h + 2), 1)
                    else:
                        pygame.draw.line(surf, (22, 20, 28), (csx, y_cur - link_h), (csx, y_cur), 4)
                        pygame.draw.line(surf, C_SILVER, (csx - 1, y_cur - link_h + 2), (csx - 1, y_cur - 2), 1)
                    y_cur -= (link_h - 3)
                    link_idx += 1


def _draw_exit_gatehouse(surf, cx):
    """Render a solid dark-gothic stone fortress gatehouse wall framing the exit doors."""
    if gs.gatehouse_x is None or gs.in_side_room:
        return
    gx = gs.gatehouse_x - int(cx)
    gw = (gs.floor_w - gs.gatehouse_x) + 260
    if gx > WIDTH + 80 or gx + gw < -80:
        return

    base_y = gs.get_ground_y(gs.gatehouse_x + 120)
    # Massive dressed stone wall behind the exit doors
    pygame.draw.rect(surf, (20, 16, 28), (gx, 0, gw, base_y))
    # Stone ashlar courses
    bh = 38
    bw = 88
    for r_i, ry in enumerate(range(0, base_y, bh)):
        off = (bw // 2) if (r_i % 2) else 0
        for rx in range(0, gw + bw, bw):
            bx = gx + rx - off
            if bx + bw < -20 or bx > WIDTH + 20:
                continue
            shade = 22 + ((rx * 3 + ry * 5) % 8)
            pygame.draw.rect(surf, (shade + 3, shade, shade + 7), (bx + 1, ry + 1, bw - 2, bh - 2))

    # Left fortress tower buttress & battlements
    pygame.draw.rect(surf, (30, 24, 40), (gx - 18, 0, 34, base_y))
    pygame.draw.rect(surf, C_STONE2, (gx - 18, 0, 34, base_y), 2)
    # Heavy stone parapet cornice above exit doors
    cornice_y = base_y - 210
    pygame.draw.rect(surf, (34, 28, 44), (gx - 22, cornice_y, gw + 22, 20))
    pygame.draw.line(surf, C_TARNISH, (gx - 22, cornice_y), (gx + gw, cornice_y), 2)
    pygame.draw.line(surf, (10, 8, 16), (gx - 22, cornice_y + 20), (gx + gw, cornice_y + 20), 2)
    for merl_x in range(gx, gx + gw, 64):
        if -40 <= merl_x <= WIDTH + 40:
            pygame.draw.rect(surf, (32, 26, 42), (merl_x, cornice_y - 22, 34, 22))
            pygame.draw.rect(surf, C_STONE2, (merl_x, cornice_y - 22, 34, 22), 1)

    # Iron portcullis grille archway framing each exit door inside the gatehouse
    for d in gs.doors:
        if d.rect.centerx < gs.gatehouse_x - 20:
            continue
        dx = d.rect.centerx - int(cx)
        if dx < -160 or dx > WIDTH + 160:
            continue
        arch_w, arch_h = 136, 186
        ax = dx - arch_w // 2
        ay = base_y - arch_h
        pygame.draw.rect(surf, (12, 9, 18), (ax, ay + 24, arch_w, arch_h - 24))
        pygame.draw.ellipse(surf, (12, 9, 18), (ax, ay, arch_w, 60))
        # Raised iron portcullis teeth visible at top of arch
        for bar_x in range(ax + 16, ax + arch_w - 10, 18):
            pygame.draw.line(surf, (52, 48, 64), (bar_x, ay + 12), (bar_x, ay + 48), 3)
        pygame.draw.line(surf, (58, 52, 70), (ax + 10, ay + 42), (ax + arch_w - 10, ay + 42), 3)
        pygame.draw.rect(surf, C_STONE2, (ax - 4, ay + 24, arch_w + 8, arch_h - 24), 3)
        pygame.draw.arc(surf, C_TARNISH if not d.locked else C_STONE2, (ax - 4, ay - 2, arch_w + 8, 62), 0, math.pi, 3)

    # Solid stone boundary tower on the right edge of the floor
    end_sx = gs.floor_w - 28 - int(cx)
    if end_sx < WIDTH + 40:
        pygame.draw.rect(surf, (16, 12, 22), (end_sx, 0, WIDTH - end_sx + 60, HEIGHT))
        pygame.draw.line(surf, C_STONE2, (end_sx, 0), (end_sx, base_y), 3)


def _draw_terrain(surf, cx):
    """Render stepped multi-level stone terrain with crisp brick risers & biome floor tiles."""
    icx = int(cx)
    ftile = assets.get_floor_tile(gs.current_biome)
    tw, th = ftile.get_width(), ftile.get_height()
    b = gs.get_biome()
    fb = b["floor_tint"][0]
    sub_col = (max(0, fb[0] - 6), max(0, fb[1] - 4), max(0, fb[2] - 6))
    edge_col = b["floor_tint"][3]
    riser_col = (min(255, fb[0] + 18), min(255, fb[1] + 15), min(255, fb[2] + 22))

    segs = gs.terrain_segments or [(0, gs.floor_w, GROUND_Y)]
    prev_clip = surf.get_clip()
    for idx, (x0, x1, gy) in enumerate(segs):
        sx0 = x0 - icx
        sx1 = x1 - icx
        # Extend first & last segment cleanly past viewport edges so camera margins never tear
        if idx == 0:
            sx0 = min(sx0, -tw)
        if idx == len(segs) - 1:
            sx1 = max(sx1, WIDTH + tw)
        vis_l = max(0, sx0)
        vis_r = min(WIDTH, sx1)
        if vis_r <= vis_l:
            continue

        surf.set_clip(pygame.Rect(vis_l, gy, vis_r - vis_l, max(1, HEIGHT - gy)))
        start_tile_x = (vis_l + icx) // tw * tw - icx
        for tx in range(start_tile_x - tw, vis_r + tw, tw):
            surf.blit(ftile, (tx, gy))
        fh = HEIGHT - (gy + th)
        if fh > 0:
            pygame.draw.rect(surf, sub_col, (vis_l, gy + th, vis_r - vis_l, fh))
        surf.set_clip(prev_clip)

        # Crisp top trim bevel along every terrain tier
        pygame.draw.line(surf, edge_col, (vis_l, gy), (vis_r, gy), 2)

        # Dressed stone riser face at elevation transitions
        if idx > 0:
            prev_gy = segs[idx - 1][2]
            if prev_gy != gy:
                rx = x0 - icx
                if -24 <= rx <= WIDTH + 24:
                    top_y = min(prev_gy, gy)
                    bot_y = max(prev_gy, gy)
                    # Draw shadowed riser wall face cleanly
                    wall_x = rx if gy < prev_gy else (rx - 10)
                    pygame.draw.rect(surf, riser_col, (wall_x, top_y, 10, bot_y - top_y))
                    pygame.draw.line(surf, edge_col, (rx, top_y), (rx, bot_y), 2)
                    for my in range(top_y + 12, bot_y, 14):
                        pygame.draw.line(surf, (12, 9, 18), (wall_x, my), (wall_x + 10, my), 1)


def _render_light_layer(cam_x):
    b = gs.get_biome()
    amb = (146, 134, 152) if gs.in_side_room else (b["dark_ambient"] if gs.curse_active("darkness") else b["ambient_light"])
    _LIGHT_LAYER.fill((*amb, 255))
    for t in gs.torches:
        t.draw_light(_LIGHT_LAYER, cam_x)
    for d in gs.doors:
        d.draw_light(_LIGHT_LAYER, cam_x)
    for eo in gs.env_objects:
        if hasattr(eo, "draw_light"):
            eo.draw_light(_LIGHT_LAYER, cam_x)
    if gs.current_biome == "eclipse_throne":
        pulse = 0.7 + 0.3 * math.sin(pygame.time.get_ticks() * 0.004)
        glow(_LIGHT_LAYER, C_GOLD, WIDTH // 2, 160, 420, int(20 * pulse))
    if gs.curse_active("darkness") and gs.player and gs.player.alive:
        px = gs.player.rect.centerx - int(cam_x)
        py = gs.player.rect.centery
        glow(_LIGHT_LAYER, C_WHITE, px, py, 160, 120)
        glow(_LIGHT_LAYER, C_CYAN, px, py, 80, 80)
    return _LIGHT_LAYER


# ── 0.25s Eclipse-Iris Transition Overlay ────────────────────────────────────
def draw_iris_overlay(surf):
    """Draw a contracting/expanding circular Eclipse-Iris wipe with a golden corona rim."""
    if gs.iris_state == "none" or _IRIS_SURF is None:
        return
    ratio = gs.iris_open_ratio()
    _IRIS_SURF.fill((4, 2, 10, 255))
    max_r = int(math.hypot(WIDTH // 2, HEIGHT // 2)) + 30
    cur_r = int(max_r * (ratio ** 1.25))
    cx_i, cy_i = WIDTH // 2, HEIGHT // 2
    if cur_r > 4:
        pygame.draw.circle(_IRIS_SURF, (0, 0, 0, 0), (cx_i, cy_i), cur_r)
        pygame.draw.circle(_IRIS_SURF, (*C_GOLD, 215), (cx_i, cy_i), cur_r + 3, 4)
        pygame.draw.circle(_IRIS_SURF, (*C_CRIMSON, 150), (cx_i, cy_i), cur_r + 8, 2)
    surf.blit(_IRIS_SURF, (0, 0))


def _draw_boss_intro_overlay(surf):
    t = gs.boss_intro_t
    dur = gs.boss_intro_dur
    is_vaelor = (gs.boss_intro_speaker == "vaelor")
    line_col = C_TEAL if is_vaelor else C_GOLD
    sub_col = C_ORANGE if is_vaelor else C_HOLY

    if t < 24.0:
        bar_h = int(110 * (t / 24.0))
    elif t > dur - 28.0:
        bar_h = int(110 * max(0.0, (dur - t) / 28.0))
    else:
        bar_h = 110
    if bar_h > 0:
        pygame.draw.rect(surf, (0, 0, 0), (0, 0, WIDTH, bar_h))
        pygame.draw.rect(surf, (0, 0, 0), (0, HEIGHT - bar_h, WIDTH, bar_h))
        rim_c = C_TEAL if is_vaelor else C_TARNISH
        pygame.draw.line(surf, rim_c, (0, bar_h), (WIDTH, bar_h), 2)
        pygame.draw.line(surf, rim_c, (0, HEIGHT - bar_h), (WIDTH, HEIGHT - bar_h), 2)

    if 26.0 <= t <= 108.0 and _TITLE_BAND_SURF is not None:
        if t < 40.0:
            fade = (t - 26.0) / 14.0
        elif t > 94.0:
            fade = (108.0 - t) / 14.0
        else:
            fade = 1.0
        fade = max(0.0, min(1.0, fade))
        _TITLE_BAND_SURF.fill((6, 3, 10, int(198 * fade)))
        band_y = HEIGHT // 2 - 82
        surf.blit(_TITLE_BAND_SURF, (0, band_y))
        line_w = int(680 * fade)
        title_c = tuple(int(c * fade) for c in line_col)
        sub_c = tuple(int(c * fade) for c in sub_col)
        pygame.draw.line(surf, title_c, (WIDTH // 2 - line_w // 2, band_y + 18), (WIDTH // 2 + line_w // 2, band_y + 18), 2)
        pygame.draw.line(surf, title_c, (WIDTH // 2 - line_w // 2, band_y + 147), (WIDTH // 2 + line_w // 2, band_y + 147), 2)
        draw_text(surf, gs.boss_intro_title or BOSS_INTRO_TITLE, assets.F_BIG, title_c, WIDTH // 2, band_y + 36, center=True)
        draw_text(surf, f"— {gs.boss_intro_subtitle or BOSS_INTRO_SUBTITLE} —", assets.F_MED, sub_c, WIDTH // 2, band_y + 102, center=True)

    if bar_h >= 40:
        sk = get_action_prompt("jump")
        draw_text(surf, f"[{sk}] SKIP", assets.F_SM, C_GREY, WIDTH - 140, HEIGHT - max(36, bar_h // 2 + 10))


# ── Slide-In Pickup Toasts, Order Feat Banners & First-Time Callouts ─────────
def _draw_pickup_toasts(surf):
    if not gs.pickup_toasts:
        return
    base_y = 225
    card_w, card_h = 376, 76
    for idx, t in enumerate(gs.pickup_toasts):
        age = t["max_life"] - t["life"]
        if age < 16.0:
            u = age / 16.0
            ease = 1.0 - ((1.0 - u) ** 3)
            slide_x = WIDTH + 20 - int((card_w + 42) * ease)
        elif t["life"] < 18.0:
            u = max(0.0, t["life"] / 18.0)
            slide_x = WIDTH + 20 - int((card_w + 42) * u)
        else:
            slide_x = WIDTH - card_w - 20

        ty = base_y + idx * (card_h + 10)
        rect = pygame.Rect(slide_x, ty, card_w, card_h)
        col = t["color"]
        draw_gothic_frame(surf, rect, bg_col=(11, 8, 19, 236), border_col=col, accent_col=col, radius=7, filigree=False)

        text_x = rect.x + 16
        if t.get("icon_kind") == "relic" and t.get("icon_id") in RELIC_DEFS:
            ic = assets.get_relic_icon(t["icon_id"], size=48, framed=True)
            surf.blit(ic, (rect.x + 14, rect.y + 14))
            text_x = rect.x + 74
        elif t.get("icon_kind") == "trinket" and t.get("icon_id"):
            ic = assets.get_trinket_icon(t["icon_id"], size=48, framed=True)
            surf.blit(ic, (rect.x + 14, rect.y + 14))
            text_x = rect.x + 74

        draw_text(surf, t["tag"], assets.F_TINY, C_PARCH2, text_x, rect.y + 8)
        draw_text(surf, t["title"][:26], assets.F_SM, col, text_x, rect.y + 25)
        draw_text(surf, t["subtitle"][:36], assets.F_TINY, C_WHITE, text_x, rect.y + 49)

        pct = max(0.0, min(1.0, t["life"] / max(1.0, t["max_life"])))
        bw = int((card_w - 24) * pct)
        if bw > 0:
            pygame.draw.rect(surf, col, (rect.x + 12, rect.bottom - 5, bw, 2))


def _draw_feat_banners(surf):
    """Steamworks-ready top-center slide-in Order Feat unlock banner."""
    if not gs.feat_banners:
        return
    fb = gs.feat_banners[0]
    age = fb["max_life"] - fb["life"]
    if age < 18.0:
        u = age / 18.0
        ease = 1.0 - ((1.0 - u) ** 3)
        by = -92 + int(112 * ease)
    elif fb["life"] < 20.0:
        u = max(0.0, fb["life"] / 20.0)
        by = -92 + int(112 * u)
    else:
        by = 20

    # Drop below boss HP bar if a boss is active
    if gs.get_active_boss_bar_target() is not None:
        by += 92

    rect = pygame.Rect(WIDTH // 2 - 230, by, 460, 74)
    col = fb["color"]
    draw_gothic_frame(surf, rect, bg_col=(14, 10, 24, 240), border_col=C_GOLD, accent_col=col, radius=8, filigree=False)
    badge = pygame.Rect(rect.x + 14, rect.y + 13, 48, 48)
    pygame.draw.rect(surf, (22, 16, 34), badge, border_radius=6)
    pygame.draw.rect(surf, col, badge, 2, border_radius=6)
    ic = assets.F_MED.render(fb["icon"], True, col)
    surf.blit(ic, (badge.centerx - ic.get_width() // 2, badge.centery - ic.get_height() // 2))
    draw_text(surf, "★ ORDER FEAT UNLOCKED", assets.F_TINY, C_GOLD, rect.x + 76, rect.y + 8)
    draw_text(surf, fb["name"], assets.F_SM, col, rect.x + 76, rect.y + 26)
    draw_text(surf, fb["desc"][:46], assets.F_TINY, C_SILVER, rect.x + 76, rect.y + 49)


def _draw_first_time_callout(surf):
    """Non-blocking bottom-center micro-prompt card on first-time mechanic encounters."""
    co = gs.active_callout
    if not co or gs.dialogue_active:
        return
    rect = pygame.Rect(WIDTH // 2 - 290, HEIGHT - 186, 580, 62)
    col = co["color"]
    draw_gothic_frame(surf, rect, bg_col=(11, 8, 19, 224), border_col=col, accent_col=col, radius=6, filigree=False)
    body = (
        co["body"]
        .replace("[ATK]", f"[{get_action_prompt('atk')}]")
        .replace("[FLASK]", f"[{get_action_prompt('flask')}]")
    )
    draw_text(surf, f"✦ {co['title']}", assets.F_SM, col, rect.centerx, rect.y + 8, center=True)
    draw_text(surf, body, assets.F_TINY, C_WHITE, rect.centerx, rect.y + 34, center=True)


# ── Shareable Run Summary Card + PNG Export ──────────────────────────────────
def _render_summary_card_body(surf, card, victory=False):
    grade_cols = {"S++": C_GOLD, "S+": C_GOLD, "S": C_GOLD, "A": C_PURPLE, "B": C_CYAN, "C": C_ORANGE, "D": C_GREY}
    if gs.run.get("final_grade") is not None:
        grade = gs.run["final_grade"]
        score = gs.run.get("final_score", 0)
        gcol = grade_cols.get(grade, C_WHITE)
    else:
        grade, gcol, score = gs.calculate_run_grade(victory=victory)

    border_col = C_GOLD if victory else C_CRIMSON
    draw_gothic_frame(surf, card, bg_col=(13, 9, 22, 245), border_col=border_col, accent_col=C_GOLD if victory else C_BLOOD, radius=10)
    draw_text(surf, "— RUN SUMMARY —", assets.F_MED, C_PARCH2, card.centerx, card.y + 16, center=True)

    gbox = pygame.Rect(card.right - 210, card.y + 66, 178, 162)
    draw_gothic_frame(surf, gbox, bg_col=(22, 14, 36, 240), border_col=gcol, accent_col=gcol, radius=8, filigree=False)
    draw_text(surf, "RUN GRADE", assets.F_TINY, C_GREY, gbox.centerx, gbox.y + 14, center=True)
    draw_text(surf, grade, assets.F_TITLE, gcol, gbox.centerx, gbox.y + 38, center=True)
    draw_text(surf, f"SCORE {score}", assets.F_TINY, C_PARCH2, gbox.centerx, gbox.bottom - 28, center=True)

    best_t = gs.meta.get("best_run_time", 0.0)
    best_g = gs.meta.get("best_grade", "") or "—"
    syns = [SYNERGY_DEFS[sid]["name"] for sid in gs.run.get("synergies_active", []) if sid in SYNERGY_DEFS]
    cd = FLOOR_CURSES[gs.current_floor_curse]
    killed_by = gs.run.get("killed_by") or "THE ABYSS"
    rows = [
        ("Clear time", format_speedrun_time(gs.run.get("run_time_s", 0.0))),
        ("Floor reached", f"{gs.run['floor']}/{TOTAL_FLOORS}" if victory else f"{gs.run['floor']}/{TOTAL_FLOORS}  (Slain by {killed_by})"),
        ("Kills / Streak", f"{gs.run['kills']}  (×{gs.kill_streak_best})"),
        ("Parries / Executes", f"{gs.run.get('parries_this_run', 0)}  /  {gs.run.get('deathblows_this_run', 0)}"),
        ("Max combo", f"×{gs.run.get('max_combo_run', gs.meta['best_combo'])}"),
        ("Floor curse", cd["name"]),
        ("Best Grade / Time", f"{best_g}  /  {format_speedrun_time(best_t) if best_t > 0 else '—'}"),
    ]
    for i, (k, v) in enumerate(rows):
        ry = card.y + 66 + i * 31
        draw_text(surf, k, assets.F_SM, C_GREY, card.x + 30, ry)
        val_x = gbox.left - 24 - assets.F_SM.size(v)[0]
        draw_text(surf, v, assets.F_SM, cd["color"] if k == "Floor curse" else C_WHITE, val_x, ry)

    rel_y = card.y + 296
    pygame.draw.line(surf, C_BRONZE, (card.x + 24, rel_y - 10), (card.right - 24, rel_y - 10), 1)
    relics = gs.run.get("relics", [])
    draw_text(surf, f"RELICS ({len(relics)}/{gs.meta['upg_relic_slots']})", assets.F_TINY, C_GOLD, card.x + 30, rel_y)
    if relics:
        for i, rid in enumerate(relics[:12]):
            ic = assets.get_relic_icon(rid, size=38, framed=True)
            surf.blit(ic, (card.x + 30 + i * 48, rel_y + 22))
    else:
        draw_text(surf, "None equipped", assets.F_TINY, C_GREY, card.x + 30, rel_y + 30)

    if syns:
        syn_lbl = assets.F_TINY.render("★ SYNERGIES: " + ", ".join(syns), True, C_GOLD)
        surf.blit(syn_lbl, (card.x + 30, rel_y + 68))

    hist = gs.meta.get("run_history", [])
    if len(hist) > 1:
        hy = card.bottom - 108
        pygame.draw.line(surf, C_STONE, (card.x + 24, hy - 8), (card.right - 24, hy - 8), 1)
        draw_text(surf, "RECENT RUNS", assets.F_TINY, (110, 100, 125), card.x + 30, hy)
        for hi, h in enumerate(hist[1:4]):
            hg = h.get("grade", "—")
            ht = format_speedrun_time(h["time_s"]) if h.get("time_s", 0) > 0 else "--:--.---"
            hl = assets.F_TINY.render(
                f"Fl.{h['floor']}  [{hg}]  {ht}  {h['kills']}k  {h['parries']}p  {h.get('deathblows', 0)}ex  {h.get('relics', 0)}r",
                True,
                (115, 110, 138),
            )
            surf.blit(hl, (card.x + 30, hy + 22 + hi * 22))
    return grade


def export_run_summary_png(victory=False):
    w, h = 940, 670
    out = pygame.Surface((w, h))
    out.fill((8, 5, 16))
    border_col = C_GOLD if victory else C_CRIMSON
    title = "SOVEREIGN SLAIN — VICTORY" if victory else "YOUR REIGN ENDS HERE"
    draw_text(out, f"ECLIPSE OF THE ORDER  •  {VERSION}", assets.F_TINY, C_PARCH2, w // 2, 18, center=True)
    draw_text(out, title, assets.F_BIG, border_col, w // 2, 42, center=True)

    card = pygame.Rect(40, 118, w - 80, 510)
    grade = _render_summary_card_body(out, card, victory=victory)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe_g = grade.replace("+", "plus")
    fname = f"eclipse_run_{stamp}_{safe_g}.png"
    full_path = os.path.join(get_run_cards_dir(), fname)
    try:
        pygame.image.save(out, full_path)
        gs.run_card_saved_msg = f"SAVED: run_cards/{fname}"
        gs.run_card_saved_t = 220.0
        audio.play("toast", 0.8)
        return full_path
    except Exception:
        gs.run_card_saved_msg = "FAILED TO SAVE RUN CARD"
        gs.run_card_saved_t = 160.0
        return None


def _draw_run_summary_card(surf, victory=False):
    if _SUMMARY_OV_SURF is not None:
        surf.blit(_SUMMARY_OV_SURF, (0, 0))
    title = "SOVEREIGN SLAIN — VICTORY" if victory else "YOUR REIGN ENDS HERE"
    border_col = C_GOLD if victory else C_CRIMSON
    draw_text(surf, title, assets.F_BIG, border_col, WIDTH // 2, HEIGHT // 2 - 325, center=True)

    sw, sh = 860, 520
    card = pygame.Rect(WIDTH // 2 - sw // 2, HEIGHT // 2 - 255, sw, sh)
    _render_summary_card_body(surf, card, victory=victory)

    btn_rect = pygame.Rect(WIDTH // 2 - 175, card.bottom + 18, 350, 48)
    gs.run_card_btn_rect = btn_rect
    draw_btn(surf, "[F12] SAVE RUN CARD (PNG)", assets.F_SM, C_GOLD, btn_rect, gs, hover_color=C_WHITE)

    if gs.run_card_saved_t > 0 and gs.run_card_saved_msg:
        draw_text(surf, gs.run_card_saved_msg, assets.F_TINY, C_PLAGUE, WIDTH // 2, btn_rect.bottom + 8, center=True)

    prompt = "[SPACE] / [GAMEPAD A] Enter the Sanctum" if victory else "[SPACE] / [GAMEPAD A] Return to Menu"
    draw_text(surf, prompt, assets.F_MED, C_PARCH2, WIDTH // 2, btn_rect.bottom + 34, center=True)


def _tutorial_bind_sig():
    b = gs.meta["binds"]
    if gs.using_gamepad:
        return ("pad", tuple(gs.meta.get("pad_binds", {}).items()))
    return (
        "kb",
        b.get("left"), b.get("right"), b.get("jump"),
        b.get("dash"), b.get("parry"), b.get("atk"),
    )


def _get_tutorial_plaques():
    sig = _tutorial_bind_sig()
    cached = _TUTORIAL_CACHE.get(sig)
    if cached is not None:
        return cached
    if len(_TUTORIAL_CACHE) >= 8:
        _TUTORIAL_CACHE.clear()
    if gs.using_gamepad:
        mv_k = "L-STICK"
        jmp_k = f"{get_action_prompt('jump')} ×2"
        dsh_k = get_action_prompt("dash")
        pry_k = get_action_prompt("parry")
        exe_k = get_action_prompt("atk")
    else:
        mv_k = f"{get_action_prompt('left')} / {get_action_prompt('right')}"
        jmp_k = f"{get_action_prompt('jump')} / ×2"
        dsh_k = get_action_prompt("dash")
        pry_k = get_action_prompt("parry")
        atk_p = get_action_prompt("atk")
        exe_k = atk_p if atk_p == "LMB" else f"LMB / {atk_p}"

    specs = [
        (135, 575, "◈", "MOVE", mv_k),
        (325, 520, "△", "JUMP / DOUBLE JUMP", jmp_k),
        (510, 460, "»", "DASH (SHADOW STEP)", dsh_k),
        (700, 460, "✦", "PARRY ON GLINT", pry_k),
        (870, 540, "†", "EXECUTE STUNNED", exe_k),
    ]
    plaques = []
    for wx, wy, icon, title, key_str in specs:
        pw, ph = 186, 74
        plq = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pygame.draw.rect(plq, (14, 10, 28, 130), (0, 0, pw, ph), border_radius=6)
        pygame.draw.rect(plq, (*C_TARNISH, 110), (0, 0, pw, ph), 1, border_radius=6)
        pygame.draw.line(plq, (*C_PARCH2, 70), (14, ph - 12), (pw - 14, ph - 12), 1)
        t_ic = assets.F_SM.render(f"{icon}  [{key_str}]", True, C_GOLD)
        t_nm = assets.F_TINY.render(title, True, C_PARCH)
        plq.blit(t_ic, (pw // 2 - t_ic.get_width() // 2, 12))
        plq.blit(t_nm, (pw // 2 - t_nm.get_width() // 2, 38))
        plaques.append((wx, wy, plq))
    _TUTORIAL_CACHE[sig] = plaques
    return plaques


def _draw_floor1_tutorial_runes(surf, cx):
    if gs.state != "game" or gs.run.get("floor", 1) != 1 or cx > 1050:
        return
    ticks = pygame.time.get_ticks()
    px = gs.player.rect.centerx if gs.player else 200
    for idx, (wx, wy, plq) in enumerate(_get_tutorial_plaques()):
        sx = int(wx - cx)
        if sx < -120 or sx > WIDTH + 120:
            continue
        pulse = 0.72 + 0.28 * math.sin(ticks * 0.003 + idx * 0.9)
        near = 1.0 if abs(px - wx) < 190 else 0.78
        glow(surf, C_RUNEGLOW, sx, wy, 72, int(18 * pulse * near))
        plq.set_alpha(int(225 * pulse * near))
        surf.blit(plq, (sx - plq.get_width() // 2, wy - plq.get_height() // 2))


def _draw_sanctum_inevitable(surf, cx):
    npc_x = 800 - int(cx)
    npc_y = GROUND_Y - 160
    glow(surf, C_RUNEGLOW, npc_x + 40, npc_y + 45, 85, 42)
    if assets.NPC_IMG:
        surf.blit(assets.NPC_IMG, (npc_x - assets.NPC_IMG.get_width() // 2 + 40, npc_y - assets.NPC_IMG.get_height() + 100))
    elif _NPC_FALLBACK_SURF is not None:
        surf.blit(_NPC_FALLBACK_SURF, (npc_x, npc_y))
    ik = _interact_key()
    lb = assets.F_SM.render(f"THE INEVITABLE [{ik}]", True, C_RUNEGLOW)
    surf.blit(lb, (npc_x + 40 - lb.get_width() // 2, npc_y - 22))


def _wrap_text_lines(text, font, max_w):
    words = text.split(" ")
    lines = []
    cur = []
    for word in words:
        cand = " ".join(cur + [word])
        if font.size(cand)[0] <= max_w:
            cur.append(word)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [word]
    if cur:
        lines.append(" ".join(cur))
    return lines


def _draw_dialogue_box(surf):
    if not gs.dialogue_active or not gs.dialogue_cur:
        return
    cur = gs.dialogue_cur
    box_w = 1080
    box_h = 192
    box_x = WIDTH // 2 - box_w // 2
    box_y = 824
    box = pygame.Rect(box_x, box_y, box_w, box_h)
    gs.dialogue_box_rect = box

    draw_gothic_frame(surf, box, bg_col=(*cur["bg"], 234), border_col=cur["border"], accent_col=cur["color"], radius=8)

    portrait = assets.get_portrait(cur["speaker_id"])
    px_pos = box.x + 18
    py_pos = box.y + (box.h - portrait.get_height()) // 2
    surf.blit(portrait, (px_pos, py_pos))

    tx = px_pos + portrait.get_width() + 20
    tw = box.right - tx - 24
    draw_text(surf, cur["name"], assets.F_SM, cur["color"], tx, box.y + 13)
    name_w = assets.F_SM.size(cur["name"])[0]
    if cur["title"] and tw - name_w > 180:
        title_surf = assets.F_TINY.render(f"—  {cur['title']}", True, C_PARCH2)
        surf.blit(title_surf, (tx + name_w + 14, box.y + 16))
    pygame.draw.line(surf, cur["border"], (tx, box.y + 41), (box.right - 22, box.y + 41), 1)

    full_lines = _wrap_text_lines(cur["text"], assets.F_SM, tw)
    chars_rem = int(gs.dialogue_chars)
    line_h = assets.F_SM.get_height() + 5
    text_y = box.y + 48
    for line_str in full_lines[:3]:
        if chars_rem <= 0:
            break
        vis = line_str[:chars_rem]
        draw_text(surf, vis, assets.F_SM, C_WHITE, tx, text_y)
        chars_rem -= len(line_str) + 1
        text_y += line_h

    if not cur["blocking"] and gs.dialogue_text_complete():
        rem_pct = max(0.0, 1.0 - (gs.dialogue_hold_t / max(1.0, cur["auto_close_t"])))
        bar_w = int((box.w - 32) * rem_pct)
        pygame.draw.rect(surf, cur["color"], (box.x + 16, box.bottom - 10, bar_w, 2))

    complete = gs.dialogue_text_complete()
    pulse = 0.6 + 0.4 * math.sin(pygame.time.get_ticks() * 0.008)
    ik = get_action_prompt("interact")
    jk = get_action_prompt("jump")
    if cur["blocking"]:
        key_hint = f"[{ik}]" if ik == jk else f"[{ik}] / [{jk}]"
        act_word = "CONTINUE ▸" if (not complete or gs.dialogue_queue) else "CLOSE ▸"
        hint_col = tuple(int(c * pulse) for c in cur["color"]) if complete else C_PARCH2
        h_lbl = assets.F_TINY.render(f"{key_hint} {act_word}", True, hint_col)
    else:
        key_hint = f"[{ik} / ENTER]"
        h_lbl = assets.F_TINY.render(f"{key_hint} SKIP", True, C_GREY)
    surf.blit(h_lbl, (box.right - h_lbl.get_width() - 18, box.bottom - h_lbl.get_height() - 12))


def draw_game(surf):
    gs.run_card_btn_rect = None
    cx = gs.camera_x + getattr(gs, "cam_recoil_x", 0.0)
    cy = getattr(gs, "camera_y", 186.0)
    w_surf = _WORLD_SURF if _WORLD_SURF is not None else surf

    # ── World Pass (Rendered onto _WORLD_SURF, then zoomed 1.35x like Dead Cells) ─
    if gs.in_side_room:
        _draw_side_room_interior(w_surf, cx)
    else:
        draw_bg(w_surf, cx)
        draw_mg(w_surf, cx)
        _draw_cathedral_dressing(w_surf, cx)
        for m in motes:
            m.draw(w_surf, cx)
        _draw_floor1_tutorial_runes(w_surf, cx)

    _draw_exit_gatehouse(w_surf, cx)
    _draw_platform_anchors(w_surf, cx)
    _draw_terrain(w_surf, cx)

    if not gs.in_side_room:
        draw_ground_mist(w_surf, cx, pygame.time.get_ticks())
    draw_decals(w_surf, cx)

    for px, py, pw in gs.platforms:
        sx = px - int(cx)
        if -pw - 40 < sx < WIDTH + 40:
            w_surf.blit(assets.get_platform_surf(pw, gs.current_biome), (sx, py))

    for t in gs.torches: t.draw(w_surf, cx)
    for brk in gs.breakables: brk.draw(w_surf, cx)
    for eo in gs.env_objects: eo.draw(w_surf, cx)
    if gs.state == "sanctum":
        _draw_sanctum_inevitable(w_surf, cx)
    for tc in gs.treasure_chests: tc.draw(w_surf, cx)
    for e in gs.enemies: e.draw(w_surf, cx)
    if gs.boss_obj: gs.boss_obj.draw(w_surf, cx)
    for r in gs.relic_pickups: r.draw(w_surf, cx)
    for d in gs.doors: d.draw(w_surf, cx)
    if gs.player: gs.player.draw(w_surf, cx)
    draw_blade_trails(w_surf, cx)
    if gs.companion and gs.state != "sanctum": gs.companion.draw(w_surf, cx)
    for p in gs.player_projs: p.draw(w_surf, cx)
    for d in gs.essence_drops: d.draw(w_surf, cx)
    for orb in gs.soul_orbs: orb.draw(w_surf, cx)
    for vt in void_tears: vt.draw(w_surf, cx)
    for at in abyssal_tears: at.draw(w_surf, cx)
    draw_particles(w_surf, cx)
    draw_parry_vfx(w_surf, cx)
    draw_shockwaves(w_surf, cx)
    draw_dmg_numbers(w_surf, cx)
    _draw_weather(w_surf, cx)
    if not gs.in_side_room:
        draw_foreground_parallax(w_surf, cx)

    # Multiplicative lighting pass inside world space so torchlight scales cleanly with zoom
    w_surf.blit(_render_light_layer(cx), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    # Draw world interact prompts AFTER foreground parallax & lighting so pillars never obscure text!
    for tc in gs.treasure_chests:
        if hasattr(tc, "draw_prompt"):
            tc.draw_prompt(w_surf, cx)
    for eo in gs.env_objects:
        if hasattr(eo, "draw_prompt"):
            eo.draw_prompt(w_surf, cx)
    for d in gs.doors:
        if hasattr(d, "draw_prompt"):
            d.draw_prompt(w_surf, cx)

    # ── 1.35x Dead Cells Viewport Crop & Scale (plus combat hit micro-zoom) ──
    eff_zoom = CAMERA_ZOOM * max(1.0, gs.cam_zoom)
    vw_base, vh_base = gs.world_view_size()
    cw = max(16, min(WIDTH, int(round(WIDTH / eff_zoom))))
    ch = max(16, min(HEIGHT, int(round(HEIGHT / eff_zoom))))
    base_rx = 0
    base_ry = max(0, min(HEIGHT - int(round(vh_base)), int(round(cy))))
    # Center micro-zoom smoothly inside the 1.35x base window
    rx = max(0, min(WIDTH - cw, base_rx + (int(round(vw_base)) - cw) // 2))
    ry = max(0, min(HEIGHT - ch, base_ry + (int(round(vh_base)) - ch) // 2))
    if w_surf is not surf:
        pygame.transform.scale(w_surf.subsurface((rx, ry, cw, ch)), (WIDTH, HEIGHT), surf)
    elif _ZOOM_BUF is not None:
        pygame.transform.scale(surf.subsurface((rx, ry, cw, ch)), (WIDTH, HEIGHT), _ZOOM_BUF)
        surf.blit(_ZOOM_BUF, (0, 0))

    # ── 1:1 Native Resolution Overlays & AAA Gothic HUD ──────────────────────
    if gs.impact_flash_t > 0 and _FLASH_SURF is not None:
        a = int(gs.impact_flash_alpha * (gs.impact_flash_t / max(1.0, gs.impact_flash_max)))
        if a > 0:
            _FLASH_SURF.fill((*gs.impact_flash_col, max(0, min(255, a))))
            surf.blit(_FLASH_SURF, (0, 0))

    if gs.boss_intro_active:
        _draw_boss_intro_overlay(surf)
        return

    draw_offscreen_threats(surf, cx, cy)
    if gs.boss_obj and hasattr(gs.boss_obj, "draw_key_indicators"):
        gs.boss_obj.draw_key_indicators(surf, cx, cy)

    if gs.player:
        gs.player.draw_hud(surf)

    # Top-center AAA Bladed Boss / Mid-Boss HP & Sekiro Posture Bar
    boss_tgt = gs.get_active_boss_bar_target()
    if boss_tgt and boss_tgt.alive and (getattr(boss_tgt, "is_sovereign_boss", False) or getattr(boss_tgt, "engaged", False)):
        b = boss_tgt
        ph = b.ph
        bw, bh = 600, 22
        bxb = WIDTH // 2 - bw // 2
        top_off = 56 if gs.meta.get("show_speedrun_timer", False) else 18
        byb = top_off + 26
        if getattr(b, "is_sovereign_boss", False):
            is_true = getattr(b, "true_phase3", False)
            phc = C_CRIMSON if is_true else {1: C_GOLD, 2: C_ORANGE, 3: C_RED}[ph]
            b_title = "SOVEREIGN AETHERIA  —  THE ECLIPSE UNBOUND" if is_true else f"SOVEREIGN AETHERIA  —  PHASE {ph}"
        else:
            phc = C_ORANGE if ph == 2 else C_TEAL
            b_title = f"VAELOR, THE HOLLOW INQUISITOR  —  PHASE {ph}"

        draw_text(surf, b_title, assets.F_SM, phc, WIDTH // 2, top_off, center=True)
        draw_bladed_bar(
            surf, bxb, byb, bw, bh,
            b.hp / max(1, b.MAX_HP), phc,
            bg_col=(18, 8, 24), border_col=C_TARNISH, notch=14, ticks=4,
        )

        posture_pct = b.posture_pct() if hasattr(b, "posture_pct") else 0.0
        pygame.draw.rect(surf, (20, 14, 28), (bxb + 14, byb + bh + 6, bw - 28, 7), border_radius=2)
        if posture_pct > 0.005 or getattr(b, "posture_broken", False):
            fill_w = max(4, int((bw - 28) * posture_pct))
            fx = WIDTH // 2 - fill_w // 2
            if getattr(b, "posture_broken", False) or posture_pct >= 0.99:
                p_col = C_RED if (pygame.time.get_ticks() // 90) % 2 == 0 else C_GOLD
            elif posture_pct >= 0.72:
                p_col = C_ORANGE
            else:
                p_col = C_GOLD
            pygame.draw.rect(surf, p_col, (fx, byb + bh + 6, fill_w, 7), border_radius=2)

        if getattr(b, "posture_broken", False):
            draw_text(surf, "EXECUTE READY!", assets.F_TINY, C_CRIMSON, bxb + bw + 10, byb + bh + 2)
        elif posture_pct >= 0.72:
            draw_text(surf, "POSTURE CRITICAL!", assets.F_TINY, C_ORANGE, bxb + bw + 10, byb + bh + 2)

        if getattr(b, "is_sovereign_boss", False) and ph == 2:
            kt = assets.F_SM.render(
                f"ASTRAL SEALS {b.keys_found}/4" + (" — BARRIER SHATTERED!" if b.p2_vuln else " — CLAIM ALL 4 SEALS"),
                True, C_CYAN if b.p2_vuln else C_GOLD,
            )
            surf.blit(kt, (WIDTH // 2 - kt.get_width() // 2, byb + bh + 18))

    # Readable obsidian pill for Entities Remaining / Active Chamber
    alive_count = sum(1 for e in gs.enemies if e.alive)
    if not gs.boss_obj and gs.state == "game":
        ent_y = 110 if gs.current_floor_curse != "none" else 68
        if gs.in_side_room:
            pill_txt = f"CHAMBER: {gs.side_room_title or 'SIDE ROOM'}"
            pill_col = C_CRIMSON if (gs.side_room_type == "trial_arena" and alive_count > 0) else C_GOLD
        else:
            pill_txt = f"ENTITIES REMAINING: {alive_count}" if alive_count > 0 else "FLOOR CLEARED — GATE OPEN"
            pill_col = C_GOLD if alive_count > 0 else C_TEAL
        et = assets.F_TINY.render(pill_txt, True, pill_col)
        pr = pygame.Rect(WIDTH - et.get_width() - 42, ent_y - 4, et.get_width() + 22, 26)
        draw_gothic_frame(surf, pr, bg_col=(11, 8, 19, 224), border_col=pill_col, accent_col=pill_col, radius=5, filigree=False)
        surf.blit(et, (pr.x + 11, pr.y + 4))

    # 5A: Straggler Edge Pips when only 1-2 enemies remain on the floor
    if gs.state == "game" and not gs.in_side_room and not gs.boss_obj and 1 <= alive_count <= 2:
        _draw_straggler_pips(surf, cx, cy)

    # Door & Sanctum NPC interaction prompt
    if not (gs.dialogue_active and gs.dialogue_blocking):
        for d in gs.doors:
            if not d.locked and not d.opening and gs.player and d.rect.colliderect(gs.player.rect):
                ht = assets.F_SM.render(f"Press {_interact_key()} to proceed", True, d.color)
                surf.blit(ht, (WIDTH // 2 - ht.get_width() // 2, HEIGHT // 2 - 90))
        if gs.state == "sanctum" and gs.player and pygame.Rect(785, GROUND_Y - 160, 110, 160).colliderect(gs.player.rect):
            ht = assets.F_SM.render(STORY_DIALOGUE["inevitable_prompt"].format(key=_interact_key()), True, C_RUNEGLOW)
            surf.blit(ht, (WIDTH // 2 - ht.get_width() // 2, HEIGHT // 2 - 90))

    # Announcement banners
    ay = HEIGHT // 4 - 20
    for ann in gs.announce_queue:
        text, col, timer, _mt = ann
        a = min(255, int(timer * 5.5))
        t = assets.F_MED.render(text, True, col)
        bg = pygame.Surface((t.get_width() + 44, 44), pygame.SRCALPHA)
        bg.fill((10, 6, 18, min(205, a)))
        pygame.draw.rect(bg, (*col, min(180, a)), (0, 0, bg.get_width(), bg.get_height()), 1, border_radius=4)
        surf.blit(bg, (WIDTH // 2 - bg.get_width() // 2, ay))
        t.set_alpha(a)
        surf.blit(t, (WIDTH // 2 - t.get_width() // 2, ay + 9))
        ay += 50

    # Slide-in Toasts, Order Feat Banners & First-Time Callouts
    _draw_pickup_toasts(surf)
    _draw_feat_banners(surf)
    _draw_first_time_callout(surf)

    # Death or Victory Run Grade Summary (or Rematch return prompt / Dialogue)
    if (gs.player and not gs.player.alive) or gs.victory_summary_active:
        _draw_run_summary_card(surf, victory=bool(gs.victory_summary_active and gs.player and gs.player.alive))
    elif gs.dialogue_active:
        _draw_dialogue_box(surf)
    else:
        sub = assets.F_TINY.render("[ESC] PAUSE   •   [I] RELIQUARY   •   [TAB / M] MAP", True, (132, 124, 156))
        surf.blit(sub, (22, HEIGHT - 28))

    # 5B: Tactical Floor Map Overlay ([TAB] / [M])
    if gs.show_floor_map and gs.state in ("game", "sanctum"):
        _draw_floor_map_overlay(surf)


def _draw_straggler_pips(surf, cx, cy):
    """5A: Draw subtle pulsing crimson edge pips pointing toward the last 1-2 off-screen straggler enemies."""
    if not gs.player or not gs.player.alive:
        return
    ticks = pygame.time.get_ticks()
    pulse = 0.6 + 0.4 * math.sin(ticks * 0.011)
    for e in gs.enemies:
        if not e.alive or getattr(e, "is_midboss", False):
            continue
        sx, sy = gs.world_to_screen(e.rect.centerx, e.rect.centery, cx, cy)
        if 30 <= sx <= WIDTH - 30:
            continue
        ay = int(max(150, min(HEIGHT - 160, sy)))
        dist_m = max(1, int(abs(e.rect.centerx - gs.player.rect.centerx) / 48.0))
        if sx < 30:
            ax = 38
            pts = [(ax - 14, ay), (ax + 6, ay - 11), (ax + 2, ay), (ax + 6, ay + 11)]
            tx = ax + 16
        else:
            ax = WIDTH - 38
            pts = [(ax + 14, ay), (ax - 6, ay - 11), (ax - 2, ay), (ax - 6, ay + 11)]
            tx = ax - 54
        glow(surf, C_CRIMSON, ax, ay, 24, int(52 * pulse))
        pygame.draw.polygon(surf, C_CRIMSON, pts)
        pygame.draw.polygon(surf, C_GOLD, pts, 1)
        draw_text(surf, f"{dist_m}m", assets.F_TINY, C_GOLD, tx, ay - 9)


def _draw_floor_map_overlay(surf):
    """5B: Toggleable dark-parchment gothic schematic of the current floor ([TAB] / [M])."""
    ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    ov.fill((4, 2, 10, 165))
    surf.blit(ov, (0, 0))

    mw, mh = 1360, 440
    mx0 = WIDTH // 2 - mw // 2
    my0 = HEIGHT // 2 - mh // 2
    card = pygame.Rect(mx0, my0, mw, mh)
    draw_gothic_frame(surf, card, bg_col=(13, 9, 22, 244), border_col=C_TARNISH, accent_col=C_GOLD, radius=10)

    biome_nm = gs.get_biome().get("name", "THE KEEP")
    fl_title = f"CHAMBER MAP — {gs.side_room_title}" if gs.in_side_room else f"FLOOR {gs.run.get('floor', 1)}/5  —  {biome_nm}"
    draw_text(surf, fl_title, assets.F_MED, C_GOLD, card.centerx, card.y + 18, center=True)

    # Inner schematic canvas
    pad_x = 46
    plot = pygame.Rect(card.x + pad_x, card.y + 66, card.w - pad_x * 2, 276)
    pygame.draw.rect(surf, (9, 7, 16), plot, border_radius=6)
    pygame.draw.rect(surf, C_STONE2, plot, 1, border_radius=6)

    fw = max(1.0, float(gs.floor_w))
    def _mx(wx):
        return plot.x + int((max(0.0, min(fw, float(wx))) / fw) * plot.w)

    def _my(wy):
        # Map vertical world space [180 .. 940] into plot height
        frac = max(0.0, min(1.0, (float(wy) - 180.0) / 760.0))
        return plot.y + int(frac * plot.h)

    # Subtle grid rules
    for gi in range(1, 8):
        gx = plot.x + int(plot.w * (gi / 8.0))
        pygame.draw.line(surf, (22, 18, 32), (gx, plot.y + 2), (gx, plot.bottom - 2), 1)

    # Draw stepped terrain silhouette & ridge line
    segs = gs.terrain_segments or [(0, gs.floor_w, GROUND_Y)]
    for x0, x1, gy in segs:
        rx0, rx1 = _mx(x0), _mx(x1)
        ry = _my(gy)
        if rx1 > rx0:
            pygame.draw.rect(surf, (32, 26, 44), (rx0, ry, rx1 - rx0, plot.bottom - ry))
            pygame.draw.line(surf, C_TARNISH, (rx0, ry), (rx1, ry), 2)

    # Draw elevated platforms
    for px, py, pw in gs.platforms:
        pygame.draw.line(surf, C_SILVER, (_mx(px), _my(py)), (_mx(px + pw), _my(py)), 3)

    # Exit Gatehouse region highlight
    if gs.gatehouse_x is not None and not gs.in_side_room:
        gx = _mx(gs.gatehouse_x)
        pygame.draw.rect(surf, (40, 26, 42), (gx, plot.y + 4, plot.right - gx - 2, plot.h - 8), 1)
        draw_text(surf, "GATE", assets.F_TINY, C_GOLD, (gx + plot.right) // 2, plot.y + 10, center=True)

    # Chests
    for tc in gs.treasure_chests:
        if tc.alive and not tc.opened:
            cx_m, cy_m = _mx(tc.x), _my(tc.y)
            pygame.draw.rect(surf, C_GOLD, (cx_m - 5, cy_m - 5, 10, 10))
            pygame.draw.rect(surf, C_WHITE, (cx_m - 5, cy_m - 5, 10, 10), 1)

    # Shrines, Lore Monoliths & Recessed Doorways
    for eo in gs.env_objects:
        if isinstance(eo, RestShrine) and not eo.used:
            sx_m, sy_m = _mx(eo.x), _my(eo.y + 50)
            pygame.draw.polygon(surf, C_HOLY, [(sx_m, sy_m - 7), (sx_m + 6, sy_m), (sx_m, sy_m + 7), (sx_m - 6, sy_m)])
        elif isinstance(eo, LoreStatue):
            sx_m, sy_m = _mx(eo.x), _my(eo.y - 30)
            pygame.draw.circle(surf, C_CYAN if not eo.read else C_STONE2, (sx_m, sy_m), 4)
        elif getattr(eo, "is_side_room_arch", False):
            sx_m, sy_m = _mx(eo.x), _my(eo.y - 50)
            col = C_GREY if (eo.room_type == "trial_arena" and eo.is_cleared()) else eo.color
            pygame.draw.rect(surf, col, (sx_m - 6, sy_m - 9, 12, 16), border_radius=3)
            pygame.draw.rect(surf, C_WHITE, (sx_m - 6, sy_m - 9, 12, 16), 1, border_radius=3)

    # Doors
    for d in gs.doors:
        dx_m, dy_m = _mx(d.rect.centerx), _my(d.rect.bottom - 50)
        pygame.draw.rect(surf, C_GREY if d.locked else d.color, (dx_m - 5, dy_m - 10, 10, 18), border_radius=2)

    # Remaining Enemies
    for e in gs.enemies:
        if not e.alive:
            continue
        ex_m, ey_m = _mx(e.rect.centerx), _my(e.rect.centery)
        if getattr(e, "is_midboss", False) or getattr(e, "bestiary_id", "") == "order_champion":
            pygame.draw.polygon(surf, C_ORANGE, [(ex_m, ey_m - 7), (ex_m + 7, ey_m), (ex_m, ey_m + 7), (ex_m - 7, ey_m)])
        else:
            pygame.draw.circle(surf, C_RED, (ex_m, ey_m), 4)

    # Player cursor
    if gs.player and gs.player.alive:
        px_m, py_m = _mx(gs.player.rect.centerx), _my(gs.player.rect.centery)
        pygame.draw.polygon(surf, C_WHITE, [(px_m, py_m - 8), (px_m + 7, py_m), (px_m, py_m + 8), (px_m - 7, py_m)])
        pygame.draw.polygon(surf, C_CYAN, [(px_m, py_m - 8), (px_m + 7, py_m), (px_m, py_m + 8), (px_m - 7, py_m)], 2)

    # Legend strip
    leg_y = plot.bottom + 20
    legend = [
        (C_WHITE,   "◆ YOU"),
        (C_RED,     "● ENEMY"),
        (C_GOLD,    "■ CHEST"),
        (C_CRIMSON, "▮ TRIAL ARENA"),
        (C_CYAN,    "▮ SANCTUARY"),
        (C_HOLY,    "◆ SHRINE"),
    ]
    lx = plot.x + 12
    for col, lbl in legend:
        draw_text(surf, lbl, assets.F_TINY, col, lx, leg_y)
        lx += assets.F_TINY.size(lbl)[0] + 34
    draw_text(surf, "[TAB / M / ESC] CLOSE", assets.F_TINY, C_PARCH2, plot.right - 185, leg_y)
