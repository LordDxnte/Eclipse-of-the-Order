"""World pickups, pixel-art Breakable Props, Vow Shrines, 20% Max HP Blood Altars, Friendly-Fire Hazards & Sanctum Portals."""
import math
import random
import pygame
from config import (
    WIDTH, GROUND_Y, RELIC_DEFS, TRINKET_DEFS, TALISMAN_DEFS,
    LORE_FRAGMENTS_BY_ID, BIOME_DEFS, HAZARD_DEFS, BREAKABLE_DEFS,
    FLOOR_CURSES, ENEMY_DAMAGE_TABLE,
    BLOOD_ALTAR_MAX_HP_PCT, BLOOD_ALTAR_HP_COST, BLOOD_ALTAR_ESSENCE_REWARD,
    C_CYAN, C_TEAL, C_WHITE, C_GOLD, C_TARNISH, C_YELLOW, C_RED, C_CRIMSON,
    C_DKRED, C_PURPLE, C_RUNEGLOW, C_STONE, C_STONE2, C_GREY, C_HOLY,
    C_BLOOD, C_PARCH, C_PARCH2, C_SEPIA, C_ORANGE, C_SILVER, C_PLAGUE,
)
from assets import assets, glow
from audio import audio
from state import gs
from input_handler import get_action_prompt
from vfx import (
    spawn_particles, spawn_heart_particles, spawn_dmg_number,
    spawn_shockwave, spawn_debris,
)


def _interact_label():
    return get_action_prompt("interact")


def _draw_contact_shadow(surf, sx, base_y, rx, ry=6, alpha=138):
    """Draw a subtle elliptical contact shadow grounding a prop firmly onto flagstones."""
    w = max(8, int(rx * 2))
    h = max(4, int(ry * 2))
    sh = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (5, 3, 12, int(alpha)), (0, 0, w, h))
    surf.blit(sh, (int(sx) - rx, int(base_y) - ry + 2))


def _draw_prompt_pill(surf, text, color, cx, y, subtext=None, sub_col=None):
    """Crisp readable dark-obsidian pill behind world [E] prompts so backgrounds never wash them out."""
    lbl = assets.F_SM.render(text, True, color)
    sub = assets.F_TINY.render(subtext, True, sub_col or color) if subtext else None
    pw = max(lbl.get_width(), sub.get_width() if sub else 0) + 22
    ph = lbl.get_height() + (sub.get_height() + 4 if sub else 0) + 10
    rx = int(cx - pw // 2)
    ry = int(y)
    pill = pygame.Surface((pw, ph), pygame.SRCALPHA)
    pygame.draw.rect(pill, (9, 6, 16, 212), (0, 0, pw, ph), border_radius=5)
    pygame.draw.rect(pill, (*color[:3], 185), (0, 0, pw, ph), 1, border_radius=5)
    surf.blit(pill, (rx, ry))
    surf.blit(lbl, (int(cx - lbl.get_width() // 2), ry + 5))
    if sub is not None:
        surf.blit(sub, (int(cx - sub.get_width() // 2), ry + 5 + lbl.get_height() + 2))


class EssenceDrop:
    def __init__(self, x, y, amount=1):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(random.uniform(-2.5, 2.5), random.uniform(-4.0, -1.5))
        self.life = 520.0
        self.amount = amount
        self.collected = False
        self.phase = random.uniform(0, math.pi * 2)

    def update(self, pl, dt):
        if self.collected:
            return
        self.life -= dt
        self.phase += 0.08 * dt
        gy_e = gs.get_ground_y(self.pos.x)
        if self.pos.y < gy_e - 20:
            self.vel.y += 0.18 * dt
        else:
            self.pos.y = gy_e - 20
            self.vel.x *= 0.82
            self.vel.y = 0
        self.pos += self.vel * dt
        if pl and pl.alive:
            dx = pl.rect.centerx - self.pos.x
            dy = pl.rect.centery - self.pos.y
            d = max(1.0, math.hypot(dx, dy))
            if d < 155:
                self.vel += pygame.Vector2(dx / d, dy / d) * 1.7 * dt
            if d < 26:
                self.collected = True
                gained = max(1, int(round(self.amount * gs.run_essence_mult())))
                gs.meta["divine_essence"] += gained
                spawn_particles(self.pos.x, self.pos.y, 4, [C_CYAN, C_WHITE], speed=3, sz=(2, 4), life=(8, 16))

    def draw(self, surf, cx):
        if self.collected or self.life <= 0:
            return
        sx, sy = int(self.pos.x - cx), int(self.pos.y) + int(math.sin(self.phase) * 4)
        if sx < -40 or sx > WIDTH + 40:
            return
        if assets.ESSENCE_IMG:
            surf.blit(assets.ESSENCE_IMG, (sx - assets.ESSENCE_IMG.get_width() // 2, sy - assets.ESSENCE_IMG.get_height() // 2))
        else:
            gsurf = pygame.Surface((14, 14), pygame.SRCALPHA)
            pygame.draw.circle(gsurf, (*C_CYAN, 90), (7, 7), 7)
            surf.blit(gsurf, (sx - 7, sy - 7))
            pygame.draw.circle(surf, C_WHITE, (sx, sy), 3)
            pygame.draw.circle(surf, C_CYAN, (sx, sy), 3, 1)


class SoulOrb:
    """Small +10 HP healing soul mote dropped from shattered dungeon urns, crates & bone piles."""
    def __init__(self, x, y, heal_amount=10):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(random.uniform(-2.0, 2.0), random.uniform(-4.5, -2.0))
        self.heal_amount = int(round(heal_amount * gs.forge_orb_heal_mult()))
        self.life = 540.0
        self.collected = False
        self.phase = random.uniform(0, math.pi * 2)

    def update(self, pl, dt):
        if self.collected:
            return
        self.life -= dt
        self.phase += 0.10 * dt
        gy_s = gs.get_ground_y(self.pos.x)
        if self.pos.y < gy_s - 22:
            self.vel.y += 0.18 * dt
        else:
            self.pos.y = gy_s - 22
            self.vel.x *= 0.80
            self.vel.y = 0
        self.pos += self.vel * dt
        if pl and pl.alive:
            dx = pl.rect.centerx - self.pos.x
            dy = pl.rect.centery - self.pos.y
            d = max(1.0, math.hypot(dx, dy))
            if d < 150:
                self.vel += pygame.Vector2(dx / d, dy / d) * 1.6 * dt
            if d < 28:
                self.collected = True
                healed = pl.heal(self.heal_amount) if hasattr(pl, "heal") else 0
                if healed > 0:
                    spawn_dmg_number(pl.rect.centerx, pl.rect.y - 16, f"+{healed}", C_PLAGUE)
                else:
                    gs.meta["divine_essence"] += 3
                spawn_particles(self.pos.x, self.pos.y, 8, [C_PLAGUE, C_HOLY, C_WHITE], speed=3.5, gravity=-0.06, sz=(2, 4), life=(10, 20))
                audio.play("toast", 0.35)

    def draw(self, surf, cx):
        if self.collected or self.life <= 0:
            return
        sx, sy = int(self.pos.x - cx), int(self.pos.y) + int(math.sin(self.phase) * 4)
        if sx < -40 or sx > WIDTH + 40:
            return
        glow(surf, C_PLAGUE, sx, sy, 22, 45)
        pygame.draw.circle(surf, C_PLAGUE, (sx, sy), 6)
        pygame.draw.circle(surf, C_WHITE, (sx, sy), 3)


class BreakableProp:
    """Smashable dungeon urns, barrels, crates, and bone piles using 16-bit pixel-art sprites."""
    def __init__(self, x, y, kind="urn"):
        self.x = float(x)
        self.y = float(y)
        self.kind = kind if kind in BREAKABLE_DEFS else "urn"
        self.spec = BREAKABLE_DEFS[self.kind]
        self.alive = True
        self.use_barrel = (self.kind == "barrel") or (self.kind == "crate" and random.random() < 0.5)
        w, h = (32, 42) if self.kind == "urn" else ((42, 42) if self.kind in ("crate", "barrel") else (48, 30))
        self.rect = pygame.Rect(int(x) - w // 2, int(y) - h, w, h)

    def shatter(self, source_x=None):
        if not self.alive:
            return
        self.alive = False
        gs.record_breakable_smashed()
        audio.play("breakable", 0.65)
        cols = [self.spec["color"], self.spec["accent"], C_STONE2]
        spawn_debris(self.rect.centerx, self.rect.centery, n=10, colors=cols, speed=5.5, sz=(4, 8), life=(28, 52))
        spawn_particles(self.rect.centerx, self.rect.centery, 8, cols, speed=4.0, gravity=0.18, sz=(2, 4), life=(10, 20))

        e_min, e_max = self.spec["essence"]
        drops = random.randint(e_min, e_max)
        for _ in range(max(1, drops // 2)):
            gs.essence_drops.append(EssenceDrop(self.rect.centerx, self.rect.centery - 6, amount=2))
        if random.random() < self.spec["heal_chance"]:
            gs.soul_orbs.append(SoulOrb(self.rect.centerx, self.rect.centery - 10, heal_amount=10))

    def _get_sprite(self):
        if self.kind == "urn":
            return getattr(assets, "PROP_URN_IMG", None)
        if self.kind in ("crate", "barrel"):
            if self.use_barrel:
                return getattr(assets, "PROP_BARREL_IMG", None) or getattr(assets, "PROP_CRATE_IMG", None)
            return getattr(assets, "PROP_CRATE_IMG", None) or getattr(assets, "PROP_BARREL_IMG", None)
        return getattr(assets, "PROP_BONES_IMG", None)

    def draw(self, surf, cx):
        if not self.alive:
            return
        sx = self.rect.x - int(cx)
        sy = self.rect.y
        if sx + self.rect.w < -60 or sx > WIDTH + 60:
            return

        _draw_contact_shadow(surf, self.rect.centerx - int(cx), self.rect.bottom, max(16, self.rect.w // 2 + 4), ry=5, alpha=125)
        spr = self._get_sprite()
        if spr is not None:
            dx = self.rect.centerx - int(cx) - spr.get_width() // 2
            dy = self.rect.bottom - spr.get_height()
            surf.blit(spr, (dx, dy))
            return

        w, h = self.rect.w, self.rect.h
        col = self.spec["color"]
        acc = self.spec["accent"]

        if self.kind == "urn":
            pygame.draw.ellipse(surf, col, (sx + 2, sy + 10, w - 4, h - 12))
            pygame.draw.ellipse(surf, acc, (sx + 2, sy + 10, w - 4, h - 12), 2)
            pygame.draw.rect(surf, col, (sx + 7, sy + 2, w - 14, 10), border_radius=2)
            pygame.draw.rect(surf, acc, (sx + 5, sy, w - 10, 5), border_radius=2)
            pygame.draw.line(surf, acc, (sx + 6, sy + 24), (sx + w - 7, sy + 24), 2)
        elif self.kind == "crate":
            pygame.draw.rect(surf, col, (sx, sy, w, h), border_radius=3)
            pygame.draw.rect(surf, acc, (sx, sy, w, h), 2, border_radius=3)
            pygame.draw.line(surf, acc, (sx + 3, sy + 3), (sx + w - 4, sy + h - 4), 2)
            pygame.draw.line(surf, acc, (sx + w - 4, sy + 3), (sx + 3, sy + h - 4), 2)
            pygame.draw.rect(surf, C_STONE2, (sx, sy + h // 2 - 2, w, 4))
        else:
            pygame.draw.ellipse(surf, C_STONE2, (sx + 2, sy + 10, w - 4, h - 10))
            pygame.draw.line(surf, col, (sx + 6, sy + h - 6), (sx + w - 8, sy + 12), 4)
            pygame.draw.line(surf, col, (sx + 8, sy + 12), (sx + w - 6, sy + h - 6), 4)
            pygame.draw.circle(surf, col, (sx + w // 2, sy + 9), 8)
            pygame.draw.circle(surf, acc, (sx + w // 2 - 3, sy + 9), 2)
            pygame.draw.circle(surf, acc, (sx + w // 2 + 3, sy + 9), 2)


class RelicPickup:
    def __init__(self, x, y, relic_id):
        self.x = float(x)
        self.y = float(y)
        self.rid = relic_id
        self.data = RELIC_DEFS[relic_id]
        self.phase = random.uniform(0, math.pi * 2)
        self.rect = pygame.Rect(int(x) - 20, int(y) - 20, 40, 40)
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.06 * dt
        if pl and pl.alive and self.rect.colliderect(pl.rect) and pl.can_pickup_relic():
            gs.run["relics"].append(self.rid)
            new_syns = pl.apply_relic(self.rid)
            gs.push_toast(
                self.data["name"].upper(),
                self.data["desc"],
                color=self.data["color"],
                icon_kind="relic",
                icon_id=self.rid,
                tag=f"{self.data.get('rarity', 'common').upper()} RELIC",
            )
            spawn_particles(self.x, self.y, 18, [self.data["color"], C_WHITE], speed=5, sz=(2, 6), life=(10, 26))
            audio.play("relic", 0.7)
            if new_syns:
                spawn_particles(self.x, self.y, 26, [C_GOLD, C_WHITE, C_CYAN], speed=6, streak=True)
                audio.play("levelup", 0.8)
            self.alive = False

    def draw(self, surf, cx):
        if not self.alive:
            return
        sx, sy = int(self.x - cx), int(self.y) + int(math.sin(self.phase) * 6)
        if sx < -80 or sx > WIDTH + 80:
            return
        c = self.data["color"]
        glow(surf, c, sx, sy, 36, 56)
        icon = assets.get_relic_icon(self.rid, size=34, framed=True)
        surf.blit(icon, (sx - icon.get_width() // 2, sy - icon.get_height() // 2))
        mx, my = gs.get_world_mouse_pos()
        near_player = gs.player and abs(gs.player.rect.centerx - self.x) < 110
        if math.hypot(mx - self.x, my - self.y) < 52 or near_player:
            lbl = assets.F_SM.render(self.data["name"], True, c)
            surf.blit(lbl, (sx - lbl.get_width() // 2, sy - 36))


class TreasureChest:
    def __init__(self, x, y, guaranteed_relic=False):
        self.x = float(x)
        self.y = float(y)
        self.phase = 0.0
        self.rect = pygame.Rect(int(x) - 24, int(y) - 28, 48, 56)
        self.alive = True
        self.opened = False
        self.guaranteed_relic = bool(guaranteed_relic)
        self.contents = ("relic", None) if self.guaranteed_relic else self._roll_contents()

    def _roll_contents(self):
        r = random.random()
        relic_thr = min(0.68, 0.38 + gs.forge_relic_drop_bonus())
        if r < relic_thr: return ("relic", None)
        if r < relic_thr + 0.22: return ("essence", random.randint(20, 42))
        if r < relic_thr + 0.40: return ("trinket", random.choice(list(TRINKET_DEFS.keys())))
        return ("hp", 35)

    def update(self, pl, dt):
        self.phase += 0.06 * dt
        if not self.opened and pl and pl.alive and gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            self._open(pl)

    def _open(self, pl):
        self.opened = True
        ctype, cval = self.contents
        spawn_particles(self.x, self.y - 20, 22, [C_GOLD, C_WHITE, C_YELLOW], speed=6, sz=(3, 7))
        if ctype == "relic":
            pool = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
            if pool and pl.can_pickup_relic():
                rid = random.choice(pool)
                gs.run["relic_offered"].append(rid)
                gs.relic_pickups.append(RelicPickup(self.x, self.y - 40, rid))
                gs.announce("TREASURE: RELIC FOUND!", C_GOLD, 140)
            else:
                gs.meta["divine_essence"] += 28
                gs.announce("TREASURE: +28 ESSENCE (RELIC SLOTS FULL)", C_CYAN, 130)
        elif ctype == "essence":
            gained = int(round(cval * gs.run_essence_mult()))
            gs.meta["divine_essence"] += gained
            gs.announce(f"TREASURE: +{gained} ESSENCE", C_CYAN, 130)
        elif ctype == "trinket":
            if gs.player_trinket is None:
                gs.player_trinket = cval
                d = TRINKET_DEFS[cval]
                gs.push_toast(
                    d["name"].upper(),
                    d["desc"],
                    color=d["color"],
                    icon_kind="trinket",
                    icon_id=cval,
                    tag="TRINKET ACQUIRED",
                )
            else:
                gs.meta["divine_essence"] += 18
                gs.announce("TREASURE: +18 ESSENCE (TRINKET SLOT FULL)", C_CYAN, 130)
        elif ctype == "hp":
            healed = pl.heal(cval) if hasattr(pl, "heal") else min(cval, pl.max_hp - pl.hp)
            if not hasattr(pl, "heal"):
                pl.hp += healed
            if healed > 0:
                gs.announce(f"TREASURE: +{healed} HP RESTORED", C_RED, 130)
            else:
                gs.meta["divine_essence"] += 18
                gs.announce("TREASURE: +18 ESSENCE (HP FULL)", C_CYAN, 130)
        gs.run["treasure_rooms_found"] = gs.run.get("treasure_rooms_found", 0) + 1
        if gs.in_side_room and gs.side_room_id:
            gs.side_room_states.setdefault(gs.side_room_id, {})["spent"] = True
        audio.play("relic", 0.9)
        self.alive = False

    def _base_y(self):
        gy = gs.get_ground_y(self.x)
        return gy if abs((self.y + 40) - gy) <= 60 else int(self.y) + 40

    def draw(self, surf, cx):
        if not self.alive:
            return
        sx = int(self.x - cx)
        if sx < -80 or sx > WIDTH + 80:
            return
        base_y = self._base_y()
        _draw_contact_shadow(surf, sx, base_y, 28, ry=6, alpha=145)
        img = assets.CHEST_OPEN_IMG if self.opened else assets.CHEST_IMG
        if img:
            if self.guaranteed_relic and not self.opened:
                glow(surf, C_GOLD, sx, base_y - img.get_height() // 2, 46, int(30 + 12 * math.sin(self.phase)))
            surf.blit(img, (sx - img.get_width() // 2, base_y - img.get_height()))
        else:
            pygame.draw.rect(surf, (70, 45, 15), (sx - 22, base_y - 40, 44, 40), border_radius=4)
            pygame.draw.rect(surf, (110, 75, 25), (sx - 22, base_y - 40, 44, 40), 2, border_radius=4)
            pygame.draw.rect(surf, (55, 35, 10), (sx - 22, base_y - 26, 44, 8))
            pygame.draw.circle(surf, C_GOLD, (sx, base_y - 22), 5)
            glow(surf, C_GOLD, sx, base_y - 20, 32, int(24 * (0.6 + 0.4 * math.sin(self.phase))))

    def draw_prompt(self, surf, cx):
        if not self.alive or self.opened or not gs.player or not self.rect.colliderect(gs.player.rect):
            return
        sx = int(self.x - cx)
        if sx < -140 or sx > WIDTH + 140:
            return
        base_y = self._base_y()
        h = assets.CHEST_IMG.get_height() if assets.CHEST_IMG else 42
        tag = f"[{_interact_label()}] OPEN RELIC CHEST" if self.guaranteed_relic else f"[{_interact_label()}] OPEN CHEST"
        _draw_prompt_pill(surf, tag, C_GOLD, sx, base_y - h - 38)


class Torch:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.phase = random.uniform(0, math.pi * 2)
        self.flames = []

    def update(self, dt):
        self.phase += 0.1 * dt
        torch_top = self.y - (assets.TORCH_IMG.get_height() if assets.TORCH_IMG else 24) + 12
        if random.random() < 0.32:
            self.flames.append([float(self.x), float(torch_top), random.uniform(-0.6, 0.6), random.uniform(-1.4, -0.4), float(random.randint(8, 18))])
        for f in self.flames:
            f[0] += f[2] * dt
            f[1] += f[3] * dt
            f[4] -= dt
        self.flames = [f for f in self.flames if f[4] > 0]

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -80 or sx > WIDTH + 80:
            return
        if assets.TORCH_IMG:
            surf.blit(assets.TORCH_IMG, (sx - assets.TORCH_IMG.get_width() // 2, sy - assets.TORCH_IMG.get_height()))
        else:
            pygame.draw.rect(surf, C_STONE2, (sx - 3, sy - 24, 6, 24), border_radius=2)
            pygame.draw.rect(surf, C_STONE, (sx - 3, sy - 24, 6, 24), 1, border_radius=2)
        flame_cols = gs.get_biome().get("torch_flame", [C_RUNEGLOW, C_PURPLE])
        for f in self.flames:
            fx, fy, t = int(f[0] - cx), int(f[1]), f[4] / 18.0
            c = flame_cols[0] if t > 0.55 else flame_cols[1 % len(flame_cols)]
            r = max(1, int(4 * t))
            pygame.draw.circle(surf, c, (fx, fy), r)

    def draw_light(self, light, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -300 or sx > WIDTH + 300:
            return
        torch_top = sy - (assets.TORCH_IMG.get_height() if assets.TORCH_IMG else 24) + 12
        flk = math.sin(self.phase) * 4
        r = int(250 + flk * 8)
        b = gs.get_biome()
        glow(light, b.get("torch_outer", C_PURPLE), sx, torch_top, r, int(60 + flk * 4))
        glow(light, b.get("torch_inner", C_RUNEGLOW), sx, torch_top, int(r * 0.5), 90)


class RestShrine:
    """Eclipse Vow Shrine: Free full respite in the Sanctum; 2-pillar Sanctuary vs. Covenant Vow on dungeon floors."""
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 42, int(y) - 54, 84, 144)
        self.phase = 0.0
        self.alive = True
        self.used = False

    def _build_vow_choices(self):
        covenant = "covenant_posture"
        if gs.current_floor_curse != "none" and FLOOR_CURSES.get(gs.current_floor_curse, {}).get("hostile", False):
            covenant = "covenant_cleanse"
        elif random.random() < 0.42:
            covenant = "covenant_greed"
        return ["sanctuary_mend", covenant]

    def update(self, pl, dt):
        self.phase += 0.06 * dt
        if not pl or not pl.alive or self.used:
            return
        if gs.state == "game" and abs(pl.rect.centerx - self.x) < 260:
            gs.trigger_callout("shrine_vow")
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            if gs.state == "sanctum":
                self.used = True
                pl.heal(pl.max_hp)
                pl.refill_vessel()
                spawn_particles(pl.rect.centerx, pl.rect.centery, 22, [C_GOLD, C_WHITE, C_HOLY], speed=5, gravity=-0.1)
                audio.play("vow", 0.75)
                gs.announce("SANCTUM RESPITE: FULL HP & ECLIPSE VESSEL REFILLED.", C_GOLD, 150)
            else:
                gs.active_shrine = self
                gs.shrine_vow_choices = self._build_vow_choices()
                gs.prev_state = gs.state
                gs.state = "paused"
                gs.menu_view = "shrine_vow"
                gs.pad_menu_idx = 0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        pulse = 0.6 + 0.4 * math.sin(self.phase * 1.5)
        c_glow = C_GOLD if not self.used else C_STONE
        base_y = int(self.y) + 90
        _draw_contact_shadow(surf, sx, base_y, 38, ry=7, alpha=145)
        if assets.REST_SHRINE_IMG:
            img = assets.REST_SHRINE_IMG.copy()
            if self.used:
                img.fill((80, 80, 80, 255), special_flags=pygame.BLEND_RGBA_MULT)
            top_y = base_y - img.get_height()
            if not self.used:
                glow(surf, C_GOLD, sx, top_y + 22, 48, int(42 * pulse))
            surf.blit(img, (sx - img.get_width() // 2, top_y))
        else:
            bob = int(math.sin(self.phase) * 4)
            pygame.draw.rect(surf, (35, 28, 52), (sx - 40, sy - 12, 80, 24), border_radius=4)
            pygame.draw.rect(surf, c_glow, (sx - 40, sy - 12, 80, 24), 2, border_radius=4)
            cx2, cy2 = sx, sy - 28 + bob
            glow(surf, c_glow, cx2, cy2, 45, int(50 * pulse))
            pygame.draw.ellipse(surf, (50, 45, 25) if not self.used else (30, 30, 30), (cx2 - 24, cy2 - 10, 48, 22))
            pygame.draw.ellipse(surf, c_glow, (cx2 - 24, cy2 - 10, 48, 22), 2)

    def draw_prompt(self, surf, cx):
        if self.used or not gs.player or not self.rect.colliderect(gs.player.rect):
            return
        sx = int(self.x - cx)
        if sx < -160 or sx > WIDTH + 160:
            return
        base_y = int(self.y) + 90
        h = assets.REST_SHRINE_IMG.get_height() if assets.REST_SHRINE_IMG else 110
        tag = f"[{_interact_label()}] SANCTUM RESPITE" if gs.state == "sanctum" else f"[{_interact_label()}] SWEAR ECLIPSE VOW"
        _draw_prompt_pill(surf, tag, C_GOLD, sx, base_y - h - 38)

    def draw_light(self, light, cx):
        if not self.used:
            glow(light, C_GOLD, int(self.x - cx), int(self.y) - 6, 160, 62)


class TalismanStone:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 40, int(y) - 60, 80, 150)
        self.phase = 0.0
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.05 * dt
        if not pl or not pl.alive:
            return
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            gs.prev_state = gs.state
            gs.state = "paused"
            gs.menu_view = "talisman_select"
            gs.pad_menu_idx = 0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        pulse = 0.6 + 0.4 * math.sin(self.phase * 1.3)
        col = C_PURPLE
        base_y = int(self.y) + 90
        if assets.TALISMAN_STONE_IMG:
            top_y = base_y - assets.TALISMAN_STONE_IMG.get_height()
            glow(surf, col, sx, top_y + 46, 46, int(44 * pulse))
            surf.blit(assets.TALISMAN_STONE_IMG, (sx - assets.TALISMAN_STONE_IMG.get_width() // 2, top_y))
            prompt_y = top_y - 26
            icon_y = top_y - 4
        else:
            pygame.draw.rect(surf, (30, 20, 45), (sx - 38, sy - 8, 76, 28), border_radius=4)
            pygame.draw.rect(surf, col, (sx - 38, sy - 8, 76, 28), 2, border_radius=4)
            glow(surf, col, sx, sy - 33, 35, int(65 * pulse))
            pygame.draw.circle(surf, col, (sx, sy - 33), 12, 2)
            prompt_y = sy - 80
            icon_y = sy - 60
        for i, tkey in enumerate(gs.active_talismans):
            td = TALISMAN_DEFS[tkey]
            ic = assets.F_SM.render(td["icon"], True, td["color"])
            surf.blit(ic, (sx - 18 + i * 22, icon_y))
        if gs.player and self.rect.colliderect(gs.player.rect):
            lbl = assets.F_SM.render(f"TALISMANS [{_interact_label()}]", True, col)
            surf.blit(lbl, (sx - lbl.get_width() // 2, prompt_y))

    def draw_light(self, light, cx):
        glow(light, C_PURPLE, int(self.x - cx), int(self.y) + 18, 140, 52)


class BossRematchPortal:
    """Sanctum golden eclipse rift unlocked after defeating Vaelor or Sovereign Aetheria."""
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 44, int(y) - 110, 88, 110)
        self.phase = 0.0
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.06 * dt
        if not pl or not pl.alive:
            return
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            gs.prev_state = gs.state
            gs.state = "paused"
            gs.menu_view = "boss_rematch"
            gs.pad_menu_idx = 0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -120 or sx > WIDTH + 120:
            return
        pulse = 0.65 + 0.35 * math.sin(self.phase * 1.4)
        cy = sy - 58
        glow(surf, C_GOLD, sx, cy, 72, int(60 * pulse))
        if assets.VOID_TEAR_IMG:
            sc = 1.05 + 0.06 * pulse
            nw = max(1, int(assets.VOID_TEAR_IMG.get_width() * sc))
            nh = max(1, int(assets.VOID_TEAR_IMG.get_height() * sc))
            vt = pygame.transform.scale(assets.VOID_TEAR_IMG, (nw, nh))
            vt.fill((255, 200, 120, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(vt, (sx - nw // 2, cy - nh // 2))
        else:
            pygame.draw.ellipse(surf, (14, 6, 22), (sx - 26, cy - 46, 52, 92))
            pygame.draw.ellipse(surf, C_GOLD, (sx - 26, cy - 46, 52, 92), 3)
            pygame.draw.ellipse(surf, C_CRIMSON, (sx - 18, cy - 34, 36, 68), 2)
            pygame.draw.circle(surf, C_HOLY, (sx, cy), int(7 + 3 * pulse))
        if gs.player and self.rect.colliderect(gs.player.rect):
            lbl = assets.F_SM.render(f"BOSS REMATCH [{_interact_label()}]", True, C_GOLD)
            surf.blit(lbl, (sx - lbl.get_width() // 2, sy - 134))

    def draw_light(self, light, cx):
        glow(light, C_GOLD, int(self.x - cx), int(self.y) - 58, 155, 65)


class AscensionMonolith:
    """Sanctum obelisk for toggling Eclipse Ascensions once Sovereign Aetheria has been defeated."""
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 38, int(y) - 104, 76, 104)
        self.phase = 0.0
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.05 * dt
        if not pl or not pl.alive:
            return
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            gs.prev_state = gs.state
            gs.state = "paused"
            gs.menu_view = "ascensions"
            gs.pad_menu_idx = 0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        pts = [(sx - 20, sy), (sx - 14, sy - 86), (sx, sy - 106), (sx + 14, sy - 86), (sx + 20, sy)]
        pygame.draw.polygon(surf, (24, 14, 28), pts)
        asc_n = len(gs.meta.get("active_ascensions", []))
        col = C_CRIMSON if asc_n > 0 else C_TARNISH
        pygame.draw.polygon(surf, col, pts, 2)
        pygame.draw.circle(surf, col, (sx, sy - 64), 10, 2)
        pygame.draw.circle(surf, (10, 4, 16), (sx + 2, sy - 64), 7)
        if asc_n > 0:
            tag = assets.F_TINY.render(f"ASC {asc_n}", True, C_CRIMSON)
            surf.blit(tag, (sx - tag.get_width() // 2, sy - 44))
        if gs.player and self.rect.colliderect(gs.player.rect):
            lbl = assets.F_SM.render(f"ECLIPSE ASCENSIONS [{_interact_label()}]", True, C_GOLD if asc_n == 0 else C_CRIMSON)
            surf.blit(lbl, (sx - lbl.get_width() // 2, sy - 130))

    def draw_light(self, light, cx):
        asc_n = len(gs.meta.get("active_ascensions", []))
        glow(light, C_CRIMSON if asc_n > 0 else C_GOLD, int(self.x - cx), int(self.y) - 64, 130, 52)


class CursedBloodAltar:
    """Trade 20% Max HP (+5% on Ascension III) for a guaranteed high-tier Eclipse Relic."""
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 32, int(y) - 96, 64, 100)
        self.phase = 0.0
        self.alive = True
        self.used = False
        self._use_cooldown = 0.0

    def _hp_cost(self, pl):
        pct = BLOOD_ALTAR_MAX_HP_PCT + (0.05 if gs.ascension_active("asc_scarce") else 0.0)
        return max(BLOOD_ALTAR_HP_COST, int(round(pl.max_hp * pct)))

    def update(self, pl, dt):
        self.phase += 0.07 * dt
        if self._use_cooldown > 0:
            self._use_cooldown -= dt
        if self.used or not pl or not pl.alive:
            return
        if abs(pl.rect.centerx - self.x) < 220:
            gs.trigger_callout("blood_altar")
        if self._use_cooldown <= 0 and gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            self._activate(pl)

    def _activate(self, pl):
        cost = self._hp_cost(pl)
        if pl.max_hp - cost < 35 or pl.hp <= cost:
            gs.announce(f"NEED >{cost} HP — THE ALTAR REFUSES YOU", C_BLOOD, 90)
            self._use_cooldown = 40.0
            return
        self.used = True
        if gs.in_side_room and gs.side_room_id:
            gs.side_room_states.setdefault(gs.side_room_id, {})["spent"] = True
        gs.run["bonus_max_hp"] = gs.run.get("bonus_max_hp", 0) - cost
        pl.sync()
        pl.hp = max(1, min(pl.hp, pl.max_hp))
        if hasattr(pl, "rally_hp"):
            pl.rally_hp = float(pl.hp)
        spawn_dmg_number(pl.rect.centerx, pl.rect.y - 16, f"-{cost} MAX HP", C_BLOOD, crit=True)
        gs.trigger_hit_feel(shake=8.0, flash_col=C_BLOOD, flash_alpha=55, flash_dur=6.0)
        gs.unlock_feat("blood_tithe")

        avail = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
        high_tier = [k for k in avail if RELIC_DEFS[k].get("rarity") in ("rare", "cursed", "boss")]
        pool = high_tier or avail
        if pool and pl.can_pickup_relic():
            rid = random.choice(pool)
            gs.run["relic_offered"].append(rid)
            gs.relic_pickups.append(RelicPickup(self.x, self.y - 50, rid))
            gs.announce(f"BLOOD PACT — -{cost} MAX HP FOR HIGH-TIER RELIC", C_BLOOD, 170)
        else:
            gs.meta["divine_essence"] += BLOOD_ALTAR_ESSENCE_REWARD
            gs.announce(f"BLOOD PACT — +{BLOOD_ALTAR_ESSENCE_REWARD} ESSENCE GRANTED", C_BLOOD, 150)

        for _ in range(5):
            gs.essence_drops.append(EssenceDrop(self.x, self.y - 20))
        spawn_particles(self.x, self.y - 32, 34, [C_BLOOD, C_RED, (10, 0, 0)], speed=8, gravity=0.15, sz=(3, 9), life=(18, 45))
        spawn_particles(self.x, self.y - 32, 18, [C_WHITE, C_BLOOD], speed=5, gravity=-0.05, sz=(2, 5), life=(10, 26))
        audio.play("relic", 0.9)

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        pulse = 0.5 + 0.5 * math.sin(self.phase * 1.6)
        c_glow = C_BLOOD if not self.used else (40, 10, 10)
        if assets.BLOOD_ALTAR_IMG:
            img = assets.BLOOD_ALTAR_IMG.copy()
            if self.used:
                img.fill((70, 30, 35, 255), special_flags=pygame.BLEND_RGBA_MULT)
            top_y = sy - img.get_height()
            if not self.used:
                glow(surf, C_BLOOD, sx, top_y + int(img.get_height() * 0.16), 34, int(68 * pulse))
            surf.blit(img, (sx - img.get_width() // 2, top_y))
            prompt_y = top_y - 26
        else:
            pygame.draw.rect(surf, (22, 14, 18), (sx - 24, sy - 8, 48, 20), border_radius=3)
            pygame.draw.rect(surf, (50, 35, 40), (sx - 24, sy - 8, 48, 20), 1, border_radius=3)
            pygame.draw.rect(surf, (28, 18, 22), (sx - 14, sy - 64, 28, 56), border_radius=4)
            pygame.draw.rect(surf, (55, 38, 44), (sx - 14, sy - 64, 28, 56), 1, border_radius=4)
            pygame.draw.rect(surf, (38, 24, 30), (sx - 18, sy - 68, 36, 10), border_radius=3)
            pygame.draw.rect(surf, (70, 45, 52), (sx - 18, sy - 68, 36, 10), 1, border_radius=3)
            rune_alpha = int(130 * pulse) if not self.used else 20
            rune_surf = pygame.Surface((20, 40), pygame.SRCALPHA)
            pygame.draw.line(rune_surf, (*c_glow, rune_alpha), (10, 2), (10, 38), 2)
            pygame.draw.line(rune_surf, (*c_glow, rune_alpha), (3, 12), (17, 12), 2)
            pygame.draw.line(rune_surf, (*c_glow, rune_alpha), (5, 24), (15, 24), 2)
            surf.blit(rune_surf, (sx - 10, sy - 58))
            if not self.used:
                orb_r = int(14 + 4 * pulse)
                glow(surf, C_BLOOD, sx, sy - 82, orb_r + 12, int(70 * pulse))
                pygame.draw.circle(surf, C_RED, (sx, sy - 82), max(1, orb_r - 5), 2)
            else:
                pygame.draw.circle(surf, (30, 8, 8), (sx, sy - 82), 5)
            prompt_y = sy - 108

        _draw_contact_shadow(surf, sx, sy, 34, ry=6, alpha=145)
        if self.used:
            spent = assets.F_TINY.render("SPENT", True, (90, 35, 35))
            surf.blit(spent, (sx - spent.get_width() // 2, prompt_y + 10))

    def draw_prompt(self, surf, cx):
        if self.used or not gs.player or not self.rect.colliderect(gs.player.rect):
            return
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -220 or sx > WIDTH + 220:
            return
        h = assets.BLOOD_ALTAR_IMG.get_height() if assets.BLOOD_ALTAR_IMG else 108
        cost = self._hp_cost(gs.player)
        _draw_prompt_pill(surf, f"[{_interact_label()}] BLOOD ALTAR (-{cost} MAX HP → RELIC)", C_BLOOD, sx, sy - h - 38)

    def draw_light(self, light, cx):
        if not self.used:
            pulse = 0.5 + 0.5 * math.sin(self.phase * 1.6)
            glow(light, C_BLOOD, int(self.x - cx), int(self.y) - 96, int(120 + 30 * pulse), int(55 * pulse))


class Merchant:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.rect = pygame.Rect(int(x) - 30, int(y) - 80, 60, 80)
        self.phase = 0.0
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.05 * dt
        if pl and pl.alive and self.rect.colliderect(pl.rect) and gs.frame_interact_pressed:
            gs.ensure_merchant_stock(gs.run.get("floor", 1))
            gs.prev_state = gs.state
            gs.state = "paused"
            gs.menu_view = "merchant_shop"
            gs.pad_menu_idx = 0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        _draw_contact_shadow(surf, sx, sy, 28, ry=6, alpha=140)
        if assets.MERCHANT_IMG:
            surf.blit(assets.MERCHANT_IMG, (sx - assets.MERCHANT_IMG.get_width() // 2, sy - assets.MERCHANT_IMG.get_height()))
        else:
            ms = pygame.Surface((60, 80), pygame.SRCALPHA)
            pygame.draw.ellipse(ms, (30, 20, 40), (10, 20, 40, 60))
            pygame.draw.circle(ms, (180, 160, 200), (30, 20), 15)
            surf.blit(ms, (sx - 30, sy - 80))

    def draw_prompt(self, surf, cx):
        if not gs.player or not self.rect.colliderect(gs.player.rect):
            return
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -140 or sx > WIDTH + 140:
            return
        h = assets.MERCHANT_IMG.get_height() if assets.MERCHANT_IMG else 82
        _draw_prompt_pill(surf, f"[{_interact_label()}] ASH PEDDLER", C_CYAN, sx, sy - h - 38)

    def draw_light(self, light, cx):
        glow(light, C_CYAN, int(self.x - cx), int(self.y) - 40, 120, 40)


class Door:
    def __init__(self, x, y, color, label, target_state, subtitle=""):
        self.rect = pygame.Rect(x, y, 90, 150)
        self.color = color
        self.label = label
        self.target = target_state
        self.subtitle = subtitle
        self.locked = True
        self.gp = 0.0
        self.open_t = 0.0
        self.opening = False
        self.is_open = False

    def unlock(self):
        self.locked = False

    def try_open(self):
        if not self.locked and not self.opening:
            self.opening = True
            audio.play("door_enter", 0.72, pitch_var=False)

    def update(self, dt):
        self.gp += 0.06 * dt
        if self.opening and not self.is_open:
            self.open_t += 0.024 * dt
            if random.random() < 0.22:
                spawn_particles(self.rect.centerx, self.rect.bottom - random.randint(0, 80), 2, [self.color, C_WHITE], speed=2)
            if self.open_t >= 1.0:
                self.is_open = True
                self.open_t = 1.0

    def draw(self, surf, cx):
        sx, sy = self.rect.x - int(cx), self.rect.y
        mid_x = self.rect.centerx - int(cx)
        if sx < -160 or sx > WIDTH + 160:
            return
        c = C_GREY if self.locked else self.color
        img_src = (assets.DOOR_OPEN if (assets.DOOR_OPEN and self.open_t > 0.5) else assets.DOOR_IDLE)
        base_y = gs.get_ground_y(self.rect.centerx)
        if img_src is not None:
            dx = mid_x - img_src.get_width() // 2
            dy = base_y - img_src.get_height()
            if not self.locked:
                glow(surf, self.color, mid_x, dy + img_src.get_height() // 2, 74, int(35 + 18 * math.sin(self.gp)))
                rim = assets.get_rim_silhouette(img_src, c, thickness=2)
                surf.blit(rim, (dx - 3, dy - 3))
            img = img_src.copy() if self.locked else img_src
            if self.locked:
                img.fill((92, 92, 102, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(img, (dx, dy))
            label_anchor_y = dy
        else:
            slide = int(45 * self.open_t)
            if self.open_t > 0:
                portal = pygame.Surface((90, 150), pygame.SRCALPHA)
                pygame.draw.rect(portal, (*c, int(140 * self.open_t)), (0, 0, 90, 150), border_radius=5)
                surf.blit(portal, (sx, sy))
            for ox in (-slide, 45 + slide):
                dp = pygame.Surface((45, 150), pygame.SRCALPHA)
                pygame.draw.rect(dp, (18, 14, 26), (0, 0, 45, 150), border_radius=5)
                pygame.draw.rect(dp, c, (0, 0, 45, 150), 2, border_radius=5)
                surf.blit(dp, (sx + ox, sy))
            if not self.locked and not self.opening:
                glow(surf, self.color, sx + 45, sy + 75, 70, int(35 + 18 * math.sin(self.gp)))
            label_anchor_y = sy

        self._label_anchor_y = label_anchor_y

    def draw_prompt(self, surf, cx):
        sx = self.rect.x - int(cx)
        mid_x = self.rect.centerx - int(cx)
        if sx < -180 or sx > WIDTH + 180:
            return
        c = C_GREY if self.locked else self.color
        label_anchor_y = getattr(self, "_label_anchor_y", gs.get_ground_y(self.rect.centerx) - 154)
        y_bob = int(math.sin(self.gp * 2) * 3) if not self.locked else 0
        lbl_text = self.label.replace("[E]", f"[{_interact_label()}]")
        sub_txt = self.subtitle if self.subtitle else None
        y_off = 64 if sub_txt else 42
        _draw_prompt_pill(surf, lbl_text, c, mid_x, label_anchor_y - y_off + y_bob, subtext=sub_txt, sub_col=c if not self.locked else C_GREY)

    def draw_light(self, light, cx):
        if not self.locked:
            base_y = gs.get_ground_y(self.rect.centerx)
            glow(light, self.color, int(self.rect.centerx - cx), base_y - 76, 115, 48 + int(40 * self.open_t))


class LoreStatue:
    """Crumbling Order monolith that reveals lore fragments and grants +5 Essence on first inspection."""
    _SPRITE_CACHE = {}

    @classmethod
    def _get_sprite(cls, biome_id, read):
        key = (biome_id, bool(read))
        cached = cls._SPRITE_CACHE.get(key)
        if cached is not None:
            return cached
        b = BIOME_DEFS.get(biome_id, BIOME_DEFS["outer_keep"])
        rune_col = b.get("torch_inner", C_CYAN) if not read else C_STONE2
        edge_col = b["floor_tint"][3] if not read else C_STONE
        s = pygame.Surface((64, 104), pygame.SRCALPHA)
        pygame.draw.rect(s, (26, 22, 34), (4, 92, 56, 12), border_radius=2)
        pygame.draw.rect(s, edge_col, (4, 92, 56, 12), 1, border_radius=2)
        pygame.draw.rect(s, (34, 28, 44), (10, 82, 44, 10), border_radius=2)
        pts = [(16, 82), (18, 22), (26, 10), (35, 16), (44, 12), (46, 28), (48, 82)]
        pygame.draw.polygon(s, (38, 34, 48), pts)
        pygame.draw.polygon(s, edge_col, pts, 2)
        pygame.draw.line(s, (18, 14, 24), (20, 44), (29, 52), 2)
        pygame.draw.line(s, (18, 14, 24), (29, 52), (24, 62), 1)
        pygame.draw.line(s, (18, 14, 24), (43, 30), (35, 38), 1)
        pygame.draw.circle(s, rune_col, (32, 38), 9, 2)
        pygame.draw.circle(s, (18, 14, 26), (34, 38), 6)
        pygame.draw.line(s, rune_col, (32, 50), (32, 74), 2)
        pygame.draw.line(s, rune_col, (25, 62), (39, 62), 2)
        cls._SPRITE_CACHE[key] = s
        return s

    def __init__(self, x, y, lore_id, biome_id="outer_keep"):
        self.x = float(x)
        self.y = float(y)
        self.lore_id = lore_id
        self.biome_id = biome_id
        self.rect = pygame.Rect(int(x) - 34, int(y) - 96, 68, 96)
        self.read = False
        self.phase = random.uniform(0, math.pi * 2)
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.06 * dt
        if not pl or not pl.alive or (gs.dialogue_active and gs.dialogue_blocking):
            return
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            frag = LORE_FRAGMENTS_BY_ID.get(self.lore_id)
            if not frag:
                return
            if not self.read:
                self.read = True
                gs.meta["divine_essence"] += 5
                disc = gs.meta.setdefault("lore_discovered", [])
                if self.lore_id not in disc:
                    disc.append(self.lore_id)
                if len(disc) >= 4:
                    gs.unlock_feat("lore_scholar")
                gs.save_meta()
                spawn_particles(
                    self.x, self.y - 68, 18, [C_CYAN, C_RUNEGLOW, C_WHITE],
                    speed=4.5, gravity=-0.08, sz=(2, 5), life=(14, 32),
                )
                gs.announce("LORE DISCOVERED — +5 DIVINE ESSENCE", C_CYAN, 140)
                audio.play("relic", 0.55)
            gs.start_dialogue("monolith", frag["lines"], blocking=True, title_override=frag["title"])

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        spr = self._get_sprite(self.biome_id, self.read)
        surf.blit(spr, (sx - 32, sy - 104))
        pulse = 0.6 + 0.4 * math.sin(self.phase * 1.4)
        if not self.read:
            gy = sy - 114 + int(math.sin(self.phase * 1.5) * 4)
            glow(surf, C_CYAN, sx, gy, 24, int(55 * pulse))
            pygame.draw.polygon(surf, C_CYAN, [(sx, gy - 7), (sx + 5, gy), (sx, gy + 7), (sx - 5, gy)])
            pygame.draw.polygon(surf, C_WHITE, [(sx, gy - 4), (sx + 2, gy), (sx, gy + 4), (sx - 2, gy)])
        _draw_contact_shadow(surf, sx, sy, 32, ry=6, alpha=140)

    def draw_prompt(self, surf, cx):
        if not gs.player or (gs.dialogue_active and gs.dialogue_blocking) or not self.rect.colliderect(gs.player.rect):
            return
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -160 or sx > WIDTH + 160:
            return
        tag = f"[{_interact_label()}] INSPECT (+5 ESSENCE)" if not self.read else f"[{_interact_label()}] READ INSCRIPTION"
        _draw_prompt_pill(surf, tag, C_CYAN if not self.read else C_PARCH2, sx, sy - 142)

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        if sx < -200 or sx > WIDTH + 200:
            return
        glow(light, C_CYAN if not self.read else C_PARCH2, sx, int(self.y) - 62, 130 if not self.read else 75, 55 if not self.read else 25)


class SanctumCat:
    """Lounging companion cat (Champa or Pepper) in the Sanctum & Live Title Screen."""
    PET_LINES_CHAMPA = (
        "Champa purrs loudly and leans into your hand!",
        "Champa kneads the ancient flagstones with warm paws!",
        "Champa lets out a tiny sunlit trill!",
    )
    PET_LINES_PEPPER = (
        "Pepper blinks slowly and curls closer around your boots!",
        "Pepper rumbles a quiet twilight purr!",
        "Pepper bumps your hand gently for more ear scratches!",
    )

    def __init__(self, x, y, is_champa=True):
        self.x = float(x)
        self.y = float(y)
        self.is_champa = bool(is_champa)
        self.name = "Champa" if self.is_champa else "Pepper"
        self.col = (240, 130, 20) if self.is_champa else (46, 42, 58)
        self.eye_col = (255, 175, 30) if self.is_champa else (175, 85, 255)
        self.rect = pygame.Rect(int(x) - 38, int(y) - 60, 76, 62)
        self.phase = random.uniform(0, math.pi * 2)
        self.happy_t = 0.0
        self.pet_count = 0
        self.facing_r = self.is_champa
        self.alive = True

    def update(self, pl, dt):
        self.phase += 0.05 * dt
        if self.happy_t > 0:
            self.happy_t = max(0.0, self.happy_t - dt)
        if not pl or not pl.alive:
            return
        if abs(pl.rect.centerx - self.x) < 160:
            self.facing_r = pl.rect.centerx >= self.x
        if gs.dialogue_active and gs.dialogue_blocking:
            return
        if gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            self.happy_t = 95.0
            lines = self.PET_LINES_CHAMPA if self.is_champa else self.PET_LINES_PEPPER
            msg = lines[self.pet_count % len(lines)]
            self.pet_count += 1
            hearts = 14 if gs.meta.get("bosses_defeated", 0) > 0 else 9
            spawn_heart_particles(self.x, self.y - 24, n=hearts)
            audio.play("purr", 0.78)
            gs.announce(msg, (255, 135, 175), 110)
            gs.pets_petted.add(self.name)
            if {"Champa", "Pepper"}.issubset(gs.pets_petted):
                gs.unlock_feat("pet_cats")

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -80 or sx > WIDTH + 80:
            return
        hop = abs(math.sin(self.phase * 3.0)) * 4 if self.happy_t > 0 else 0
        breathe = int(round(math.sin(self.phase) * 1.2))
        cat_img = assets.CAT_CHAMPA_IMG if self.is_champa else assets.CAT_PEPPER_IMG
        spr_h = 34
        if cat_img:
            ci = cat_img if self.facing_r else pygame.transform.flip(cat_img, True, False)
            spr_h = ci.get_height()
            surf.blit(ci, (sx - ci.get_width() // 2, sy - spr_h - int(hop)))
        else:
            d = 1 if self.facing_r else -1
            pygame.draw.ellipse(surf, self.col, (sx - 16, sy - 16 - breathe - int(hop), 32, 16 + breathe))
            accent = (255, 175, 75) if self.is_champa else (78, 72, 98)
            pygame.draw.ellipse(surf, accent, (sx - 8, sy - 13 - breathe - int(hop), 14, 7))
            hx = sx + d * 11
            hy = sy - 18 - int(hop)
            pygame.draw.circle(surf, self.col, (hx, hy), 9)
            pygame.draw.polygon(surf, self.col, [(hx - 7, hy - 4), (hx - 3, hy - 13), (hx - 1, hy - 6)])
            pygame.draw.polygon(surf, self.col, [(hx + 1, hy - 6), (hx + 3, hy - 13), (hx + 7, hy - 4)])
            if self.happy_t > 0:
                pygame.draw.arc(surf, self.eye_col, (hx - 5, hy - 4, 5, 4), 0, math.pi, 2)
                pygame.draw.arc(surf, self.eye_col, (hx + 1, hy - 4, 5, 4), 0, math.pi, 2)
            else:
                pygame.draw.circle(surf, self.eye_col, (hx + d * 2, hy - 1), 2)
                pygame.draw.circle(surf, self.eye_col, (hx + d * 6, hy - 1), 2)
            sway = math.sin(self.phase * 1.4) * 5
            tx = sx - d * 14
            pygame.draw.line(surf, self.col, (tx, sy - 7 - int(hop)), (tx - d * 10, sy - 14 + int(sway) - int(hop)), 3)

        name_lbl = assets.F_TINY.render(self.name, True, self.col if self.is_champa else (195, 185, 225))
        surf.blit(name_lbl, (sx - name_lbl.get_width() // 2, sy - spr_h - 18 - int(hop)))
        if gs.player and gs.state == "sanctum" and not (gs.dialogue_active and gs.dialogue_blocking) and self.rect.colliderect(gs.player.rect):
            tag = f"[{_interact_label()}] PET {self.name.upper()}"
            lbl = assets.F_SM.render(tag, True, (255, 145, 185))
            surf.blit(lbl, (sx - lbl.get_width() // 2, sy - spr_h - 42 - int(hop)))

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        glow(light, C_ORANGE if self.is_champa else C_PURPLE, sx, int(self.y) - 14, 90, 35)


# ---------------------------------------------------------------------------
# Friendly-Fire Environmental Hazards (Damage BOTH Player & Knocked-In Enemies)
# ---------------------------------------------------------------------------
def _tick_enemy_hazard_hits(hazard_rect, source_x, dmg, color, cooldown_map, dt, radius_center=None, radius=None):
    """Apply friendly-fire hazard ticks to enemies cleanly on a per-enemy cooldown."""
    for eid in list(cooldown_map.keys()):
        cooldown_map[eid] -= dt
        if cooldown_map[eid] <= 0:
            del cooldown_map[eid]
    for e in gs.all_combat_targets():
        if not e.alive or getattr(e, "is_sovereign_boss", False):
            continue
        eid = id(e)
        if eid in cooldown_map:
            continue
        hit = False
        if radius_center is not None and radius is not None:
            hit = math.hypot(e.rect.centerx - radius_center[0], e.rect.centery - radius_center[1]) <= radius
        else:
            hit = hazard_rect.colliderect(e.rect)
        if hit:
            cooldown_map[eid] = 36.0
            e.take_damage(dmg, source_x, unblockable=True, knockback=6.0, posture=18.0, dmg_color=color)
            spawn_particles(e.rect.centerx, e.rect.centery, 6, [color, C_WHITE], speed=3.5)


class SpikeTrap:
    """Floor 1/2 Spiked Iron Grates — damages both player and enemies knocked onto them."""
    IDLE_DUR = 115.0
    WARN_DUR = 38.0
    ACTIVE_DUR = 52.0

    def __init__(self, x, y=GROUND_Y, width=88):
        self.x = float(x)
        self.y = float(y)
        self.w = int(width)
        self.alive = True
        self.state = "idle"
        self.timer = float(random.randint(35, int(self.IDLE_DUR)))
        self.damage = HAZARD_DEFS["spike_trap"]["damage"]
        self.enemy_damage = HAZARD_DEFS["spike_trap"]["enemy_damage"]
        self.name = HAZARD_DEFS["spike_trap"]["name"]
        self.rect = pygame.Rect(int(x) - self.w // 2, int(y) - 28, self.w, 28)
        self._enemy_cds = {}

    def update(self, pl, dt):
        self.timer -= dt
        if self.state == "idle":
            if self.timer <= 0:
                self.state = "warn"
                self.timer = self.WARN_DUR
        elif self.state == "warn":
            if self.timer <= 0:
                self.state = "active"
                self.timer = self.ACTIVE_DUR
                if pl and abs(pl.rect.centerx - self.x) < 750:
                    audio.play("hazard", 0.45)
                spawn_particles(self.x, self.y - 6, 8, [C_SILVER, C_RED, C_STONE], speed=4.0, direction=-math.pi / 2, spread=math.pi * 0.6, gravity=0.22, sz=(2, 4), life=(8, 16))
        elif self.state == "active":
            if pl and pl.alive and self.rect.colliderect(pl.rect):
                pl.take_damage(self.damage, self.name)
            _tick_enemy_hazard_hits(self.rect, self.x, self.enemy_damage, C_SILVER, self._enemy_cds, dt)
            if self.timer <= 0:
                self.state = "idle"
                self.timer = self.IDLE_DUR

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx + self.w < -40 or sx - self.w > WIDTH + 40:
            return
        left = sx - self.w // 2
        pygame.draw.rect(surf, (24, 22, 30), (left, sy - 6, self.w, 8), border_radius=2)
        pygame.draw.rect(surf, C_STONE2, (left, sy - 6, self.w, 8), 1, border_radius=2)

        count = max(4, self.w // 14)
        step = self.w / count
        if self.state == "warn":
            rattle = int(math.sin(pygame.time.get_ticks() * 0.08) * 2)
            glow(surf, C_RED, sx, sy - 10, 46, 38)
            for i in range(count):
                px = int(left + (i + 0.5) * step) + rattle
                pygame.draw.polygon(surf, C_RED, [(px - 4, sy - 5), (px, sy - 13), (px + 4, sy - 5)])
        elif self.state == "active":
            ext = min(1.0, (self.ACTIVE_DUR - self.timer) / 6.0)
            h = int(26 * ext)
            for i in range(count):
                px = int(left + (i + 0.5) * step)
                pts = [(px - 5, sy - 5), (px, sy - 5 - h), (px + 5, sy - 5)]
                pygame.draw.polygon(surf, C_SILVER, pts)
                pygame.draw.line(surf, C_WHITE, (px, sy - 5 - h), (px - 2, sy - 5), 1)
                pygame.draw.circle(surf, C_RED, (px, sy - 5 - h + 3), 2)

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        if sx < -150 or sx > WIDTH + 150:
            return
        if self.state in ("warn", "active"):
            glow(light, C_RED, sx, int(self.y) - 12, 85, 42)


class FireBrazier:
    """Floor 2 Blood-Fire Vents — erupting flame pillar that damages both player & enemies."""
    IDLE_DUR = 135.0
    WARN_DUR = 48.0
    ACTIVE_DUR = 58.0

    def __init__(self, x, y=GROUND_Y):
        self.x = float(x)
        self.y = float(y)
        self.alive = True
        self.state = "idle"
        self.timer = float(random.randint(40, int(self.IDLE_DUR)))
        self.phase = random.uniform(0, math.pi * 2)
        self.damage = HAZARD_DEFS["fire_brazier"]["damage"]
        self.enemy_damage = HAZARD_DEFS["fire_brazier"]["enemy_damage"]
        self.name = HAZARD_DEFS["fire_brazier"]["name"]
        self.rect = pygame.Rect(int(x) - 22, int(y) - 148, 44, 134)
        self._enemy_cds = {}

    def update(self, pl, dt):
        self.phase += 0.14 * dt
        self.timer -= dt
        if self.state == "idle":
            if self.timer <= 0:
                self.state = "warn"
                self.timer = self.WARN_DUR
        elif self.state == "warn":
            if random.random() < 0.30:
                spawn_particles(self.x + random.uniform(-14, 14), self.y - 24, 1, [C_ORANGE, C_GOLD], speed=2.5, direction=-math.pi / 2, spread=0.5, gravity=-0.05, sz=(2, 4), life=(10, 18))
            if self.timer <= 0:
                self.state = "active"
                self.timer = self.ACTIVE_DUR
                if pl and abs(pl.rect.centerx - self.x) < 750:
                    audio.play("hazard", 0.55)
                spawn_particles(self.x, self.y - 32, 12, [C_GOLD, C_ORANGE, C_RED], speed=6.5, direction=-math.pi / 2, spread=0.45, gravity=-0.04, sz=(3, 6), life=(14, 26), streak=True)
        elif self.state == "active":
            if random.random() < 0.45:
                spawn_particles(self.x + random.uniform(-16, 16), self.y - random.uniform(35, 135), 1, [C_GOLD, C_ORANGE, C_RED], speed=3.5, direction=-math.pi / 2, spread=0.35, gravity=-0.06, sz=(2, 5), life=(8, 16))
            if pl and pl.alive and self.rect.colliderect(pl.rect):
                pl.take_damage(self.damage, self.name)
            _tick_enemy_hazard_hits(self.rect, self.x, self.enemy_damage, C_ORANGE, self._enemy_cds, dt)
            if self.timer <= 0:
                self.state = "idle"
                self.timer = self.IDLE_DUR

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -100 or sx > WIDTH + 100:
            return
        pygame.draw.polygon(surf, (32, 22, 26), [(sx - 24, sy - 22), (sx + 24, sy - 22), (sx + 16, sy), (sx - 16, sy)])
        pygame.draw.polygon(surf, C_STONE2, [(sx - 24, sy - 22), (sx + 24, sy - 22), (sx + 16, sy), (sx - 16, sy)], 2)
        pygame.draw.ellipse(surf, C_DKRED if self.state == "idle" else C_ORANGE, (sx - 18, sy - 26, 36, 9))

        if self.state == "warn":
            prog = 1.0 - (self.timer / self.WARN_DUR)
            glow(surf, C_ORANGE, sx, sy - 30, int(44 + 28 * prog), int(55 + 40 * prog))
            pygame.draw.line(surf, C_GOLD, (sx, sy - 26), (sx, sy - 26 - int(110 * prog)), 2)
        elif self.state == "active":
            wobble = int(math.sin(self.phase * 2.5) * 4)
            col_s = pygame.Surface((64, 150), pygame.SRCALPHA)
            pygame.draw.ellipse(col_s, (*C_RED, 165), (8, 8, 48, 136))
            pygame.draw.ellipse(col_s, (*C_ORANGE, 210), (15 + wobble // 2, 16, 34, 122))
            pygame.draw.ellipse(col_s, (*C_GOLD, 240), (22 + wobble, 28, 20, 102))
            pygame.draw.ellipse(col_s, (*C_WHITE, 220), (27 + wobble, 48, 10, 74))
            surf.blit(col_s, (sx - 32, sy - 162))

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        if sx < -200 or sx > WIDTH + 200:
            return
        if self.state == "active":
            glow(light, C_ORANGE, sx, int(self.y) - 84, 210, 95)
            glow(light, C_GOLD, sx, int(self.y) - 64, 115, 105)
        elif self.state == "warn":
            glow(light, C_ORANGE, sx, int(self.y) - 32, 140, 65)
        else:
            glow(light, C_RED, sx, int(self.y) - 24, 90, 32)


class CursedWater:
    """Floor 3 (Sunken Ossuary) flooded basin — slows movement & ticks void damage to player and enemies."""
    def __init__(self, x, y=GROUND_Y, width=240):
        self.x = float(x)
        self.y = float(y)
        self.w = int(width)
        self.alive = True
        self.phase = random.uniform(0, math.pi * 2)
        self.damage = HAZARD_DEFS["cursed_water"]["damage"]
        self.enemy_damage = HAZARD_DEFS["cursed_water"]["enemy_damage"]
        self.name = HAZARD_DEFS["cursed_water"]["name"]
        self.rect = pygame.Rect(int(x) - self.w // 2, int(y) - 20, self.w, 24)
        self._pl_tick = 0.0
        self._enemy_cds = {}

    def update(self, pl, dt):
        self.phase += 0.08 * dt
        if random.random() < 0.16:
            bx = self.x + random.uniform(-self.w * 0.45, self.w * 0.45)
            spawn_particles(bx, self.y - 6, 1, [C_TEAL, C_PURPLE, C_CYAN], speed=1.4, direction=-math.pi / 2, spread=0.5, gravity=-0.04, sz=(2, 4), life=(14, 26))

        if pl and pl.alive and self.rect.colliderect(pl.rect) and pl.on_ground:
            pl.water_slow_t = max(getattr(pl, "water_slow_t", 0.0), 8.0)
            self._pl_tick -= dt
            if self._pl_tick <= 0:
                self._pl_tick = 42.0
                pl.take_damage(self.damage, self.name)
                spawn_particles(pl.rect.centerx, self.y - 8, 6, [C_TEAL, C_PURPLE], speed=3.0, direction=-math.pi / 2, spread=0.9)
        else:
            self._pl_tick = min(self._pl_tick, 18.0)

        for e in gs.all_combat_targets():
            if e.alive and self.rect.colliderect(e.rect):
                e.kb_vx *= (0.85 ** dt)
        _tick_enemy_hazard_hits(self.rect, self.x, self.enemy_damage, C_TEAL, self._enemy_cds, dt)

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        left = sx - self.w // 2
        if left + self.w < -40 or left > WIDTH + 40:
            return
        pool = pygame.Surface((self.w, 24), pygame.SRCALPHA)
        pygame.draw.rect(pool, (14, 52, 62, 185), (0, 6, self.w, 18), border_radius=4)
        pygame.draw.rect(pool, (*C_PURPLE, 70), (4, 10, self.w - 8, 12), border_radius=3)
        pts = []
        for i in range(0, self.w + 12, 12):
            px = min(self.w - 1, i)
            py = 6 + int(math.sin(self.phase + i * 0.08) * 2.5)
            pts.append((px, py))
        if len(pts) >= 2:
            pygame.draw.lines(pool, (*C_TEAL, 230), False, pts, 2)
        surf.blit(pool, (left, sy - 16))

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        if sx < -260 or sx > WIDTH + 260:
            return
        glow(light, C_TEAL, sx, int(self.y) - 10, max(120, self.w // 2), 42)


class VoidRift:
    """Floor 4 Astral Spire Void Rift — charges & detonates using void_tear.png, damaging both player and enemies."""
    IDLE_DUR = 140.0
    WARN_DUR = 46.0
    ACTIVE_DUR = 36.0
    RADIUS = 64

    def __init__(self, x, y=GROUND_Y - 72):
        self.x = float(x)
        self.y = float(y)
        self.alive = True
        self.state = "idle"
        self.timer = float(random.randint(45, int(self.IDLE_DUR)))
        self.phase = random.uniform(0, math.pi * 2)
        self.damage = HAZARD_DEFS["void_rift"]["damage"]
        self.enemy_damage = HAZARD_DEFS["void_rift"]["enemy_damage"]
        self.name = HAZARD_DEFS["void_rift"]["name"]
        self.rect = pygame.Rect(int(x) - self.RADIUS, int(y) - self.RADIUS, self.RADIUS * 2, self.RADIUS * 2)
        self._enemy_cds = {}

    def update(self, pl, dt):
        self.phase += 0.09 * dt
        self.timer -= dt
        if self.state == "idle":
            if self.timer <= 0:
                self.state = "warn"
                self.timer = self.WARN_DUR
        elif self.state == "warn":
            if self.timer <= 0:
                self.state = "active"
                self.timer = self.ACTIVE_DUR
                spawn_shockwave(self.x, self.y, max_r=self.RADIUS + 26, color=C_PURPLE, secondary=C_CYAN, life=18.0)
                if pl and abs(pl.rect.centerx - self.x) < 750:
                    audio.play("hazard", 0.55)
                spawn_particles(self.x, self.y, 12, [C_PURPLE, C_CYAN, C_WHITE], speed=5.5, gravity=-0.02, sz=(2, 5), life=(10, 22), streak=True)
        elif self.state == "active":
            if pl and pl.alive and math.hypot(pl.rect.centerx - self.x, pl.rect.centery - self.y) <= self.RADIUS:
                pl.take_damage(self.damage, self.name)
            _tick_enemy_hazard_hits(self.rect, self.x, self.enemy_damage, C_PURPLE, self._enemy_cds, dt, radius_center=(self.x, self.y), radius=self.RADIUS)
            if self.timer <= 0:
                self.state = "idle"
                self.timer = self.IDLE_DUR

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -120 or sx > WIDTH + 120:
            return
        bob = int(math.sin(self.phase) * 5)
        cy = sy + bob
        vt = getattr(assets, "VOID_TEAR_IMG", None)
        if vt is not None:
            if self.state == "idle":
                glow(surf, C_PURPLE, sx, cy, 42, 32)
                sc = 0.58 + 0.04 * math.sin(self.phase * 1.5)
                nw, nh = max(1, int(vt.get_width() * sc)), max(1, int(vt.get_height() * sc))
                surf.blit(pygame.transform.scale(vt, (nw, nh)), (sx - nw // 2, cy - nh // 2))
            elif self.state == "warn":
                prog = 1.0 - (self.timer / self.WARN_DUR)
                glow(surf, C_RUNEGLOW, sx, cy, int(48 + 30 * prog), int(48 + 45 * prog))
                ring_r = max(14, int(self.RADIUS * (1.25 - 0.55 * prog)))
                pygame.draw.circle(surf, C_CYAN, (sx, cy), ring_r, 2)
                sc = 0.72 + 0.24 * prog
                nw, nh = max(1, int(vt.get_width() * sc)), max(1, int(vt.get_height() * sc))
                surf.blit(pygame.transform.scale(vt, (nw, nh)), (sx - nw // 2, cy - nh // 2))
            else:
                glow(surf, C_PURPLE, sx, cy, 96, 88)
                pygame.draw.circle(surf, C_PURPLE, (sx, cy), self.RADIUS, 4)
                pygame.draw.circle(surf, C_CYAN, (sx, cy), self.RADIUS - 12, 2)
                sc = 1.18 + 0.08 * math.sin(self.phase * 4.0)
                nw, nh = max(1, int(vt.get_width() * sc)), max(1, int(vt.get_height() * sc))
                surf.blit(pygame.transform.scale(vt, (nw, nh)), (sx - nw // 2, cy - nh // 2))
            return

        if self.state == "idle":
            glow(surf, C_PURPLE, sx, cy, 42, 32)
            pygame.draw.ellipse(surf, (16, 4, 34), (sx - 10, cy - 22, 20, 44))
            pygame.draw.ellipse(surf, C_PURPLE, (sx - 10, cy - 22, 20, 44), 2)
        elif self.state == "warn":
            prog = 1.0 - (self.timer / self.WARN_DUR)
            glow(surf, C_RUNEGLOW, sx, cy, int(48 + 30 * prog), int(48 + 45 * prog))
            ring_r = max(14, int(self.RADIUS * (1.25 - 0.55 * prog)))
            pygame.draw.circle(surf, C_CYAN, (sx, cy), ring_r, 2)
            pygame.draw.ellipse(surf, (24, 6, 46), (sx - 14, cy - 28, 28, 56))
            pygame.draw.ellipse(surf, C_WHITE, (sx - 14, cy - 28, 28, 56), 2)
        elif self.state == "active":
            glow(surf, C_PURPLE, sx, cy, 96, 88)
            pygame.draw.circle(surf, C_PURPLE, (sx, cy), self.RADIUS, 4)
            pygame.draw.circle(surf, C_CYAN, (sx, cy), self.RADIUS - 12, 2)
            pygame.draw.ellipse(surf, (10, 2, 20), (sx - 18, cy - 36, 36, 72))
            pygame.draw.ellipse(surf, C_WHITE, (sx - 18, cy - 36, 36, 72), 2)

    def draw_light(self, light, cx):
        sx = int(self.x - cx)
        if sx < -200 or sx > WIDTH + 200:
            return
        r = 175 if self.state == "active" else (130 if self.state == "warn" else 90)
        a = 80 if self.state == "active" else (55 if self.state == "warn" else 30)
        glow(light, C_PURPLE, sx, int(self.y), r, a)


class SideRoomArchway:
    """Immersed stone buttress doorway using pixel-art door_idle/door_open sprites for purposeful chambers."""
    is_side_room_arch = True

    _SPECS = {
        "trial_arena":        ("CURSED TRIAL ARENA",   "ELITE GAUNTLET • RELIC",     C_CRIMSON, "⚔"),
        "wayfarer_sanctuary": ("WAYFARER'S SANCTUARY", "PEDDLER & BLOOD ALTAR",      C_CYAN,    "◈"),
        "exit":               ("RETURN TO CORRIDOR",   "STEP BACK OUTSIDE",          C_SILVER,  "◄"),
    }

    def __init__(self, x, y, room_type, room_id="", label=None, subtitle=None, locked=False):
        self.x = float(x)
        self.y = float(y)
        self.room_type = room_type
        self.room_id = room_id or f"{room_type}_{int(x)}"
        def_lbl, def_sub, col, sym = self._SPECS.get(room_type, ("STONE CHAMBER", "RECESSED ARCHWAY", C_PARCH, "◈"))
        self.label = label or def_lbl
        self.subtitle = subtitle or def_sub
        self.color = col
        self.symbol = sym
        self.locked = bool(locked)
        self.rect = pygame.Rect(int(x) - 52, int(y) - 154, 104, 154)
        self.phase = random.uniform(0.0, math.pi * 2.0)
        self.alive = True
        self._trigger_cd = 0.0

    def is_cleared(self):
        st = gs.side_room_states.get(self.room_id, {})
        return bool(st.get("cleared", False) or st.get("spent", False))

    def update(self, pl, dt):
        self.phase += 0.055 * dt
        if self._trigger_cd > 0:
            self._trigger_cd = max(0.0, self._trigger_cd - dt)
        if not pl or not pl.alive or gs.iris_state != "none":
            return
        if gs.dialogue_active and gs.dialogue_blocking:
            return
        if self._trigger_cd <= 0 and gs.frame_interact_pressed and self.rect.colliderect(pl.rect):
            if self.locked:
                self._trigger_cd = 20.0
                audio.play("parry", 0.35)
                gs.announce("SEALED — SLAY ALL TRIAL FOES FIRST!", C_CRIMSON, 75)
                return
            if self.room_type == "trial_arena" and self.is_cleared():
                self._trigger_cd = 20.0
                gs.announce("TRIAL ALREADY CONQUERED", C_GREY, 65)
                return
            self._trigger_cd = 30.0
            audio.play("door_enter", 0.72, pitch_var=False)
            if self.room_type == "exit":
                gs.pending_side_room_action = ("exit", None)
            else:
                gs.pending_side_room_action = ("enter", self)

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -200 or sx > WIDTH + 200:
            return

        cleared = self.is_cleared() and self.room_type == "trial_arena"
        sealed = self.locked or cleared
        pulse = 0.65 + 0.35 * math.sin(self.phase * 1.4)
        accent = C_STONE2 if sealed else self.color

        # Grounded gothic stone buttress facade integrating the doorway into castle architecture
        butt_w = 176
        butt_h = 204
        bx = sx - butt_w // 2
        by = sy - butt_h
        pygame.draw.rect(surf, (22, 18, 28), (bx, by + 26, butt_w, butt_h - 26))
        # Stepped crenellated top cornice on the buttress pier
        pygame.draw.rect(surf, (30, 24, 38), (bx - 8, by + 16, butt_w + 16, 14))
        pygame.draw.line(surf, C_TARNISH if not sealed else C_STONE2, (bx - 8, by + 16), (bx + butt_w + 8, by + 16), 2)
        for mx in range(bx - 4, bx + butt_w - 14, 36):
            pygame.draw.rect(surf, (28, 22, 36), (mx, by + 2, 20, 14))
            pygame.draw.rect(surf, C_STONE2, (mx, by + 2, 20, 14), 1)
        # Ashlar stone course joints on left & right piers
        pygame.draw.rect(surf, C_STONE2, (bx, by + 26, butt_w, butt_h - 26), 2)
        for ry in range(by + 52, sy - 10, 26):
            pygame.draw.line(surf, (13, 10, 18), (bx + 2, ry), (bx + 36, ry), 1)
            pygame.draw.line(surf, (13, 10, 18), (bx + butt_w - 36, ry), (bx + butt_w - 2, ry), 1)

        # Render the pixel-art stone archway door flush on the ground inside the buttress!
        near = gs.player and self.rect.colliderect(gs.player.rect)
        door_img = (assets.DOOR_OPEN if (near and not sealed and assets.DOOR_OPEN) else assets.DOOR_IDLE)
        if door_img is not None:
            dx = sx - door_img.get_width() // 2
            dy = sy - door_img.get_height()
            if not sealed:
                glow(surf, accent, sx, dy + door_img.get_height() // 2, 66, int(34 * pulse))
                rim = assets.get_rim_silhouette(door_img, accent, thickness=2)
                surf.blit(rim, (dx - 3, dy - 3))
            img = door_img.copy() if sealed else door_img
            if sealed:
                img.fill((88, 86, 98, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(img, (dx, dy))
        else:
            pygame.draw.rect(surf, (10, 8, 16), (sx - 44, sy - 140, 88, 140), border_radius=8)
            pygame.draw.rect(surf, accent, (sx - 44, sy - 140, 88, 140), 2, border_radius=8)

        # Twin flanking wall-mounted iron braziers on the buttress pilasters
        for side_x in (bx + 18, bx + butt_w - 18):
            scy = sy - 92
            pygame.draw.rect(surf, C_STONE2, (side_x - 4, scy, 8, 16))
            if not sealed:
                glow(surf, C_ORANGE if self.room_type != "wayfarer_sanctuary" else C_CYAN, side_x, scy - 6, 36, int(45 * pulse))
                pygame.draw.circle(surf, C_GOLD if self.room_type != "wayfarer_sanctuary" else C_CYAN, (side_x, scy - 5), int(3 + pulse))

        # Threshold step grounding the facade seamlessly to flagstones
        pygame.draw.rect(surf, (44, 38, 52), (bx - 6, sy - 6, butt_w + 12, 6))
        pygame.draw.line(surf, C_TARNISH if not sealed else C_STONE2, (bx - 6, sy - 6), (bx + butt_w + 6, sy - 6), 1)

    def draw_prompt(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -200 or sx > WIDTH + 200:
            return
        cleared = self.is_cleared() and self.room_type == "trial_arena"
        sealed = self.locked or cleared
        accent = C_GREY if sealed else self.color
        near = gs.player and self.rect.colliderect(gs.player.rect)
        y_bob = int(math.sin(self.phase * 2.0) * 3) if (near and not sealed) else 0
        top_y = sy - 208

        if near:
            if self.locked:
                _draw_prompt_pill(surf, "SEALED — DEFEAT TRIAL FOES", C_CRIMSON, sx, top_y - 44)
            elif cleared:
                _draw_prompt_pill(surf, f"{self.label} (CONQUERED)", C_GREY, sx, top_y - 44)
            else:
                verb = "EXIT" if self.room_type == "exit" else "ENTER"
                _draw_prompt_pill(surf, f"[{_interact_label()}] {verb}: {self.label}", C_WHITE, sx, top_y - 56 + y_bob, subtext=self.subtitle, sub_col=accent)
        else:
            tag = f"{self.symbol} {self.label}" + (" ✓" if cleared else (" [LOCKED]" if self.locked else ""))
            _draw_prompt_pill(surf, tag, accent, sx, top_y - 34)

    def draw_light(self, light, cx):
        sx, sy = int(self.x - cx), int(self.y)
        if sx < -240 or sx > WIDTH + 240:
            return
        cleared = self.is_cleared() and self.room_type == "trial_arena"
        if not self.locked and not cleared:
            pulse = 0.7 + 0.3 * math.sin(self.phase * 1.4)
            glow(light, self.color, sx, sy - 102, 145, int(55 * pulse))
