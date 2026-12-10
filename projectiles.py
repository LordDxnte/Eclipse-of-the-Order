"""Projectiles (full 16-bit pixel-art sprites), HolyPillar, parry/unblockable resolution, Inquisitor counter-arcs, and poison tick helpers."""
import math
import random
import pygame
from config import (
    GROUND_Y, POSTURE_DMG, ENEMY_DAMAGE_TABLE, VESSEL_GAIN_SLASH,
    C_RED, C_CRIMSON, C_CYAN, C_TEAL, C_ORANGE, C_PURPLE, C_WHITE,
    C_GOLD, C_HOLY, C_PLAGUE, C_SILVER, C_BLOOD,
)
from assets import assets
from audio import audio
from state import gs
from vfx import (
    spawn_particles, spawn_parry_vfx, spawn_shockwave,
    spawn_decal, spawn_dmg_number, spawn_blade_trail,
)


def _vampiric_leech(attacker, pl):
    if (
        attacker and getattr(attacker, "alive", False)
        and getattr(attacker, "elite", False)
        and getattr(attacker, "elite_mod", None) == "vampiric"
    ):
        max_hp = getattr(attacker, "HP", getattr(attacker, "MAX_HP", attacker.hp))
        if attacker.hp < max_hp:
            healed = min(2, max_hp - attacker.hp)
            attacker.hp += healed
            spawn_dmg_number(attacker.rect.centerx, attacker.rect.y - 12, f"+{healed}", C_BLOOD)
            spawn_particles(attacker.rect.centerx, attacker.rect.centery, 8, [C_BLOOD, C_RED, C_WHITE], speed=3.5, gravity=-0.08)


def on_successful_parry():
    gs.run["parries_this_run"] = gs.run.get("parries_this_run", 0) + 1
    gs.meta["total_parries"] = gs.meta.get("total_parries", 0) + 1

    if gs.meta["total_parries"] >= 10:
        gs.unlock_feat("parry_10")
    if gs.meta["total_parries"] >= 50:
        gs.unlock_feat("parry_50")

    if gs.run_has("parry_master") and gs.player:
        gs.run["parry_heal_counter"] = gs.run.get("parry_heal_counter", 0) + 1
        if gs.run["parry_heal_counter"] >= 3:
            gs.run["parry_heal_counter"] = 0
            if hasattr(gs.player, "heal"):
                gs.player.heal(15)
            else:
                gs.player.hp = min(gs.player.max_hp, gs.player.hp + 15)
            gs.announce("PARRY MASTER — +15 HP RESTORED", C_SILVER, 80)
            spawn_particles(gs.player.rect.centerx, gs.player.rect.centery, 10, [C_SILVER, C_WHITE], speed=3, gravity=-0.1)

    if gs.curse_active("parry_boon") and gs.player:
        gs.player.mana = gs.player.max_mana

    if gs.has_synergy("temporal_edge") and gs.player:
        max_dashes = 2 if gs.run_has("swiftness") else 1
        if gs.player.dash_charges < max_dashes:
            gs.player.dash_charges += 1
        else:
            gs.player.dash_cd = 0.0
        spawn_particles(gs.player.rect.centerx, gs.player.rect.centery, 12, [C_CYAN, C_WHITE], speed=4.5, gravity=-0.06, streak=True)
        gs.announce("TEMPORAL EDGE — DASH REFUNDED!", C_CYAN, 65)

    # Boss Talisman (Vaelor): Seal of the Hollow Inquisitor counter-arc
    if gs.talisman_active("inquisitor") and gs.player and gs.player.alive:
        pl = gs.player
        d = 1 if pl.facing_r else -1
        arc_dmg = max(2, int(round((4 + gs.run_atk_bonus()) * gs.run_dmg_mult())))
        gs.player_projs.append(Proj(
            pl.rect.centerx + d * 24, pl.rect.centery,
            d * 11.5, 0.0,
            C_ORANGE, 14, speed=11.5, shooter=pl,
            ptype="player_wave", damage=arc_dmg, piercing=True,
        ))
        spawn_blade_trail(pl.rect.centerx + d * 22, pl.rect.centery, pl.facing_r, style="vaelor_ember", life=13.0)
        spawn_particles(pl.rect.centerx + d * 26, pl.rect.centery, 12, [C_TEAL, C_ORANGE, C_GOLD], speed=5.5, streak=True)


def resolve_melee_vs_parry(enemy, pl, unblockable=False, dmg_override=None):
    """Resolve an enemy melee hit against the player (handling Parries & Unblockable Crimson attacks)."""
    if pl.parry_state == "active" and not unblockable:
        pl.parry_state = "none"
        pl.parry_cd = 5
        pl.invincible = max(pl.invincible, 18)

        # Cancel enemy swing cleanly so it cannot double-hit, and release attack token
        enemy.melee_a = 0.0
        if hasattr(enemy, "melee_windup"):
            enemy.melee_windup = 0.0
        if hasattr(enemy, "lunge_t"):
            enemy.lunge_t = 0.0
        enemy.melee_hit_this_swing = True
        gs.release_attack_token(enemy)
        if hasattr(enemy, "apply_knockback"):
            enemy.apply_knockback(pl.rect.centerx, 13.5)

        recoil_dir = 1.0 if pl.facing_r else -1.0
        gs.trigger_hit_feel(
            hit_stop=4.0, shake=9.0, zoom=1.035, zoom_hold=7.0,
            flash_col=C_WHITE, flash_alpha=42, flash_dur=4.0,
            recoil_x=recoil_dir * 10.0,
        )

        # Sekiro-style Posture damage on melee parry
        is_boss_tier = getattr(enemy, "is_sovereign_boss", False) or getattr(enemy, "is_midboss", False)
        if hasattr(enemy, "add_posture"):
            if getattr(enemy, "instant_parry_break", False):
                enemy.add_posture(enemy.posture_max)
            else:
                enemy.add_posture(POSTURE_DMG["parry"])
            if getattr(enemy, "posture_broken", False) and is_boss_tier:
                enemy.stun_t = max(enemy.stun_t, 220.0)
        elif hasattr(enemy, "stagger_meter"):
            enemy.stagger_meter += 1.0
            if getattr(enemy, "instant_parry_break", False):
                enemy.stagger_meter = max(enemy.stagger_meter, enemy.stagger_threshold)
            if enemy.stagger_meter >= enemy.stagger_threshold:
                stun_dur = 250 if is_boss_tier else 220
                if hasattr(enemy, "_trigger_stagger"):
                    enemy._trigger_stagger(stun_dur)
                else:
                    enemy.state = "stunned"
                    enemy.stun_t = stun_dur
                    enemy.stagger_meter = 0
                    gs.announce("POSTURE BROKEN!", C_GOLD, 80)

        spawn_parry_vfx(pl.rect.centerx, pl.rect.centery, pl.facing_r)
        audio.play("parry", 1.0)

        if hasattr(pl, "on_parry_success"):
            pl.on_parry_success(is_melee=True)
        else:
            pl.mana = min(pl.max_mana, pl.mana + 15 + gs.forge_parry_mana_bonus())
            if gs.curse_active("parry_boon"):
                pl.mana = pl.max_mana
            if gs.talisman_active("voidwarden"):
                pl.mana = min(pl.max_mana, pl.mana + 8)
                gs.talisman_voidwarden_on_parry()
                gs.announce("VOID WARDEN — ENEMIES SLOWED!", C_CYAN, 70)

        if gs.run_has("thorn_mantle"):
            enemy.take_damage(3, pl.rect.centerx, unblockable=True, knockback=0.0, posture=0.0, dmg_color=C_GOLD)
            spawn_particles(enemy.rect.centerx, enemy.rect.centery, 8, [C_PLAGUE, C_WHITE], speed=4)

        gs.add_combo(2)
        on_successful_parry()
        return True
    else:
        was_hp = pl.hp
        dmg = dmg_override if dmg_override is not None else getattr(enemy, "melee_damage", ENEMY_DAMAGE_TABLE["grunt"])
        src = getattr(enemy, "display_name", "HOLLOW FOE")
        if unblockable and pl.parry_state == "active":
            pl.parry_state = "none"
            gs.announce("UNBLOCKABLE — DODGE!", C_CRIMSON, 55)
        pl.take_damage(dmg, src, attacker=enemy, unblockable=unblockable)
        if pl.hp < was_hp:
            _vampiric_leech(enemy, pl)
        return True


def apply_poison_tick(enemy, dt):
    if not hasattr(enemy, "poison_timer") or enemy.poison_timer <= 0:
        return
    prev_tick = int(enemy.poison_timer)
    enemy.poison_timer = max(0.0, enemy.poison_timer - dt)
    tick_rate = 20 if getattr(enemy, "fast_poison", False) else 40
    if (prev_tick // tick_rate) != (int(enemy.poison_timer) // tick_rate):
        rot_syn = gs.has_synergy("ossuary_rot")
        posture_tick = 12.0 if rot_syn else 0.0
        enemy.take_damage(1, enemy.rect.centerx, unblockable=True, posture=posture_tick, dmg_color=C_TEAL if rot_syn else C_PURPLE)
        spawn_particles(
            enemy.rect.centerx, enemy.rect.y + 10, 4,
            [C_TEAL, C_PLAGUE] if rot_syn else [C_PLAGUE, C_PURPLE],
            speed=2, gravity=-0.1, sz=(2, 4),
        )


def _blit_rotated_proj(surf, img, sx, sy, angle_deg, tint=None, scale=1.0, alpha=255):
    """Rotate, optionally scale/tint, and blit a projectile sprite centered at (sx, sy)."""
    work = img
    if scale != 1.0:
        nw = max(1, int(round(work.get_width() * scale)))
        nh = max(1, int(round(work.get_height() * scale)))
        work = pygame.transform.scale(work, (nw, nh))
    if tint is not None:
        work = work.copy()
        work.fill((*tint[:3], 255), special_flags=pygame.BLEND_RGBA_MULT)
    rot = pygame.transform.rotate(work, angle_deg)
    if alpha < 255:
        rot.set_alpha(alpha)
    surf.blit(rot, (sx - rot.get_width() // 2, sy - rot.get_height() // 2))


class Proj:
    def __init__(
        self, x, y, vx, vy, color=C_RED, radius=7,
        homing=False, target=None, speed=5, shooter=None,
        ptype="generic", damage=1, piercing=False, poison=False
    ):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(vx, vy)
        self.color = color
        self.radius = radius
        self.alive = True
        self.trail = []
        self.homing = homing
        self.target = target
        self.speed = speed
        self.shooter = shooter
        self.ptype = ptype
        self.damage = damage
        self.piercing = bool(piercing or (ptype == "player_bolt" and gs.run_has("astral_lens")))
        self.poison = poison
        self.parried = False
        self.age = 0.0
        self.hit_ids = set()
        self._mana_refunded = False

    def deflect(self):
        spd = max(9.0, self.vel.length() * 1.40)
        if self.shooter and getattr(self.shooter, "alive", False):
            dx = self.shooter.rect.centerx - self.pos.x
            dy = self.shooter.rect.centery - self.pos.y
            d = max(1.0, math.hypot(dx, dy))
            self.vel = pygame.Vector2(dx / d * spd, dy / d * spd)
        else:
            self.vel = -self.vel * 1.40
        self.homing = False
        self.color = C_CYAN
        self.parried = True

    def update(self, pl, dt):
        self.age += dt
        if self.homing and self.target and getattr(self.target, "alive", False):
            dx = self.target.rect.centerx - self.pos.x
            dy = self.target.rect.centery - self.pos.y
            d = max(1.0, math.hypot(dx, dy))
            self.vel += (pygame.Vector2(dx / d * self.speed, dy / d * self.speed) - self.vel) * 0.05 * dt

        self.trail.append((self.pos.x, self.pos.y))
        if len(self.trail) > 9:
            self.trail.pop(0)
        self.pos += self.vel * dt

        if self.pos.x < -500 or self.pos.x > gs.floor_w + 500 or self.pos.y > 1200 or self.pos.y < -250:
            self.alive = False
            return

        if self.ptype in ("player_bolt", "player_wave", "player_ult"):
            # Smash breakable dungeon props in the projectile's path
            for brk in gs.breakables:
                if brk.alive and brk.rect.inflate(10, 10).collidepoint(self.pos):
                    brk.shatter(self.pos.x)
                    if not self.piercing:
                        self.alive = False
                        return

            targets = gs.all_combat_targets()
            for e in targets:
                eid = id(e)
                if eid in self.hit_ids:
                    continue
                if e.rect.collidepoint(self.pos):
                    self.hit_ids.add(eid)
                    kb = 6.0 if self.ptype == "player_wave" else 3.0
                    is_runic = (self.radius >= 10 and self.ptype == "player_bolt")
                    is_crit = is_runic or (random.random() < gs.forge_crit_chance())
                    dmg = self.damage
                    posture_hit = POSTURE_DMG["bolt"]
                    if gs.run_has("blight_fang") and getattr(e, "poison_timer", 0) > 0:
                        dmg = int(round(dmg * 1.25))
                        posture_hit *= 1.25
                    if is_crit and not is_runic:
                        dmg = max(dmg + 1, int(round(dmg * 1.5)))
                    e.take_damage(
                        dmg, self.pos.x, knockback=kb,
                        posture=posture_hit,
                        dmg_color=C_GOLD if is_crit else C_PURPLE,
                        crit=is_crit,
                    )
                    if gs.player and hasattr(gs.player, "charge_vessel"):
                        gs.player.charge_vessel(VESSEL_GAIN_SLASH * 0.5)
                    if self.ptype == "player_bolt" and gs.run_has("astral_lens") and not self._mana_refunded and gs.player:
                        self._mana_refunded = True
                        gs.player.mana = min(gs.player.max_mana, gs.player.mana + 10)
                    if self.poison and hasattr(e, "poison_timer"):
                        e.poison_timer = 200
                    spawn_particles(self.pos.x, self.pos.y, 10, [C_PURPLE, C_WHITE, C_CYAN], speed=4, streak=True)
                    if not self.piercing:
                        self.alive = False
                        break
            return

        if self.parried:
            check_targets = []
            if self.shooter and getattr(self.shooter, "alive", False):
                check_targets.append(self.shooter)
            for e in gs.all_combat_targets():
                if e is not self.shooter:
                    check_targets.append(e)
            for tgt in check_targets:
                if tgt.rect.inflate(12, 12).collidepoint(self.pos):
                    self.alive = False
                    recoil_dir = 1.0 if self.vel.x >= 0 else -1.0
                    deflect_dmg = 3 + (4 if gs.run_has("eclipse_shard") else 0)
                    shatter_syn = gs.has_synergy("shattering_veil")
                    posture_hit = getattr(tgt, "posture_max", 200.0) if shatter_syn else POSTURE_DMG["deflect"]
                    tgt.take_damage(
                        deflect_dmg, self.pos.x, unblockable=True, knockback=8.0,
                        posture=posture_hit, dmg_color=C_GOLD, crit=True,
                    )
                    if shatter_syn:
                        spawn_shockwave(tgt.rect.centerx, tgt.rect.centery, 160, C_CYAN, C_GOLD, 18.0)
                        gs.announce("SHATTERING VEIL — POSTURE BROKEN!", C_CYAN, 85)
                    gs.trigger_hit_feel(
                        hit_stop=2.5, shake=5.5, zoom=1.02, zoom_hold=4.0,
                        recoil_x=recoil_dir * 7.5,
                    )
                    spawn_particles(self.pos.x, self.pos.y, 14, [C_CYAN, C_WHITE, C_GOLD], speed=5, streak=True)
                    audio.play("parry", 0.75)
                    return

        if not self.parried and pl and pl.alive:
            if math.hypot(pl.rect.centerx - self.pos.x, pl.rect.centery - self.pos.y) < self.radius + 14:
                if pl.parry_state == "active":
                    self.deflect()
                    pl.invincible = max(pl.invincible, 18)
                    recoil_dir = 1.0 if pl.facing_r else -1.0
                    gs.trigger_hit_feel(
                        hit_stop=3.0, shake=6.5, zoom=1.025, zoom_hold=5.0,
                        recoil_x=recoil_dir * 9.0,
                    )
                    spawn_parry_vfx(pl.rect.centerx, pl.rect.centery, pl.facing_r)
                    spawn_particles(int(self.pos.x), int(self.pos.y), 14, [C_CYAN, C_WHITE, C_GOLD], speed=5, gravity=-0.05, streak=True)
                    gs.add_combo(1)
                    if hasattr(pl, "on_parry_success"):
                        pl.on_parry_success(is_melee=False)
                    else:
                        pl.mana = min(pl.max_mana, pl.mana + 15 + gs.forge_parry_mana_bonus())
                        if gs.curse_active("parry_boon"):
                            pl.mana = pl.max_mana
                        if gs.talisman_active("voidwarden"):
                            pl.mana = min(pl.max_mana, pl.mana + 8)
                            gs.talisman_voidwarden_on_parry()
                            gs.announce("VOID WARDEN — ENEMIES SLOWED!", C_CYAN, 70)
                    audio.play("parry", 0.9)
                    on_successful_parry()
                else:
                    self.alive = False
                    was_hp = pl.hp
                    dmg = self.damage if self.damage >= 5 else ENEMY_DAMAGE_TABLE["wraith_bolt"]
                    src = getattr(self.shooter, "display_name", "VOID BOLT")
                    pl.take_damage(dmg, src)
                    if pl.hp < was_hp:
                        _vampiric_leech(self.shooter, pl)

    def draw(self, surf, cx):
        sx, sy = int(self.pos.x - cx), int(self.pos.y)
        ang_deg = -math.degrees(math.atan2(self.vel.y, self.vel.x))

        # 1. Sovereign Aetheria Golden Fireballs (proj_fireball.png)
        if self.ptype == "flaming_gold" and assets.PROJ_FIREBALL:
            tint = (90, 235, 255) if self.parried else None
            if self.parried:
                assets.draw_glow(surf, C_CYAN, sx, sy, 28, 65)
            _blit_rotated_proj(surf, assets.PROJ_FIREBALL, sx, sy, ang_deg, tint=tint)
            return

        # 2. Seraph Holy Spears (proj_spear.png)
        if self.ptype == "spearhead" and getattr(assets, "PROJ_SPEAR", None):
            tint = (90, 235, 255) if self.parried else None
            if self.parried:
                assets.draw_glow(surf, C_CYAN, sx, sy, 26, 65)
            _blit_rotated_proj(surf, assets.PROJ_SPEAR, sx, sy, ang_deg, tint=tint)
            return

        # 3. Vaelor Spinning Ghost-Fire Censer Orbs (proj_censer.png)
        if self.ptype == "censer_spark" and getattr(assets, "PROJ_CENSER", None):
            spin_deg = -(self.age * 11.0)
            tint = (90, 235, 255) if self.parried else ((255, 190, 120) if self.color == C_ORANGE else None)
            assets.draw_glow(surf, C_CYAN if self.parried else self.color, sx, sy, 26, 48)
            _blit_rotated_proj(surf, assets.PROJ_CENSER, sx, sy, spin_deg, tint=tint)
            return

        # 4. Wide Crescent Energy Waves (player_wave / player_ult -> proj_darkwave.png)
        if self.ptype in ("player_wave", "player_ult") and assets.PROJ_DARKWAVE:
            tint = None
            if self.color == C_ORANGE:
                tint = (255, 190, 90)
            elif self.color == C_PURPLE:
                tint = (195, 130, 255)
            _blit_rotated_proj(surf, assets.PROJ_DARKWAVE, sx, sy, ang_deg, tint=tint, alpha=235)
            return

        # 5. Void / Wraith / Arcane / Player Bolts (proj_bolt.png)
        if self.ptype in ("player_bolt", "wraith_bolt", "arcane_orb", "generic") and getattr(assets, "PROJ_BOLT", None):
            scale = 1.28 if self.radius >= 10 else 1.0
            tint = None
            if self.parried:
                tint = (110, 245, 255)
                assets.draw_glow(surf, C_CYAN, sx, sy, 24, 60)
            elif self.poison:
                tint = (145, 255, 165)
            elif self.radius >= 10:
                assets.draw_glow(surf, self.color, sx, sy, 24, 52)
            _blit_rotated_proj(surf, assets.PROJ_BOLT, sx, sy, ang_deg, tint=tint, scale=scale)
            return

        # Procedural fallback (only if PNGs are missing)
        if self.ptype == "censer_spark":
            col = C_CYAN if self.parried else self.color
            ring_col = C_WHITE if self.parried else C_TEAL
            for i, (tx, ty) in enumerate(self.trail):
                a = int(150 * i / max(1, len(self.trail)))
                r = max(2, int(self.radius * 0.75 * (i / max(1, len(self.trail)))))
                ts = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(ts, (*col, a), (r, r), r)
                surf.blit(ts, (int(tx - cx) - r, int(ty) - r))
            spin = self.age * 0.28
            r = self.radius
            pts = [
                (sx + int(math.cos(spin + k * math.pi / 2) * (r + 3)), sy + int(math.sin(spin + k * math.pi / 2) * (r + 3)))
                for k in range(4)
            ]
            pygame.draw.polygon(surf, col, pts)
            pygame.draw.polygon(surf, ring_col, pts, 2)
            pygame.draw.circle(surf, C_WHITE, (sx, sy), max(2, r // 2))
            return

        for i, (tx, ty) in enumerate(self.trail):
            a = int(140 * i / max(1, len(self.trail)))
            r = max(1, self.radius - int((len(self.trail) - i) * 0.6))
            ts = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(ts, (*self.color, a), (r, r), r)
            surf.blit(ts, (int(tx - cx) - r, int(ty) - r))
        for r, a in [(self.radius * 3, 25), (self.radius * 2, 55), (self.radius, 255)]:
            s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(s, (*self.color, a), (r, r), r)
            surf.blit(s, (sx - r, sy - r))


class HolyPillar:
    def __init__(self, x, warn=60, damage=None, source_name="HOLY PILLAR", color_main=None, color_core=None):
        self.x = float(x)
        self.w = 56
        self.state = "warn"
        self.timer = float(warn)
        self.warn_max = max(1.0, float(warn))
        self.alive = True
        self.alpha = 0
        self.damage = ENEMY_DAMAGE_TABLE["seraph"] if damage is None else int(damage)
        self.source_name = source_name
        self.color_main = color_main or C_GOLD
        self.color_core = color_core or C_WHITE
        self.ground_y = int(gs.get_ground_y(x))
        self.rect = pygame.Rect(int(x) - self.w // 2, 0, self.w, self.ground_y)

    def update(self, pl, dt):
        if self.state == "warn":
            self.timer -= dt
            self.alpha = min(155, int(155 * (1.0 - self.timer / self.warn_max)))
            if self.timer <= 0:
                self.state = "active"
                self.timer = 14.0
                self.alpha = 255
                gs.trigger_hit_feel(shake=5.0)
                spawn_decal(self.x, "scorch", width=80, y=self.ground_y)
                spawn_particles(
                    self.x, self.ground_y, 14,
                    [self.color_main, C_HOLY, self.color_core],
                    speed=6, direction=-math.pi / 2, spread=math.pi, gravity=0.15,
                )
        elif self.state == "active":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "fade"
                self.timer = 26.0
            if pl and pl.alive and self.rect.colliderect(pl.rect):
                pl.take_damage(self.damage, self.source_name)
        elif self.state == "fade":
            self.timer -= dt
            self.alpha = max(0, int(255 * (self.timer / 26.0)))
            if self.timer <= 0:
                self.alive = False

    def draw(self, surf, cx):
        sx = int(self.x - cx)
        gy = self.ground_y
        if self.state == "warn":
            prog = 1.0 - max(0.0, self.timer / self.warn_max)
            ring_w = max(14, int(self.w * (1.35 - 0.35 * prog)))
            pygame.draw.ellipse(surf, (*C_CRIMSON, 175), (sx - ring_w // 2, gy - 12, ring_w, 18), 2)
            ws = pygame.Surface((self.w, gy), pygame.SRCALPHA)
            ws.fill((*self.color_main, int(self.alpha * 0.22)))
            surf.blit(ws, (sx - self.w // 2, 0))
            pygame.draw.line(surf, C_CRIMSON, (sx, 0), (sx, gy), 1)
        else:
            ps = pygame.Surface((self.w, gy), pygame.SRCALPHA)
            pygame.draw.rect(ps, (*self.color_main, int(self.alpha * 0.58)), (0, 0, self.w, gy))
            pygame.draw.rect(ps, (*self.color_core, self.alpha), (self.w // 4, 0, self.w // 2, gy))
            surf.blit(ps, (sx - self.w // 2, 0))
            pygame.draw.ellipse(surf, (*self.color_core, self.alpha), (sx - self.w // 2 - 8, gy - 17, self.w + 16, 26))
