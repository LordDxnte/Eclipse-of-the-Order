"""Asset loading (full animation banks, projectiles, props, biome-tinted pixel tiles), cached AAA UI & radial glow."""
import math
import os
import random
import pygame
from config import (
    asset, WIDTH, HEIGHT, BIOME_DEFS, RELIC_DEFS, TRINKET_DEFS, RARITY_COLORS,
    C_OBSIDIAN, C_TARNISH, C_BRONZE, C_CRIMSON, C_TEAL,
    C_GREY, C_WHITE, C_RUNEGLOW, C_PURPLE, C_GOLD, C_RED, C_DKRED, C_BLOOD,
    C_CYAN, C_PARCH, C_PARCH2, C_STONE, C_STONE2, C_ORANGE, C_PLAGUE, C_HOLY, C_SILVER, C_VOID,
)

_FRAME_CACHE = {}
_BTN_BG_CACHE = {}

_BIOME_TILE_TINTS = {
    "outer_keep":     (235, 232, 245),
    "crimson_nave":   (245, 195, 198),
    "sunken_ossuary": (195, 238, 235),
    "astral_spire":   (210, 218, 255),
    "eclipse_throne": (245, 224, 190),
    "sanctum_dawn":   (255, 238, 215),
}


def _load_font(size, bold=True):
    for fname in ("font.ttf", "gothic.ttf", "pixel.ttf"):
        p = asset(fname)
        if os.path.exists(p):
            try:
                return pygame.font.Font(p, size)
            except Exception:
                pass
    return pygame.font.SysFont("georgia,palatino,couriernew", size, bold=bold)


def _try_load_image(path):
    try:
        return pygame.image.load(path).convert_alpha()
    except Exception:
        return None


def _load_scale(path, height):
    try:
        img = pygame.image.load(path).convert_alpha()
        w = max(1, int(round(img.get_width() * (height / img.get_height()))))
        return pygame.transform.scale(img, (w, height))
    except Exception:
        return None


def _load_exact(path, w, h):
    try:
        return pygame.transform.scale(pygame.image.load(path).convert_alpha(), (w, h))
    except Exception:
        return None


def _trim_alpha(img, alpha_floor=16):
    """Tight-crop transparent padding so scaled sprites keep exact visual height."""
    try:
        rect = img.get_bounding_rect(min_alpha=alpha_floor)
        if rect.w > 0 and rect.h > 0:
            return img.subsurface(rect).copy()
    except Exception:
        pass
    return img


def _load_scale_trimmed(path, height):
    try:
        img = _trim_alpha(pygame.image.load(path).convert_alpha())
        w = max(1, int(round(img.get_width() * (height / max(1, img.get_height())))))
        return pygame.transform.scale(img, (w, height))
    except Exception:
        return None


def _measure_body_height(surf):
    """Measure feet-to-head solid core body height, ignoring thin overhead weapons & translucent slash arcs."""
    w, h = surf.get_size()
    if w <= 0 or h <= 0:
        return float(max(1, h))
    work = surf
    inv_sc = 1.0
    if max(w, h) > 128:
        sc = 128.0 / max(w, h)
        nw, nh = max(1, int(round(w * sc))), max(1, int(round(h * sc)))
        work = pygame.transform.scale(surf, (nw, nh))
        inv_sc = 1.0 / sc
    else:
        nw, nh = w, h
    try:
        raw = pygame.image.tobytes(work, "RGBA")
    except AttributeError:
        raw = pygame.image.tostring(work, "RGBA")
    alphas = raw[3::4]
    row_solid = [
        sum(1 for a in alphas[y * nw : (y + 1) * nw] if a >= 120)
        for y in range(nh)
    ]
    # Reference torso width from the lower 65% of the sprite (immune to overhead scythes/arcs)
    bot_slice = sorted(c for c in row_solid[int(nh * 0.35):] if c > 0)
    if not bot_slice:
        return float(h)
    ref_w = bot_slice[len(bot_slice) // 2]
    thr = max(2, int(ref_w * 0.28))

    bot_y = nh - 1
    for y in range(nh - 1, -1, -1):
        if row_solid[y] >= thr:
            bot_y = y
            break

    max_gap = max(2, int(nh * 0.07))
    top_y = bot_y
    gap = 0
    for y in range(bot_y, -1, -1):
        if row_solid[y] >= thr:
            top_y = y
            gap = 0
        else:
            gap += 1
            if gap > max_gap:
                break

    bh = (bot_y - top_y + 1) * inv_sc
    return max(h * 0.45, min(float(h), bh))


def _load_seq(prefix, count, height, max_overshoot=1.12):
    """Load a walk/idle animation sequence using ONE uniform scale factor."""
    trimmed = []
    for i in range(1, count + 1):
        p = asset(f"{prefix}{i}.png")
        try:
            raw = pygame.image.load(p).convert_alpha()
            trimmed.append(_trim_alpha(raw))
        except Exception:
            pass
    if not trimmed:
        return [], []
    hs = sorted(im.get_height() for im in trimmed)
    med_h = max(1, hs[len(hs) // 2])
    max_h = max(1, hs[-1])
    scale = min(height / med_h, (height * max_overshoot) / max_h)
    frames_r = [
        pygame.transform.scale(
            im,
            (max(1, int(round(im.get_width() * scale))), max(1, int(round(im.get_height() * scale)))),
        )
        for im in trimmed
    ]
    frames_l = [pygame.transform.flip(f, True, False) for f in frames_r]
    return frames_r, frames_l


def _load_atk_seq(prefix, count, ref_frames, fallback_h):
    """Load an attack sequence matched directly to the character's walk/idle core body height.

    Guarantees the character's actual body neither grows bigger nor shrinks smaller mid-swing,
    while allowing raised weapons / overhead slash arcs to extend naturally above head height.
    """
    trimmed = []
    for i in range(1, count + 1):
        p = asset(f"{prefix}{i}.png")
        try:
            raw = pygame.image.load(p).convert_alpha()
            trimmed.append(_trim_alpha(raw))
        except Exception:
            pass
    if not trimmed:
        return [], []

    refs = [r for r in (ref_frames or []) if r is not None]
    if refs:
        ref_bhs = sorted(_measure_body_height(r) for r in refs)
        target_body_h = ref_bhs[len(ref_bhs) // 2]
        ref_hs = sorted(r.get_height() for r in refs)
        walk_h = float(ref_hs[len(ref_hs) // 2])
    else:
        target_body_h = float(fallback_h) * 0.88
        walk_h = float(fallback_h)

    atk_bhs = sorted(_measure_body_height(im) for im in trimmed)
    med_atk_bh = max(1.0, atk_bhs[len(atk_bhs) // 2])
    scale = target_body_h / med_atk_bh

    # Gentle outlier guard (never crushes real overhead swings, prevents broken alpha artifacts)
    atk_hs = sorted(im.get_height() for im in trimmed)
    med_atk_h = max(1.0, float(atk_hs[len(atk_hs) // 2]))
    min_scale = (walk_h * 0.80) / med_atk_h
    max_scale = (walk_h * 1.48) / med_atk_h
    scale = max(min_scale, min(max_scale, scale))

    frames_r = [
        pygame.transform.scale(
            im,
            (max(1, int(round(im.get_width() * scale))), max(1, int(round(im.get_height() * scale)))),
        )
        for im in trimmed
    ]
    frames_l = [pygame.transform.flip(f, True, False) for f in frames_r]
    return frames_r, frames_l


def _slice_horizontal_sheet(path, expected_frames, height):
    """Auto-slice a transparent horizontal sprite sheet (e.g. 4-frame walk strip) into clean RGBA frames."""
    if not os.path.exists(path):
        return [], []
    try:
        sheet = pygame.image.load(path).convert_alpha()
    except Exception:
        return [], []

    sw, sh = sheet.get_size()
    if sw < expected_frames * 8 or sh < 8:
        return [], []

    # Scan transparent vertical column gaps using mask
    mask = pygame.mask.from_surface(sheet, 18)
    col_active = [False] * sw
    for x in range(sw):
        for y in range(sh):
            if mask.get_at((x, y)):
                col_active[x] = True
                break

    segs = []
    in_seg = False
    start = 0
    for x, active in enumerate(col_active):
        if active and not in_seg:
            in_seg = True
            start = x
        elif not active and in_seg:
            in_seg = False
            if x - start >= 8:
                segs.append((start, x))
    if in_seg and sw - start >= 8:
        segs.append((start, sw))

    # Merge tiny detached flame/ember fragments into the nearest character body
    while len(segs) > expected_frames:
        min_i = min(range(len(segs)), key=lambda i: segs[i][1] - segs[i][0])
        if min_i == 0:
            segs[1] = (segs[0][0], segs[1][1])
            segs.pop(0)
        elif min_i == len(segs) - 1:
            segs[-2] = (segs[-2][0], segs[-1][1])
            segs.pop()
        else:
            d_left = segs[min_i][0] - segs[min_i - 1][1]
            d_right = segs[min_i + 1][0] - segs[min_i][1]
            if d_left <= d_right:
                segs[min_i - 1] = (segs[min_i - 1][0], segs[min_i][1])
            else:
                segs[min_i + 1] = (segs[min_i][0], segs[min_i + 1][1])
            segs.pop(min_i)

    if len(segs) != expected_frames:
        step = sw / expected_frames
        segs = [(int(round(i * step)), int(round((i + 1) * step))) for i in range(expected_frames)]

    cropped = []
    for x0, x1 in segs:
        cell = sheet.subsurface((x0, 0, max(1, x1 - x0), sh)).copy()
        cropped.append(_trim_alpha(cell))

    max_h = max(1, max(c.get_height() for c in cropped))
    scale = height / max_h
    frames_r = []
    for c in cropped:
        nw = max(1, int(round(c.get_width() * scale)))
        nh = max(1, int(round(c.get_height() * scale)))
        frames_r.append(pygame.transform.scale(c, (nw, nh)))
    frames_l = [pygame.transform.flip(f, True, False) for f in frames_r]
    return frames_r, frames_l


def _load_walk_seq(prefix, sheet_name, count, height):
    """Load individual walk frames (prefix1..N.png) or fall back to auto-slicing sheet_name."""
    frames_r, frames_l = _load_seq(prefix, count, height)
    if frames_r:
        return frames_r, frames_l
    return _slice_horizontal_sheet(asset(sheet_name), count, height)


def _build_radial_glow_base(size=128):
    """Pre-render a smooth Gaussian-cubic radial falloff map that hits 0 well before the edge."""
    half = size / 2.0
    max_r = half * 0.94
    buf = bytearray(size * size * 3)
    idx = 0
    for y in range(size):
        dy = (y + 0.5 - half) / max_r
        dy2 = dy * dy
        for x in range(size):
            dx = (x + 0.5 - half) / max_r
            d2 = dx * dx + dy2
            if d2 < 1.0:
                val = ((1.0 - d2) ** 2.0) * math.exp(-2.2 * d2)
                v = max(0, min(255, int(round(val * 255.0))))
                buf[idx] = v
                buf[idx + 1] = v
                buf[idx + 2] = v
            idx += 3
    return pygame.image.frombuffer(bytes(buf), (size, size), "RGB")


def _chamfer_pts(w, h, c):
    c = max(2, min(c, w // 4, h // 4))
    return [
        (c, 0), (w - c - 1, 0),
        (w - 1, c), (w - 1, h - c - 1),
        (w - c - 1, h - 1), (c, h - 1),
        (0, h - c - 1), (0, c),
    ]


def _draw_procedural_emblem(surf, item_id, col):
    """Draw a crisp 64x64 procedural gothic emblem onto surf (scaled cleanly afterward)."""
    cx, cy = 32, 32
    hi = tuple(min(255, c + 65) for c in col)
    dk = tuple(max(0, int(c * 0.45)) for c in col)

    if item_id == "void_heart":
        pygame.draw.circle(surf, col, (24, 24), 11)
        pygame.draw.circle(surf, col, (40, 24), 11)
        pygame.draw.polygon(surf, col, [(14, 27), (50, 27), (32, 52)])
        pygame.draw.lines(surf, (14, 4, 22), False, [(32, 16), (29, 28), (35, 36), (31, 47)], 3)
        pygame.draw.circle(surf, hi, (22, 22), 3)
    elif item_id == "obsidian_edge":
        pygame.draw.polygon(surf, (38, 36, 48), [(46, 10), (52, 16), (22, 48), (14, 52), (18, 42)])
        pygame.draw.line(surf, C_WHITE, (47, 13), (20, 44), 2)
        pygame.draw.line(surf, C_PURPLE, (12, 40), (24, 52), 4)
        pygame.draw.polygon(surf, hi, [(46, 10), (52, 16), (34, 34)], 1)
    elif item_id == "swiftness":
        for off in (-8, 6):
            pts = [(12 + off, 20), (30 + off, 32), (12 + off, 44), (20 + off, 32)]
            pygame.draw.polygon(surf, col, pts)
            pygame.draw.polygon(surf, C_WHITE, pts, 1)
        pygame.draw.line(surf, hi, (42, 18), (52, 32), 3)
        pygame.draw.line(surf, hi, (52, 32), (42, 46), 3)
    elif item_id == "soulsucker":
        pygame.draw.polygon(surf, col, [(32, 10), (42, 32), (32, 52), (22, 32)])
        pygame.draw.circle(surf, C_WHITE, (32, 32), 6)
        pygame.draw.circle(surf, C_VOID, (32, 32), 3)
        pygame.draw.line(surf, hi, (32, 8), (32, 54), 1)
    elif item_id == "thorn_mantle":
        pygame.draw.circle(surf, col, (cx, cy), 17, 4)
        for i in range(8):
            a = i * math.pi / 4.0
            x0, y0 = cx + int(math.cos(a) * 15), cy + int(math.sin(a) * 15)
            x1, y1 = cx + int(math.cos(a) * 24), cy + int(math.sin(a) * 24)
            pygame.draw.line(surf, hi, (x0, y0), (x1, y1), 3)
        pygame.draw.circle(surf, dk, (cx, cy), 8)
    elif item_id == "void_echo":
        pygame.draw.circle(surf, col, (cx, cy), 22, 3)
        pygame.draw.circle(surf, C_CYAN, (cx, cy), 14, 2)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 6)
        pygame.draw.circle(surf, C_VOID, (cx, cy), 3)
    elif item_id == "cursed_blade":
        pygame.draw.polygon(surf, col, [(32, 8), (38, 20), (36, 48), (28, 48), (26, 20)])
        pygame.draw.line(surf, C_WHITE, (32, 12), (32, 44), 2)
        pygame.draw.rect(surf, C_GOLD, (18, 42, 28, 5), border_radius=2)
        pygame.draw.rect(surf, dk, (29, 47, 6, 9))
        pygame.draw.circle(surf, C_RED, (32, 55), 3)
    elif item_id == "gilded_soul":
        pygame.draw.circle(surf, col, (cx, cy), 20)
        pygame.draw.circle(surf, dk, (cx, cy), 16, 2)
        pts = [(cx, 16), (36, 28), (48, cy), (36, 36), (cx, 48), (28, 36), (16, cy), (28, 28)]
        pygame.draw.polygon(surf, C_WHITE, pts)
    elif item_id == "iron_will":
        shield = [(16, 14), (48, 14), (46, 36), (32, 52), (18, 36)]
        pygame.draw.polygon(surf, (130, 134, 150), shield)
        pygame.draw.polygon(surf, C_WHITE, shield, 3)
        pygame.draw.line(surf, C_GOLD, (32, 16), (32, 48), 4)
        pygame.draw.line(surf, C_GOLD, (19, 28), (45, 28), 4)
    elif item_id == "plague_touch":
        pygame.draw.rect(surf, C_SILVER, (27, 11, 10, 8), border_radius=2)
        pygame.draw.circle(surf, dk, (cx, 38), 16)
        pygame.draw.circle(surf, col, (cx, 38), 13)
        pygame.draw.rect(surf, (18, 22, 30), (19, 23, 26, 10))
        pygame.draw.circle(surf, C_WHITE, (28, 37), 3)
        pygame.draw.circle(surf, hi, (36, 42), 2)
        pygame.draw.circle(surf, C_SILVER, (cx, 38), 15, 2)
    elif item_id == "parry_master":
        pygame.draw.line(surf, col, (14, 50), (50, 14), 5)
        pygame.draw.line(surf, col, (50, 50), (14, 14), 5)
        pygame.draw.line(surf, C_WHITE, (16, 48), (48, 16), 2)
        pygame.draw.line(surf, C_WHITE, (48, 48), (16, 16), 2)
        pygame.draw.circle(surf, C_GOLD, (cx, cy), 6)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 3)
    elif item_id == "momentum_stone":
        pygame.draw.circle(surf, col, (cx, cy), 18, 4)
        pygame.draw.polygon(surf, C_GOLD, [(cx, 12), (48, cy), (cx, 52), (16, cy)], 2)
        pygame.draw.circle(surf, C_RED, (cx, cy), 8)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 3)
    elif item_id == "solar_chalice":
        pygame.draw.circle(surf, C_GOLD, (cx, 18), 9)
        pygame.draw.circle(surf, C_WHITE, (cx, 18), 4)
        pygame.draw.polygon(surf, col, [(16, 24), (48, 24), (40, 38), (24, 38)])
        pygame.draw.rect(surf, col, (29, 38, 6, 10))
        pygame.draw.rect(surf, hi, (20, 48, 24, 5), border_radius=2)
    elif item_id == "shatter_seal":
        pts = [(cx, 10), (52, cy), (cx, 54), (12, cy)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, C_GOLD, pts, 2)
        pygame.draw.lines(surf, (20, 10, 16), False, [(22, 20), (34, 30), (27, 36), (42, 44)], 3)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 3)
    elif item_id == "crimson_vow":
        pygame.draw.rect(surf, C_PARCH, (18, 12, 28, 40), border_radius=3)
        pygame.draw.rect(surf, C_PARCH2, (18, 12, 28, 40), 2, border_radius=3)
        pygame.draw.line(surf, C_BLOOD, (24, 21), (40, 21), 2)
        pygame.draw.line(surf, C_BLOOD, (24, 28), (38, 28), 2)
        pygame.draw.circle(surf, col, (cx, 41), 8)
        pygame.draw.circle(surf, hi, (cx, 41), 4)
    elif item_id == "phantom_cloak":
        pygame.draw.polygon(surf, dk, [(16, 52), (24, 18), (32, 12), (40, 18), (48, 52)])
        pygame.draw.polygon(surf, col, [(16, 52), (24, 18), (32, 12), (40, 18), (48, 52)], 3)
        pygame.draw.circle(surf, C_CYAN, (28, 26), 2)
        pygame.draw.circle(surf, C_CYAN, (36, 26), 2)
        pygame.draw.arc(surf, C_WHITE, (18, 8, 28, 22), 0.3, 2.8, 2)
    elif item_id == "ashen_crown":
        crown = [(12, 46), (14, 20), (24, 32), (32, 14), (40, 32), (50, 20), (52, 46)]
        pygame.draw.polygon(surf, col, crown)
        pygame.draw.polygon(surf, C_GOLD, crown, 2)
        pygame.draw.circle(surf, C_RED, (32, 36), 4)
        pygame.draw.circle(surf, C_ORANGE, (21, 38), 2)
        pygame.draw.circle(surf, C_ORANGE, (43, 38), 2)
    elif item_id == "astral_lens":
        pygame.draw.circle(surf, C_SILVER, (cx, cy), 20, 3)
        pygame.draw.polygon(surf, col, [(cx, 15), (45, cy), (cx, 49), (19, cy)])
        pygame.draw.polygon(surf, C_WHITE, [(cx, 21), (39, cy), (cx, 43), (25, cy)], 2)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 4)
    elif item_id == "executioners_chain":
        pygame.draw.ellipse(surf, C_SILVER, (12, 22, 24, 16), 4)
        pygame.draw.ellipse(surf, col, (28, 26, 24, 16), 4)
        pygame.draw.line(surf, C_RED, (26, 30), (38, 34), 3)
        pygame.draw.circle(surf, hi, (18, 26), 2)
        pygame.draw.circle(surf, hi, (44, 38), 2)
    elif item_id == "eclipse_shard":
        pygame.draw.circle(surf, C_GOLD, (cx, cy), 19, 3)
        pygame.draw.circle(surf, (8, 4, 14), (cx, cy), 17)
        pygame.draw.polygon(surf, C_SILVER, [(36, 10), (50, 28), (34, 52), (40, 30)])
        pygame.draw.line(surf, C_WHITE, (36, 12), (48, 28), 2)
    elif item_id == "blight_fang":
        fang = [(22, 12), (38, 12), (44, 28), (32, 48), (24, 34)]
        pygame.draw.polygon(surf, C_PARCH, fang)
        pygame.draw.polygon(surf, col, fang, 2)
        pygame.draw.polygon(surf, col, [(32, 42), (38, 52), (32, 57), (26, 52)])
        pygame.draw.circle(surf, C_WHITE, (31, 51), 2)
    elif item_id == "martyr_ring":
        pygame.draw.circle(surf, C_TARNISH, (cx, cy + 4), 17, 5)
        pygame.draw.circle(surf, C_GOLD, (cx, cy + 4), 17, 2)
        ruby = [(cx, 10), (42, 20), (cx, 30), (22, 20)]
        pygame.draw.polygon(surf, col, ruby)
        pygame.draw.polygon(surf, C_WHITE, ruby, 2)
        pygame.draw.circle(surf, hi, (cx - 2, 18), 2)
    # Trinkets
    elif item_id == "time_shard":
        pygame.draw.polygon(surf, col, [(18, 12), (46, 12), (32, 32)])
        pygame.draw.polygon(surf, hi, [(18, 52), (46, 52), (32, 32)])
        pygame.draw.line(surf, C_WHITE, (16, 12), (48, 12), 3)
        pygame.draw.line(surf, C_WHITE, (16, 52), (48, 52), 3)
    elif item_id == "soul_bomb":
        pygame.draw.circle(surf, col, (cx, cy), 16)
        for i in range(8):
            a = i * math.pi / 4.0
            pygame.draw.line(surf, C_WHITE, (cx + int(math.cos(a) * 14), cy + int(math.sin(a) * 14)), (cx + int(math.cos(a) * 23), cy + int(math.sin(a) * 23)), 2)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 5)
    elif item_id == "essence_jar":
        pygame.draw.rect(surf, C_SILVER, (25, 12, 14, 6), border_radius=2)
        pygame.draw.rect(surf, dk, (18, 18, 28, 34), border_radius=8)
        pygame.draw.rect(surf, col, (21, 24, 22, 25), border_radius=6)
        pygame.draw.rect(surf, C_WHITE, (18, 18, 28, 34), 2, border_radius=8)
        pygame.draw.circle(surf, C_WHITE, (cx, 36), 5)
    elif item_id == "relic_shard":
        pts = [(cx, 10), (48, 26), (40, 52), (24, 52), (16, 26)]
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, C_WHITE, pts, 2)
        pygame.draw.line(surf, hi, (cx, 12), (cx, 50), 2)
    else:
        pygame.draw.polygon(surf, col, [(cx, 12), (52, cy), (cx, 52), (12, cy)])
        pygame.draw.polygon(surf, C_WHITE, [(cx, 12), (52, cy), (cx, 52), (12, cy)], 2)


class AssetBank:
    def __init__(self):
        self.F_TITLE = None
        self.F_BIG = None
        self.F_MED = None
        self.F_SM = None
        self.F_TINY = None

        self.SKY_IMG = None
        self.MOON_IMG = None
        self.CASTLES_IMG = None
        self.RUINS_IMG = None
        self.NPC_IMG = None
        self.RIFT_IMG = None
        self.DUMMY_IMG = None

        # Player sprites & scythe attack sequence
        self.PLAYER_FRAMES_R = []
        self.PLAYER_FRAMES_L = []
        self.PLAYER_ATK_FRAMES_R = []
        self.PLAYER_ATK_FRAMES_L = []
        self.SLASH_IMG = None
        self.SLASH_ULT = None

        # Enemy & Boss walk + real weapon attack sequences
        self.GRUNT_FRAMES_R = []
        self.GRUNT_FRAMES_L = []
        self.GRUNT_ATK_FRAMES_R = []
        self.GRUNT_ATK_FRAMES_L = []

        self.SERAPH_IMG_R = None
        self.SERAPH_IMG_L = None
        self.SERAPH_FRAMES_R = []
        self.SERAPH_FRAMES_L = []

        self.BOSS_FRAMES_R = []
        self.BOSS_FRAMES_L = []
        self.BOSS_ATK_FRAMES_R = []
        self.BOSS_ATK_FRAMES_L = []

        self.WRAITH_IMG_R = None
        self.WRAITH_IMG_L = None

        self.VAELOR_IMG_R = None
        self.VAELOR_IMG_L = None
        self.VAELOR_WALK_FRAMES_R = []
        self.VAELOR_WALK_FRAMES_L = []
        self.VAELOR_ATK_FRAMES_R = []
        self.VAELOR_ATK_FRAMES_L = []

        self.CHAMPION_IMG_R = None
        self.CHAMPION_IMG_L = None
        self.CHAMPION_WALK_FRAMES_R = []
        self.CHAMPION_WALK_FRAMES_L = []
        self.CHAMPION_ATK_FRAMES_R = []
        self.CHAMPION_ATK_FRAMES_L = []

        self.STALKER_IMG_R = None
        self.STALKER_IMG_L = None
        self.STALKER_ATK_FRAMES_R = []
        self.STALKER_ATK_FRAMES_L = []

        # Armored cat companions (sitting idle + 4-frame walk)
        self.CAT_CHAMPA_IMG = None
        self.CAT_CHAMPA_WALK_R = []
        self.CAT_CHAMPA_WALK_L = []
        self.CAT_PEPPER_IMG = None
        self.CAT_PEPPER_WALK_R = []
        self.CAT_PEPPER_WALK_L = []

        # Projectiles & Rifts
        self.PROJ_FIREBALL = None
        self.PROJ_BOLT = None
        self.PROJ_DARKWAVE = None
        self.PROJ_CENSER = None
        self.PROJ_SPEAR = None
        self.VOID_TEAR_IMG = None

        # Doors, Shrines, Chests & Breakable Props
        self.DOOR_IDLE = None
        self.DOOR_OPEN = None
        self.TORCH_IMG = None
        self.ESSENCE_IMG = None
        self.CHEST_IMG = None
        self.CHEST_OPEN_IMG = None
        self.REST_SHRINE_IMG = None
        self.TALISMAN_STONE_IMG = None
        self.BLOOD_ALTAR_IMG = None
        self.MERCHANT_IMG = None
        self.PROP_URN_IMG = None
        self.PROP_BARREL_IMG = None
        self.PROP_CRATE_IMG = None
        self.PROP_BONES_IMG = None

        # Tiles & Caches
        self.FLOOR_TILE_RAW = None
        self.PLAT_TILE_RAW = None
        self.FLOOR_TILE = None
        self.GLOW_BASE = None
        self._plat_cache = {}
        self._floor_tile_cache = {}
        self._rim_cache = {}
        self._glow_size_cache = {}
        self._glow_cache = {}
        self._white_mask_cache = {}
        self._portrait_cache = {}
        self._icon_cache = {}

    def load_all(self):
        self.F_TITLE = _load_font(78, bold=True)
        self.F_BIG   = _load_font(52, bold=True)
        self.F_MED   = _load_font(26, bold=True)
        self.F_SM    = _load_font(19, bold=True)
        self.F_TINY  = _load_font(15, bold=False)

        # Parallax Backgrounds & World Tiles
        self.SKY_IMG = _try_load_image(asset("sky.png"))
        # Skip legacy standalone moon if the new Eclipse sky.png is loaded
        self.MOON_IMG = None if self.SKY_IMG else _try_load_image(asset("moon.png"))
        self.CASTLES_IMG = _try_load_image(asset("bg_castles.png"))
        self.RUINS_IMG = _try_load_image(asset("mg_ruins.png"))
        self.FLOOR_TILE_RAW = _load_scale(asset("floor_tile.png"), 96)
        self.PLAT_TILE_RAW = _load_scale(asset("platform_tile.png"), 52)

        self.NPC_IMG = _load_scale(asset("inevitable.png"), 100)
        self.RIFT_IMG = _try_load_image(asset("rift.png")) or _try_load_image(asset("portal.png"))
        self.DUMMY_IMG = _load_scale(asset("dummy.png"), 90)

        # Player Run & Scythe Attack Frames (body-height locked so scythe arcs rise freely while body stays 1:1)
        self.PLAYER_FRAMES_R, self.PLAYER_FRAMES_L = _load_seq("run", 5, 78, max_overshoot=1.08)
        self.PLAYER_ATK_FRAMES_R, self.PLAYER_ATK_FRAMES_L = _load_atk_seq("atk", 5, self.PLAYER_FRAMES_R, 78)
        self.SLASH_IMG = _load_scale(asset("slash.png"), 80)
        self.SLASH_ULT = _load_scale(asset("slash.png"), 130)

        # Grunt / Bulwark Walk & Ink-Dagger Attack
        self.GRUNT_FRAMES_R, self.GRUNT_FRAMES_L = _load_seq("thug", 5, 68, max_overshoot=1.08)
        self.GRUNT_ATK_FRAMES_R, self.GRUNT_ATK_FRAMES_L = _load_atk_seq("thug_atk", 4, self.GRUNT_FRAMES_R, 68)

        # Gilded Seraph 4-Frame Wing-Flap Loop
        self.SERAPH_FRAMES_R, self.SERAPH_FRAMES_L = _load_seq("seraph", 4, 104, max_overshoot=1.10)
        if self.SERAPH_FRAMES_R:
            self.SERAPH_IMG_R = self.SERAPH_FRAMES_R[0]
            self.SERAPH_IMG_L = self.SERAPH_FRAMES_L[0]
        else:
            self.SERAPH_IMG_R = _load_scale_trimmed(asset("seraph.png"), 96)
            self.SERAPH_IMG_L = pygame.transform.flip(self.SERAPH_IMG_R, True, False) if self.SERAPH_IMG_R else None

        # Sovereign Aetheria Walk & Giant Skeleton-Key Attack
        self.BOSS_FRAMES_R, self.BOSS_FRAMES_L = _load_seq("boss_p1_walk", 5, 172, max_overshoot=1.08)
        if not self.BOSS_FRAMES_R:
            s = pygame.Surface((106, 172), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (185, 145, 35, 220), (14, 28, 78, 132))
            pygame.draw.circle(s, (220, 185, 65, 235), (53, 24), 20)
            self.BOSS_FRAMES_R = [s]
            self.BOSS_FRAMES_L = [pygame.transform.flip(s, True, False)]
        self.BOSS_ATK_FRAMES_R, self.BOSS_ATK_FRAMES_L = _load_atk_seq("boss_atk", 4, self.BOSS_FRAMES_R, 172)

        # Vaelor, Oathbound Champion, Ash Stalker & Wraith (all body-height matched across idle/walk/attack)
        self.WRAITH_IMG_R = _load_scale_trimmed(asset("wraith.png"), 60)
        self.WRAITH_IMG_L = pygame.transform.flip(self.WRAITH_IMG_R, True, False) if self.WRAITH_IMG_R else None

        self.VAELOR_IMG_R = _load_scale_trimmed(asset("vaelor.png"), 124)
        self.VAELOR_IMG_L = pygame.transform.flip(self.VAELOR_IMG_R, True, False) if self.VAELOR_IMG_R else None
        self.VAELOR_WALK_FRAMES_R, self.VAELOR_WALK_FRAMES_L = _load_walk_seq("vaelor_walk", "vaelor_walk_sheet.png", 4, 124)
        self.VAELOR_ATK_FRAMES_R, self.VAELOR_ATK_FRAMES_L = _load_atk_seq(
            "vaelor_atk", 4, self.VAELOR_WALK_FRAMES_R or [self.VAELOR_IMG_R], 124
        )

        self.CHAMPION_IMG_R = _load_scale_trimmed(asset("champion.png"), 98)
        self.CHAMPION_IMG_L = pygame.transform.flip(self.CHAMPION_IMG_R, True, False) if self.CHAMPION_IMG_R else None
        self.CHAMPION_WALK_FRAMES_R, self.CHAMPION_WALK_FRAMES_L = _load_walk_seq("champion_walk", "champion_walk_sheet.png", 4, 98)
        self.CHAMPION_ATK_FRAMES_R, self.CHAMPION_ATK_FRAMES_L = _load_atk_seq(
            "champion_atk", 4, self.CHAMPION_WALK_FRAMES_R or [self.CHAMPION_IMG_R], 98
        )

        self.STALKER_IMG_R = _load_scale_trimmed(asset("stalker.png"), 64)
        self.STALKER_IMG_L = pygame.transform.flip(self.STALKER_IMG_R, True, False) if self.STALKER_IMG_R else None
        self.STALKER_ATK_FRAMES_R, self.STALKER_ATK_FRAMES_L = _load_atk_seq(
            "stalker_atk", 4, [self.STALKER_IMG_R], 64
        )

        # Armored Cat Companions (Sitting Idle + 4-Frame Walk)
        self.CAT_CHAMPA_IMG = _load_scale_trimmed(asset("cat_champa.png"), 42)
        self.CAT_CHAMPA_WALK_R, self.CAT_CHAMPA_WALK_L = _load_seq("cat_champa_walk", 4, 38, max_overshoot=1.04)
        self.CAT_PEPPER_IMG = _load_scale_trimmed(asset("cat_pepper.png"), 42)
        self.CAT_PEPPER_WALK_R, self.CAT_PEPPER_WALK_L = _load_seq("cat_pepper_walk", 4, 38, max_overshoot=1.04)

        # Projectiles & Rifts (aspect-preserving scales)
        self.PROJ_FIREBALL = _load_scale(asset("proj_fireball.png"), 26)
        self.PROJ_BOLT     = _load_scale(asset("proj_bolt.png"), 22)
        self.PROJ_DARKWAVE = _load_scale(asset("proj_darkwave.png"), 48)
        self.PROJ_CENSER   = _load_scale(asset("proj_censer.png"), 30)
        self.PROJ_SPEAR    = _load_scale(asset("proj_spear.png"), 26)
        self.VOID_TEAR_IMG = _load_scale(asset("void_tear.png"), 88)

        # Doors, Shrines, Chests & Breakables (tight alpha-trimmed so every prop sits flush on stone)
        self.DOOR_IDLE = _load_scale_trimmed(asset("door_idle.png"), 154)
        self.DOOR_OPEN = _load_scale_trimmed(asset("door_open.png"), 154)
        self.TORCH_IMG = _load_scale_trimmed(asset("torch.png"), 64)
        self.ESSENCE_IMG = _load_scale_trimmed(asset("essence.png"), 16)
        self.CHEST_IMG = _load_scale_trimmed(asset("chest.png"), 52)
        self.CHEST_OPEN_IMG = _load_scale_trimmed(asset("chest_open.png"), 58)
        self.REST_SHRINE_IMG = _load_scale_trimmed(asset("rest_shrine.png"), 126)
        self.TALISMAN_STONE_IMG = _load_scale_trimmed(asset("talisman_stone.png"), 118)
        self.BLOOD_ALTAR_IMG = _load_scale_trimmed(asset("blood_altar.png"), 118)
        self.MERCHANT_IMG = _load_scale_trimmed(asset("merchant.png"), 82)

        self.PROP_URN_IMG = _load_scale_trimmed(asset("prop_urn.png"), 44)
        self.PROP_BARREL_IMG = _load_scale_trimmed(asset("prop_barrel.png"), 44)
        self.PROP_CRATE_IMG = _load_scale_trimmed(asset("prop_crate.png"), 42)
        self.PROP_BONES_IMG = _load_scale_trimmed(asset("prop_bones.png"), 32)

        self.FLOOR_TILE = self._make_floor_tile()
        self.GLOW_BASE = _build_radial_glow_base(128)

    def _make_floor_tile(self, biome_id="outer_keep"):
        if self.FLOOR_TILE_RAW is not None:
            s = self.FLOOR_TILE_RAW.copy()
            tint = _BIOME_TILE_TINTS.get(biome_id, (235, 232, 245))
            s.fill((*tint, 255), special_flags=pygame.BLEND_RGBA_MULT)
            return s.convert_alpha()
        b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
        base_col, cmin, cmax, edge_col = b["floor_tint"]
        rng = random.Random(42 + sum(ord(ch) for ch in biome_id))
        s = pygame.Surface((128, 128))
        s.fill(base_col)
        for y in range(0, 128, 16):
            off = 8 if (y // 16) % 2 else 0
            for x in range(-16, 128, 32):
                col = (
                    rng.randint(cmin[0], cmax[0]),
                    rng.randint(cmin[1], cmax[1]),
                    rng.randint(cmin[2], cmax[2]),
                )
                pygame.draw.rect(s, col, (x + off, y, 30, 14), border_radius=2)
        pygame.draw.line(s, edge_col, (0, 0), (128, 0), 3)
        return s

    def get_floor_tile(self, biome_id="outer_keep"):
        if biome_id not in self._floor_tile_cache:
            self._floor_tile_cache[biome_id] = self._make_floor_tile(biome_id)
        return self._floor_tile_cache[biome_id]

    def get_platform_surf(self, w, biome_id="outer_keep"):
        w = int(w)
        key = (w, biome_id)
        if key not in self._plat_cache:
            if self.PLAT_TILE_RAW is not None:
                pw_t, ph_t = self.PLAT_TILE_RAW.get_size()
                s = pygame.Surface((w, ph_t), pygame.SRCALPHA)
                for ox in range(0, w, pw_t):
                    s.blit(self.PLAT_TILE_RAW, (ox, 0))
                tint = _BIOME_TILE_TINTS.get(biome_id, (235, 232, 245))
                s.fill((*tint, 255), special_flags=pygame.BLEND_RGBA_MULT)
                # Subtle dark iron endcaps so cut edges look clean
                pygame.draw.line(s, (22, 18, 28), (0, 0), (0, 22), 2)
                pygame.draw.line(s, (22, 18, 28), (w - 1, 0), (w - 1, 22), 2)
                self._plat_cache[key] = s.convert_alpha()
            else:
                b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
                base_col, cmin, cmax, edge_col = b["floor_tint"]
                rng = random.Random(w * 31 + 7)
                s = pygame.Surface((w, 24), pygame.SRCALPHA)
                pygame.draw.rect(s, base_col, (0, 0, w, 24), border_radius=3)
                for y in range(3, 24, 7):
                    off = 6 if (y // 7) % 2 else 0
                    for x in range(-6, w, 24):
                        col = (
                            rng.randint(cmin[0], cmax[0]),
                            rng.randint(cmin[1], cmax[1]),
                            rng.randint(cmin[2], cmax[2]),
                        )
                        pygame.draw.rect(s, col, (x + off, y, 22, 5))
                pygame.draw.line(s, edge_col, (0, 0), (w, 0), 2)
                pygame.draw.line(s, (10, 6, 16), (0, 23), (w, 23), 2)
                self._plat_cache[key] = s
        return self._plat_cache[key]

    def get_rim_silhouette(self, img, color, thickness=2):
        """Return a cached crisp silhouette outline (zero boxiness) for bosses, elites & buffs."""
        t = max(1, min(4, int(thickness)))
        key = (id(img), color[0], color[1], color[2], t)
        cached = self._rim_cache.get(key)
        if cached is None:
            if len(self._rim_cache) > 256:
                self._rim_cache.clear()
            w, h = img.get_size()
            pad = t + 1
            mask = pygame.mask.from_surface(img)
            solid = mask.to_surface(setcolor=(color[0], color[1], color[2], 255), unsetcolor=(0, 0, 0, 0))
            rim = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
            for ox, oy in ((-t, 0), (t, 0), (0, -t), (0, t), (-t, -t), (t, -t), (-t, t), (t, t)):
                rim.blit(solid, (pad + ox, pad + oy))
            inner = mask.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
            rim.blit(inner, (pad, pad), special_flags=pygame.BLEND_RGBA_SUB)
            self._rim_cache[key] = rim.convert_alpha()
        return self._rim_cache[key]

    def get_white_flash(self, img):
        key = id(img)
        cached = self._white_mask_cache.get(key)
        if cached is None:
            if len(self._white_mask_cache) > 256:
                self._white_mask_cache.clear()
            mask = pygame.mask.from_surface(img)
            cached = mask.to_surface(setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))
            cached = cached.convert_alpha()
            self._white_mask_cache[key] = cached
        return cached

    def draw_glow(self, surf, color, cx, cy, r, a=70):
        if a <= 1 or r < 4 or self.GLOW_BASE is None:
            return
        qr = max(8, (int(r) + 8) // 16 * 16)
        qa = max(4, min(255, (int(a) + 4) // 8 * 8))
        key = (color[0], color[1], color[2], qr, qa)
        g = self._glow_cache.get(key)
        if g is None:
            base = self._glow_size_cache.get(qr)
            if base is None:
                if len(self._glow_size_cache) >= 32:
                    self._glow_size_cache.clear()
                base = pygame.transform.smoothscale(self.GLOW_BASE, (qr * 2, qr * 2))
                self._glow_size_cache[qr] = base
            if len(self._glow_cache) >= 256:
                self._glow_cache.clear()
            gain = min(1.0, qa / 145.0)
            g = base.copy()
            g.fill(
                (int(color[0] * gain), int(color[1] * gain), int(color[2] * gain)),
                special_flags=pygame.BLEND_RGB_MULT,
            )
            self._glow_cache[key] = g
        surf.blit(g, (int(cx) - qr, int(cy) - qr), special_flags=pygame.BLEND_RGB_ADD)

    def _get_item_icon(self, kind, item_id, color, border_col=None, size=36, framed=True):
        size = max(16, int(size))
        bcol = border_col or color
        key = (kind, item_id, bcol[0], bcol[1], bcol[2], size, bool(framed))
        cached = self._icon_cache.get(key)
        if cached is not None:
            return cached
        if len(self._icon_cache) >= 320:
            self._icon_cache.clear()

        raw = pygame.Surface((64, 64), pygame.SRCALPHA)
        if framed:
            pts = _chamfer_pts(60, 60, 8)
            shifted = [(x + 2, y + 2) for x, y in pts]
            pygame.draw.polygon(raw, (14, 10, 24, 240), shifted)
            if self.GLOW_BASE is not None:
                self.draw_glow(raw, color, 32, 32, 26, 46)
        _draw_procedural_emblem(raw, item_id, color)
        if framed:
            pts = _chamfer_pts(60, 60, 8)
            shifted = [(x + 2, y + 2) for x, y in pts]
            pygame.draw.polygon(raw, bcol, shifted, 3)
            inner = [(x + 6, y + 6) for x, y in _chamfer_pts(52, 52, 6)]
            pygame.draw.polygon(raw, (*C_WHITE, 55), inner, 1)
            for dx, dy in ((8, 8), (55, 8), (8, 55), (55, 55)):
                pygame.draw.circle(raw, bcol, (dx, dy), 2)

        icon = pygame.transform.smoothscale(raw, (size, size)).convert_alpha()
        self._icon_cache[key] = icon
        return icon

    def get_relic_icon(self, rid, size=36, framed=True):
        d = RELIC_DEFS.get(rid, {"color": C_GOLD, "rarity": "common"})
        bcol = RARITY_COLORS.get(d.get("rarity", "common"), d["color"])
        return self._get_item_icon("relic", rid, d["color"], border_col=bcol, size=size, framed=framed)

    def get_trinket_icon(self, tid, size=36, framed=True):
        d = TRINKET_DEFS.get(tid, {"color": C_CYAN})
        return self._get_item_icon("trinket", tid, d["color"], border_col=d["color"], size=size, framed=framed)

    def get_portrait(self, speaker_id):
        cached = self._portrait_cache.get(speaker_id)
        if cached is not None:
            return cached
        sz = 120
        p = pygame.Surface((sz, sz), pygame.SRCALPHA)
        palettes = {
            "inevitable": ((14, 10, 28), C_PURPLE,  C_RUNEGLOW),
            "vaelor":     ((10, 22, 26), C_TEAL,    C_ORANGE),
            "aetheria":   ((24, 8, 14),  C_RED,     C_GOLD),
            "monolith":   ((10, 16, 28), C_PARCH2,  C_CYAN),
            "merchant":   ((10, 16, 26), C_CYAN,    C_TARNISH),
        }
        bg_c, bdr_c, acc_c = palettes.get(speaker_id, ((14, 12, 24), C_STONE2, C_WHITE))
        p.fill((*bg_c, 245))
        if self.GLOW_BASE is not None:
            self.draw_glow(p, acc_c, sz // 2, sz // 2 - 4, 54, 46)

        if speaker_id == "inevitable":
            if self.NPC_IMG:
                w0, h0 = self.NPC_IMG.get_size()
                scale = min(98.0 / max(1, w0), 104.0 / max(1, h0))
                nw, nh = max(1, int(w0 * scale)), max(1, int(h0 * scale))
                spr = pygame.transform.smoothscale(self.NPC_IMG, (nw, nh))
                p.blit(spr, (sz // 2 - nw // 2, sz - nh - 6))
            else:
                pygame.draw.polygon(p, (28, 18, 52), [(26, 114), (40, 44), (60, 22), (80, 44), (94, 114)])
                pygame.draw.ellipse(p, (18, 10, 34), (42, 24, 36, 40))
                pygame.draw.circle(p, C_RUNEGLOW, (52, 42), 3)
                pygame.draw.circle(p, C_RUNEGLOW, (68, 42), 3)
        elif speaker_id == "vaelor":
            if self.VAELOR_IMG_R:
                w0, h0 = self.VAELOR_IMG_R.get_size()
                crop_h = max(1, int(h0 * 0.68))
                bust = self.VAELOR_IMG_R.subsurface((0, 0, w0, crop_h))
                scale = min(104.0 / max(1, w0), 104.0 / max(1, crop_h))
                nw, nh = max(1, int(w0 * scale)), max(1, int(crop_h * scale))
                spr = pygame.transform.scale(bust, (nw, nh))
                p.blit(spr, (sz // 2 - nw // 2, sz - nh - 4))
            else:
                pygame.draw.polygon(p, (22, 34, 38), [(14, 114), (30, 62), (90, 62), (106, 114)])
                pygame.draw.polygon(p, C_TEAL, [(14, 114), (30, 62), (90, 62), (106, 114)], 2)
                pygame.draw.polygon(p, (48, 54, 62), [(38, 34), (60, 10), (82, 34), (74, 68), (46, 68)])
                pygame.draw.polygon(p, C_SILVER, [(38, 34), (60, 10), (82, 34), (74, 68), (46, 68)], 2)
                pygame.draw.line(p, C_ORANGE, (48, 44), (72, 44), 3)
        elif speaker_id == "aetheria":
            pygame.draw.circle(p, C_GOLD, (sz // 2, 50), 34, 2)
            pygame.draw.circle(p, (10, 4, 8), (sz // 2, 50), 31)
            src = self.BOSS_FRAMES_R[0] if self.BOSS_FRAMES_R else None
            if src and src.get_width() > 30:
                w0, h0 = src.get_size()
                crop_h = max(1, int(h0 * 0.65))
                bust = src.subsurface((0, 0, w0, crop_h))
                scale = min(104.0 / max(1, w0), 108.0 / max(1, crop_h))
                nw, nh = max(1, int(w0 * scale)), max(1, int(crop_h * scale))
                spr = pygame.transform.scale(bust, (nw, nh))
                p.blit(spr, (sz // 2 - nw // 2, sz - nh - 4))
            else:
                pygame.draw.polygon(p, (48, 16, 22), [(24, 114), (42, 48), (78, 48), (96, 114)])
                pygame.draw.polygon(p, C_GOLD, [(42, 34), (48, 18), (56, 30), (60, 14), (64, 30), (72, 18), (78, 34)])
                pygame.draw.circle(p, C_GOLD, (53, 44), 3)
                pygame.draw.circle(p, C_GOLD, (67, 44), 3)
        elif speaker_id == "monolith":
            pygame.draw.polygon(p, C_STONE, [(36, 112), (40, 32), (56, 16), (78, 28), (84, 112)])
            pygame.draw.polygon(p, C_STONE2, [(36, 112), (40, 32), (56, 16), (78, 28), (84, 112)], 2)
            pygame.draw.circle(p, C_CYAN, (60, 52), 14, 2)
            pygame.draw.line(p, C_CYAN, (60, 32), (60, 96), 2)
            pygame.draw.line(p, C_CYAN, (48, 72), (72, 72), 2)
        elif speaker_id == "merchant":
            if self.MERCHANT_IMG:
                w0, h0 = self.MERCHANT_IMG.get_size()
                scale = min(98.0 / max(1, w0), 104.0 / max(1, h0))
                nw, nh = max(1, int(w0 * scale)), max(1, int(h0 * scale))
                spr = pygame.transform.smoothscale(self.MERCHANT_IMG, (nw, nh))
                p.blit(spr, (sz // 2 - nw // 2, sz - nh - 6))
            else:
                pygame.draw.ellipse(p, (24, 28, 46), (32, 32, 56, 82))
                pygame.draw.circle(p, C_CYAN, (60, 44), 14)

        pygame.draw.rect(p, bdr_c, (0, 0, sz, sz), 2, border_radius=6)
        pygame.draw.rect(p, acc_c, (4, 4, sz - 8, sz - 8), 1, border_radius=4)
        for cx_t, cy_t in ((6, 6), (sz - 7, 6), (6, sz - 7), (sz - 7, sz - 7)):
            pygame.draw.circle(p, acc_c, (cx_t, cy_t), 2)
        self._portrait_cache[speaker_id] = p
        return p


assets = AssetBank()


# ---------------------------------------------------------------------------
# AAA Dark-Gothic UI Primitives (Obsidian, Tarnished Gold, Filigree, Bladed Bars)
# ---------------------------------------------------------------------------
def draw_gothic_frame(surf, rect, bg_col=(11, 8, 19, 224), border_col=C_TARNISH, accent_col=C_GOLD, radius=8, filigree=True):
    """Cached chamfered obsidian-and-gold gothic frame with subtle gradient sheen and corner filigree."""
    w, h = int(rect.w), int(rect.h)
    if w < 8 or h < 8:
        return
    bg_t = (bg_col[0], bg_col[1], bg_col[2], bg_col[3] if len(bg_col) > 3 else 224)
    key = (w, h, bg_t, border_col[:3], accent_col[:3], int(radius), bool(filigree))
    cached = _FRAME_CACHE.get(key)
    if cached is None:
        if len(_FRAME_CACHE) >= 160:
            _FRAME_CACHE.clear()
        pad = 6
        panel = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        c = max(4, min(int(radius) + 2, 16, w // 4, h // 4))
        pts = [(x + pad, y + pad) for x, y in _chamfer_pts(w, h, c)]

        sh_pts = [(x + 3, y + 4) for x, y in pts]
        pygame.draw.polygon(panel, (0, 0, 0, 125), sh_pts)
        pygame.draw.polygon(panel, bg_t, pts)

        grad = pygame.Surface((w, h), pygame.SRCALPHA)
        top_h = max(4, h // 3)
        for row in range(top_h):
            a = int(26 * (1.0 - row / top_h))
            pygame.draw.line(grad, (255, 240, 215, a), (c, row), (w - c - 1, row))
        bot_h = max(4, h // 3)
        for row in range(bot_h):
            a = int(42 * (row / bot_h))
            y_r = h - bot_h + row
            pygame.draw.line(grad, (0, 0, 0, a), (c, y_r), (w - c - 1, y_r))
        panel.blit(grad, (pad, pad))

        pygame.draw.polygon(panel, border_col[:3], pts, 2)
        if w > 20 and h > 20:
            in_pts = [(x + pad + 5, y + pad + 5) for x, y in _chamfer_pts(w - 10, h - 10, max(2, c - 3))]
            pygame.draw.polygon(panel, (*accent_col[:3], 95), in_pts, 1)

        if filigree and w > 44 and h > 36:
            fl = min(14, w // 6, h // 4)
            for sx, sy, dx, dy in (
                (pad + c, pad + 3, 1, 1),
                (pad + w - c - 1, pad + 3, -1, 1),
                (pad + c, pad + h - 4, 1, -1),
                (pad + w - c - 1, pad + h - 4, -1, -1),
            ):
                pygame.draw.line(panel, accent_col[:3], (sx, sy), (sx + dx * fl, sy), 2)
                pygame.draw.polygon(panel, accent_col[:3], [
                    (sx, sy - 3), (sx + 3, sy), (sx, sy + 3), (sx - 3, sy)
                ])
            if w >= 220:
                mx = pad + w // 2
                pygame.draw.polygon(panel, accent_col[:3], [
                    (mx - 16, pad), (mx, pad - 4), (mx + 16, pad), (mx, pad + 4)
                ])
                pygame.draw.circle(panel, C_WHITE, (mx, pad), 2)

        cached = panel.convert_alpha()
        _FRAME_CACHE[key] = cached
    surf.blit(cached, (rect.x - 6, rect.y - 6))


def draw_bladed_bar(
    surf, x, y, w, h, pct, fill_col,
    bg_col=(20, 12, 22), border_col=C_TARNISH,
    rally_pct=0.0, rally_col=(236, 230, 242),
    notch=12, ticks=0, sheen=True,
):
    """Draw a sleek gothic blade-tipped bar with optional delayed Rally fill and metallic edge."""
    w, h = int(w), int(h)
    notch = max(4, min(int(notch), h, w // 4))
    pct = max(0.0, min(1.0, float(pct)))
    rally_pct = max(0.0, min(1.0, float(rally_pct)))

    outer = [
        (x, y), (x + w, y),
        (x + w - notch, y + h), (x, y + h),
    ]
    pygame.draw.polygon(surf, bg_col, outer)

    def _fill_poly(ratio):
        fw = int(round(w * ratio))
        if fw <= 2:
            return None
        bot_w = max(1, fw - int(notch * ratio))
        return [(x + 1, y + 1), (x + fw, y + 1), (x + bot_w, y + h - 1), (x + 1, y + h - 1)]

    if rally_pct > pct + 0.002:
        rp = _fill_poly(rally_pct)
        if rp:
            pygame.draw.polygon(surf, rally_col, rp)

    if pct > 0.002:
        fp = _fill_poly(pct)
        if fp:
            pygame.draw.polygon(surf, fill_col, fp)
            if sheen and h >= 8:
                hi = tuple(min(255, c + 85) for c in fill_col)
                pygame.draw.line(surf, hi, (x + 3, y + 2), (x + max(3, int(w * pct) - 4), y + 2), 1)
                dk = tuple(max(0, int(c * 0.55)) for c in fill_col)
                bot_x = x + max(3, int(w * pct) - int(notch * pct) - 2)
                pygame.draw.line(surf, dk, (x + 3, y + h - 2), (bot_x, y + h - 2), 2)

    if ticks > 1:
        for i in range(1, ticks):
            tx = x + int(w * (i / ticks))
            pygame.draw.line(surf, (14, 8, 18), (tx, y + 2), (tx - 3, y + h - 2), 1)

    pygame.draw.polygon(surf, border_col, outer, 2)


def draw_ability_tile(surf, rect, key_lbl, name_lbl, cd, max_cd, accent_col, locked=False, low_mana=False, active=False):
    """Render a beveled obsidian ability tile with cooldown curtain and corner keybind pill."""
    ready = (cd <= 0 or max_cd <= 0) and not locked
    bcol = C_GOLD if active else (C_RED if low_mana else (accent_col if ready else C_STONE2))

    pts = [(rect.x + x, rect.y + y) for x, y in _chamfer_pts(rect.w, rect.h, 6)]
    tile = pygame.Surface(rect.size, pygame.SRCALPHA)
    tpts = _chamfer_pts(rect.w, rect.h, 6)
    pygame.draw.polygon(tile, (15, 11, 24, 220), tpts)

    if ready and not low_mana:
        glow_c = (*accent_col[:3], 34)
        pygame.draw.polygon(tile, glow_c, [(x + 3, y + 3) for x, y in _chamfer_pts(rect.w - 6, rect.h - 6, 4)])

    if cd > 0 and max_cd > 0:
        frac = max(0.0, min(1.0, cd / max_cd))
        h_cd = int(rect.h * frac)
        if h_cd > 0:
            pygame.draw.rect(tile, (4, 2, 8, 190), (0, rect.h - h_cd, rect.w, h_cd))

    surf.blit(tile, rect.topleft)
    pygame.draw.polygon(surf, bcol, pts, 2)

    if cd > 0 and max_cd > 0:
        cd_s = f"{cd / 60.0:.1f}"
        draw_text(surf, cd_s, assets.F_SM, C_WHITE, rect.centerx, rect.centery - 10, center=True)
    else:
        draw_text(surf, name_lbl, assets.F_SM, bcol if not locked else C_GREY, rect.centerx, rect.centery - 10, center=True)

    pill_txt = key_lbl[:7]
    pw = max(32, assets.F_TINY.size(pill_txt)[0] + 12)
    pill = pygame.Rect(rect.centerx - pw // 2, rect.y - 20, pw, 18)
    pygame.draw.rect(surf, (14, 10, 22), pill, border_radius=3)
    pygame.draw.rect(surf, bcol, pill, 1, border_radius=3)
    kt = assets.F_TINY.render(pill_txt, True, C_WHITE if ready else C_GREY)
    surf.blit(kt, (pill.centerx - kt.get_width() // 2, pill.y + 1))


def draw_status_badge(surf, cx, cy, kind):
    """Draw compact vector status emblems above enemies (plague, staggered, elite modifiers)."""
    cx, cy = int(cx), int(cy)
    if kind == "plague":
        pygame.draw.circle(surf, (12, 26, 16), (cx, cy), 8)
        pygame.draw.circle(surf, C_PLAGUE, (cx, cy), 8, 1)
        pygame.draw.polygon(surf, C_PLAGUE, [(cx, cy - 5), (cx + 4, cy + 2), (cx, cy + 5), (cx - 4, cy + 2)])
    elif kind == "staggered":
        pygame.draw.circle(surf, (36, 10, 12), (cx, cy), 9)
        pygame.draw.polygon(surf, C_RED, [(cx, cy - 7), (cx + 7, cy), (cx, cy + 7), (cx - 7, cy)])
        pygame.draw.polygon(surf, C_GOLD, [(cx, cy - 7), (cx + 7, cy), (cx, cy + 7), (cx - 7, cy)], 1)
    elif kind in ("frenzied", "vampiric", "arcane"):
        col = {"frenzied": C_RED, "vampiric": C_BLOOD, "arcane": C_RUNEGLOW}[kind]
        pygame.draw.circle(surf, (18, 12, 26), (cx, cy), 8)
        pygame.draw.circle(surf, col, (cx, cy), 8, 2)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 2)


def draw_text(surf, text, font, color, x, y, center=False, shadow=True):
    if shadow:
        sh = font.render(text, True, (0, 0, 0))
        surf.blit(sh, (x - sh.get_width() // 2 + 2 if center else x + 2, y + 2))
    t = font.render(text, True, color)
    surf.blit(t, (x - t.get_width() // 2 if center else x, y))


def draw_text_wrapped(surf, text, font, color, x, y, max_width, center=True):
    words = text.split(" ")
    lines = []
    cur = []
    for word in words:
        test = " ".join(cur + [word])
        if font.size(test)[0] <= max_width:
            cur.append(word)
        else:
            if cur:
                lines.append(" ".join(cur))
            cur = [word]
    if cur:
        lines.append(" ".join(cur))
    for i, line in enumerate(lines):
        draw_text(surf, line, font, color, x, y + i * (font.get_height() + 5), center=center)


def glow(surf, color, cx, cy, r, a=70):
    assets.draw_glow(surf, color, cx, cy, r, a)


def menu_btn(index, total, btn_w=280, btn_h=54, spacing=66):
    start_y = HEIGHT // 2 - 160
    x = WIDTH // 2 - btn_w // 2
    y = start_y + index * spacing
    return pygame.Rect(x, y, btn_w, btn_h)


def draw_btn(surf, text, font, color, rect, gs, hover_color=None, disabled=False):
    if rect not in gs.current_menu_rects:
        gs.current_menu_rects.append(rect)

    idx = gs.current_menu_rects.index(rect)
    if gs.pad_menu_idx >= len(gs.current_menu_rects):
        gs.pad_menu_idx = len(gs.current_menu_rects) - 1
    if gs.pad_menu_idx < 0:
        gs.pad_menu_idx = 0
    is_pad_selected = (idx == gs.pad_menu_idx) and gs.using_gamepad

    if disabled:
        color = C_GREY
        hover_color = C_GREY
    mx, my = gs.get_mouse_pos()
    hovered = (rect.collidepoint(mx, my) or is_pad_selected) and not disabled
    c = (hover_color or C_WHITE) if hovered else color

    w, h = rect.w, rect.h
    key = (w, h, c[:3], hovered, disabled)
    bg = _BTN_BG_CACHE.get(key)
    if bg is None:
        if len(_BTN_BG_CACHE) >= 240:
            _BTN_BG_CACHE.clear()
        bg = pygame.Surface((w, h), pygame.SRCALPHA)
        pts = _chamfer_pts(w, h, 8)
        fill = (min(255, c[0] // 5 + 14), min(255, c[1] // 5 + 10), min(255, c[2] // 5 + 22), 218 if hovered else 178)
        pygame.draw.polygon(bg, fill, pts)
        if hovered:
            pygame.draw.line(bg, (*C_WHITE, 90), (10, 2), (w - 11, 2), 1)
            pygame.draw.polygon(bg, c[:3], [(4, h // 2 - 5), (10, h // 2), (4, h // 2 + 5)])
            pygame.draw.polygon(bg, c[:3], [(w - 5, h // 2 - 5), (w - 11, h // 2), (w - 5, h // 2 + 5)])
        pygame.draw.polygon(bg, c[:3], pts, 2)
        bg = bg.convert_alpha()
        _BTN_BG_CACHE[key] = bg

    surf.blit(bg, rect.topleft)
    draw_text(surf, text, font, c, rect.centerx, rect.centery - font.get_height() // 2, center=True, shadow=True)
    return hovered