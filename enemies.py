"""Enemy classes: EnemyBase, TrainingDummy, Grunt, Bulwark, Wraith, Seraph, AshStalker, OrderChampion, WardenVaelor, Boss."""
import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, RELIC_DEFS, STORY_DIALOGUE, ELITE_MODIFIERS,
    POSTURE_MAX, POSTURE_REGEN_DELAY, POSTURE_BASE_REGEN,
    POSTURE_MIN_REGEN_MULT, POSTURE_DEATHBLOW_WINDOW,
    ENEMY_DAMAGE_TABLE, ENEMY_POSTURE_MULT,
    VAELOR_INTRO_TITLE, VAELOR_INTRO_SUBTITLE,
    C_RED, C_CRIMSON, C_DKRED, C_ORANGE, C_GOLD, C_TARNISH, C_WHITE, C_CYAN, C_TEAL,
    C_PURPLE, C_RUNEGLOW, C_GREY, C_HOLY, C_PLAGUE, C_VOID, C_STONE, C_STONE2,
    C_PARCH, C_PARCH2, C_BLOOD, C_SILVER,
)
from assets import assets, draw_text, draw_status_badge
from audio import audio
from state import gs
from input_handler import get_action_prompt
from vfx import (
    spawn_particles, spawn_dmg_number, spawn_shockwave, spawn_decal,
    spawn_debris, spawn_barrier_shatter, draw_weapon_glint,
    VoidTear, void_tears,
)
from projectiles import Proj, HolyPillar, apply_poison_tick, resolve_melee_vs_parry
from interactables import EssenceDrop, RelicPickup


def _exec_btn():
    return get_action_prompt("atk")


def _blit_anchored(surf, img, rect, cx, pull_x=0, y_off=0, flash=False, rim_col=None, rim_thick=2, center_y=False):
    """Blit sprite centered horizontally and bottom-aligned (or vertically centered) to rect."""
    w, h = img.get_size()
    dx = rect.centerx - int(cx) - w // 2 + int(pull_x)
    dy = (rect.centery - h // 2 if center_y else rect.bottom - h) + int(y_off)
    if flash:
        surf.blit(assets.get_white_flash(img), (dx, dy))
        return dx, dy
    if rim_col is not None:
        pad = max(1, min(4, int(rim_thick))) + 1
        surf.blit(assets.get_rim_silhouette(img, rim_col, thickness=rim_thick), (dx - pad, dy - pad))
    surf.blit(img, (dx, dy))
    return dx, dy


class EnemyBase:
    is_sovereign_boss = False
    is_midboss = False
    bestiary_id = "grunt"

    def __init__(self):
        self.alive = True
        self.hit_timer = 0.0
        self.flash_timer = 0.0
        self.poison_timer = 0.0
        self.projs = []
        self.projectiles = self.projs

        self._posture_archetype = "grunt"
        self._posture_extra_mult = 1.0
        self.posture = 0.0
        self.posture_max = float(POSTURE_MAX)
        self.posture_regen_delay = 0.0
        self.posture_broken = False
        self.stun_t = 0.0

        self.melee_damage = ENEMY_DAMAGE_TABLE["grunt"]
        self.display_name = "HOLLOW FOE"

        self.kb_vx = 0.0
        self.kb_dust_t = 0.0
        self.kb_resist = 1.0
        self.melee_windup = 0.0
        self.WINDUP_DUR = 18.0
        self.windup_dir = 1
        self.melee_a = 0.0
        self.MELEE_DUR = 12
        self.melee_recovery = 0.0
        self.RECOVERY_DUR = 22.0
        self.melee_hit_this_swing = False
        self.elite = False
        self.elite_mod = None
        self.arcane_cd = 150.0
        self.instant_parry_break = False

    @property
    def stagger_meter(self):
        return self.posture

    @stagger_meter.setter
    def stagger_meter(self, value):
        if value <= 0:
            self.posture = 0.0
            self.posture_broken = False
        else:
            delta = float(value) - self.posture
            if 0.0 < delta <= 5.0:
                self.add_posture(delta * 42.0)
            else:
                self.posture = min(self.posture_max, float(value))
                self.posture_regen_delay = float(POSTURE_REGEN_DELAY)

    @property
    def stagger_threshold(self):
        return self.posture_max

    @stagger_threshold.setter
    def stagger_threshold(self, value):
        if value >= 20.0:
            self.posture_max = float(value)

    def _windup_mult(self):
        return 0.90 if gs.ascension_active("asc_swift") else 1.0

    def _swift_mult(self):
        return 1.18 if gs.ascension_active("asc_swift") else 1.0

    def _init_posture(self, archetype, extra_mult=1.0):
        self._posture_archetype = archetype
        self._posture_extra_mult = float(extra_mult)
        base_mult = ENEMY_POSTURE_MULT.get(archetype, 1.0)
        curse_mult = 1.0 + gs.ascension_count() * 0.12
        poise_mult = 1.25 if gs.ascension_active("asc_poise") else 1.0
        elite_mult = ENEMY_POSTURE_MULT["elite"] if self.elite else 1.0
        self.posture_max = float(POSTURE_MAX * base_mult * self._posture_extra_mult * curse_mult * poise_mult * elite_mult)

    def _max_hp_val(self):
        if hasattr(self, "MAX_HP"):
            return max(1, int(self.MAX_HP))
        if hasattr(self, "HP"):
            return max(1, int(self.HP))
        return max(1, int(getattr(self, "hp", 1)))

    def posture_pct(self):
        return max(0.0, min(1.0, self.posture / max(1.0, self.posture_max)))

    def add_posture(self, amount):
        if not self.alive or amount <= 0:
            return
        if self.is_sovereign_boss and getattr(self, "ph", 1) == 2 and not getattr(self, "p2_vuln", True):
            return
        scaled = float(amount) * 32.0 if amount <= 2.0 else float(amount)
        scaled *= gs.run_posture_mult()
        self.posture_regen_delay = float(POSTURE_REGEN_DELAY)
        self.posture = min(self.posture_max, self.posture + scaled)
        if self.posture >= self.posture_max and getattr(self, "state", "") != "stunned":
            self._trigger_stagger(POSTURE_DEATHBLOW_WINDOW)

    def _tick_posture(self, dt):
        if getattr(self, "state", "") == "stunned":
            self.posture_broken = True
            return
        self.posture_broken = False
        if self.posture_regen_delay > 0:
            self.posture_regen_delay = max(0.0, self.posture_regen_delay - dt)
        elif self.posture > 0:
            hp_ratio = max(0.0, min(1.0, float(self.hp) / float(self._max_hp_val())))
            regen_mult = POSTURE_MIN_REGEN_MULT + (1.0 - POSTURE_MIN_REGEN_MULT) * hp_ratio
            asc_regen = (1.0 + gs.ascension_count() * 0.06) * (1.22 if gs.ascension_active("asc_poise") else 1.0)
            self.posture = max(0.0, self.posture - POSTURE_BASE_REGEN * regen_mult * asc_regen * dt)

    def _spread_ossuary_rot(self):
        if not gs.has_synergy("ossuary_rot"):
            return
        for other in gs.all_combat_targets():
            if other is self or not other.alive:
                continue
            if math.hypot(other.rect.centerx - self.rect.centerx, other.rect.centery - self.rect.centery) <= 230:
                if hasattr(other, "poison_timer"):
                    other.poison_timer = max(other.poison_timer, 220.0)
                    spawn_particles(other.rect.centerx, other.rect.centery, 6, [C_TEAL, C_PLAGUE], speed=3.5)

    def receive_deathblow(self, source_x):
        if not self.alive:
            return
        self.posture = 0.0
        self.posture_broken = False
        self._spread_ossuary_rot()
        fatal = max(int(self.hp) + 10, self._max_hp_val() * 2, 999)
        audio.play("deathblow", 0.9)
        gs.announce("EXECUTE!", C_RED, 75)
        self.take_damage(fatal, source_x, unblockable=True, knockback=14.0, posture=0.0, dmg_color=C_GOLD, crit=True)

    def _draw_posture_bar(self, surf, center_x, y, bw=56, bh=4):
        pct = self.posture_pct()
        if pct <= 0.005 and not self.posture_broken:
            return
        bx = int(center_x - bw // 2)
        pygame.draw.rect(surf, (20, 14, 28), (bx - 1, y - 1, bw + 2, bh + 2), border_radius=2)
        fill_w = max(2, int(bw * pct))
        fx = int(center_x - fill_w // 2)
        if self.posture_broken or pct >= 0.99:
            col = C_RED if (pygame.time.get_ticks() // 90) % 2 == 0 else C_GOLD
        elif pct >= 0.70:
            col = C_ORANGE
        else:
            col = C_GOLD
        pygame.draw.rect(surf, col, (fx, y, fill_w, bh), border_radius=1)

    def _draw_status_badges(self, surf, cx, top_y):
        badges = []
        if self.poison_timer > 0:
            badges.append("plague")
        if self.posture_broken or getattr(self, "state", "") == "stunned":
            badges.append("staggered")
        if not badges:
            return
        sp = 20
        start_x = int(cx) - ((len(badges) - 1) * sp) // 2
        for i, b in enumerate(badges):
            draw_status_badge(surf, start_x + i * sp, int(top_y), b)

    def _draw_deathblow_sigil(self, surf, cx, cy, prompt_y=None):
        pulse = 0.65 + 0.35 * math.sin(pygame.time.get_ticks() * 0.014)
        r = int(11 + 4 * pulse)
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        assets.draw_glow(surf, C_RED, cx, cy, 32, int(60 * pulse))
        pygame.draw.polygon(surf, C_RED, pts)
        pygame.draw.polygon(surf, C_GOLD, pts, 2)
        pygame.draw.circle(surf, C_WHITE, (cx, cy), 3)
        ty = (cy - 34) if prompt_y is None else prompt_y
        draw_text(surf, f"EXECUTE [{_exec_btn()}]", assets.F_SM, C_RED, cx, ty, center=True)

    def make_elite(self, mod=None, rng=None):
        self.elite = True
        picker = rng.choice if rng else random.choice
        self.elite_mod = mod if mod in ELITE_MODIFIERS else picker(list(ELITE_MODIFIERS.keys()))
        self._init_posture(self._posture_archetype, self._posture_extra_mult)
        if self.elite_mod == "frenzied":
            for attr in ("MELEE_CD", "lunge_cd_max", "BEAM_CD", "DIVE_CD", "PILLAR_CD"):
                if hasattr(self, attr):
                    setattr(self, attr, max(20, int(getattr(self, attr) * 0.78)))
        return self

    def _elite_speed_mult(self):
        return (1.30 if (self.elite and self.elite_mod == "frenzied") else 1.0) * self._swift_mult()

    def _elite_aura_color(self):
        if self.elite and self.elite_mod in ELITE_MODIFIERS:
            return ELITE_MODIFIERS[self.elite_mod]["color"]
        return C_GOLD

    def _tick_elite_modifier(self, pl, dt):
        if self.elite and self.elite_mod == "arcane" and getattr(self, "state", "") != "stunned" and pl and pl.alive:
            self.arcane_cd -= dt
            if self.arcane_cd <= 0 and abs(pl.rect.centerx - self.rect.centerx) < 560:
                self.arcane_cd = 175.0
                dx = pl.rect.centerx - self.rect.centerx
                dy = pl.rect.centery - (self.rect.centery - 8)
                d = max(1.0, math.hypot(dx, dy))
                self.projs.append(Proj(
                    self.rect.centerx, self.rect.centery - 8,
                    dx / d * 4.0, dy / d * 4.0,
                    C_RUNEGLOW, 8, homing=True, target=pl, speed=4.1,
                    shooter=self, ptype="arcane_orb", damage=ENEMY_DAMAGE_TABLE["wraith_bolt"],
                ))
                spawn_particles(self.rect.centerx, self.rect.centery - 8, 6, [C_RUNEGLOW, C_CYAN, C_WHITE], speed=3.2, gravity=-0.05)

    def _draw_elite_badge(self, surf, cx, top_y):
        if not self.elite:
            return
        col = self._elite_aura_color()
        crown_y = top_y - 12
        pts = [
            (cx - 7, crown_y + 4), (cx - 7, crown_y - 3),
            (cx - 3, crown_y + 1), (cx, crown_y - 5),
            (cx + 3, crown_y + 1), (cx + 7, crown_y - 3),
            (cx + 7, crown_y + 4),
        ]
        pygame.draw.polygon(surf, C_GOLD, pts)
        if self.elite_mod in ELITE_MODIFIERS:
            tag = assets.F_TINY.render(ELITE_MODIFIERS[self.elite_mod]["name"], True, col)
            surf.blit(tag, (cx - tag.get_width() // 2, crown_y - 19))

    def apply_knockback(self, source_x, force, lift=0.0):
        if force <= 0 or self.kb_resist <= 0:
            return
        push_dir = 1 if self.rect.centerx >= source_x else -1
        self.kb_vx = push_dir * float(force) * self.kb_resist
        if lift > 0 and hasattr(self, "vel_y") and self.kb_resist >= 0.5:
            self.vel_y = min(self.vel_y, -float(lift) * self.kb_resist)

    def _tick_knockback(self, dt):
        if abs(self.kb_vx) > 0.15:
            prev_x = self.pos.x
            self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + self.kb_vx * dt))
            self.rect.x = int(self.pos.x)
            lead_x = (self.rect.right - 2) if self.pos.x > prev_x else (self.rect.left + 2)
            lead_gy = gs.get_ground_y(lead_x)
            rise = self.rect.bottom - lead_gy
            if rise > 32:
                self.pos.x = prev_x
                self.rect.x = int(self.pos.x)
                self.kb_vx = 0.0
            elif rise > 0:
                self.rect.bottom = lead_gy
                self.pos.y = float(self.rect.y)
            self.kb_vx *= (0.82 ** dt)
            gy_kb = gs.get_ground_y(self.rect.centerx)
            if abs(self.kb_vx) > 3.2 and self.rect.bottom >= gy_kb - 6:
                self.kb_dust_t -= dt
                if self.kb_dust_t <= 0:
                    self.kb_dust_t = 3.0
                    spawn_particles(
                        self.rect.centerx, self.rect.bottom - 2, 2,
                        [C_STONE, C_GREY, C_PARCH2], speed=2.4,
                        direction=-math.pi / 2, spread=math.pi * 0.7,
                        gravity=0.12, sz=(2, 4), life=(8, 16),
                    )
        else:
            self.kb_vx = 0.0

    def _trigger_stagger(self, stun_dur=POSTURE_DEATHBLOW_WINDOW):
        self.state = "stunned"
        self.stun_t = float(stun_dur)
        self.posture = self.posture_max
        self.posture_broken = True
        self.melee_windup = 0.0
        self.melee_a = 0.0
        self.melee_recovery = 0.0
        gs.release_attack_token(self)
        gs.trigger_callout("posture_break")
        audio.play("posture_break", 0.85)
        spawn_shockwave(self.rect.centerx, self.rect.centery, 115, C_GOLD, C_WHITE, 18.0)
        gs.trigger_hit_feel(
            hit_stop=6.0, shake=9.0, zoom=1.04, zoom_hold=9.0,
            flash_col=C_GOLD, flash_alpha=50, flash_dur=5.0,
        )
        gs.announce("POSTURE BROKEN — EXECUTE READY!", C_GOLD, 85)

    def _recover_from_stagger(self, next_state):
        self.stun_t = 0.0
        self.state = next_state
        self.posture_broken = False
        self.posture = self.posture_max * 0.35
        self.posture_regen_delay = 60.0

    def _tick_hit(self, dt):
        if self.hit_timer > 0:
            self.hit_timer = max(0.0, self.hit_timer - dt)
        if self.flash_timer > 0:
            self.flash_timer = max(0.0, self.flash_timer - dt)

    def _land_on_floor(self, dt):
        self.vel_y = min(getattr(self, "vel_y", 0.0) + 0.75 * dt, 18.0)
        self.pos.y += self.vel_y * dt
        self.rect.y = int(self.pos.y)
        gy = gs.get_ground_y_span(self.rect.left + 4, self.rect.right - 4)
        if self.rect.bottom >= gy:
            self.rect.bottom = gy
            self.vel_y = 0.0
            self.pos.y = float(self.rect.y)

    def _step_x_terrain(self, dx, reverse_on_wall=False):
        prev_x = self.pos.x
        self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + dx))
        self.rect.x = int(self.pos.x)
        if abs(self.pos.x - prev_x) < 0.01:
            return
        lead_x = (self.rect.right - 2) if self.pos.x > prev_x else (self.rect.left + 2)
        lead_gy = gs.get_ground_y(lead_x)
        rise = self.rect.bottom - lead_gy
        if rise > 0:
            if rise <= 32:
                self.rect.bottom = lead_gy
                self.pos.y = float(self.rect.y)
            else:
                self.pos.x = prev_x
                self.rect.x = int(self.pos.x)
                if reverse_on_wall:
                    self.direction = -self.direction

    def _move_towards(self, tx, speed, dt):
        speed_mod = (1.35 if gs.curse_active("haste") else 1.0) * self._elite_speed_mult()
        if gs.talisman_slow_active():
            speed_mod *= 0.6
        dx = tx - self.rect.centerx
        self.direction = 1 if dx >= 0 else -1
        if abs(dx) > 4:
            self._step_x_terrain(speed * speed_mod * self.direction * dt)

    def _drop_essence(self, n=1, elite=False):
        gs.release_attack_token(self)
        gs.record_bestiary_kill(self.bestiary_id)
        spawn_decal(self.rect.centerx, "void_ink" if isinstance(self, Wraith) else "blood")
        gs.on_enemy_killed_synergy()
        if gs.player and hasattr(gs.player, "on_kill_enemy"):
            gs.player.on_kill_enemy()
        amount = 3 if elite else 1
        for _ in range(n):
            gs.essence_drops.append(EssenceDrop(self.rect.centerx, self.rect.centery, amount))
        gs.meta["total_kills"] += 1
        gs.run["kills"] += 1
        gs.kill_streak += 1
        if gs.kill_streak > gs.kill_streak_best:
            gs.kill_streak_best = gs.kill_streak
        if gs.curse_active("bloodlust") and gs.player and not gs.run.get("_bloodlust_used", False) and random.random() < 0.3:
            gs.run["_bloodlust_used"] = True
            if hasattr(gs.player, "heal"):
                gs.player.heal(25)
            else:
                gs.player.hp = min(gs.player.max_hp, gs.player.hp + 25)
            gs.announce("BLOODLUST — +25 HP RESTORED", C_RED, 80)
        if gs.kill_streak == 5:
            gs.announce("KILL STREAK  ×5 — RELENTLESS!", C_ORANGE, 95)
        elif gs.kill_streak == 10:
            gs.announce("KILL STREAK  ×10 — UNSTOPPABLE!", C_RED, 110)
        elif gs.kill_streak > 10 and gs.kill_streak % 5 == 0:
            gs.announce(f"KILL STREAK  ×{gs.kill_streak} — VOID INCARNATE!", C_RUNEGLOW, 110)

    def _maybe_drop_relic(self, guaranteed=False):
        base_chance = 0.70 if gs.curse_active("elite_surge") else 0.50
        chance = min(0.95, base_chance + gs.forge_relic_drop_bonus())
        if guaranteed or random.random() < chance:
            pool = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
            if pool and len(gs.run["relics"]) < gs.meta["upg_relic_slots"]:
                rid = random.choice(pool)
                gs.run["relic_offered"].append(rid)
                gs.relic_pickups.append(RelicPickup(self.rect.centerx, self.rect.centery - 30, rid))


class TrainingDummy(EnemyBase):
    """Training Room target with a Live DPS Meter."""
    def __init__(self, x, y):
        super().__init__()
        self.display_name = "TRAINING DUMMY"
        self.pos = pygame.Vector2(x, y)
        self.rect = pygame.Rect(x, y - 40, 50, 90)
        self.HP = 999999
        self.hp = self.HP
        self.state = "idle"
        self._init_posture("grunt", extra_mult=1.2)
        self.total_dmg = 0
        self.best_combo_dmg = 0
        self.last_hit = 0
        self.hit_log = []
        self.dps_t = 0.0
        self.kb_resist = 0.0
        self.wobble_t = 0.0
        self.wobble_dir = 1
        if assets.DUMMY_IMG:
            self.rect.width = assets.DUMMY_IMG.get_width()
            self.rect.height = assets.DUMMY_IMG.get_height()

    def _record_hit(self, amount):
        now = pygame.time.get_ticks() / 1000.0
        self.hit_log.append((now, int(amount)))
        self.last_hit = int(amount)
        self.total_dmg += int(amount)
        self.best_combo_dmg = max(self.best_combo_dmg, self.total_dmg)
        self.dps_t = 210.0

    def current_dps(self):
        now = pygame.time.get_ticks() / 1000.0
        cutoff = now - 4.0
        self.hit_log = [(t, d) for (t, d) in self.hit_log if t >= cutoff]
        if not self.hit_log:
            return 0.0
        span = max(0.75, now - self.hit_log[0][0])
        return sum(d for _t, d in self.hit_log) / span

    def receive_deathblow(self, source_x):
        self.posture = 0.0
        self.posture_broken = False
        self.state = "idle"
        self.stun_t = 0.0
        self._record_hit(30)
        self.flash_timer = 8.0
        self.wobble_t = 14.0
        self.wobble_dir = 1 if self.rect.centerx >= source_x else -1
        audio.play("deathblow", 0.85)
        spawn_dmg_number(self.rect.centerx, self.rect.y - 12, 30, C_GOLD, crit=True)
        gs.announce("EXECUTE LANDED!", C_GOLD, 70)

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        self.hit_timer = 12.0
        self.flash_timer = 4.0
        self.add_posture(posture)
        self._record_hit(amount)
        self.wobble_t = min(14.0, 5.0 + knockback * 0.6)
        self.wobble_dir = 1 if self.rect.centerx >= sx else -1
        col = dmg_color or (C_GOLD if (crit or unblockable) else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)

    def update(self, pl, plats, dt):
        self._tick_hit(dt)
        self._tick_posture(dt)
        if self.wobble_t > 0:
            self.wobble_t = max(0.0, self.wobble_t - dt)
        apply_poison_tick(self, dt)
        if self.dps_t > 0:
            self.dps_t -= dt
            if self.dps_t <= 0:
                self.total_dmg = 0
                self.hit_log.clear()
        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("idle")
                self.posture = 0.0
            return
        self._land_on_floor(dt)

    def draw(self, surf, cx):
        wx = int(math.sin(self.wobble_t * 1.4) * self.wobble_t * 0.5 * self.wobble_dir) if self.wobble_t > 0 else 0
        sx, sy = self.rect.x - int(cx) + wx, self.rect.y
        if assets.DUMMY_IMG:
            img = assets.get_white_flash(assets.DUMMY_IMG) if self.flash_timer > 0 else assets.DUMMY_IMG
            surf.blit(img, (sx, sy))
        else:
            col_a = C_WHITE if self.flash_timer > 0 else (90, 60, 40)
            col_b = C_WHITE if self.flash_timer > 0 else (120, 90, 70)
            pygame.draw.rect(surf, col_a, (sx + 15, sy + 30, 20, 60))
            pygame.draw.ellipse(surf, col_b, (sx, sy, 50, 40))
            pygame.draw.rect(surf, col_a, (sx - 10, sy + 40, 70, 15), border_radius=4)

        mid_x = sx + self.rect.width // 2
        dps = self.current_dps()
        if self.total_dmg > 0 or self.best_combo_dmg > 0:
            panel = pygame.Rect(mid_x - 124, sy - 76, 248, 54)
            bg = pygame.Surface(panel.size, pygame.SRCALPHA)
            pygame.draw.rect(bg, (12, 8, 22, 215), (0, 0, panel.w, panel.h), border_radius=6)
            pygame.draw.rect(bg, C_TARNISH, (0, 0, panel.w, panel.h), 1, border_radius=6)
            surf.blit(bg, panel.topleft)
            draw_text(surf, f"DPS: {dps:04.1f}   |   LAST: {self.last_hit}", assets.F_SM, C_GOLD, mid_x, panel.y + 6, center=True)
            draw_text(surf, f"COMBO: {self.total_dmg}   |   BEST: {self.best_combo_dmg}", assets.F_TINY, C_CYAN, mid_x, panel.y + 30, center=True)
        if self.state == "stunned":
            self._draw_deathblow_sigil(surf, mid_x, sy + self.rect.height // 2, prompt_y=sy - 104)
        self._draw_posture_bar(surf, mid_x, sy - 10, bw=64, bh=5)
        self._draw_status_badges(surf, mid_x, sy - 24)


class Grunt(EnemyBase):
    bestiary_id = "grunt"

    def __init__(self, x, y, pl, pr):
        super().__init__()
        self.display_name = "HOLLOW GRUNT"
        self.melee_damage = ENEMY_DAMAGE_TABLE["grunt"]
        self.pos = pygame.Vector2(x, y)
        self.vel_y = 0.0
        self.HP = max(2, int(4 * gs.get_diff()))
        self.hp = self.HP
        self.direction = 1
        self.rect = pygame.Rect(x, y, 44, 62)
        self.pl = pl
        self.pr = pr
        self.state = "patrol"
        self.MELEE_CD = 62
        self.MELEE_DUR = 12
        self.WINDUP_DUR = 20.0
        self.RECOVERY_DUR = 24.0
        self.melee_t = float(random.randint(18, 46))
        self.anim_t = 0.0
        self._init_posture("grunt")
        if assets.GRUNT_FRAMES_R:
            self._imgs_r = assets.GRUNT_FRAMES_R
            self._imgs_l = assets.GRUNT_FRAMES_L
            self.rect = pygame.Rect(x, y, assets.GRUNT_FRAMES_R[0].get_width(), assets.GRUNT_FRAMES_R[0].get_height())
        else:
            s = pygame.Surface((44, 62), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (155, 90, 220, 210), (8, 12, 28, 42))
            pygame.draw.circle(s, (120, 80, 160, 230), (22, 10), 9)
            self._imgs_r = [s]
            self._imgs_l = [pygame.transform.flip(s, True, False)]

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.hit_timer = 14.0
        self.flash_timer = 4.0
        self.apply_knockback(sx, knockback)
        col = dmg_color or (C_GOLD if crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)
        if self.hp <= 0:
            self.alive = False
            self._drop_essence(random.randint(1, 2), elite=self.elite)
            gs.talisman_bloodpact_kill_reset()
            if self.elite:
                self._maybe_drop_relic()
        else:
            self.add_posture(posture)

    def update(self, pl, plats, dt):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return
        self._tick_elite_modifier(pl, dt)
        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]

        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("patrol")
            self._land_on_floor(dt)
            return

        if self.melee_recovery > 0:
            self.melee_recovery = max(0.0, self.melee_recovery - dt)
            if self.melee_recovery <= 0:
                gs.release_attack_token(self)
            self._land_on_floor(dt)
            return

        if self.melee_windup > 0:
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.melee_a = float(self.MELEE_DUR)
                self.melee_t = float(self.MELEE_CD)
                self.melee_hit_this_swing = False
                self.kb_vx += self.direction * 3.8
                audio.play("slash", 0.42)
        elif self.melee_a <= 0:
            dist = math.hypot(pl.rect.centerx - self.rect.centerx, pl.rect.centery - self.rect.centery)
            if dist < 82: self.state = "attack"
            elif dist < 380: self.state = "chase"
            else: self.state = "patrol"

            if self.state == "patrol":
                slow = 0.6 if gs.talisman_slow_active() else 1.0
                haste = 1.35 if gs.curse_active("haste") else 1.0
                self._step_x_terrain(1.7 * haste * slow * self._elite_speed_mult() * self.direction * dt, reverse_on_wall=True)
                if self.pos.x < self.pl: self.direction = 1
                if self.pos.x > self.pr: self.direction = -1
            elif self.state == "chase":
                self._move_towards(pl.rect.centerx, 2.6, dt)
            elif self.state == "attack":
                self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
                self.melee_t -= dt
                if self.melee_t <= 0 and gs.request_attack_token(self):
                    self.melee_windup = float(self.WINDUP_DUR * self._windup_mult())
                    self.windup_dir = self.direction
                    self.melee_hit_this_swing = False
                    audio.play("telegraph", 0.52)

        if self.melee_a > 0:
            self.melee_a -= dt
            mr = pygame.Rect(0, 0, 56, 62)
            if self.direction > 0: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
            if self.melee_a <= 0:
                self.melee_a = 0.0
                self.melee_recovery = self.RECOVERY_DUR

        self._land_on_floor(dt)
        self.anim_t = (self.anim_t + 0.12 * dt) % len(self._imgs_r)

    def _select_sprite(self):
        atk_bank = assets.GRUNT_ATK_FRAMES_R if self.direction > 0 else assets.GRUNT_ATK_FRAMES_L
        if len(atk_bank) >= 4:
            if self.melee_windup > 0:
                return atk_bank[0]
            if self.melee_a > 0:
                prog = 1.0 - (self.melee_a / max(1.0, self.MELEE_DUR))
                return atk_bank[1] if prog < 0.45 else atk_bank[2]
            if self.melee_recovery > 0:
                return atk_bank[3]
        walk_bank = self._imgs_r if self.direction > 0 else self._imgs_l
        return walk_bank[int(self.anim_t) % len(walk_bank)]

    def draw(self, surf, cx):
        if not self.alive:
            return
        for p in self.projs:
            p.draw(surf, cx)
        sx = self.rect.x - int(cx)
        if sx < -140 or sx > WIDTH + 140:
            return

        pull_x = 0
        wind_prog = 0.0
        if self.melee_windup > 0:
            wind_prog = max(0.0, min(1.0, 1.0 - (self.melee_windup / max(1.0, self.WINDUP_DUR * self._windup_mult()))))
            pull_x = -self.direction * int(6 * math.sin(wind_prog * math.pi * 0.7))

        base_img = self._select_sprite()
        rim_col = self._elite_aura_color() if self.elite else (C_PLAGUE if self.poison_timer > 0 else None)
        _blit_anchored(surf, base_img, self.rect, cx, pull_x=pull_x, flash=(self.flash_timer > 0), rim_col=rim_col, rim_thick=2)

        mid_x = sx + self.rect.w // 2
        if self.melee_windup > 0:
            draw_weapon_glint(surf, mid_x + pull_x + self.direction * 18, self.rect.centery - 10, wind_prog, C_GOLD)

        if self.state == "stunned":
            self._draw_deathblow_sigil(surf, mid_x, self.rect.centery, prompt_y=self.rect.y - 34)
        if self.hp < self.HP:
            for i in range(min(self.HP, 10)):
                pygame.draw.rect(surf, C_RED if i < self.hp else C_GREY, (sx + i * 9, self.rect.y - 10, 7, 4))
        self._draw_posture_bar(surf, mid_x, self.rect.y - 4, bw=48, bh=4)
        self._draw_status_badges(surf, mid_x, self.rect.y - 22)
        if self.elite:
            self._draw_elite_badge(surf, mid_x, self.rect.y - 22)


class Bulwark(Grunt):
    bestiary_id = "bulwark"

    def __init__(self, x, y, pl, pr):
        super().__init__(x, y, pl, pr)
        self.display_name = "IRON BULWARK"
        self.melee_damage = ENEMY_DAMAGE_TABLE["bulwark"]
        self.HP = max(4, int(5 * gs.get_diff()))
        self.hp = self.HP
        self.MELEE_CD = 82
        self.RECOVERY_DUR = 28.0
        self.kb_resist = 0.65
        self.WINDUP_DUR = 22.0
        self._init_posture("bulwark")

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if (
            self.state != "stunned"
            and self.melee_recovery <= 0
            and not unblockable
            and ((self.direction > 0 and sx > self.rect.centerx) or (self.direction < 0 and sx < self.rect.centerx))
        ):
            spawn_particles(self.rect.centerx + self.direction * 22, self.rect.centery, 7, [C_GOLD, C_WHITE, C_GREY], speed=5, streak=True)
            audio.play("parry", 0.5)
            self.apply_knockback(sx, min(knockback, 3.0))
            self.add_posture(posture * 0.25)
            if gs.player and hasattr(gs.player, "kb_vx"):
                gs.player.kb_vx = -self.direction * 7.0
        else:
            super().take_damage(amount, sx, unblockable=unblockable, knockback=knockback, posture=posture, hit_stop=hit_stop, dmg_color=dmg_color, crit=crit)

    def update(self, pl, plats, dt):
        old_dir = self.direction
        super().update(pl, plats, dt)
        if self.melee_a > 0 or self.melee_windup > 0:
            self.direction = old_dir

    def draw(self, surf, cx):
        super().draw(surf, cx)
        if self.alive:
            pull_x = 0
            if self.melee_windup > 0:
                wind_prog = 1.0 - (self.melee_windup / max(1.0, self.WINDUP_DUR * self._windup_mult()))
                pull_x = -self.direction * int(6 * math.sin(wind_prog * math.pi * 0.7))
            sx = self.rect.x - int(cx) + pull_x
            sr = (sx + self.rect.w - 4, self.rect.y + 8, 10, 44) if self.direction > 0 else (sx - 6, self.rect.y + 8, 10, 44)
            pygame.draw.rect(surf, (82, 82, 94), sr, border_radius=3)
            pygame.draw.rect(surf, C_TARNISH, sr, 2, border_radius=3)
            pygame.draw.circle(surf, C_GOLD, (int(sr[0] + 5), int(sr[1] + 22)), 4, 1)


class Wraith(EnemyBase):
    bestiary_id = "wraith"

    def __init__(self, x, y, is_boss=False):
        super().__init__()
        self.display_name = "WRAITH KING" if is_boss else "VOID WRAITH"
        self.melee_damage = ENEMY_DAMAGE_TABLE["wraith"]
        self.pos = pygame.Vector2(x, y)
        self.is_boss = is_boss
        self.kb_resist = 0.35 if is_boss else 0.85
        self.HP = max(2, int(4 * gs.get_diff())) * (12 if is_boss else 1)
        self.hp = self.HP
        self.direction = 1
        self.rect = pygame.Rect(x, y, 80 if is_boss else 46, 108 if is_boss else 60)
        self.phase = random.uniform(0, math.pi * 2)
        self.base_y = float(y)
        self.tele_cd = 135.0
        self.shoot_cd = 95.0
        self.state = "hover"
        self._init_posture("wraith", extra_mult=2.4 if is_boss else 1.0)

    def receive_deathblow(self, source_x):
        if not self.alive:
            return
        if not self.is_boss:
            super().receive_deathblow(source_x)
            return
        self.posture = 0.0
        self.posture_broken = False
        self.state = "hover"
        self.stun_t = 0.0
        self._spread_ossuary_rot()
        burst = max(15, int(math.ceil(self.HP * 0.45)))
        audio.play("deathblow", 0.95)
        gs.announce("WRAITH KING — EXECUTE!", C_PURPLE, 90)
        self.take_damage(burst, source_x, unblockable=True, knockback=12.0, posture=0.0, dmg_color=C_GOLD, crit=True)

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.hit_timer = 14.0
        self.flash_timer = 4.0
        self.apply_knockback(sx, knockback)
        col = dmg_color or (C_GOLD if crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)
        if self.hp <= 0:
            self.alive = False
            self._drop_essence(10 if self.is_boss else 2, elite=self.is_boss)
            gs.talisman_bloodpact_kill_reset()
            if not self.is_boss:
                gs.run["wraiths_killed"] = gs.run.get("wraiths_killed", 0) + 1
                if gs.run["wraiths_killed"] >= 5 and not gs.run.get("slayer_spawned", False):
                    gs.run["slayer_spawned"] = True
                    gs.announce("SLAYER BOUNTY: WRAITH KING APPEARS!", C_PURPLE, 200)
                    gs.enemies.append(Wraith(self.rect.centerx, 240, is_boss=True))
            else:
                gs.announce("WRAITH KING SLAIN! MASSIVE LOOT DROPPED.", C_GOLD, 200)
                self._maybe_drop_relic(guaranteed=True)
                self._maybe_drop_relic()
        else:
            self.add_posture(posture)

    def update(self, pl, plats, dt):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return
        self.phase += 0.06 * dt
        self.tele_cd -= dt
        self.shoot_cd -= dt
        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("hover")
            return

        self.direction = 1 if pl.rect.centerx > self.rect.centerx else -1
        self.pos.y = self.base_y + math.sin(self.phase) * (26 if self.is_boss else 18)
        dx = pl.rect.centerx - self.rect.centerx
        slow = 0.6 if gs.talisman_slow_active() else 1.0
        speed_mod = (1.35 if gs.curse_active("haste") else 1.0) * (1.35 if self.is_boss else 1.0) * slow * self._swift_mult()
        if abs(dx) > 380: self.pos.x += 2.4 * speed_mod * self.direction * dt
        elif abs(dx) > 220: self.pos.x += 1.4 * speed_mod * self.direction * dt
        elif abs(dx) < 140: self.pos.x -= 1.6 * speed_mod * self.direction * dt
        self.rect.topleft = (int(self.pos.x), int(self.pos.y))

        if self.tele_cd <= 0:
            self.tele_cd = 135.0 if self.is_boss else 190.0
            self.pos.x = max(80.0, min(float(gs.floor_w - 140), pl.rect.centerx + random.choice([-1, 1]) * random.randint(150, 260)))
            void_tears.append(VoidTear(self.pos.x, self.pos.y, (80, 0, 120)))
            spawn_particles(int(self.pos.x), int(self.pos.y), 12, [(80, 0, 140), C_PURPLE], speed=4)

        if self.shoot_cd <= 0:
            self.shoot_cd = 64.0 if self.is_boss else 112.0
            dx2 = pl.rect.centerx - self.rect.centerx
            dy2 = pl.rect.centery - self.rect.centery
            d = max(1.0, math.hypot(dx2, dy2))
            bolt_dmg = int(ENEMY_DAMAGE_TABLE["wraith_bolt"] * 1.35) if self.is_boss else ENEMY_DAMAGE_TABLE["wraith_bolt"]
            if self.is_boss:
                base_a = math.atan2(dy2, dx2)
                for a in (-0.22, 0.0, 0.22):
                    self.projs.append(Proj(self.rect.centerx, self.rect.centery, math.cos(base_a + a) * 5.2, math.sin(base_a + a) * 5.2, (150, 0, 200), 10, shooter=self, ptype="wraith_bolt", damage=bolt_dmg))
            else:
                self.projs.append(Proj(self.rect.centerx, self.rect.centery, dx2 / d * 4.5, dy2 / d * 4.5, (120, 0, 160), 7, shooter=self, ptype="wraith_bolt", damage=bolt_dmg))

        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]

    def draw(self, surf, cx):
        if not self.alive:
            return
        sx, sy = self.rect.x - int(cx), self.rect.y
        if sx < -160 or sx > WIDTH + 160:
            for p in self.projs:
                p.draw(surf, cx)
            return
        mid_x = sx + self.rect.w // 2
        a = int(195 + 55 * math.sin(self.phase))
        wi = assets.WRAITH_IMG_R if self.direction > 0 else assets.WRAITH_IMG_L
        if wi:
            img_use = pygame.transform.scale(wi, (int(wi.get_width() * 1.65), int(wi.get_height() * 1.65))) if self.is_boss else wi
            rim_col = C_PURPLE if self.is_boss else (C_PLAGUE if self.poison_timer > 0 else None)
            if self.flash_timer > 0:
                _blit_anchored(surf, img_use, self.rect, cx, flash=True, center_y=True)
            else:
                img_c = img_use.copy()
                img_c.set_alpha(a)
                _blit_anchored(surf, img_c, self.rect, cx, rim_col=rim_col, rim_thick=2, center_y=True)
        else:
            gsurf = pygame.Surface(self.rect.size, pygame.SRCALPHA)
            pygame.draw.ellipse(gsurf, (*C_WHITE, 230) if self.flash_timer > 0 else (*C_VOID, a), (4, 8, self.rect.w - 8, self.rect.h - 14))
            surf.blit(gsurf, (sx, sy))

        for p in self.projs:
            p.draw(surf, cx)
        if self.state == "stunned":
            self._draw_deathblow_sigil(surf, mid_x, sy + self.rect.h // 2, prompt_y=sy - 30)
        if self.is_boss:
            bw = 100
            bx = mid_x - bw // 2
            by = sy - 12
            pygame.draw.rect(surf, (30, 15, 45), (bx, by, bw, 6))
            pygame.draw.rect(surf, C_PURPLE, (bx, by, max(0, int(bw * self.hp / self.HP)), 6))
            self._draw_posture_bar(surf, mid_x, by + 7, bw=bw, bh=4)
        else:
            self._draw_posture_bar(surf, mid_x, sy - 6, bw=44, bh=4)
        self._draw_status_badges(surf, mid_x, sy - 24)


class Seraph(EnemyBase):
    bestiary_id = "seraph"

    def __init__(self, x, y, elite=False):
        super().__init__()
        self.display_name = "ELITE SERAPH" if elite else "GILDED SERAPH"
        self.melee_damage = ENEMY_DAMAGE_TABLE["seraph"]
        self.pos = pygame.Vector2(x, y)
        self.base_y = float(y)
        self.MAX_HP = max(3, int(6 * gs.get_diff()))
        self.hp = self.MAX_HP + (2 if elite else 0)
        self.direction = 1
        self.elite = elite
        self.rect = pygame.Rect(x, y, 56, 84)
        self.state = "hover"
        self.hover_t = random.uniform(0, math.pi * 2)
        self.wing_t = random.uniform(0, math.pi * 2)
        self.BEAM_CD, self.DIVE_CD, self.PILLAR_CD = 460, 580, 680
        self._init_posture("seraph")
        if elite:
            self.make_elite()
        atk_scale = max(0.45, gs.get_diff())
        self.beam_cd = float(random.randint(int(240 / atk_scale), int(self.BEAM_CD / atk_scale)))
        self.dive_cd = float(random.randint(int(340 / atk_scale), int(self.DIVE_CD / atk_scale)))
        self.pillar_cd = float(random.randint(int(380 / atk_scale), int(self.PILLAR_CD / atk_scale)))
        self._atk_scale = atk_scale
        self.pillars = []
        self.dive_origin = pygame.Vector2(x, y)
        self.dive_target = pygame.Vector2(x, y)
        self.dive_t = 0.0
        self.facing_r = True
        self.anim_t = random.uniform(0.0, 4.0)
        self.kb_resist = 0.45 if elite else 0.6
        self._body = pygame.Surface((52, 72), pygame.SRCALPHA)
        pygame.draw.ellipse(self._body, (*C_HOLY, 210), (8, 22, 36, 44))
        pygame.draw.circle(self._body, (*C_HOLY, 230), (26, 14), 11)

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.apply_knockback(sx, knockback)
        self.hit_timer = 14.0
        self.flash_timer = 4.0
        col = dmg_color or (C_GOLD if crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)
        if self.hp <= 0:
            self.alive = False
            self._drop_essence(random.randint(2, 4), elite=self.elite)
            gs.talisman_bloodpact_kill_reset()
            if self.elite:
                self._maybe_drop_relic()
        else:
            self.add_posture(posture)

    def _fire(self, pl):
        dx = pl.rect.centerx - self.rect.centerx
        dy = pl.rect.centery - self.rect.centery
        d = max(1.0, math.hypot(dx, dy))
        self.projs.append(Proj(self.rect.centerx, self.rect.centery, dx / d * 4.2, dy / d * 4.2, C_GOLD, 9, target=pl, speed=3.4, shooter=self, ptype="spearhead", damage=ENEMY_DAMAGE_TABLE["seraph"]))
        if self.elite:
            ang = math.atan2(dy, dx) + 0.28
            self.projs.append(Proj(self.rect.centerx, self.rect.centery, math.cos(ang) * 4.2, math.sin(ang) * 4.2, C_HOLY, 7, shooter=self, ptype="spearhead", damage=ENEMY_DAMAGE_TABLE["seraph"]))

    def update(self, pl, dt):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return
        self._tick_elite_modifier(pl, dt)
        for pil in self.pillars:
            pil.update(pl, dt)
        self.pillars = [p for p in self.pillars if p.alive]
        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]

        self.hover_t += 0.045 * dt
        self.wing_t += 0.09 * dt
        flap_spd = 0.14 if self.state == "hover" else 0.24
        self.anim_t = (self.anim_t + flap_spd * dt) % max(1, len(assets.SERAPH_FRAMES_R) or 4)
        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("hover")
            return

        if self.state == "hover":
            self.direction = 1 if pl.rect.centerx > self.rect.centerx else -1
            self.facing_r = self.direction > 0
            sc = self._atk_scale
            slow = 0.6 if gs.talisman_slow_active() else 1.0
            speed_mod = (1.35 if gs.curse_active("haste") else 1.0) * slow * self._elite_speed_mult()
            self.pos.x += 1.5 * speed_mod * self.direction * dt * sc
            self.pos.y = self.base_y + math.sin(self.hover_t) * 16
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            self.beam_cd -= dt
            self.dive_cd -= dt
            self.pillar_cd -= dt
            if self.beam_cd <= 0:
                self._fire(pl)
                self.beam_cd = float(int(self.BEAM_CD / sc))
            if self.pillar_cd <= 0:
                tx = pl.rect.centerx + int(pl.vel.x * 10 if hasattr(pl, "vel") else 0)
                self.pillars.append(HolyPillar(tx))
                if self.elite:
                    self.pillars.append(HolyPillar(tx + random.choice([-180, 180])))
                self.pillar_cd = float(int(self.PILLAR_CD / sc))
            if self.dive_cd <= 0:
                self.state = "dive"
                self.dive_origin = pygame.Vector2(self.pos)
                self.dive_target = pygame.Vector2(pl.rect.centerx, gs.get_ground_y(pl.rect.centerx) - 84)
                self.dive_t = 0.0
                self.dive_cd = float(int(self.DIVE_CD / sc))
        elif self.state == "dive":
            self.dive_t += dt
            t = min(1.0, self.dive_t / 20.0)
            ease = t * t * (3 - 2 * t)
            self.pos.x = self.dive_origin.x + (self.dive_target.x - self.dive_origin.x) * ease
            self.pos.y = self.dive_origin.y + (self.dive_target.y - self.dive_origin.y) * ease
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            if t >= 1.0:
                spawn_particles(self.rect.centerx, self.rect.bottom, 12, [C_GOLD, C_WHITE, C_HOLY], speed=5, spread=math.pi, direction=-math.pi / 2, gravity=0.18)
                if abs(pl.rect.centerx - self.rect.centerx) < 70:
                    pl.take_damage(self.melee_damage, self.display_name)
                self.state = "return"
                self.dive_t = 0.0
                self.base_y = self.dive_origin.y
        elif self.state == "return":
            self.dive_t += dt
            t = min(1.0, self.dive_t / 32.0)
            ease = t * t * (3 - 2 * t)
            self.pos.x = self.dive_target.x + (self.dive_origin.x - self.dive_target.x) * ease
            self.pos.y = self.dive_target.y + (self.dive_origin.y - self.dive_target.y) * ease
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            if t >= 1.0:
                self.state = "hover"

    def draw(self, surf, cx):
        if not self.alive:
            return
        for pil in self.pillars:
            pil.draw(surf, cx)
        for p in self.projs:
            p.draw(surf, cx)
        sx, sy = self.rect.x - int(cx), self.rect.y
        if sx < -160 or sx > WIDTH + 160:
            return
        mid_x = sx + self.rect.w // 2
        is_stun = self.state == "stunned"

        s_frames = assets.SERAPH_FRAMES_R if self.facing_r else assets.SERAPH_FRAMES_L
        if s_frames:
            seq = (0, 1, 2, 3, 2, 1) if len(s_frames) >= 4 else tuple(range(len(s_frames)))
            base_body = s_frames[seq[int(self.anim_t * 1.5) % len(seq)]]
        elif assets.SERAPH_IMG_R and assets.SERAPH_IMG_L:
            base_body = assets.SERAPH_IMG_R if self.facing_r else assets.SERAPH_IMG_L
        else:
            base_body = self._body

        bob = int(math.sin(self.hover_t * 1.3) * 3)
        rim_col = self._elite_aura_color() if self.elite else (C_PLAGUE if self.poison_timer > 0 else None)
        body_to_draw = base_body
        if is_stun and self.flash_timer <= 0:
            body_to_draw = base_body.copy()
            body_to_draw.fill((100, 100, 100, 255), special_flags=pygame.BLEND_RGBA_MULT)
        _blit_anchored(surf, body_to_draw, self.rect, cx, y_off=bob, flash=(self.flash_timer > 0), rim_col=rim_col, rim_thick=2, center_y=True)

        if is_stun:
            self._draw_deathblow_sigil(surf, mid_x, sy + self.rect.h // 2, prompt_y=sy - 30)
        bw, bx, by = 56, mid_x - 28, sy - 18
        pygame.draw.rect(surf, (30, 15, 45), (bx, by, bw, 4))
        pygame.draw.rect(surf, C_RED, (bx, by, max(0, int(bw * self.hp / max(1, self.MAX_HP))), 4))
        self._draw_posture_bar(surf, mid_x, by + 5, bw=bw, bh=4)
        self._draw_status_badges(surf, mid_x, sy - 32)
        if self.elite:
            self._draw_elite_badge(surf, mid_x, sy - 32)


class AshStalker(EnemyBase):
    bestiary_id = "ash_stalker"
    _SPRITES = None

    @classmethod
    def _ensure_sprites(cls):
        if cls._SPRITES is not None:
            return
        if assets.STALKER_IMG_R:
            cls._SPRITES = {"idle_r": assets.STALKER_IMG_R, "idle_l": assets.STALKER_IMG_L}
            return
        idle_r = pygame.Surface((48, 44), pygame.SRCALPHA)
        pygame.draw.polygon(idle_r, (28, 22, 32, 235), [(8, 20), (26, 12), (40, 24), (36, 42), (10, 42)])
        cls._SPRITES = {"idle_r": idle_r, "idle_l": pygame.transform.flip(idle_r, True, False)}

    def __init__(self, x, y, pl, pr, elite=False):
        super().__init__()
        self._ensure_sprites()
        self.display_name = "ELITE ASH STALKER" if elite else "ASH STALKER"
        self.melee_damage = ENEMY_DAMAGE_TABLE["stalker"]
        self.pos = pygame.Vector2(x, y)
        self.vel_y = 0.0
        self.HP = max(3, int(5 * gs.get_diff())) + (3 if elite else 0)
        self.hp = self.HP
        self.rect = pygame.Rect(x, y, 52, 60)
        self.pl = pl
        self.pr = pr
        self.direction = 1
        self.kb_resist = 1.1
        self.WINDUP_DUR = 22.0
        self.instant_parry_break = True
        self.state = "stalk"
        self.lunge_cd_max = 84.0
        self.lunge_cd = float(random.randint(25, 65))
        self.lunge_t = 0.0
        self.leap_vx = 0.0
        self._init_posture("stalker")
        if elite:
            self.make_elite()

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.hit_timer = 14.0
        self.flash_timer = 4.0
        self.apply_knockback(sx, knockback)
        col = dmg_color or (C_GOLD if crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)
        if self.hp <= 0:
            self.alive = False
            self._drop_essence(random.randint(2, 3), elite=self.elite)
            gs.talisman_bloodpact_kill_reset()
            if self.elite:
                self._maybe_drop_relic()
        else:
            self.add_posture(posture)

    def update(self, pl, plats, dt):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return
        self._tick_elite_modifier(pl, dt)
        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]

        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("stalk")
            self._land_on_floor(dt)
            return

        slow = 0.6 if gs.talisman_slow_active() else 1.0
        haste = 1.35 if gs.curse_active("haste") else 1.0
        emult = self._elite_speed_mult()

        if self.state == "stalk":
            self.lunge_cd -= dt
            dx = abs(pl.rect.centerx - self.rect.centerx)
            dy = abs(pl.rect.centery - self.rect.centery)
            if dx < 330 and dy < 160 and self.lunge_cd <= 0 and gs.request_attack_token(self):
                self.state = "crouch"
                self.melee_windup = float(self.WINDUP_DUR * self._windup_mult())
                self.windup_dir = 1 if pl.rect.centerx >= self.rect.centerx else -1
                self.direction = self.windup_dir
                self.melee_hit_this_swing = False
                audio.play("telegraph", 0.65)
            elif dx < 500:
                self._move_towards(pl.rect.centerx, 3.8, dt)
            else:
                self._step_x_terrain(2.5 * haste * slow * emult * self.direction * dt, reverse_on_wall=True)
                if self.pos.x < self.pl: self.direction = 1
                if self.pos.x > self.pr: self.direction = -1
        elif self.state == "crouch":
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.state = "lunge"
                self.lunge_t = 15.0
                self.melee_hit_this_swing = False
                self.lunge_cd = float(self.lunge_cd_max)
                audio.play("slash", 0.55)
                spawn_particles(self.rect.centerx, self.rect.bottom - 10, 8, [C_RED, C_GREY, C_WHITE], speed=5.0, gravity=0.1, streak=True)
        elif self.state == "lunge":
            self.lunge_t -= dt
            spd = 15.5 * haste * slow * emult
            self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + spd * self.direction * dt))
            self.rect.x = int(self.pos.x)
            if not self.melee_hit_this_swing and self.rect.inflate(14, 6).colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
                if self.state != "stunned":
                    gs.release_attack_token(self)
                    self.state = "leap_back"
                    self.vel_y = -11.5
                    self.leap_vx = -self.direction * 7.6
                    self.lunge_t = 0.0
            elif self.lunge_t <= 0:
                gs.release_attack_token(self)
                self.state = "leap_back"
                self.vel_y = -11.0
                self.leap_vx = -self.direction * 7.0
        elif self.state == "leap_back":
            self._step_x_terrain(self.leap_vx * dt)
            self._land_on_floor(dt)
            if self.rect.bottom >= gs.get_ground_y(self.rect.centerx):
                self.leap_vx = 0.0
                self.state = "stalk"
            return

        self._land_on_floor(dt)

    def _select_sprite(self):
        atk_bank = assets.STALKER_ATK_FRAMES_R if self.direction > 0 else assets.STALKER_ATK_FRAMES_L
        if len(atk_bank) >= 4:
            if self.state == "crouch":
                return atk_bank[0]
            if self.state == "lunge":
                return atk_bank[1] if self.lunge_t > 6.5 else atk_bank[2]
            if self.state == "leap_back":
                return atk_bank[3]
        return self._SPRITES["idle_r" if self.direction > 0 else "idle_l"]

    def draw(self, surf, cx):
        if not self.alive:
            return
        for p in self.projs:
            p.draw(surf, cx)
        sx = self.rect.x - int(cx)
        if sx < -140 or sx > WIDTH + 140:
            return

        base_img = self._select_sprite()
        rim_col = self._elite_aura_color() if self.elite else (C_PLAGUE if self.poison_timer > 0 else None)
        _blit_anchored(surf, base_img, self.rect, cx, flash=(self.flash_timer > 0), rim_col=rim_col, rim_thick=2)

        mid_x = sx + self.rect.w // 2
        if self.state == "crouch" and self.melee_windup > 0:
            prog = 1.0 - (self.melee_windup / max(1.0, self.WINDUP_DUR * self._windup_mult()))
            draw_weapon_glint(surf, mid_x - self.direction * 14, self.rect.centery - 6, prog, C_GOLD)

        if self.state == "stunned":
            self._draw_deathblow_sigil(surf, mid_x, self.rect.centery, prompt_y=self.rect.y - 30)
        if self.hp < self.HP:
            for i in range(min(self.HP, 10)):
                pygame.draw.rect(surf, C_RED if i < self.hp else C_GREY, (sx + i * 8, self.rect.y - 10, 6, 4))
        self._draw_posture_bar(surf, mid_x, self.rect.y - 4, bw=48, bh=4)
        self._draw_status_badges(surf, mid_x, self.rect.y - 22)
        if self.elite:
            self._draw_elite_badge(surf, mid_x, self.rect.y - 22)


class OrderChampion(EnemyBase):
    bestiary_id = "order_champion"
    _SPRITES = None

    @classmethod
    def _ensure_sprites(cls):
        if cls._SPRITES is not None:
            return
        if assets.CHAMPION_IMG_R:
            cls._SPRITES = {"r": assets.CHAMPION_IMG_R, "l": assets.CHAMPION_IMG_L}
            return
        body_r = pygame.Surface((62, 94), pygame.SRCALPHA)
        pygame.draw.rect(body_r, (46, 42, 56), (18, 22, 28, 48), border_radius=6)
        cls._SPRITES = {"r": body_r, "l": pygame.transform.flip(body_r, True, False)}

    def __init__(self, x, y, pl, pr, elite=True):
        super().__init__()
        self._ensure_sprites()
        self.display_name = "OATHBOUND CHAMPION"
        self.melee_damage = ENEMY_DAMAGE_TABLE["champion"]
        self.pos = pygame.Vector2(x, y)
        self.vel_y = 0.0
        self.HP = max(10, int(13 * gs.get_diff()))
        self.hp = self.HP
        spr = self._SPRITES["r"]
        self.rect = pygame.Rect(x, y, max(64, int(spr.get_width() * 0.72)), spr.get_height())
        self.pl = pl
        self.pr = pr
        self.direction = 1
        self.kb_resist = 0.45
        self.WINDUP_DUR = 24.0
        self.MELEE_CD = 74
        self.MELEE_DUR = 14
        self.RECOVERY_DUR = 28.0
        self.melee_t = 35.0
        self.slam_cd = 175.0
        self.slam_windup = 0.0
        self.slam_vx = 0.0
        self.anim_t = 0.0
        self._moving = False
        self.state = "patrol"
        self._init_posture("champion")
        if elite:
            self.make_elite()

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.hp -= amount
        self.hit_timer = 14.0
        self.flash_timer = 4.0
        self.apply_knockback(sx, knockback)
        col = dmg_color or (C_GOLD if crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y, amount, col, crit=crit)
        if self.hp <= 0:
            self.alive = False
            self._drop_essence(random.randint(5, 7), elite=True)
            gs.talisman_bloodpact_kill_reset()
            self._maybe_drop_relic(guaranteed=True)
        else:
            self.add_posture(posture)

    def update(self, pl, plats=None, dt=1.0):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return
        self._tick_elite_modifier(pl, dt)
        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]

        self._moving = False
        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("patrol")
            self._land_on_floor(dt)
            return

        if self.melee_recovery > 0:
            self.melee_recovery = max(0.0, self.melee_recovery - dt)
            if self.melee_recovery <= 0:
                gs.release_attack_token(self)
            self._land_on_floor(dt)
            return

        if self.state == "slam_windup":
            self.slam_windup -= dt
            if self.slam_windup <= 0:
                self.state = "slam"
                self.vel_y = -13.5
                self.slam_vx = self.direction * 7.2
                audio.play("dash", 0.7)
            self._land_on_floor(dt)
            return

        if self.state == "slam":
            self._step_x_terrain(self.slam_vx * dt)
            self._land_on_floor(dt)
            gy_s = gs.get_ground_y(self.rect.centerx)
            if self.rect.bottom >= gy_s:
                self.state = "patrol"
                self.slam_vx = 0.0
                self.slam_cd = 195.0
                self.melee_recovery = 32.0
                spawn_shockwave(self.rect.centerx, gy_s, max_r=165, color=C_CRIMSON, secondary=C_GOLD, life=20.0, ground_flat=True)
                spawn_particles(self.rect.centerx, gy_s, 16, [C_GOLD, C_RED, C_STONE], speed=6.0, direction=-math.pi / 2, spread=math.pi * 0.9, gravity=0.22, streak=True)
                audio.play("plunge", 0.72)
                gs.trigger_hit_feel(shake=8.0)
                if pl and pl.alive and abs(pl.rect.centerx - self.rect.centerx) <= 155 and abs(pl.rect.bottom - gy_s) <= 52:
                    pl.take_damage(self.melee_damage, self.display_name, attacker=self, unblockable=True)
            return

        self.slam_cd -= dt
        if self.melee_windup > 0:
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.melee_a = float(self.MELEE_DUR)
                self.melee_t = float(self.MELEE_CD)
                self.melee_hit_this_swing = False
                self.kb_vx += self.direction * 5.2
                audio.play("slash", 0.72)
        elif self.melee_a <= 0:
            dist = abs(pl.rect.centerx - self.rect.centerx)
            if 165 <= dist <= 340 and self.slam_cd <= 0 and self.rect.bottom >= gs.get_ground_y(self.rect.centerx) - 4 and gs.request_attack_token(self):
                self.state = "slam_windup"
                self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
                self.slam_windup = 22.0
                audio.play("telegraph", 0.8)
                return
            if dist < 118:
                self.state = "attack"
            elif dist < 480:
                self.state = "chase"
            else:
                self.state = "patrol"

            if self.state == "patrol":
                prev_x = self.pos.x
                self._step_x_terrain(1.6 * self._elite_speed_mult() * self.direction * dt, reverse_on_wall=True)
                if self.pos.x < self.pl: self.direction = 1
                if self.pos.x > self.pr: self.direction = -1
                self._moving = abs(self.pos.x - prev_x) > 0.15
            elif self.state == "chase":
                prev_x = self.pos.x
                self._move_towards(pl.rect.centerx, 2.5, dt)
                self._moving = abs(self.pos.x - prev_x) > 0.15
            elif self.state == "attack":
                self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
                self.melee_t -= dt
                if self.melee_t <= 0 and gs.request_attack_token(self):
                    self.melee_windup = float(self.WINDUP_DUR * self._windup_mult())
                    self.windup_dir = self.direction
                    self.melee_hit_this_swing = False
                    audio.play("telegraph", 0.75)

        if self.melee_a > 0:
            self.melee_a -= dt
            mr = pygame.Rect(0, 0, 96, 90)
            if self.direction > 0: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
            if self.melee_a <= 0:
                self.melee_a = 0.0
                self.melee_recovery = self.RECOVERY_DUR

        self._land_on_floor(dt)
        if self._moving:
            w_len = max(1, len(assets.CHAMPION_WALK_FRAMES_R) or 4)
            self.anim_t = (self.anim_t + 0.11 * dt) % w_len

    def _select_sprite(self):
        atk_bank = assets.CHAMPION_ATK_FRAMES_R if self.direction > 0 else assets.CHAMPION_ATK_FRAMES_L
        if len(atk_bank) >= 4:
            if self.state == "slam_windup" or self.melee_windup > 0:
                return atk_bank[0]
            if self.state == "slam":
                return atk_bank[1] if self.vel_y < 4.0 else atk_bank[2]
            if self.melee_a > 0:
                prog = 1.0 - (self.melee_a / max(1.0, self.MELEE_DUR))
                return atk_bank[1] if prog < 0.42 else atk_bank[2]
            if self.melee_recovery > 0:
                return atk_bank[3]
        walk_bank = assets.CHAMPION_WALK_FRAMES_R if self.direction > 0 else assets.CHAMPION_WALK_FRAMES_L
        if self._moving and walk_bank:
            return walk_bank[int(self.anim_t) % len(walk_bank)]
        return self._SPRITES["r" if self.direction > 0 else "l"]

    def draw(self, surf, cx):
        if not self.alive:
            return
        for p in self.projs:
            p.draw(surf, cx)
        sx = self.rect.x - int(cx)
        if sx < -180 or sx > WIDTH + 180:
            return

        pull_x = 0
        wind_prog = 0.0
        if self.melee_windup > 0:
            wind_prog = max(0.0, min(1.0, 1.0 - (self.melee_windup / max(1.0, self.WINDUP_DUR * self._windup_mult()))))
            pull_x = -self.direction * int(8 * math.sin(wind_prog * math.pi * 0.7))

        base_img = self._select_sprite()
        rim_col = C_PLAGUE if self.poison_timer > 0 else self._elite_aura_color()
        _blit_anchored(surf, base_img, self.rect, cx, pull_x=pull_x, flash=(self.flash_timer > 0), rim_col=rim_col, rim_thick=2)

        mid_x = sx + self.rect.w // 2 + pull_x
        if self.state == "slam_windup":
            sp = max(0.0, min(1.0, 1.0 - (self.slam_windup / 22.0)))
            draw_weapon_glint(surf, mid_x - self.direction * 18, self.rect.y - 12, sp, C_CRIMSON, unblockable=True)
        elif self.melee_windup > 0:
            draw_weapon_glint(surf, mid_x - self.direction * 20, self.rect.y - 10, wind_prog, C_GOLD)

        if self.state == "stunned":
            self._draw_deathblow_sigil(surf, mid_x, self.rect.centery, prompt_y=self.rect.y - 34)
        bw = 68
        bx = mid_x - bw // 2
        pygame.draw.rect(surf, (24, 14, 28), (bx, self.rect.y - 14, bw, 5))
        pygame.draw.rect(surf, C_RED, (bx, self.rect.y - 14, max(0, int(bw * self.hp / max(1, self.HP))), 5))
        self._draw_posture_bar(surf, mid_x, self.rect.y - 7, bw=bw, bh=4)
        self._draw_status_badges(surf, mid_x, self.rect.y - 26)
        if self.elite:
            self._draw_elite_badge(surf, mid_x, self.rect.y - 26)


class WardenVaelor(EnemyBase):
    is_midboss = True
    bestiary_id = "vaelor"
    _SPRITES = None

    @classmethod
    def _ensure_sprites(cls):
        if cls._SPRITES is not None:
            return
        if assets.VAELOR_IMG_R:
            cls._SPRITES = {
                "p1_r": assets.VAELOR_IMG_R, "p1_l": assets.VAELOR_IMG_L,
                "p2_r": assets.VAELOR_IMG_R, "p2_l": assets.VAELOR_IMG_L,
            }
            return
        s = pygame.Surface((82, 118), pygame.SRCALPHA)
        pygame.draw.rect(s, (36, 40, 50), (24, 30, 36, 52), border_radius=7)
        sl = pygame.transform.flip(s, True, False)
        cls._SPRITES = {"p1_r": s, "p1_l": sl, "p2_r": s, "p2_l": sl}

    def __init__(self, x, y):
        super().__init__()
        self._ensure_sprites()
        self.display_name = "VAELOR, HOLLOW INQUISITOR"
        self.melee_damage = ENEMY_DAMAGE_TABLE["vaelor"]
        self.pos = pygame.Vector2(x, y)
        self.vel_y = 0.0
        self.MAX_HP = max(28, int(38 * gs.get_diff()))
        self.HP = self.MAX_HP
        self.hp = self.MAX_HP
        self.P2 = self.MAX_HP * 0.50
        spr = self._SPRITES["p1_r"]
        self.rect = pygame.Rect(x, y, max(80, int(spr.get_width() * 0.68)), spr.get_height())
        self.direction = -1
        self.state = "idle"
        self.kb_resist = 0.25
        self.WINDUP_DUR = 20.0
        self.MELEE_DUR = 13
        self.pillars = []
        self.phase2_done = False
        self.greeted = False
        self.engaged = False

        self.pattern_idx = 0
        self.idle_pause = 32.0
        self.combo_step = 0
        self.lunge_t = 0.0
        self.plunge_target_x = float(x)
        self.plunge_hang_t = 0.0
        self.anim_t = 0.0
        self._moving = False
        self._init_posture("vaelor")

    @property
    def ph(self):
        return 1 if self.hp > self.P2 else 2

    def receive_deathblow(self, source_x):
        if not self.alive:
            return
        self.posture = 0.0
        self.posture_broken = False
        self.state = "idle"
        self.idle_pause = 36.0
        self.stun_t = 0.0
        audio.play("deathblow", 0.96)
        if self.ph == 1:
            dmg = max(14, int(math.ceil(self.hp - self.P2)) + 1)
            gs.announce("VAELOR — PHASE-BREAK EXECUTE!", C_TEAL, 110)
        else:
            dmg = max(16, int(math.ceil(self.hp)) + 5)
            gs.announce("INQUISITOR FELLED — EXECUTE!", C_GOLD, 120)
        self.take_damage(dmg, source_x, unblockable=True, knockback=10.0, posture=0.0, dmg_color=C_GOLD, crit=True)

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        self.engaged = True
        self.hp -= amount
        self.hit_timer = 12.0
        self.flash_timer = 4.0
        self.apply_knockback(sx, knockback)
        is_crit = bool(crit or amount >= 6)
        col = dmg_color or (C_GOLD if is_crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y - 16, amount, col, crit=is_crit)
        spawn_particles(self.rect.centerx, self.rect.centery, 8, [C_TEAL, C_ORANGE, C_WHITE], speed=4.8, streak=True)
        if self.hp <= 0:
            self.alive = False
            self.projs.clear()
            self.pillars.clear()
            spawn_shockwave(self.rect.centerx, self.rect.centery, 310, C_TEAL, C_GOLD, 26.0)
            spawn_debris(self.rect.centerx, self.rect.centery, n=22, colors=[C_TEAL, C_ORANGE, C_GOLD, C_SILVER], speed=8.5, sz=(5, 11), life=(45, 85))
            spawn_decal(self.rect.centerx, "execution")
            self._drop_essence(14, elite=True)
            gs.talisman_bloodpact_kill_reset()
            self._maybe_drop_relic(guaranteed=True)
            gs.unlock_talisman("inquisitor")
            audio.play("phase_shift", 0.95)
            gs.time_scale = 0.20
            gs.bullet_time_timer = 55
            gs.trigger_hit_feel(
                hit_stop=24.0, shake=18.0, zoom=1.06, zoom_hold=18.0,
                flash_col=C_GOLD, flash_alpha=110, flash_dur=12.0,
            )
            gs.start_dialogue("vaelor", STORY_DIALOGUE["vaelor_defeat"], blocking=True)
            gs.announce("VAELOR VANQUISHED — BOSS TALISMAN CLAIMED!", C_TEAL, 190)
            audio.bgm("bgm_explore", audio.bgm_vol)
        else:
            self.add_posture(posture)

    def _fire_censer_sparks(self, pl):
        d_dir = 1 if pl.rect.centerx >= self.rect.centerx else -1
        angles = (-0.12, 0.08) if self.ph == 1 else (-0.22, 0.0, 0.20)
        for ang in angles:
            vx = math.cos(ang) * 6.2 * d_dir
            vy = math.sin(ang) * 6.2
            self.projs.append(Proj(
                self.rect.centerx + d_dir * 32, self.rect.centery + 4,
                vx, vy, C_ORANGE if self.ph == 2 else C_TEAL, 9,
                shooter=self, ptype="censer_spark",
                damage=ENEMY_DAMAGE_TABLE["vaelor"],
            ))
        audio.play("slash", 0.72)

    def _next_pattern(self, pl):
        dist = abs(pl.rect.centerx - self.rect.centerx)
        self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
        p_idx = self.pattern_idx
        self.pattern_idx += 1

        if self.ph == 2 and (p_idx % 4 == 3):
            self.state = "plunge_rise"
            self.plunge_target_x = float(pl.rect.centerx)
            self.vel_y = -17.5
            self.plunge_hang_t = 22.0
            audio.play("telegraph", 0.9)
            return

        if dist <= 155 or (p_idx % 3 == 0):
            self.state = "combo_windup"
            self.combo_step = 1
            self.melee_windup = float(20.0 * self._windup_mult())
            self.windup_dir = self.direction
            self.melee_hit_this_swing = False
            audio.play("telegraph", 0.8)
        elif p_idx % 3 == 1:
            self.state = "lunge_windup"
            self.melee_windup = float(24.0 * self._windup_mult())
            self.windup_dir = self.direction
            self.melee_hit_this_swing = False
            audio.play("telegraph", 0.85)
        else:
            self.state = "censer_windup"
            self.melee_windup = float(18.0 * self._windup_mult())
            self.windup_dir = self.direction
            audio.play("telegraph", 0.75)

    def update(self, pl, plats=None, dt=1.0):
        if not self.alive:
            return
        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return

        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]
        for pil in self.pillars:
            pil.update(pl, dt)
        self.pillars = [p for p in self.pillars if p.alive]

        if not self.greeted and pl and abs(pl.rect.centerx - self.rect.centerx) < 620:
            self.greeted = True
            self.engaged = True
            gs.start_boss_intro(
                self.rect.centerx,
                title=VAELOR_INTRO_TITLE,
                subtitle=VAELOR_INTRO_SUBTITLE,
                speaker="vaelor",
                greet_line=STORY_DIALOGUE["vaelor_greet"],
            )
            audio.bgm("bgm_vaelor", audio.bgm_vol)
            return

        if not self.engaged:
            self._land_on_floor(dt)
            return

        if self.ph == 2 and not self.phase2_done:
            self.phase2_done = True
            self.posture = 0.0
            self.posture_broken = False
            self.state = "idle"
            self.idle_pause = 32.0
            self.melee_damage = int(ENEMY_DAMAGE_TABLE["vaelor"] * 1.15)
            audio.play("phase_shift", 0.9)
            spawn_shockwave(self.rect.centerx, self.rect.centery, 260, C_ORANGE, C_TEAL, 24.0)
            gs.trigger_hit_feel(
                hit_stop=9.0, shake=14.0, zoom=1.05, zoom_hold=12.0,
                flash_col=C_ORANGE, flash_alpha=68, flash_dur=8.0,
            )
            gs.start_dialogue("vaelor", STORY_DIALOGUE["vaelor_p2"], blocking=True)
            return

        self._moving = False
        if self.state == "stunned":
            self.stun_t -= dt
            if self.stun_t <= 0:
                self._recover_from_stagger("idle")
                self.idle_pause = 28.0
            self._land_on_floor(dt)
            return

        slow = 0.6 if gs.talisman_slow_active() else 1.0
        ph_spd = (1.18 if self.ph == 2 else 1.0) * self._swift_mult()

        if self.state == "idle":
            self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
            self.idle_pause -= dt
            dist = abs(pl.rect.centerx - self.rect.centerx)
            if dist > 160:
                prev_x = self.pos.x
                self._move_towards(pl.rect.centerx, 3.2 * ph_spd, dt)
                self._moving = abs(self.pos.x - prev_x) > 0.15
            if self.idle_pause <= 0:
                self._next_pattern(pl)

        elif self.state == "combo_windup":
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.state = "combo_active"
                self.melee_a = float(self.MELEE_DUR)
                self.melee_hit_this_swing = False
                self.kb_vx += self.direction * (7.0 if self.combo_step == 3 else 4.5)
                audio.play("slash", 0.72)

        elif self.state == "combo_active":
            self.melee_a -= dt
            mr = pygame.Rect(0, 0, 102, 108)
            if self.direction > 0: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
                if self.state == "stunned":
                    return
                if pl.invincible >= 18 and self.melee_a <= 0:
                    self.state = "recovery"
                    self.melee_recovery = 24.0
                    return
            if self.melee_a <= 0:
                if self.combo_step < 3:
                    self.combo_step += 1
                    self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
                    self.windup_dir = self.direction
                    self.state = "combo_windup"
                    self.melee_windup = float((15.0 if self.combo_step == 2 else 21.0) * self._windup_mult())
                    audio.play("telegraph", 0.72)
                else:
                    self.state = "recovery"
                    self.melee_recovery = 32.0 / ph_spd

        elif self.state == "lunge_windup":
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.state = "lunge_thrust"
                self.lunge_t = 16.0
                self.melee_hit_this_swing = False
                audio.play("dash", 0.8)
                spawn_particles(self.rect.centerx, self.rect.bottom - 14, 12, [C_TEAL, C_ORANGE, C_GOLD], speed=5.5, streak=True)

        elif self.state == "lunge_thrust":
            self.lunge_t -= dt
            self.pos.x = max(60.0, min(float(gs.floor_w - self.rect.w - 60), self.pos.x + 15.0 * ph_spd * slow * self.direction * dt))
            self.rect.x = int(self.pos.x)
            mr = pygame.Rect(0, 0, 96, 86)
            if self.direction > 0: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
                if self.state == "stunned":
                    return
            if self.lunge_t <= 0:
                self.state = "recovery"
                self.melee_recovery = 30.0 / ph_spd

        elif self.state == "censer_windup":
            self.direction = self.windup_dir
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self._fire_censer_sparks(pl)
                self.state = "recovery"
                self.melee_recovery = 26.0 / ph_spd

        elif self.state == "plunge_rise":
            self.vel_y += 0.65 * dt
            self.pos.y += self.vel_y * dt
            dx = self.plunge_target_x - self.rect.centerx
            self.pos.x += max(-9.0, min(9.0, dx * 0.14)) * dt
            self.pos.x = max(80.0, min(float(gs.floor_w - self.rect.w - 80), self.pos.x))
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            if self.vel_y >= 0:
                self.state = "plunge_hang"
                self.vel_y = 0.0
                self.plunge_target_x = float(pl.rect.centerx)
            return

        elif self.state == "plunge_hang":
            self.plunge_hang_t -= dt
            self.pos.x += (self.plunge_target_x - self.rect.centerx) * 0.12 * dt
            self.rect.x = int(self.pos.x)
            if self.plunge_hang_t <= 0:
                self.state = "plunge_drop"
                self.vel_y = 22.0
                audio.play("slash", 0.85)
            return

        elif self.state == "plunge_drop":
            self.pos.y += self.vel_y * dt
            self.rect.y = int(self.pos.y)
            gy_v = gs.get_ground_y(self.rect.centerx)
            if self.rect.bottom >= gy_v:
                self.rect.bottom = gy_v
                self.pos.y = float(self.rect.y)
                self.vel_y = 0.0
                spawn_shockwave(self.rect.centerx, gy_v, max_r=220, color=C_ORANGE, secondary=C_TEAL, life=22.0, ground_flat=True)
                spawn_particles(self.rect.centerx, gy_v, 18, [C_ORANGE, C_GOLD, C_TEAL], speed=7.0, direction=-math.pi / 2, spread=math.pi, gravity=0.2, streak=True)
                audio.play("plunge", 0.9)
                gs.trigger_hit_feel(shake=11.0)
                if pl and pl.alive and abs(pl.rect.centerx - self.rect.centerx) <= 135 and abs(pl.rect.bottom - gy_v) <= 58:
                    pl.take_damage(self.melee_damage, self.display_name, attacker=self, unblockable=True)
                for off in (-190, 190):
                    px_p = max(80, min(gs.floor_w - 80, self.rect.centerx + off))
                    self.pillars.append(HolyPillar(px_p, warn=46, damage=ENEMY_DAMAGE_TABLE["vaelor"], source_name=self.display_name, color_main=C_ORANGE, color_core=C_TEAL))
                self.state = "recovery"
                self.melee_recovery = 38.0
            return

        elif self.state == "recovery":
            self.melee_recovery -= dt
            if self.melee_recovery <= 0:
                self.state = "idle"
                self.idle_pause = 26.0 / ph_spd

        self._land_on_floor(dt)
        if self._moving:
            w_len = max(1, len(assets.VAELOR_WALK_FRAMES_R) or 4)
            self.anim_t = (self.anim_t + 0.13 * dt) % w_len

    def _select_sprite(self):
        atk_bank = assets.VAELOR_ATK_FRAMES_R if self.direction > 0 else assets.VAELOR_ATK_FRAMES_L
        if len(atk_bank) >= 4:
            if self.state in ("combo_windup", "lunge_windup", "censer_windup", "plunge_hang"):
                return atk_bank[0]
            if self.state == "combo_active":
                prog = 1.0 - (self.melee_a / max(1.0, self.MELEE_DUR))
                return atk_bank[1] if prog < 0.42 else atk_bank[2]
            if self.state in ("lunge_thrust", "plunge_drop"):
                return atk_bank[2]
            if self.state == "recovery":
                return atk_bank[3]
        walk_bank = assets.VAELOR_WALK_FRAMES_R if self.direction > 0 else assets.VAELOR_WALK_FRAMES_L
        if self._moving and walk_bank:
            return walk_bank[int(self.anim_t) % len(walk_bank)]
        return self._SPRITES[f"p{self.ph}_{'r' if self.direction > 0 else 'l'}"]

    def draw(self, surf, cx):
        if not self.alive:
            return
        for pil in self.pillars:
            pil.draw(surf, cx)
        for p in self.projs:
            p.draw(surf, cx)
        sx = self.rect.x - int(cx)
        if sx < -220 or sx > WIDTH + 220:
            return

        pull_x = 0
        wind_prog = 0.0
        if self.melee_windup > 0:
            wind_prog = max(0.0, min(1.0, 1.0 - (self.melee_windup / 22.0)))
            pull_x = -self.direction * int(8 * math.sin(wind_prog * math.pi * 0.7))

        base_img = self._select_sprite()
        mid_x = sx + self.rect.w // 2 + pull_x

        if self.state in ("plunge_hang", "plunge_drop"):
            tx = int(self.rect.centerx - cx)
            gy_vd = gs.get_ground_y(self.rect.centerx)
            pygame.draw.ellipse(surf, C_ORANGE, (tx - 90, gy_vd - 14, 180, 24), 3)
            pygame.draw.line(surf, C_CRIMSON, (tx, self.rect.bottom), (tx, gy_vd), 2)

        if self.state == "stunned":
            img = base_img.copy()
            img.fill((95, 95, 95, 255), special_flags=pygame.BLEND_RGBA_MULT)
            _blit_anchored(surf, img, self.rect, cx, pull_x=random.randint(-2, 2), y_off=8)
            self._draw_deathblow_sigil(surf, mid_x, self.rect.centery, prompt_y=self.rect.y - 34)
            self._draw_posture_bar(surf, mid_x, self.rect.y - 10, bw=96, bh=5)
            return

        rim_col = C_PLAGUE if self.poison_timer > 0 else (C_ORANGE if self.ph == 2 else C_TEAL)
        _blit_anchored(surf, base_img, self.rect, cx, pull_x=pull_x, flash=(self.flash_timer > 0), rim_col=rim_col, rim_thick=2)

        if self.state in ("combo_windup", "lunge_windup"):
            draw_weapon_glint(surf, mid_x + self.direction * 22, self.rect.y - 8, wind_prog, C_GOLD)
        elif self.state == "censer_windup":
            draw_weapon_glint(surf, mid_x - self.direction * 32, self.rect.centery + 18, wind_prog, C_TEAL if self.ph == 1 else C_ORANGE)

        self._draw_posture_bar(surf, mid_x, self.rect.y - 10, bw=96, bh=5)
        self._draw_status_badges(surf, mid_x, self.rect.y - 26)


HollowInquisitor = WardenVaelor


class Boss(EnemyBase):
    is_sovereign_boss = True
    bestiary_id = "aetheria"

    def __init__(self, x, y):
        super().__init__()
        self.display_name = "SOVEREIGN AETHERIA"
        self.melee_damage = ENEMY_DAMAGE_TABLE["aetheria"]
        self.pos = pygame.Vector2(x, y)
        self.vel_y = 0.0
        self.MAX_HP = max(32, int(46 * gs.get_diff()))
        self.hp = self.MAX_HP
        self.P2 = self.MAX_HP * 0.70
        self.P3 = self.MAX_HP * 0.35
        self.rect = pygame.Rect(x, y, 106, 172)
        self.state = "idle"
        self.direction = -1
        self.facing_r = False
        self.anim_t = 0.0
        self.death_t = 115.0
        self.phase2_done = False
        self.phase3_done = False
        self.true_phase3 = False
        self.p2_vuln = False
        self.keys_list = []
        self.keys_found = 0
        self.key_tethers = []
        self.pillars = []
        self.adds = []

        self.pattern_idx = 0
        self.idle_pause = 40.0
        self.combo_step = 0
        self.MELEE_DUR = 16
        self.WINDUP_DUR = 22.0
        self.charge_t = 0.0
        self.nova_windup = 0.0
        self.NOVA_WINDUP = 58.0
        self.nova_safe_ang = -0.38
        self.CHARGE_SPD = 11.5 * max(0.75, min(1.35, gs.get_diff()))
        self._init_posture("aetheria")
        self.kb_resist = 0.22
        self.death_shattered = False
        self.shatter_shards = []
        self.death_burst_t = 0.0
        self._mk_frames()

    def _mk_frames(self):
        if assets.BOSS_FRAMES_R:
            self._frames_r = list(assets.BOSS_FRAMES_R)
            self._frames_l = [pygame.transform.flip(f, True, False) for f in self._frames_r]
            self.rect = pygame.Rect(int(self.pos.x), int(self.pos.y), self._frames_r[0].get_width(), self._frames_r[0].get_height())
            return
        s = pygame.Surface((106, 172), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (195, 155, 40, 230), (14, 28, 78, 134))
        self._frames_r = [s]
        self._frames_l = [pygame.transform.flip(s, True, False)]

    @property
    def _frames(self):
        return {1: self._frames_r, 2: self._frames_r, 3: self._frames_r}

    @property
    def ph(self):
        if self.hp > self.P2: return 1
        if self.hp > self.P3: return 2
        return 3

    def receive_deathblow(self, source_x):
        if not self.alive:
            return
        if self.ph == 2 and not self.p2_vuln:
            gs.announce("SHATTER THE RUNIC BARRIER FIRST!", C_GOLD, 70)
            return
        self.posture = 0.0
        self.posture_broken = False
        self.state = "idle"
        self.idle_pause = 36.0
        self.stun_t = 0.0
        audio.play("deathblow", 1.0)
        if self.ph == 1:
            phase_dmg = max(14, int(math.ceil(self.hp - self.P2)) + 1)
            gs.announce("PHASE-BREAK EXECUTE!", C_GOLD, 110)
        elif self.ph == 2:
            phase_dmg = max(14, int(math.ceil(self.hp - self.P3)) + 1)
            gs.announce("PHASE-BREAK EXECUTE!", C_GOLD, 110)
        else:
            phase_dmg = max(18, int(math.ceil(self.hp)) + 5)
            gs.announce("ECLIPSE SEVERED — FINAL EXECUTE!", C_RED, 140)
        self.take_damage(phase_dmg, source_x, unblockable=True, knockback=10.0, posture=0.0, dmg_color=C_GOLD, crit=True)

    def take_damage(self, amount, sx, unblockable=False, knockback=0.0, posture=0.25, hit_stop=0.0, dmg_color=None, crit=False):
        if not self.alive:
            return
        if self.ph == 2 and not self.p2_vuln:
            audio.play("parry", 0.4)
            gs.announce("CLAIM ALL 4 ASTRAL SEALS TO BREAK HER BARRIER!", C_GOLD, 70)
            return
        self.hp -= amount
        self.apply_knockback(sx, knockback)
        self.hit_timer = 12.0
        self.flash_timer = 4.0
        is_crit = bool(crit or amount >= 6)
        col = dmg_color or (C_GOLD if is_crit else C_WHITE)
        spawn_dmg_number(self.rect.centerx, self.rect.y - 20, amount, col, crit=is_crit)
        spawn_particles(self.rect.centerx, self.rect.centery, 10, [C_GOLD, C_ORANGE, C_WHITE], speed=5, streak=True)
        if self.hp <= 0:
            self.alive = False
            self.projs.clear()
            self.pillars.clear()
            self.adds.clear()
            self.death_t = 115.0
            self.death_shattered = False
            self.shatter_shards = []
            self.death_burst_t = 0.0
            self.nova_windup = 0.0
            self.melee_windup = 0.0
            self.melee_a = 0.0
            spawn_decal(self.rect.centerx - 36, "blood")
            spawn_decal(self.rect.centerx, "execution")
            spawn_decal(self.rect.centerx + 36, "void_ink")
            for _ in range(22):
                gs.essence_drops.append(EssenceDrop(self.rect.centerx, self.rect.centery, 3))
            gs.record_bestiary_kill("aetheria")
            gs.meta["total_kills"] += 1
            gs.run["kills"] += 1
            gs.meta["bosses_defeated"] = gs.meta.get("bosses_defeated", 0) + 1
            gs.talisman_bloodpact_kill_reset()
            gs.on_enemy_killed_synergy()
            if gs.player and hasattr(gs.player, "on_kill_enemy"):
                gs.player.on_kill_enemy()
            audio.play("phase_shift", 1.0)
            gs.time_scale = 0.16
            gs.bullet_time_timer = 115
            gs.trigger_hit_feel(
                hit_stop=24.0, shake=24.0, zoom=1.08, zoom_hold=28.0,
                flash_col=C_GOLD, flash_alpha=130, flash_dur=16.0,
            )
            pool = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
            if pool:
                rid = random.choice(pool)
                gs.run["relic_offered"].append(rid)
                gs.relic_pickups.append(RelicPickup(self.rect.centerx, self.rect.centery - 30, rid))
            gs.start_dialogue("aetheria", STORY_DIALOGUE["boss_defeat"], blocking=True)
            if not gs.rematch_mode:
                gs.finalize_run(victory=True)
        else:
            self.add_posture(posture)

    def _fire(self, pl, count=1, spread=0, spd=5.8):
        ba = math.atan2(pl.rect.centery - self.rect.centery, pl.rect.centerx - self.rect.centerx)
        for i in range(count):
            a = ba + math.radians(spread * (i - (count - 1) / 2))
            self.projs.append(Proj(
                self.rect.centerx, self.rect.centery,
                math.cos(a) * spd, math.sin(a) * spd,
                C_GOLD, 11, shooter=self, ptype="flaming_gold",
                damage=ENEMY_DAMAGE_TABLE["aetheria"],
            ))
        audio.play("slash", 0.65)

    def _spawn_keys(self):
        self.keys_list = []
        self.keys_found = 0
        self.p2_vuln = False
        for px, py, pw in random.sample(gs.platforms, min(4, len(gs.platforms))):
            self.keys_list.append([
                float(px + pw // 2), float(py - 24), False,
                pygame.Rect(int(px + pw // 2) - 14, int(py - 24) - 14, 28, 28),
                random.uniform(0, math.pi * 2),
            ])

    def _choose_next_pattern(self, pl):
        dist = abs(pl.rect.centerx - self.rect.centerx)
        self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
        self.facing_r = self.direction > 0
        idx = self.pattern_idx
        self.pattern_idx += 1

        if self.ph == 1:
            if dist <= 185 or (idx % 2 == 0):
                self.state = "sweep_windup"
                self.combo_step = 1
                self.melee_windup = float(22.0 * self._windup_mult())
                self.windup_dir = self.direction
                self.melee_hit_this_swing = False
                audio.play("telegraph", 0.8)
            else:
                self.state = "volley_windup"
                self.melee_windup = float(20.0 * self._windup_mult())
                self.windup_dir = self.direction
                audio.play("telegraph", 0.72)

        elif self.ph == 2:
            if not self.p2_vuln:
                if idx % 2 == 0:
                    self.state = "volley_windup"
                    self.melee_windup = float(20.0 * self._windup_mult())
                    self.windup_dir = self.direction
                    audio.play("telegraph", 0.75)
                else:
                    self.state = "pillar_cast"
                    self.melee_windup = float(22.0 * self._windup_mult())
                    self.windup_dir = self.direction
                    audio.play("telegraph", 0.78)
            else:
                if dist <= 190 or (idx % 3 != 2):
                    self.state = "sweep_windup"
                    self.combo_step = 1
                    self.melee_windup = float(20.0 * self._windup_mult())
                    self.windup_dir = self.direction
                    self.melee_hit_this_swing = False
                    audio.play("telegraph", 0.82)
                else:
                    self.state = "volley_windup"
                    self.melee_windup = float(18.0 * self._windup_mult())
                    self.windup_dir = self.direction
                    audio.play("telegraph", 0.75)

        else:
            mod = idx % 4
            if mod == 0:
                self.state = "sweep_windup"
                self.combo_step = 1
                self.melee_windup = float(19.0 * self._windup_mult())
                self.windup_dir = self.direction
                self.melee_hit_this_swing = False
                audio.play("telegraph", 0.85)
            elif mod == 1:
                self.state = "charge_windup"
                self.melee_windup = float(24.0 * self._windup_mult())
                self.windup_dir = self.direction
                self.melee_hit_this_swing = False
                audio.play("telegraph", 0.9)
            elif mod == 2:
                self.state = "nova_windup"
                self.nova_windup = float(self.NOVA_WINDUP)
                self.nova_safe_ang = -0.42 if self.facing_r else -(math.pi - 0.42)
                gs.announce("AETHERIA: ECLIPSE UNBOUND NOVA!" if self.true_phase3 else "AETHERIA: ECLIPSE NOVA!", C_GOLD, 75)
                audio.play("telegraph", 0.95)
            else:
                self.state = "pillar_cast"
                self.melee_windup = float(20.0 * self._windup_mult())
                self.windup_dir = self.direction
                audio.play("telegraph", 0.85)

    def update(self, pl, dt):
        if not self.alive:
            step = max(dt, 0.85)
            if self.death_t > 0:
                self.death_t = max(0.0, self.death_t - step)
                if self.death_t > 68.0:
                    self.death_burst_t -= step
                    if self.death_burst_t <= 0:
                        self.death_burst_t = 6.0
                        spawn_particles(self.rect.centerx, self.rect.centery, 8, [C_GOLD, C_WHITE, C_RED], speed=6, streak=True)
                elif not self.death_shattered:
                    self.death_shattered = True
                    spawn_shockwave(self.rect.centerx, self.rect.centery, 460, C_GOLD, C_WHITE, 28.0)
                    spawn_shockwave(self.rect.centerx, self.rect.centery, 320, C_RED, C_ORANGE, 22.0)
                    gs.trigger_hit_feel(
                        hit_stop=8.0, shake=22.0, zoom=1.06, zoom_hold=16.0,
                        flash_col=C_WHITE, flash_alpha=145, flash_dur=14.0,
                    )
                    audio.play("plunge", 1.0)
                    audio.play("barrier_shatter", 0.95)
                    shard_cols = [C_GOLD, C_WHITE, C_RED, C_ORANGE, (45, 25, 55)]
                    for _ in range(36):
                        ang = random.uniform(0, math.pi * 2)
                        spd = random.uniform(4.5, 16.0)
                        self.shatter_shards.append({
                            "x": float(self.rect.centerx + random.randint(-24, 24)),
                            "y": float(self.rect.centery + random.randint(-55, 55)),
                            "vx": math.cos(ang) * spd,
                            "vy": math.sin(ang) * spd - random.uniform(2.0, 6.0),
                            "rot": random.uniform(0, math.pi * 2),
                            "vrot": random.uniform(-0.22, 0.22),
                            "sz": random.randint(6, 15),
                            "col": random.choice(shard_cols),
                            "life": 120.0,
                            "ml": 120.0,
                        })
            for sh in self.shatter_shards:
                sh["x"] += sh["vx"] * step
                sh["y"] += sh["vy"] * step
                sh["vy"] += 0.35 * step
                gy_sh = gs.get_ground_y(sh["x"])
                if sh["y"] >= gy_sh - 4:
                    sh["y"] = float(gy_sh - 4)
                    sh["vy"] = -abs(sh["vy"]) * 0.35
                    sh["vx"] *= 0.82
                sh["rot"] += sh["vrot"] * step
                sh["life"] -= step
            self.shatter_shards = [sh for sh in self.shatter_shards if sh["life"] > 0]
            return

        self._tick_hit(dt)
        self._tick_knockback(dt)
        self._tick_posture(dt)
        apply_poison_tick(self, dt)
        if not self.alive:
            return

        if self.ph == 2 and not self.phase2_done:
            self.phase2_done = True
            self.posture = 0.0
            self.posture_broken = False
            self.state = "idle"
            self.idle_pause = 36.0
            audio.play("phase_shift", 0.92)
            gs.trigger_hit_feel(
                hit_stop=9.0, shake=15.0, zoom=1.05, zoom_hold=14.0,
                flash_col=C_GOLD, flash_alpha=70, flash_dur=8.0,
            )
            spawn_shockwave(self.rect.centerx, self.rect.centery, 260, C_GOLD, C_ORANGE, 24.0)
            gs.start_dialogue("aetheria", STORY_DIALOGUE["boss_p2"], blocking=True)
            self._spawn_keys()
            return

        if self.ph == 3 and not self.phase3_done:
            self.phase3_done = True
            self.p2_vuln = True
            self.posture = 0.0
            self.posture_broken = False
            self.state = "idle"
            self.idle_pause = 36.0
            self.melee_damage = ENEMY_DAMAGE_TABLE["aetheria_heavy"]
            self.true_phase3 = gs.true_aetheria_unlocked()
            if self.true_phase3:
                gs.run["true_phase3_triggered"] = True
                self.display_name = "AETHERIA — ECLIPSE UNBOUND"
                self.hp = min(self.MAX_HP, self.hp + int(self.MAX_HP * 0.12))
                audio.bgm("bgm_true_boss", audio.bgm_vol)
                line = STORY_DIALOGUE["boss_true_p3"]
            else:
                line = STORY_DIALOGUE["boss_p3"]
            audio.play("phase_shift", 1.0)
            gs.trigger_hit_feel(
                hit_stop=12.0, shake=20.0, zoom=1.07, zoom_hold=18.0,
                flash_col=C_CRIMSON, flash_alpha=90, flash_dur=10.0,
            )
            spawn_shockwave(self.rect.centerx, self.rect.centery, 340, C_CRIMSON, C_GOLD, 28.0)
            gs.start_dialogue("aetheria", line, blocking=True)
            return

        for kt in self.key_tethers:
            kt["life"] -= dt
        self.key_tethers = [kt for kt in self.key_tethers if kt["life"] > 0]

        for k in self.keys_list:
            k[4] += 0.07 * dt
            k[3].x = int(k[0]) - 14
            if not k[2] and k[3].colliderect(pl.rect):
                k[2] = True
                self.keys_found += 1
                spawn_particles(int(k[0]), int(k[1]), 14, [C_GOLD, C_WHITE, C_CYAN], speed=4, gravity=-0.1)
                audio.play("relic", 0.65)
                rem = sum(1 for kk in self.keys_list if not kk[2])
                self.key_tethers.append({"x": float(k[0]), "y": float(k[1]), "life": 34.0, "ml": 34.0, "final": (rem == 0)})
                if rem == 0:
                    self.p2_vuln = True
                    spawn_barrier_shatter(self.rect.centerx, self.rect.centery, radius=104)
                    gs.trigger_hit_feel(
                        hit_stop=8.0, shake=15.0, zoom=1.05, zoom_hold=12.0,
                        flash_col=C_CYAN, flash_alpha=70, flash_dur=7.0,
                    )
                    gs.announce(STORY_DIALOGUE["boss_keys_found"], C_CYAN, 120)
                else:
                    spawn_shockwave(self.rect.centerx, self.rect.centery, 120, C_GOLD, C_WHITE, 16.0)
                    gs.announce(f"ASTRAL SEAL {self.keys_found}/4 — {rem} REMAIN", C_GOLD, 80)

        for pil in self.pillars:
            pil.update(pl, dt)
        self.pillars = [p for p in self.pillars if p.alive]
        for p in self.projs:
            p.update(pl, dt)
        self.projs = [p for p in self.projs if p.alive]
        for add in self.adds:
            add.update(pl, gs.platforms, dt)
        self.adds = [a for a in self.adds if a.alive]

        if self.state == "stunned":
            self.stun_t -= dt
            self._land_on_floor(dt)
            if self.stun_t <= 0:
                self._recover_from_stagger("idle")
                self.idle_pause = 32.0
            return

        self._land_on_floor(dt)
        slow = 0.6 if gs.talisman_slow_active() else 1.0
        ph_mult = (1.28 if self.true_phase3 else (1.15 if self.ph == 3 else 1.0)) * self._swift_mult()

        if self.state == "idle":
            self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
            self.facing_r = self.direction > 0
            self.idle_pause -= dt
            if abs(pl.rect.centerx - self.rect.centerx) > 175:
                self.pos.x += 2.6 * ph_mult * slow * self.direction * dt
                self.rect.x = int(self.pos.x)
            if self.idle_pause <= 0:
                self._choose_next_pattern(pl)

        elif self.state == "sweep_windup":
            self.direction = self.windup_dir
            self.facing_r = self.direction > 0
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.state = "sweep_active"
                self.melee_a = float(self.MELEE_DUR)
                self.melee_hit_this_swing = False
                self.kb_vx += self.direction * 6.5
                audio.play("slash", 0.85)

        elif self.state == "sweep_active":
            self.melee_a -= dt
            mr = pygame.Rect(0, 0, 126, 142)
            if self.facing_r: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl)
                if self.state == "stunned":
                    return
            if self.melee_a <= 0:
                max_hits = 2 if (self.ph >= 2 or self.true_phase3) else 1
                if self.combo_step < max_hits:
                    self.combo_step += 1
                    self.direction = 1 if pl.rect.centerx >= self.rect.centerx else -1
                    self.facing_r = self.direction > 0
                    self.windup_dir = self.direction
                    self.state = "sweep_windup"
                    self.melee_windup = float(18.0 * self._windup_mult())
                    audio.play("telegraph", 0.82)
                else:
                    self.state = "recovery"
                    self.melee_recovery = 34.0 / ph_mult

        elif self.state == "volley_windup":
            self.direction = self.windup_dir
            self.facing_r = self.direction > 0
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                cnt = 3 if self.ph >= 2 else 2
                self._fire(pl, count=cnt, spread=18, spd=6.0)
                self.state = "recovery"
                self.melee_recovery = 36.0 / ph_mult

        elif self.state == "charge_windup":
            self.direction = self.windup_dir
            self.facing_r = self.direction > 0
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                self.state = "charge_active"
                self.charge_t = 22.0
                self.melee_hit_this_swing = False
                audio.play("dash", 0.9)

        elif self.state == "charge_active":
            self.charge_t -= dt
            self.pos.x = max(80.0, min(float(gs.floor_w - self.rect.w - 80), self.pos.x + self.CHARGE_SPD * ph_mult * slow * self.direction * dt))
            self.rect.x = int(self.pos.x)
            mr = pygame.Rect(0, 0, 122, 134)
            if self.facing_r: mr.left = self.rect.centerx
            else: mr.right = self.rect.centerx
            mr.centery = self.rect.centery
            if not self.melee_hit_this_swing and mr.colliderect(pl.rect):
                self.melee_hit_this_swing = True
                resolve_melee_vs_parry(self, pl, unblockable=self.true_phase3)
                if self.state == "stunned":
                    return
            if self.charge_t <= 0:
                self.state = "recovery"
                self.melee_recovery = 36.0 / ph_mult

        elif self.state == "nova_windup":
            self.nova_windup -= dt
            if int(self.nova_windup) % 4 == 0:
                ang_p = random.uniform(0, math.pi * 2)
                spawn_particles(
                    self.rect.centerx + math.cos(ang_p) * 85, self.rect.centery + math.sin(ang_p) * 85,
                    2, [C_GOLD, C_RED, C_WHITE], speed=3.5, direction=ang_p + math.pi, spread=0.3,
                    sz=(2, 5), life=(8, 16), streak=True,
                )
            if self.nova_windup <= 0:
                self.nova_windup = 0.0
                spawn_shockwave(self.rect.centerx, self.rect.centery, 360, C_CRIMSON if self.true_phase3 else C_GOLD, C_GOLD, 26.0)
                gs.trigger_hit_feel(hit_stop=4.0, shake=13.0, zoom=1.04, zoom_hold=8.0, flash_col=C_GOLD, flash_alpha=55, flash_dur=6.0)
                audio.play("plunge", 0.9)
                n_orbs = 12 if self.true_phase3 else 10
                for oi in range(n_orbs):
                    ang = -math.pi + (math.pi + 0.15) * (oi / (n_orbs - 1))
                    diff_ang = abs((ang - self.nova_safe_ang + math.pi) % (2 * math.pi) - math.pi)
                    if diff_ang < 0.28:
                        continue
                    self.projs.append(Proj(
                        self.rect.centerx, self.rect.centery,
                        math.cos(ang) * 5.6, math.sin(ang) * 5.6,
                        C_GOLD, 11, shooter=self, ptype="flaming_gold", damage=ENEMY_DAMAGE_TABLE["aetheria"],
                    ))
                p_col = C_CRIMSON if self.true_phase3 else C_GOLD
                for off_p in (-310, 310):
                    px_pil = max(80, min(gs.floor_w - 80, self.rect.centerx + off_p))
                    self.pillars.append(HolyPillar(px_pil, warn=56, damage=self.melee_damage, source_name=self.display_name, color_main=p_col))
                self.state = "recovery"
                self.melee_recovery = 42.0 / ph_mult

        elif self.state == "pillar_cast":
            self.melee_windup -= dt
            if self.melee_windup <= 0:
                self.melee_windup = 0.0
                p_col = C_CRIMSON if self.true_phase3 else C_GOLD
                offsets = (-220, 0, 220) if self.true_phase3 else (-150, 150)
                for idx_p, off in enumerate(offsets):
                    px_pil = max(80, min(gs.floor_w - 80, pl.rect.centerx + off))
                    self.pillars.append(HolyPillar(px_pil, warn=50 + idx_p * 12, damage=self.melee_damage, source_name=self.display_name, color_main=p_col))
                self.state = "recovery"
                self.melee_recovery = 38.0 / ph_mult

        elif self.state == "recovery":
            self.melee_recovery -= dt
            if self.melee_recovery <= 0:
                self.state = "idle"
                self.idle_pause = 30.0 / ph_mult

        self.anim_t = (self.anim_t + 0.09 * dt) % len(self._frames_r)

    def _select_sprite(self):
        atk_bank = assets.BOSS_ATK_FRAMES_R if self.facing_r else assets.BOSS_ATK_FRAMES_L
        if len(atk_bank) >= 4:
            if self.state in ("sweep_windup", "charge_windup", "pillar_cast", "volley_windup", "nova_windup"):
                return atk_bank[0]
            if self.state == "sweep_active":
                prog = 1.0 - (self.melee_a / max(1.0, self.MELEE_DUR))
                return atk_bank[1] if prog < 0.42 else atk_bank[2]
            if self.state == "charge_active":
                return atk_bank[2]
            if self.state == "recovery":
                return atk_bank[3]
        walk_bank = self._frames_r if self.facing_r else self._frames_l
        return walk_bank[int(self.anim_t) % len(walk_bank)]

    def _draw_runic_barrier(self, surf, cx_b, cy_b):
        ticks = pygame.time.get_ticks() * 0.0022
        r = 104
        layer = pygame.Surface((r * 2 + 24, r * 2 + 24), pygame.SRCALPHA)
        mid = r + 12
        hex_pts = [
            (mid + int(math.cos(ticks + i * math.pi / 3.0) * r), mid + int(math.sin(ticks + i * math.pi / 3.0) * r))
            for i in range(6)
        ]
        pygame.draw.polygon(layer, (*C_GOLD, 28), hex_pts)
        pygame.draw.polygon(layer, (*C_GOLD, 195), hex_pts, 3)
        inner_pts = [
            (mid + int(math.cos(-ticks * 1.4 + i * math.pi / 3.0) * (r - 16)), mid + int(math.sin(-ticks * 1.4 + i * math.pi / 3.0) * (r - 16)))
            for i in range(6)
        ]
        pygame.draw.polygon(layer, (*C_HOLY, 130), inner_pts, 2)
        pygame.draw.circle(layer, (*C_GOLD, 155), (mid, mid), r - 6, 2)
        for px, py in hex_pts:
            pygame.draw.circle(layer, (*C_WHITE, 220), (px, py), 4)
        surf.blit(layer, (cx_b - mid, cy_b - mid))

    def draw_key_indicators(self, surf, cx, cy=None):
        if not self.alive or self.ph != 2 or self.p2_vuln:
            return
        for k in self.keys_list:
            if k[2]:
                continue
            sx, sy = gs.world_to_screen(k[0], k[1], cx, cy)
            if 24 <= sx <= WIDTH - 24:
                continue
            ay = int(max(120, min(HEIGHT - 140, sy)))
            if sx < 24:
                ax = 42
                pygame.draw.polygon(surf, C_GOLD, [(ax - 16, ay), (ax + 4, ay - 12), (ax + 4, ay + 12)])
                draw_text(surf, "SEAL", assets.F_TINY, C_GOLD, ax + 26, ay - 9)
            else:
                ax = WIDTH - 42
                pygame.draw.polygon(surf, C_GOLD, [(ax + 16, ay), (ax - 4, ay - 12), (ax - 4, ay + 12)])
                draw_text(surf, "SEAL", assets.F_TINY, C_GOLD, ax - 64, ay - 9)

    def draw(self, surf, cx):
        for p in self.projs:
            p.draw(surf, cx)
        for add in self.adds:
            add.draw(surf, cx)
        for pil in self.pillars:
            pil.draw(surf, cx)

        bx_c = self.rect.centerx - int(cx)
        by_c = self.rect.centery - 12
        for kt in self.key_tethers:
            ratio = max(0.0, min(1.0, kt["life"] / kt["ml"]))
            prog = 1.0 - ratio
            kx0 = int(kt["x"] - cx)
            ky0 = int(kt["y"])
            beam_col = tuple(int(c * ratio) for c in (C_CYAN if kt["final"] else C_GOLD))
            core_col = tuple(int(c * ratio) for c in C_WHITE)
            pygame.draw.line(surf, beam_col, (kx0, ky0), (bx_c, by_c), max(1, int(7 * ratio)))
            pygame.draw.line(surf, core_col, (kx0, ky0), (bx_c, by_c), max(1, int(2 * ratio)))
            orb_x = int(kx0 + (bx_c - kx0) * prog)
            orb_y = int(ky0 + (by_c - ky0) * prog)
            assets.draw_glow(surf, C_CYAN if kt["final"] else C_GOLD, orb_x, orb_y, 32, int(85 * ratio))
            pygame.draw.circle(surf, C_WHITE, (orb_x, orb_y), max(2, int(6 * ratio)))

        pulse = 0.65 + 0.35 * math.sin(pygame.time.get_ticks() * 0.008)
        for k in self.keys_list:
            if k[2]:
                continue
            kx = int(k[0] - cx)
            ky = int(k[1]) + int(math.sin(k[4]) * 6)
            if -40 <= kx <= WIDTH + 40:
                assets.draw_glow(surf, C_GOLD, kx, ky, 26, int(55 * pulse))
                pygame.draw.circle(surf, C_GOLD, (kx, ky), 8, 3)
                pygame.draw.line(surf, C_GOLD, (kx, ky + 8), (kx, ky + 18), 3)
                pygame.draw.line(surf, C_GOLD, (kx, ky + 14), (kx + 5, ky + 14), 2)
                draw_text(surf, "SEAL", assets.F_TINY, C_GOLD, kx, ky - 26, center=True)

        if not self.alive:
            for sh in self.shatter_shards:
                ratio = max(0.0, min(1.0, sh["life"] / sh["ml"]))
                sx_s, sy_s = int(sh["x"] - cx), int(sh["y"])
                sz = sh["sz"] * (0.4 + 0.6 * ratio)
                r0 = sh["rot"]
                pts = [
                    (sx_s + int(math.cos(r0) * sz), sy_s + int(math.sin(r0) * sz)),
                    (sx_s + int(math.cos(r0 + 1.4) * sz * 0.55), sy_s + int(math.sin(r0 + 1.4) * sz * 0.55)),
                    (sx_s + int(math.cos(r0 + math.pi) * sz), sy_s + int(math.sin(r0 + math.pi) * sz)),
                    (sx_s + int(math.cos(r0 + 4.5) * sz * 0.55), sy_s + int(math.sin(r0 + 4.5) * sz * 0.55)),
                ]
                col = tuple(int(c * ratio) for c in sh["col"])
                pygame.draw.polygon(surf, col, pts)
                pygame.draw.polygon(surf, tuple(int(c * ratio) for c in C_WHITE), pts, 1)
            if self.death_t <= 0:
                return
            if not self.death_shattered:
                walk_bank = self._frames_r if self.facing_r else self._frames_l
                base_img = walk_bank[int(self.anim_t) % len(walk_bank)]
                ox, oy = random.randint(-4, 4), random.randint(-3, 3)
                _blit_anchored(surf, base_img, self.rect, cx, pull_x=ox, y_off=oy, flash=True)
                cx_b, cy_b = self.rect.centerx - int(cx) + ox, self.rect.centery + oy
                for ri in range(6):
                    a_f = ri * (math.pi / 3) + 0.2
                    pygame.draw.line(surf, C_GOLD, (cx_b, cy_b), (cx_b + int(math.cos(a_f) * 85), cy_b + int(math.sin(a_f) * 105)), 2)
            return

        sx, sy = self.rect.x - int(cx), self.rect.y
        base_img = self._select_sprite()

        if self.state == "stunned":
            img = base_img.copy()
            img.fill((85, 85, 85, 255), special_flags=pygame.BLEND_RGBA_MULT)
            _blit_anchored(surf, img, self.rect, cx, pull_x=random.randint(-2, 2), y_off=12)
            self._draw_deathblow_sigil(surf, sx + self.rect.w // 2, sy + self.rect.h // 2, prompt_y=sy - 36)
            self._draw_posture_bar(surf, sx + self.rect.w // 2, sy - 10, bw=120, bh=6)
            return

        pull_x = 0
        wind_prog = 0.0
        if self.melee_windup > 0:
            wind_prog = max(0.0, min(1.0, 1.0 - (self.melee_windup / 22.0)))
            pull_x = -self.direction * int(8 * math.sin(wind_prog * math.pi * 0.7))
        mid_x = sx + self.rect.w // 2 + pull_x

        ph_col = C_CRIMSON if self.true_phase3 else {1: C_GOLD, 2: C_ORANGE, 3: C_RED}[self.ph]
        _blit_anchored(
            surf, base_img, self.rect, cx, pull_x=pull_x,
            flash=(self.flash_timer > 0), rim_col=ph_col,
            rim_thick=3 if self.true_phase3 else 2,
        )

        if self.ph == 2 and not self.p2_vuln:
            self._draw_runic_barrier(surf, mid_x, sy + self.rect.h // 2)

        if self.state == "nova_windup" and self.nova_windup > 0:
            nprog = 1.0 - (self.nova_windup / self.NOVA_WINDUP)
            ncx, ncy = mid_x, sy + self.rect.h // 2
            nr = max(28, int(210 * (1.0 - 0.55 * nprog)))
            pygame.draw.circle(surf, C_CRIMSON if self.true_phase3 else C_RED, (ncx, ncy), nr, 3)
            pygame.draw.circle(surf, C_GOLD, (ncx, ncy), max(12, nr // 2), 2)
            for r_ang in (-2.6, -2.0, -1.4, -0.8, -0.15):
                if abs((r_ang - self.nova_safe_ang + math.pi) % (2 * math.pi) - math.pi) < 0.28:
                    continue
                pygame.draw.line(surf, C_RED, (ncx, ncy), (ncx + int(math.cos(r_ang) * nr), ncy + int(math.sin(r_ang) * nr)), 1)
            safe_tx = ncx + int(math.cos(self.nova_safe_ang) * (nr + 26))
            safe_ty = ncy + int(math.sin(self.nova_safe_ang) * (nr + 26))
            pygame.draw.line(surf, C_CYAN, (ncx, ncy), (safe_tx, safe_ty), 3)
            draw_text(surf, "SAFE", assets.F_TINY, C_CYAN, safe_tx, safe_ty - 16, center=True)
            draw_weapon_glint(surf, ncx, ncy, nprog, C_GOLD)

        if self.state == "sweep_windup":
            draw_weapon_glint(surf, mid_x + (32 if self.facing_r else -32), self.rect.y - 16, wind_prog, C_GOLD)
        elif self.state == "charge_windup":
            draw_weapon_glint(surf, mid_x + (34 if self.facing_r else -34), self.rect.y - 8, wind_prog, C_CRIMSON if self.true_phase3 else C_GOLD, unblockable=self.true_phase3)

        self._draw_posture_bar(surf, mid_x, sy - 10, bw=120, bh=6)
        self._draw_status_badges(surf, mid_x, sy - 28)
