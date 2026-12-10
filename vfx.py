"""Visual effects: razor-sharp procedural blade ribbons, physics debris, parry shockwaves, tears, damage numbers, zoomed threat arrows & atmosphere."""
import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, BIOME_DEFS, POSTURE_DMG,
    C_CYAN, C_WHITE, C_GOLD, C_SILVER, C_PURPLE, C_RUNEGLOW, C_VOID,
    C_BLOOD, C_DKRED, C_RED, C_CRIMSON, C_ORANGE, C_TEAL, C_HOLY, C_PLAGUE,
)
from assets import assets
from audio import audio
from state import gs

particles = []
debris_shards = []
parry_sparks = []
parry_rings = []
shockwaves = []
blade_trails = []
decals = []
void_tears = []
abyssal_tears = []
dmg_numbers = []
motes = []

MAX_PARTICLES = 180
MAX_DEBRIS = 90
MAX_DECALS = 40
DECAL_LIFE = 600.0


def clear_vfx():
    particles.clear()
    debris_shards.clear()
    parry_sparks.clear()
    parry_rings.clear()
    shockwaves.clear()
    blade_trails.clear()
    decals.clear()
    void_tears.clear()
    abyssal_tears.clear()
    dmg_numbers.clear()


def spawn_particles(
    x, y, n, colors, speed=4, spread=math.pi * 2,
    direction=None, gravity=0.3, sz=(2, 6), life=(12, 35), streak=False
):
    # Trim excess micro-sparks so combat stays crisp and readable
    count = max(1, int(round(n * 0.72))) if n > 8 else int(n)
    overflow = (len(particles) + count) - MAX_PARTICLES
    if overflow > 0:
        del particles[:overflow]
    for _ in range(count):
        ang = (direction if direction is not None else random.uniform(0, math.pi * 2)) + random.uniform(-spread / 2, spread / 2)
        sp = random.uniform(speed * 0.4, speed)
        lt = random.randint(*life)
        particles.append({
            "x": float(x), "y": float(y),
            "vx": math.cos(ang) * sp, "vy": math.sin(ang) * sp,
            "g": gravity, "life": float(lt), "ml": float(life[1]),
            "sz": random.randint(*sz), "col": random.choice(colors),
            "streak": streak,
        })


def spawn_debris(x, y, n=12, colors=None, speed=6.5, sz=(4, 10), life=(35, 70), glow_col=None):
    """Spawn rotating polygon shards that bounce on GROUND_Y (urns, crates, bone piles, shattered barriers)."""
    cols = colors or [C_SILVER, C_GOLD, C_WHITE]
    overflow = (len(debris_shards) + n) - MAX_DEBRIS
    if overflow > 0:
        del debris_shards[:overflow]
    for _ in range(n):
        ang = random.uniform(-math.pi * 0.92, -math.pi * 0.08)
        spd = random.uniform(speed * 0.45, speed * 1.15)
        lt = float(random.randint(*life))
        debris_shards.append({
            "x": float(x) + random.uniform(-12.0, 12.0),
            "y": float(y) + random.uniform(-16.0, 6.0),
            "vx": math.cos(ang) * spd,
            "vy": math.sin(ang) * spd - random.uniform(1.0, 3.5),
            "rot": random.uniform(0.0, math.pi * 2.0),
            "vrot": random.uniform(-0.26, 0.26),
            "sz": random.randint(*sz),
            "col": random.choice(cols),
            "glow": glow_col,
            "life": lt,
            "ml": lt,
        })


def spawn_barrier_shatter(x, y, radius=110):
    """Dramatic crystalline golden shatter when Aetheria's Phase 2 Runic Barrier breaks."""
    cols = [C_GOLD, C_HOLY, C_CYAN, C_WHITE]
    for i in range(28):
        ang = (i / 28.0) * math.pi * 2.0 + random.uniform(-0.1, 0.1)
        px = x + math.cos(ang) * radius * random.uniform(0.6, 1.0)
        py = y + math.sin(ang) * radius * random.uniform(0.6, 1.0)
        spd = random.uniform(5.0, 13.0)
        lt = float(random.randint(48, 88))
        debris_shards.append({
            "x": float(px),
            "y": float(py),
            "vx": math.cos(ang) * spd,
            "vy": math.sin(ang) * spd - 2.2,
            "rot": ang,
            "vrot": random.uniform(-0.28, 0.28),
            "sz": random.randint(6, 13),
            "col": random.choice(cols),
            "glow": C_GOLD,
            "life": lt,
            "ml": lt,
        })
    spawn_shockwave(x, y, max_r=290, color=C_GOLD, secondary=C_CYAN, life=24.0)
    audio.play("barrier_shatter", 0.95)


def spawn_heart_particles(x, y, n=8):
    cols = [(255, 95, 145), (255, 145, 185), C_RED, C_GOLD]
    for _ in range(n):
        lt = random.randint(38, 65)
        particles.append({
            "x": float(x) + random.uniform(-16.0, 16.0),
            "y": float(y) + random.uniform(-10.0, 6.0),
            "vx": random.uniform(-0.75, 0.75),
            "vy": random.uniform(-2.1, -0.9),
            "g": -0.025,
            "life": float(lt),
            "ml": float(lt),
            "sz": random.randint(5, 8),
            "col": random.choice(cols),
            "streak": False,
            "heart": True,
            "phase": random.uniform(0.0, math.pi * 2),
        })


def update_particles(dt):
    for p in particles:
        if p.get("heart"):
            p["phase"] += 0.12 * dt
            p["x"] += (p["vx"] + math.sin(p["phase"]) * 0.4) * dt
        else:
            p["x"] += p["vx"] * dt
        p["y"] += p["vy"] * dt
        p["vy"] += p["g"] * dt
        p["life"] -= dt
    particles[:] = [p for p in particles if p["life"] > 0]

    for sh in debris_shards:
        sh["x"] += sh["vx"] * dt
        sh["y"] += sh["vy"] * dt
        sh["vy"] += 0.36 * dt
        gy_sh = gs.get_ground_y(sh["x"])
        if sh["y"] >= gy_sh - 3:
            sh["y"] = float(gy_sh - 3)
            sh["vy"] = -abs(sh["vy"]) * 0.34
            sh["vx"] *= 0.78
            sh["vrot"] *= 0.75
        sh["rot"] += sh["vrot"] * dt
        sh["life"] -= dt
    debris_shards[:] = [sh for sh in debris_shards if sh["life"] > 0]


def draw_particles(surf, cx):
    icx = int(cx)
    for p in particles:
        sx = int(p["x"]) - icx
        sy = int(p["y"])
        if sx < -30 or sx > WIDTH + 30 or sy < -30 or sy > HEIGHT + 30:
            continue
        ratio = max(0.0, min(1.0, p["life"] / p["ml"]))
        if p.get("heart"):
            s = max(3, int(p["sz"] * (0.55 + 0.45 * ratio)))
            col = tuple(int(c * ratio) for c in p["col"])
            hl = tuple(min(255, int(c * ratio)) for c in C_WHITE)
            r = max(2, s // 2)
            pygame.draw.circle(surf, col, (sx - r, sy - r // 2), r)
            pygame.draw.circle(surf, col, (sx + r, sy - r // 2), r)
            pygame.draw.polygon(surf, col, [(sx - s, sy), (sx + s, sy), (sx, sy + s + 1)])
            pygame.draw.circle(surf, hl, (sx - r - 1, sy - r // 2 - 1), 1)
        elif p.get("streak"):
            ex = sx - int(p["vx"] * 2.4)
            ey = sy - int(p["vy"] * 2.4)
            col = tuple(int(c * ratio) for c in p["col"])
            pygame.draw.line(surf, col, (sx, sy), (ex, ey), max(1, p["sz"] // 2))
        else:
            r = max(1, int(p["sz"] * (0.4 + 0.6 * ratio)))
            if ratio > 0.75:
                pygame.draw.circle(surf, p["col"], (sx, sy), r)
            else:
                s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(s, (*p["col"], int(255 * ratio)), (r, r), r)
                surf.blit(s, (sx - r, sy - r))

    for sh in debris_shards:
        sx = int(sh["x"]) - icx
        sy = int(sh["y"])
        if sx < -30 or sx > WIDTH + 30 or sy < -30 or sy > HEIGHT + 30:
            continue
        ratio = max(0.0, min(1.0, sh["life"] / sh["ml"]))
        sz = sh["sz"] * (0.45 + 0.55 * ratio)
        r0 = sh["rot"]
        pts = [
            (sx + int(math.cos(r0) * sz), sy + int(math.sin(r0) * sz)),
            (sx + int(math.cos(r0 + 1.55) * sz * 0.55), sy + int(math.sin(r0 + 1.55) * sz * 0.55)),
            (sx + int(math.cos(r0 + math.pi) * sz), sy + int(math.sin(r0 + math.pi) * sz)),
            (sx + int(math.cos(r0 + 4.7) * sz * 0.55), sy + int(math.sin(r0 + 4.7) * sz * 0.55)),
        ]
        col = tuple(int(c * ratio) for c in sh["col"])
        edge = tuple(int(c * ratio) for c in C_WHITE)
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, edge, pts, 1)


# ── Unified Razor-Sharp Procedural Crescent Blade Ribbons ───────────────────
def spawn_blade_trail(x, y, facing_r, style="slash_1", life=12.0, radius_override=None):
    """Spawn a single crisp tapered crescent blade ribbon (replaces double PNG+ribbon clutter)."""
    if len(blade_trails) >= 20:
        blade_trails.pop(0)

    # Normalize legacy stance names cleanly to the unified moveset
    aliases = {
        "reaper_1": "slash_1",
        "reaper_2": "slash_2",
        "reaper_3": "finisher",
        "executioner": "finisher",
        "switch_to_exec": "cleave",
        "switch_to_reaper": "slash_2",
    }
    st = aliases.get(style, style)
    bm = gs.blood_moon_timer > 0
    is_heavy = st in ("finisher", "cleave", "deathblow", "ult", "aetheria_gold")

    presets = {
        "slash_1":       (84.0,  19.0, -1.35,  1.15, C_DKRED, C_BLOOD if bm else C_CRIMSON, C_WHITE, 11.0, False),
        "slash_2":       (90.0,  21.0,  1.25, -1.35, C_DKRED, C_RED,                        C_WHITE, 12.0, False),
        "finisher":      (124.0, 29.0, -1.65,  1.30, C_BLOOD, C_GOLD if not bm else C_RED,  C_WHITE, 16.0, True),
        "cleave":        (136.0, 32.0, -1.75,  1.35, C_VOID,  C_PURPLE,                     C_CYAN,  17.0, True),
        "deathblow":     (148.0, 34.0, -1.85,  1.45, C_DKRED, C_RED,                        C_GOLD,  18.0, True),
        "ult":           (240.0, 48.0, -2.10,  1.75, C_DKRED, C_CRIMSON,                    C_GOLD,  22.0, True),
        # Enemy / Boss hitbox-locked attack arcs
        "enemy_gold":    (68.0,  14.0, -1.25,  1.10, (90, 50, 12), C_ORANGE, C_GOLD,  10.0, False),
        "enemy_crimson": (82.0,  18.0, -1.40,  1.15, C_DKRED,      C_RED,    C_WHITE, 12.0, False),
        "vaelor_teal":   (104.0, 22.0, -1.55,  1.25, (14, 58, 62), C_TEAL,   C_GOLD,  13.0, True),
        "vaelor_ember":  (110.0, 24.0,  1.35, -1.45, C_BLOOD,      C_ORANGE, C_HOLY,  14.0, True),
        "aetheria_gold": (146.0, 30.0, -1.65,  1.35, C_BLOOD,      C_GOLD,   C_WHITE, 15.0, True),
    }
    rad, thick, a0, a1, c_out, c_mid, c_core, def_life, ripple = presets.get(
        st, (84.0, 19.0, -1.35, 1.15, C_DKRED, C_RED, C_WHITE, 12.0, False)
    )
    if radius_override is not None:
        rad = float(radius_override)
    dur = max(float(life), def_life)

    blade_trails.append({
        "x": float(x),
        "y": float(y),
        "facing_r": bool(facing_r),
        "style": st,
        "is_heavy": is_heavy,
        "ripple": ripple,
        "radius": rad,
        "thickness": thick,
        "start_a": a0,
        "end_a": a1,
        "outer_col": c_out,
        "mid_col": c_mid,
        "core_col": c_core,
        "life": dur,
        "ml": dur,
    })


def update_blade_trails(dt):
    for bt in blade_trails:
        bt["life"] -= dt
    blade_trails[:] = [bt for bt in blade_trails if bt["life"] > 0]


def _build_crescent_poly(cx, cy, radius, thickness, a0, a1, flip_x, steps=16):
    outer_pts = []
    inner_pts = []
    for i in range(steps + 1):
        t = i / steps
        ang = a0 + (a1 - a0) * t
        # Asymmetric blade taper: sharp trailing tail, thick sweeping belly near leading edge
        taper = (math.sin(t * math.pi) ** 0.65) * (0.45 + 0.55 * t)
        dx = math.cos(ang)
        dy = math.sin(ang)
        if flip_x:
            dx = -dx
        r_out = radius + thickness * 0.22 * taper
        r_in = max(6.0, radius - thickness * taper)
        outer_pts.append((cx + dx * r_out, cy + dy * r_out))
        inner_pts.append((cx + dx * r_in, cy + dy * r_in))
    return outer_pts + list(reversed(inner_pts))


def draw_blade_trails(surf, cx):
    icx = int(cx)
    for bt in blade_trails:
        sx = int(bt["x"]) - icx
        sy = int(bt["y"])
        rad = bt["radius"]
        if sx + rad + 60 < 0 or sx - rad - 60 > WIDTH:
            continue
        ratio = max(0.0, min(1.0, bt["life"] / bt["ml"]))
        prog = 1.0 - ratio
        sweep_end = bt["start_a"] + (bt["end_a"] - bt["start_a"]) * min(1.0, prog * 2.8 + 0.32)
        sweep_start = bt["start_a"] + (bt["end_a"] - bt["start_a"]) * max(0.0, (prog - 0.30) * 1.25)
        if abs(sweep_end - sweep_start) < 0.08:
            continue

        pad = int(rad + bt["thickness"] + 34)
        sz = pad * 2
        layer = pygame.Surface((sz, sz), pygame.SRCALPHA)
        flip_x = not bt["facing_r"]
        exp_r = rad + prog * (14.0 if bt["is_heavy"] else 6.0)

        # Dark crimson/void shadow under-ribbon for crisp silhouette contrast
        poly_outer = _build_crescent_poly(pad, pad, exp_r, bt["thickness"] * 1.32 * ratio, sweep_start, sweep_end, flip_x)
        pygame.draw.polygon(layer, (*bt["outer_col"], int(165 * ratio)), poly_outer)

        # Vivid primary energy sweep
        poly_mid = _build_crescent_poly(pad, pad, exp_r + 2.0, bt["thickness"] * 0.78 * ratio, sweep_start, sweep_end, flip_x)
        pygame.draw.polygon(layer, (*bt["mid_col"], int(235 * ratio)), poly_mid)

        # Razor-sharp white-hot leading steel edge
        poly_core = _build_crescent_poly(pad, pad, exp_r + 4.0, max(2.2, bt["thickness"] * 0.24 * ratio), sweep_start, sweep_end, flip_x)
        pygame.draw.polygon(layer, (*bt["core_col"], int(250 * ratio)), poly_core)

        # Secondary shockwave ripple on heavy finishers / boss cleaves
        if bt["ripple"]:
            poly_shock = _build_crescent_poly(pad, pad, exp_r + 12.0 + prog * 16.0, max(2.0, 5.5 * ratio), sweep_start, sweep_end, flip_x)
            pygame.draw.polygon(layer, (*bt["core_col"], int(125 * ratio)), poly_shock)

        surf.blit(layer, (sx - pad, sy - pad))


def spawn_parry_vfx(x, y, facing_r):
    cx = x + (34 if facing_r else -34)
    cy = y
    parry_rings.append({"x": cx, "y": cy, "r": 8, "max_r": 88, "life": 20.0, "ml": 20.0, "col": C_CYAN})
    parry_rings.append({"x": cx, "y": cy, "r": 4, "max_r": 60, "life": 15.0, "ml": 15.0, "col": C_WHITE})
    parry_rings.append({"x": cx, "y": cy, "r": 2, "max_r": 44, "life": 12.0, "ml": 12.0, "col": C_GOLD})
    for _ in range(18):
        ang = (0.0 if facing_r else math.pi) + random.uniform(-math.pi * 0.65, math.pi * 0.65)
        spd = random.uniform(4.5, 11.5)
        parry_sparks.append({
            "x": float(cx), "y": float(cy),
            "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd - 1.5,
            "g": 0.45, "life": float(random.randint(10, 22)), "ml": 22.0,
            "col": random.choice([C_CYAN, C_WHITE, C_GOLD, C_SILVER]),
            "sz": random.randint(2, 5),
        })


def update_parry_vfx(dt):
    for s in parry_sparks:
        s["x"] += s["vx"] * dt
        s["y"] += s["vy"] * dt
        s["vy"] += s["g"] * dt
        s["life"] -= dt
    parry_sparks[:] = [s for s in parry_sparks if s["life"] > 0]
    for r in parry_rings:
        r["r"] = r["max_r"] * (1.0 - r["life"] / r["ml"])
        r["life"] -= dt
    parry_rings[:] = [r for r in parry_rings if r["life"] > 0]


def draw_parry_vfx(surf, cx):
    icx = int(cx)
    for s in parry_sparks:
        sx, sy = int(s["x"]) - icx, int(s["y"])
        ratio = max(0.0, s["life"] / s["ml"])
        ex, ey = sx - int(s["vx"] * 1.8), sy - int(s["vy"] * 1.8)
        pygame.draw.line(surf, s["col"], (sx, sy), (ex, ey), max(1, int(s["sz"] * ratio)))
    for r in parry_rings:
        radius = max(1, int(r["r"]))
        ratio = max(0.0, r["life"] / r["ml"])
        rs = pygame.Surface((radius * 2 + 4, radius * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(rs, (*r["col"], int(210 * ratio)), (radius + 2, radius + 2), radius, max(1, int(3 * ratio)))
        surf.blit(rs, (int(r["x"]) - icx - radius - 2, int(r["y"]) - radius - 2))


def spawn_shockwave(x, y, max_r=180, color=C_PURPLE, secondary=C_CYAN, life=20.0, ground_flat=False):
    if len(shockwaves) >= 24:
        shockwaves.pop(0)
    shockwaves.append({
        "x": float(x), "y": float(y),
        "r": 12.0, "max_r": float(max_r),
        "col": color, "sec": secondary,
        "life": float(life), "ml": float(life),
        "flat": bool(ground_flat),
    })


def update_shockwaves(dt):
    for s in shockwaves:
        s["life"] -= dt
        prog = max(0.0, min(1.0, 1.0 - s["life"] / s["ml"]))
        ease = 1.0 - (1.0 - prog) ** 2
        s["r"] = 12.0 + (s["max_r"] - 12.0) * ease
    shockwaves[:] = [s for s in shockwaves if s["life"] > 0]


def draw_shockwaves(surf, cx):
    icx = int(cx)
    for s in shockwaves:
        sx, sy = int(s["x"]) - icx, int(s["y"])
        r = max(2, int(s["r"]))
        if sx + r < -40 or sx - r > WIDTH + 40:
            continue
        ratio = max(0.0, min(1.0, s["life"] / s["ml"]))
        c_outer = tuple(int(c * ratio) for c in s["col"])
        c_inner = tuple(int(c * ratio) for c in s["sec"])
        c_core = tuple(int(c * ratio) for c in C_WHITE)
        w = max(1, int(5 * ratio))
        if s["flat"]:
            rx = r
            ry = max(6, int(r * 0.22))
            pygame.draw.ellipse(surf, c_outer, (sx - rx, sy - ry, rx * 2, ry * 2), w)
            irx = max(2, int(rx * 0.72))
            iry = max(4, int(ry * 0.72))
            pygame.draw.ellipse(surf, c_inner, (sx - irx, sy - iry, irx * 2, iry * 2), max(1, w - 1))
            ripple_y = sy - int((1.0 - ratio) * 28)
            crx = max(2, int(rx * 0.55))
            cry = max(4, int(ry * 0.85))
            pygame.draw.ellipse(surf, c_core, (sx - crx, ripple_y - cry, crx * 2, cry * 2), 1)
        else:
            pygame.draw.circle(surf, c_outer, (sx, sy), r, w)
            pygame.draw.circle(surf, c_inner, (sx, sy), max(2, int(r * 0.72)), max(1, w - 1))


def draw_weapon_glint(surf, sx, sy, prog, color=C_GOLD, unblockable=False):
    """Draw a crisp 4-point telegraph flare (Gold = Parryable; Crimson + ! = Unblockable)."""
    p = max(0.0, min(1.0, prog))
    intensity = math.sin(p * math.pi)
    if 0.6 <= p <= 0.94:
        intensity = min(1.30, intensity + 0.45 * math.sin(((p - 0.6) / 0.34) * math.pi))
    if intensity <= 0.05:
        return
    col = C_CRIMSON if unblockable else color
    assets.draw_glow(surf, col, sx, sy, int(22 + 30 * intensity), int(85 * intensity))
    long_r = int(14 + 34 * intensity)
    short_r = max(2, int(4 + 4 * intensity))
    star_pts = [
        (sx, sy - long_r), (sx + short_r, sy - short_r),
        (sx + long_r, sy), (sx + short_r, sy + short_r),
        (sx, sy + long_r), (sx - short_r, sy + short_r),
        (sx - long_r, sy), (sx - short_r, sy - short_r),
    ]
    pygame.draw.polygon(surf, col, star_pts)
    diag_r = int(long_r * 0.55)
    pygame.draw.line(surf, col, (sx - diag_r, sy - diag_r), (sx + diag_r, sy + diag_r), 2)
    pygame.draw.line(surf, col, (sx - diag_r, sy + diag_r), (sx + diag_r, sy - diag_r), 2)
    core_r = max(2, int(long_r * 0.32))
    core_w = max(1, short_r // 2 + 1)
    pygame.draw.polygon(surf, C_WHITE, [(sx, sy - core_r), (sx + core_w, sy), (sx, sy + core_r), (sx - core_w, sy)])
    pygame.draw.polygon(surf, C_WHITE, [(sx - core_r, sy), (sx, sy - core_w), (sx + core_r, sy), (sx, sy + core_w)])

    if unblockable:
        uy = sy - long_r - 14
        pygame.draw.polygon(surf, C_CRIMSON, [(sx, uy - 12), (sx + 10, uy), (sx, uy + 12), (sx - 10, uy)])
        pygame.draw.polygon(surf, C_GOLD, [(sx, uy - 12), (sx + 10, uy), (sx, uy + 12), (sx - 10, uy)], 2)
        ex = assets.F_SM.render("!", True, C_WHITE)
        surf.blit(ex, (sx - ex.get_width() // 2, uy - ex.get_height() // 2))


def spawn_dmg_number(x, y, amount, color=None, crit=False):
    dmg_numbers.append({
        "x": float(x) + random.uniform(-12, 12),
        "y": float(y),
        "vx": random.uniform(-0.45, 0.45),
        "vy": (-3.1 if crit else -2.4) - random.uniform(0, 0.9),
        "life": 42.0 if crit else 36.0,
        "ml": 42.0 if crit else 36.0,
        "text": str(amount),
        "col": color or (C_GOLD if crit else C_WHITE),
        "crit": bool(crit),
    })


def update_dmg_numbers(dt):
    for d in dmg_numbers:
        d["x"] += d.get("vx", 0.0) * dt
        d["y"] += d["vy"] * dt
        d["vy"] = min(d["vy"] + 0.08 * dt, 0)
        d["life"] -= dt
    dmg_numbers[:] = [d for d in dmg_numbers if d["life"] > 0]


def draw_dmg_numbers(surf, cx):
    icx = int(cx)
    for d in dmg_numbers:
        ratio = max(0.0, min(1.0, d["life"] / d["ml"]))
        a = int(255 * min(1.0, ratio * 1.4))
        if a <= 0:
            continue
        font = assets.F_MED if d["crit"] else assets.F_SM
        shadow = font.render(d["text"], True, (10, 6, 16))
        t = font.render(d["text"], True, d["col"])
        if d["crit"] and ratio > 0.78:
            pop = 1.0 + 0.25 * ((ratio - 0.78) / 0.22)
            nw = max(1, int(t.get_width() * pop))
            nh = max(1, int(t.get_height() * pop))
            shadow = pygame.transform.scale(shadow, (nw, nh))
            t = pygame.transform.scale(t, (nw, nh))
        shadow.set_alpha(a)
        t.set_alpha(a)
        tx = int(d["x"]) - icx - t.get_width() // 2
        ty = int(d["y"]) - t.get_height() // 2
        surf.blit(shadow, (tx + 2, ty + 2))
        surf.blit(t, (tx, ty))


def draw_offscreen_threats(surf, cx, cy=None):
    """Draw pulsing 1:1 edge-of-screen arrows whenever off-camera enemy projectiles approach the player."""
    if not gs.player or not gs.player.alive:
        return

    proj_lists = [e.projs for e in gs.enemies if e.alive and hasattr(e, "projs")]
    if gs.boss_obj:
        if hasattr(gs.boss_obj, "projs"):
            proj_lists.append(gs.boss_obj.projs)
        if hasattr(gs.boss_obj, "adds"):
            for add in gs.boss_obj.adds:
                if add.alive and hasattr(add, "projs"):
                    proj_lists.append(add.projs)

    ticks = pygame.time.get_ticks()
    for plist in proj_lists:
        for p in plist:
            if not getattr(p, "alive", False) or getattr(p, "parried", False):
                continue
            sx, sy = gs.world_to_screen(p.pos.x, p.pos.y, cx, cy)
            vx = p.vel.x

            side = None
            dist_off = 0.0
            if sx < -14 and vx > 0.25:
                side = "left"
                dist_off = -sx
            elif sx > WIDTH + 14 and vx < -0.25:
                side = "right"
                dist_off = sx - WIDTH
            else:
                continue

            if dist_off > 1600:
                continue

            urgency = max(0.0, min(1.0, 1.0 - (dist_off / 1600.0)))
            pulse = 0.55 + 0.45 * math.sin(ticks * (0.012 + 0.014 * urgency))
            ay = int(max(110, min(HEIGHT - 125, sy)))
            col = C_RED if urgency > 0.55 else C_GOLD
            r_glow = int(26 + 18 * urgency)

            if side == "left":
                ax = 34
                pts = [(ax - 15, ay), (ax + 7, ay - 13), (ax + 2, ay), (ax + 7, ay + 13)]
                pip_x = ax + 16
            else:
                ax = WIDTH - 34
                pts = [(ax + 15, ay), (ax - 7, ay - 13), (ax - 2, ay), (ax - 7, ay + 13)]
                pip_x = ax - 16

            assets.draw_glow(surf, col, ax, ay, r_glow, int(75 * pulse))
            pygame.draw.polygon(surf, col, pts)
            pygame.draw.polygon(surf, C_WHITE, pts, 2)
            pygame.draw.circle(surf, C_WHITE if pulse > 0.7 else C_GOLD, (pip_x, ay), 3)


class Afterimage:
    def __init__(self, img, x, y, tint=None, alpha=145, decay=20):
        self.img = img.copy()
        if tint is not None:
            self.img.fill((*tint, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.x = x
        self.y = y
        self.a = int(alpha)
        self.decay = int(decay)
        self.alive = True

    def update(self):
        self.a -= self.decay
        self.alive = self.a > 0

    def draw(self, surf, cx):
        if not self.alive:
            return
        self.img.set_alpha(max(0, self.a))
        surf.blit(self.img, (self.x - int(cx), self.y))


class VoidTear:
    def __init__(self, x, y, color=None):
        self.x = x
        self.y = y
        self.col = color or C_PURPLE
        self.life = 35.0
        self.ml = 35.0
        self.alive = True

    def update(self, dt):
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cx):
        if not self.alive:
            return
        t = self.life / self.ml
        r = max(1, int(28 * t))
        a = int(210 * t)
        sx, sy = int(self.x - cx), int(self.y)
        s = pygame.Surface((r * 2 + 8, r * 4 + 8), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (*self.col, a), (0, 0, r * 2 + 8, r * 4 + 8))
        pygame.draw.ellipse(s, (*C_WHITE, min(255, a + 50)), (r // 2, r, r + 8, r * 2 + 8), 2)
        surf.blit(s, (sx - r - 4, sy - r * 2 - 4))


class AbyssalTear:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.life = 170.0
        self.max_life = 170.0
        self.radius = 320
        self.damage_timer = 0.0
        self.alive = True
        self.phase = 0.0

    def update(self, dt):
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return
        self.phase += 0.05 * dt
        self.damage_timer -= dt

        targets = gs.all_combat_targets()
        hit_any = False
        chain_mult = 1.35 if gs.run_has("executioners_chain") else 1.0
        fin_mult = gs.forge_finisher_mult()
        for e in targets:
            dx = self.x - e.rect.centerx
            dy = self.y - e.rect.centery
            dist = math.hypot(dx, dy)
            if 10 < dist < self.radius and getattr(e, "kb_resist", 1.0) > 0:
                pull_force = ((self.radius - dist) / self.radius) * 5.2 * getattr(e, "kb_resist", 1.0) * dt
                e.pos.x += (dx / dist) * pull_force
                e.rect.x = int(e.pos.x)
            if dist < 76 and self.damage_timer <= 0:
                dmg = max(1, int(round((5 + gs.run_atk_bonus()) * gs.run_dmg_mult() * chain_mult * fin_mult)))
                e.take_damage(dmg, self.x, unblockable=True, posture=POSTURE_DMG["bolt"] * 1.2, dmg_color=C_PURPLE)
                spawn_particles(e.rect.centerx, e.rect.centery, 4, [C_VOID, C_PURPLE, C_WHITE], speed=5, streak=True)
                hit_any = True

        if hit_any:
            self.damage_timer = 16.0
            audio.play("hit", 0.3)

    def draw(self, surf, cx):
        if not self.alive:
            return
        sx, sy = int(self.x - cx), int(self.y)
        scale = min(1.0, self.life / 20.0) if self.life < 20 else min(1.0, (self.max_life - self.life) / 20.0)
        tear_img = assets.VOID_TEAR_IMG or assets.RIFT_IMG
        if tear_img:
            w = max(1, int(tear_img.get_width() * scale))
            h = max(1, int(tear_img.get_height() * scale))
            scaled = pygame.transform.scale(tear_img, (w, h))
            surf.blit(scaled, (sx - w // 2, sy - h // 2))
        else:
            r = int(50 * scale)
            if r > 0:
                pygame.draw.circle(surf, (15, 0, 30), (sx, sy), r)
                pygame.draw.circle(surf, C_PURPLE, (sx, sy), r, max(1, r // 5))
                pygame.draw.circle(surf, C_CYAN, (sx, sy), r // 2, 1)


class EssenceMote:
    def __init__(self):
        self.reset()

    def reset(self):
        biome = gs.get_biome()
        self.style = biome.get("mote_style", "rune_mote")
        self.col = random.choice(biome.get("mote_cols", [C_PURPLE, C_CYAN, C_RUNEGLOW]))
        self.x = random.uniform(0, max(WIDTH, gs.floor_w))
        self.y = random.uniform(60, max(120, gs.get_ground_y(self.x) - 20))
        self.phase = random.uniform(0, math.pi * 2)
        if self.style == "ember":
            self.vx = random.uniform(-0.35, 0.55)
            self.vy = random.uniform(-0.95, -0.35)
            self.r = random.randint(2, 4)
        elif self.style == "starlight":
            self.vx = random.uniform(-0.12, 0.12)
            self.vy = random.uniform(-0.45, -0.12)
            self.r = random.randint(2, 5)
        elif self.style == "golden_ash":
            self.vx = random.uniform(-0.65, -0.18)
            self.vy = random.uniform(-0.15, 0.28)
            self.r = random.randint(2, 4)
        else:
            self.vx = random.uniform(-0.18, 0.18)
            self.vy = random.uniform(-0.25, -0.06)
            self.r = random.randint(1, 4)
        self.life = self.ml = float(random.randint(180, 580))

    def update(self, dt):
        self.phase += 0.05 * dt
        sway = math.sin(self.phase) * (0.28 if self.style in ("ember", "golden_ash") else 0.12)
        self.x += (self.vx + sway) * dt
        self.y += self.vy * dt
        self.life -= dt
        if self.life <= 0 or self.y < 10 or self.y > gs.get_ground_y(self.x):
            self.reset()

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if -20 <= sx <= WIDTH + 20:
            ratio = max(0.0, min(1.0, self.life / self.ml))
            fade = min(1.0, ratio * 2.2) * (0.65 + 0.35 * math.sin(self.phase * 1.4))
            c = tuple(max(0, min(255, int(ch * fade))) for ch in self.col)
            if self.style == "starlight":
                r = max(2, self.r)
                pts = [(sx, sy - r), (sx + r, sy), (sx, sy + r), (sx - r, sy)]
                pygame.draw.polygon(surf, c, pts)
                if fade > 0.55:
                    pygame.draw.circle(surf, C_WHITE, (sx, sy), 1)
            elif self.style == "ember":
                pygame.draw.circle(surf, c, (sx, sy), self.r)
                if fade > 0.5:
                    pygame.draw.circle(surf, C_GOLD, (sx, sy), max(1, self.r // 2))
            elif self.style == "golden_ash":
                pygame.draw.ellipse(surf, c, (sx - self.r, sy - 1, self.r * 2, 3))
            else:
                pygame.draw.circle(surf, c, (sx, sy), self.r)


def init_motes(count=90):
    motes[:] = [EssenceMote() for _ in range(count)]


def refresh_motes_for_biome():
    for m in motes:
        m.reset()


# ── Persistent Combat Decals (Ground-only, pre-baked stamps, capped at 40) ──
def _bake_decal_stamp(kind, width):
    if kind == "scorch":
        w = int(width or random.randint(68, 88))
        h = max(16, int(w * 0.28))
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (8, 5, 12, 185), (0, 0, w, h))
        pygame.draw.ellipse(s, (26, 12, 18, 170), (w // 8, h // 6, w * 3 // 4, h * 2 // 3))
        pygame.draw.arc(s, (*C_ORANGE, 145), (w // 5, h // 4, w * 3 // 5, h // 2), 0.2, 2.8, 2)
        pygame.draw.arc(s, (*C_GOLD, 110), (w // 4, h // 3, w // 2, h // 3), 3.3, 5.9, 1)
        return s

    if kind == "void_ink":
        w = int(width or random.randint(52, 82))
        h = max(12, int(w * 0.24))
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (10, 4, 22, 195), (4, 2, w - 8, h - 4))
        pygame.draw.ellipse(s, (*C_PURPLE, 110), (w // 5, h // 4, w * 3 // 5, h // 2))
        for _ in range(5):
            dx = random.randint(4, max(5, w - 6))
            dy = random.randint(2, max(3, h - 4))
            pygame.draw.circle(s, (*C_RUNEGLOW, 175), (dx, dy), random.randint(1, 3))
        return s

    if kind == "execution":
        w = int(width or random.randint(84, 114))
        h = max(18, int(w * 0.24))
        s = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (*C_DKRED, 210), (6, 2, w - 12, h - 4))
        pygame.draw.ellipse(s, (14, 4, 24, 170), (w // 4, h // 5, w // 2, h * 3 // 5))
        pygame.draw.ellipse(s, (*C_BLOOD, 195), (w // 6, h // 3, w * 2 // 3, h // 3))
        for _ in range(8):
            dx = random.randint(2, max(4, w - 4))
            dy = random.randint(2, max(4, h - 4))
            col = C_RED if random.random() < 0.7 else C_PURPLE
            pygame.draw.circle(s, (*col, 190), (dx, dy), random.randint(1, 3))
        return s

    w = int(width or random.randint(48, 76))
    h = max(12, int(w * 0.24))
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(s, (*C_DKRED, 200), (4, 2, w - 8, h - 4))
    pygame.draw.ellipse(s, (*C_BLOOD, 185), (w // 5, h // 4, w * 3 // 5, h // 2))
    for _ in range(5):
        dx = random.randint(3, max(5, w - 4))
        dy = random.randint(2, max(4, h - 4))
        pygame.draw.circle(s, (*C_RED, 175), (dx, dy), random.randint(1, 3))
    return s


def spawn_decal(x, kind="blood", width=None, y=None):
    while len(decals) >= MAX_DECALS:
        decals.pop(0)
    stamp = _bake_decal_stamp(kind, width)
    decals.append({
        "x": float(x),
        "y": float(gs.get_ground_y(x) if y is None else y),
        "kind": kind,
        "stamp": stamp,
        "life": DECAL_LIFE,
        "ml": DECAL_LIFE,
    })


def update_decals(dt):
    for d in decals:
        d["life"] -= dt
    decals[:] = [d for d in decals if d["life"] > 0]


def draw_decals(surf, cx):
    icx = int(cx)
    for d in decals:
        sx = int(d["x"]) - icx
        stamp = d["stamp"]
        hw = stamp.get_width() // 2
        if sx + hw < -20 or sx - hw > WIDTH + 20:
            continue
        ratio = max(0.0, min(1.0, d["life"] / d["ml"]))
        a = int(230 * (ratio ** 0.7))
        if a <= 0:
            continue
        stamp.set_alpha(a)
        surf.blit(stamp, (sx - hw, int(d["y"]) - stamp.get_height() // 2 + 4))


# ── Atmospheric Ground Mist & Foreground Parallax ────────────────────────────
_MIST_SURFS = {}
_FG_SURFS = {}


def _ensure_atmosphere(biome_id):
    b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
    if biome_id not in _MIST_SURFS:
        mw, mh = 1920, 130
        mist = pygame.Surface((mw, mh), pygame.SRCALPHA)
        rng = random.Random(99 + sum(ord(ch) for ch in biome_id))
        mist_cols = b["mist_cols"]
        for _ in range(55):
            bx = rng.randint(0, mw)
            by = rng.randint(30, mh - 10)
            rx = rng.randint(120, 280)
            ry = rng.randint(24, 55)
            col = rng.choice(mist_cols)
            pygame.draw.ellipse(mist, col, (bx - rx, by - ry, rx * 2, ry * 2))
            if bx + rx > mw:
                pygame.draw.ellipse(mist, col, (bx - mw - rx, by - ry, rx * 2, ry * 2))
        _MIST_SURFS[biome_id] = mist
    if biome_id not in _FG_SURFS:
        fw = 3840
        fg = pygame.Surface((fw, HEIGHT), pygame.SRCALPHA)
        rng = random.Random(101 + sum(ord(ch) for ch in biome_id))
        fg_col = b["fg_col"]
        fg_rim = b["fg_rim"]
        for x in range(300, fw, 950):
            pw = rng.randint(48, 76)
            pygame.draw.rect(fg, fg_col, (x, 0, pw, HEIGHT))
            pygame.draw.rect(fg, fg_rim, (x, 0, 5, HEIGHT))
            cx_ch = x + pw + rng.randint(140, 280)
            ch_len = rng.randint(140, 260)
            for ly in range(0, ch_len, 16):
                pygame.draw.ellipse(fg, (fg_col[0] + 4, fg_col[1] + 3, fg_col[2] + 6, 150), (cx_ch, ly, 8, 14), 2)
        _FG_SURFS[biome_id] = fg


def draw_ground_mist(surf, cam_x, ticks_ms):
    biome_id = gs.current_biome
    _ensure_atmosphere(biome_id)
    mist = _MIST_SURFS[biome_id]
    w = mist.get_width()
    # Two overlapping drifting low-fog strata for rich Blasphemous atmosphere
    ox1 = int(cam_x * 0.65 + ticks_ms * 0.016) % w
    y1 = GROUND_Y - mist.get_height() + 24
    surf.blit(mist, (-ox1, y1))
    if -ox1 + w < WIDTH:
        surf.blit(mist, (-ox1 + w, y1))

    ox2 = int(cam_x * 0.85 - ticks_ms * 0.011) % w
    y2 = GROUND_Y - mist.get_height() + 48
    surf.blit(mist, (-ox2, y2))
    if -ox2 + w < WIDTH:
        surf.blit(mist, (-ox2 + w, y2))


def draw_foreground_parallax(surf, cam_x):
    biome_id = gs.current_biome
    _ensure_atmosphere(biome_id)
    fg = _FG_SURFS[biome_id]
    w = fg.get_width()
    ox = int(cam_x * 1.28) % w
    surf.blit(fg, (-ox, 0))
    if -ox + w < WIDTH:
        surf.blit(fg, (-ox + w, 0))