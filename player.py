"""Unified Player (stance-free moveset, real scythe attack animations, 20 Forge upgrades, 22 Relics, AAA Gothic HUD) and animated armored CatCompanion."""
import math
import random
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, COMBO_WINDOW,
    MOUSE_LMB, LOW_HP_THRESHOLD, HURT_IFRAMES,
    RALLY_DURATION, RALLY_DRAIN_RATE, RALLY_PARRY_RECOVER_PCT, RALLY_DEATHBLOW_RECOVER_PCT,
    VESSEL_BASE_MAX_CHARGES, VESSEL_MAX_CAP, VESSEL_HEAL_AMOUNT, VESSEL_CHARGE_MAX,
    VESSEL_GAIN_SLASH, VESSEL_GAIN_HEAVY, VESSEL_GAIN_PARRY, VESSEL_GAIN_DODGE,
    VESSEL_GAIN_DEATHBLOW, VESSEL_GAIN_KILL,
    POSTURE_DMG, ENEMY_DAMAGE_TABLE,
    RELIC_DEFS, TRINKET_DEFS, TALISMAN_DEFS, FLOOR_CURSES,
    C_WHITE, C_RED, C_CRIMSON, C_DKRED, C_ORANGE, C_GOLD, C_TARNISH, C_BRONZE, C_CYAN, C_TEAL,
    C_PURPLE, C_RUNEGLOW, C_GREY, C_PARCH, C_PARCH2, C_PLAGUE, C_HOLY, C_STONE,
    C_STONE2, C_BLOOD, C_YELLOW, C_SILVER,
)
from assets import (
    assets, draw_text, draw_gothic_frame, draw_bladed_bar, draw_ability_tile, glow,
)
from audio import audio
from state import gs, format_speedrun_time
from vfx import (
    spawn_particles, spawn_blade_trail, spawn_parry_vfx, spawn_shockwave,
    spawn_decal, spawn_dmg_number,
    Afterimage, VoidTear, AbyssalTear, void_tears, abyssal_tears,
)
from projectiles import Proj, on_successful_parry
from interactables import EssenceDrop, RestShrine, Merchant
from enemies import Grunt, Seraph, Wraith, Boss, TrainingDummy, OrderChampion, WardenVaelor
from input_handler import (
    get_action_prompt,
    get_active_input_device,
    key_pressed,
    rumble,
    safe_key,
)


def _draw_solar_ring(surf, cx, cy, radius, pct, charges, max_charges, flash_t=0.0):
    """Draw the obsidian & tarnished-gold Eclipse Crest encircled by the live Solar Ring meter."""
    full = charges >= max_charges
    outer_r = radius + 6
    pygame.draw.circle(surf, (8, 5, 14), (cx, cy), outer_r)
    pygame.draw.circle(surf, C_TARNISH if charges > 0 else C_STONE2, (cx, cy), outer_r, 1)
    pygame.draw.circle(surf, (42, 34, 54), (cx, cy), radius, 4)

    arc_rect = pygame.Rect(cx - radius, cy - radius, radius * 2, radius * 2)
    if full:
        glow(surf, C_GOLD, cx, cy, radius + 16, 46 if flash_t <= 0 else 86)
        pygame.draw.circle(surf, C_GOLD, (cx, cy), radius, 4)
    elif pct > 0.01:
        frac = max(0.0, min(1.0, pct))
        start_a = math.pi / 2.0 - frac * 2.0 * math.pi
        end_a = math.pi / 2.0
        pygame.draw.arc(surf, C_GOLD, arc_rect, start_a, end_a, 4)
        tip_x = cx + int(math.cos(start_a) * radius)
        tip_y = cy - int(math.sin(start_a) * radius)
        pygame.draw.circle(surf, C_WHITE, (tip_x, tip_y), 3)

    if flash_t > 0:
        pygame.draw.circle(surf, C_WHITE, (cx, cy), radius + 3, 2)

    # Inner dark-sun eclipse medallion
    pygame.draw.circle(surf, (18, 12, 28), (cx, cy), radius - 5)
    pygame.draw.circle(surf, C_GOLD if charges > 0 else C_STONE2, (cx, cy), radius - 6, 1)
    pygame.draw.circle(surf, (8, 5, 14), (cx + 3, cy - 1), radius - 9)

    v_col = C_WHITE if flash_t > 0 else (C_GOLD if charges > 0 else C_GREY)
    lbl = assets.F_MED.render(str(charges), True, v_col)
    surf.blit(lbl, (cx - lbl.get_width() // 2, cy - lbl.get_height() // 2 - 2))

    # Vessel capacity pips tucked inside bottom bezel
    pip_sp = 8
    start_px = cx - ((max_charges - 1) * pip_sp) // 2
    pip_y = cy + radius - 9
    for i in range(max_charges):
        pcol = C_GOLD if i < charges else (52, 46, 62)
        pygame.draw.circle(surf, pcol, (start_px + i * pip_sp, pip_y), 2)


def _draw_floor_progress_bar(surf, player):
    """Compact top-right obsidian Floor Progress track showing Chests, Shrines, Merchants & Exit."""
    if gs.state != "game" or gs.floor_w <= 0:
        return
    bw, bh = 286, 44
    bx = WIDTH - bw - 20
    by = 16
    rect = pygame.Rect(bx, by, bw, bh)
    draw_gothic_frame(surf, rect, bg_col=(11, 8, 19, 212), border_col=C_TARNISH, accent_col=C_GOLD, radius=6, filigree=False)

    biome_nm = gs.get_biome().get("name", "THE KEEP")
    draw_text(surf, f"FL {gs.run.get('floor', 1)}  •  {biome_nm}", assets.F_TINY, C_PARCH, bx + 12, by + 5)

    track_x = bx + 14
    track_w = bw - 28
    track_y = by + 30
    pygame.draw.line(surf, C_STONE2, (track_x, track_y), (track_x + track_w, track_y), 3)

    fw = max(1.0, float(gs.floor_w))
    p_frac = max(0.0, min(1.0, player.rect.centerx / fw))
    px = track_x + int(track_w * p_frac)
    pygame.draw.line(surf, C_TARNISH, (track_x, track_y), (px, track_y), 3)

    # Chest markers (gold dots)
    for tc in gs.treasure_chests:
        if tc.alive and not tc.opened:
            mx = track_x + int(track_w * max(0.0, min(1.0, tc.x / fw)))
            pygame.draw.rect(surf, C_GOLD, (mx - 3, track_y - 4, 6, 6))

    # Shrine & Merchant markers
    for eo in gs.env_objects:
        if isinstance(eo, RestShrine) and not eo.used:
            mx = track_x + int(track_w * max(0.0, min(1.0, eo.x / fw)))
            pygame.draw.circle(surf, C_HOLY, (mx, track_y), 4)
        elif isinstance(eo, Merchant):
            mx = track_x + int(track_w * max(0.0, min(1.0, eo.x / fw)))
            pygame.draw.circle(surf, C_CYAN, (mx, track_y), 4)

    # Mid-Boss / Boss marker
    boss_tgt = gs.get_active_boss_bar_target()
    if boss_tgt and boss_tgt.alive:
        bmx = track_x + int(track_w * max(0.0, min(1.0, boss_tgt.rect.centerx / fw)))
        pygame.draw.polygon(surf, C_CRIMSON, [(bmx, track_y - 6), (bmx + 5, track_y), (bmx, track_y + 6), (bmx - 5, track_y)])

    # Recessed Side Room archway markers
    for eo in gs.env_objects:
        if getattr(eo, "is_side_room_arch", False) and getattr(eo, "room_type", "") != "exit":
            mx = track_x + int(track_w * max(0.0, min(1.0, eo.x / fw)))
            pygame.draw.circle(surf, eo.color, (mx, track_y), 4)

    # Exit gate marker on far right
    ex = track_x + track_w
    pygame.draw.rect(surf, C_GOLD, (ex - 3, track_y - 5, 6, 10), 1)

    # Player diamond cursor
    pygame.draw.polygon(surf, C_WHITE, [(px, track_y - 6), (px + 5, track_y), (px, track_y + 6), (px - 5, track_y)])
    pygame.draw.polygon(surf, C_CYAN, [(px, track_y - 6), (px + 5, track_y), (px, track_y + 6), (px - 5, track_y)], 1)


class Player:
    DASH_DUR = 9
    SHADOW_STEP_WINDOW = 9.0    # 0.15s base perfect-dodge window at 60 FPS
    ATK_CD = 14
    PARRY_MAX_CD = 36
    BLINK_MAX = 1100
    ULT_DUR = 26
    PARRY_ACTIVE = 14
    CLEAVE_DUR = 12
    CLEAVE_MAX_CD = 420
    COYOTE_MAX = 7.2            # 0.12s at 60 FPS
    JUMP_BUF_MAX = 7.2          # 0.12s at 60 FPS
    COMBO_RESET_MAX = 30.0
    ATK_BUF_MAX = 7.2           # 0.12s at 60 FPS
    CORNER_CORRECTION_PX = 4    # 4px ledge forgiveness
    PLUNGE_SPEED = 26.0

    def __init__(self, x, y):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(0, 0)
        self.last_safe_pos = pygame.Vector2(x, min(y, gs.get_ground_y(x) - 78))
        self.max_hp = max(1, int(gs.meta["upg_max_hp"] + gs.run_hp_bonus()))
        self.hp = self.max_hp
        self.rally_hp = float(self.hp)
        self.rally_timer = 0.0
        self.low_hp_pulse_t = 0.0
        self._vignette_surf = None

        # Eclipse Vessel (synced cleanly with gs.run["flasks"])
        self.vessel_max_charges = max(
            1,
            min(VESSEL_MAX_CAP, VESSEL_BASE_MAX_CHARGES + gs.run_vessel_max_bonus()),
        )
        gs.run["max_flasks"] = self.vessel_max_charges
        gs.run["flasks"] = max(0, min(self.vessel_max_charges, int(gs.run.get("flasks", self.vessel_max_charges))))
        self.vessel_charge_pct = 0.0
        self.vessel_flash_t = 0.0

        self.max_mana = 100.0
        self.mana = self.max_mana
        self.mana_regen = 5.5
        self.target_h = 72
        self.rect = pygame.Rect(x, y, 42, self.target_h)
        self.alive = True
        self.facing_r = True
        self.on_ground = False
        self.was_on_ground = False
        self.coyote_t = 0.0
        self.jump_buf_t = 0.0
        self.squash_t = 0.0
        self.squash_x = 1.0
        self.squash_y = 1.0
        self.invincible = 0.0
        self.crouching = False
        self.drop_through_t = 0.0
        self.water_slow_t = 0.0
        self._step_cd = 0.0

        self.dashing = False
        self.dash_t = 0.0
        self.dash_cd = 0.0
        self.dash_dir = pygame.Vector2(1, 0)
        self.dash_charges = 2 if gs.run_has("swiftness") else 1
        self.shadow_step_t = 0.0
        self.shadow_step_triggered = False

        self.cleaving = False
        self.cleave_t = 0.0
        self.cleave_cd = 0.0
        self.cleave_dir = pygame.Vector2(1, 0)

        self.atk_t = 0.0
        self.atk_cd = 0.0
        self.atk_hit = False
        self.is_atk = False
        self.atk_facing_r = True
        self.combo_step = 0
        self.combo_reset_t = 0.0
        self.atk_kind = "slash_1"
        self.atk_dur = 13.0
        self.atk_buf_t = 0.0
        self.prev_atk = False
        self.prev_trinket = False

        self.plunging = False
        self.plunge_start_y = 0.0
        self.plunge_hit_ids = set()
        self.kb_vx = 0.0
        self.air_stall_used = False

        self.ult_t = 0.0
        self.ult_cd = 0.0
        self.is_ult = False
        self.ult_hit = False
        self.ult_facing_r = True

        self.parry_state = "none"
        self.parry_timer = 0.0
        self.parry_cd = 0.0
        self.blink_cd = 0.0
        self.shoot_cd = 0.0
        self.dj_used = False
        self.anim_t = 0.0
        self.afterimages = []
        self.prev_jump = False
        self.prev_r = False

        if gs.curse_active("iron_curse"):
            self.hp = max(1, int(self.hp * 0.65))
            self.rally_hp = float(self.hp)
            gs.announce("IRON CURSE — YOU BEGIN WOUNDED", C_DKRED, 160)
        self._build_sprite()

    @property
    def vessel_charges(self):
        return max(0, min(self.vessel_max_charges, int(gs.run.get("flasks", 0))))

    @vessel_charges.setter
    def vessel_charges(self, value):
        gs.run["flasks"] = max(0, min(self.vessel_max_charges, int(value)))

    def _build_sprite(self):
        if assets.PLAYER_FRAMES_R:
            self._frames_r = assets.PLAYER_FRAMES_R
            self._frames_l = assets.PLAYER_FRAMES_L
            self._base_r = assets.PLAYER_FRAMES_R[0]
            self._base_l = assets.PLAYER_FRAMES_L[0]
            self.target_h = assets.PLAYER_FRAMES_R[0].get_height()
            self.rect = pygame.Rect(int(self.pos.x), int(self.pos.y), assets.PLAYER_FRAMES_R[0].get_width(), self.target_h)
        else:
            s = pygame.Surface((42, 72), pygame.SRCALPHA)
            pygame.draw.ellipse(s, (30, 15, 55, 220), (4, 10, 34, 54))
            pygame.draw.line(s, (130, 130, 150, 200), (32, 0), (22, 60), 3)
            pygame.draw.arc(s, (180, 180, 220, 220), (18, 0, 22, 16), -math.pi / 2, math.pi / 2, 4)
            pygame.draw.circle(s, (20, 12, 38, 230), (20, 8), 9)
            pygame.draw.circle(s, (*C_RUNEGLOW, 255), (16, 6), 2)
            pygame.draw.circle(s, (*C_RUNEGLOW, 255), (24, 6), 2)
            self._frames_r = [s]
            self._frames_l = [pygame.transform.flip(s, True, False)]
            self._base_r = s
            self._base_l = self._frames_l[0]

    def can_pickup_relic(self):
        return len(gs.run["relics"]) < gs.meta["upg_relic_slots"]

    def apply_relic(self, rid):
        if rid == "void_heart":
            self.sync()
            self.hp = min(self.max_hp, self.hp + 25)
            self.rally_hp = max(self.rally_hp, float(self.hp))
        elif rid == "cursed_blade":
            self.sync()
        elif rid == "swiftness":
            self.dash_charges = 2
        elif rid == "solar_chalice":
            self.sync()
            self.vessel_charges = min(self.vessel_max_charges, self.vessel_charges + 1)
            self.vessel_flash_t = 40.0
        return gs.check_new_synergies()

    def sync(self):
        self.max_hp = max(1, int(gs.meta["upg_max_hp"] + gs.run_hp_bonus()))
        self.hp = min(self.hp, self.max_hp)
        self.rally_hp = min(float(self.max_hp), max(self.rally_hp, float(self.hp)))
        self.vessel_max_charges = max(
            1,
            min(VESSEL_MAX_CAP, VESSEL_BASE_MAX_CHARGES + gs.run_vessel_max_bonus()),
        )
        gs.run["max_flasks"] = self.vessel_max_charges
        if gs.run.get("flasks", 0) > self.vessel_max_charges:
            gs.run["flasks"] = self.vessel_max_charges

    def heal(self, amount):
        if not self.alive or amount <= 0:
            return 0
        before = self.hp
        self.hp = min(self.max_hp, int(self.hp + amount))
        self.rally_hp = max(self.rally_hp, float(self.hp))
        return self.hp - before

    def recover_rally(self, pct):
        if not self.alive:
            return 0
        pool = max(0.0, self.rally_hp - float(self.hp))
        if pool <= 0.5:
            return 0
        eff_pct = min(1.0, float(pct) + gs.run_rally_recover_bonus())
        gain = max(1, int(round(pool * eff_pct)))
        healed = self.heal(gain)
        if healed > 0:
            spawn_particles(self.rect.centerx, self.rect.centery, 8, [C_WHITE, C_HOLY, C_RED], speed=3.5, gravity=-0.08)
        return healed

    def charge_vessel(self, amount):
        if amount <= 0 or not self.alive:
            return
        if self.vessel_charges >= self.vessel_max_charges:
            self.vessel_charge_pct = 0.0
            return
        self.vessel_charge_pct += float(amount) * gs.run_vessel_charge_mult()
        while self.vessel_charge_pct >= VESSEL_CHARGE_MAX and self.vessel_charges < self.vessel_max_charges:
            self.vessel_charge_pct -= VESSEL_CHARGE_MAX
            self.vessel_charges = self.vessel_charges + 1
            self.vessel_flash_t = 45.0
            gs.unlock_feat("vessel_forged")
            gs.trigger_callout("vessel_full")
            audio.play("levelup", 0.65)
            rumble(0.25, 0.55, 90)
            spawn_particles(self.rect.centerx, self.rect.centery, 16, [C_GOLD, C_HOLY, C_WHITE], speed=5.0, gravity=-0.12)
            gs.announce(f"ECLIPSE VESSEL FORGED! ({self.vessel_charges}/{self.vessel_max_charges})", C_GOLD, 110)
        if self.vessel_charges >= self.vessel_max_charges:
            self.vessel_charge_pct = 0.0

    def refill_vessel(self):
        self.vessel_charges = self.vessel_max_charges
        self.vessel_charge_pct = 0.0
        self.vessel_flash_t = 30.0

    def on_parry_success(self, is_melee=False):
        self.charge_vessel(VESSEL_GAIN_PARRY)
        self.recover_rally(RALLY_PARRY_RECOVER_PCT)
        self.mana = min(self.max_mana, self.mana + 15.0 + gs.forge_parry_mana_bonus())
        if gs.curse_active("parry_boon"):
            self.mana = self.max_mana
        if gs.talisman_active("voidwarden"):
            self.mana = min(self.max_mana, self.mana + 8)
            gs.talisman_voidwarden_on_parry()
            gs.announce("VOID WARDEN — ENEMIES SLOWED!", C_CYAN, 70)
        rumble(0.45, 0.75, 110)

    def on_kill_enemy(self):
        self.charge_vessel(VESSEL_GAIN_KILL)
        if gs.run_has("soulsucker"):
            self.heal(8)

    def _trigger_squash(self, sx, sy, dur=6.0):
        self.squash_x = sx
        self.squash_y = sy
        self.squash_t = dur

    def _smash_breakables(self, hitbox):
        for brk in gs.breakables:
            if brk.alive and hitbox.colliderect(brk.rect):
                brk.shatter(self.rect.centerx)

    def use_trinket(self):
        if gs.player_trinket is None:
            return
        d = TRINKET_DEFS[gs.player_trinket]
        gs.announce(f"USED: {d['name']} — {d['desc']}", d["color"], 120)
        if gs.player_trinket == "time_shard":
            gs.time_scale = 0.22
            gs.bullet_time_timer = 300
        elif gs.player_trinket == "soul_bomb":
            killed = 0
            for e in gs.enemies:
                if e.alive and not getattr(e, "is_midboss", False) and (
                    not isinstance(e, (Seraph, Boss, Wraith, TrainingDummy, OrderChampion, WardenVaelor))
                    or (isinstance(e, Wraith) and not getattr(e, "is_boss", False))
                ):
                    e.hp = 0
                    e.alive = False
                    spawn_particles(e.rect.centerx, e.rect.centery, 10, [C_PURPLE, C_WHITE], speed=4)
                    killed += 1
            if killed > 0:
                gs.run["kills"] += killed
                gs.meta["total_kills"] += killed
                self.charge_vessel(VESSEL_GAIN_KILL * killed)
                for _ in range(killed):
                    gs.essence_drops.append(EssenceDrop(self.rect.centerx, self.rect.centery, 1))
        elif gs.player_trinket == "essence_jar":
            gs.meta["divine_essence"] += 35
        elif gs.player_trinket == "relic_shard":
            pool = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
            if pool and self.can_pickup_relic():
                rid = random.choice(pool)
                gs.run["relics"].append(rid)
                self.apply_relic(rid)
                rd = RELIC_DEFS[rid]
                gs.push_toast(
                    rd["name"].upper(),
                    rd["desc"],
                    color=rd["color"],
                    icon_kind="relic",
                    icon_id=rid,
                    tag="RELIC SHARD",
                )
        audio.play("relic", 0.9)
        gs.player_trinket = None

    def _trigger_shadow_step(self, attacker=None, unblockable=False):
        """Perfect Dodge (0.15s+ window) + Sekiro-style Shadow Counter (Mikiri) against lunges & unblockables."""
        self.shadow_step_triggered = True
        self.shadow_step_t = 0.0
        gs.time_scale = 0.28
        gs.bullet_time_timer = 55
        self.invincible = max(self.invincible, self.DASH_DUR + 14.0)
        self.dash_cd *= 0.5
        self.charge_vessel(VESSEL_GAIN_DODGE)
        gs.unlock_feat("shadow_step")
        gs.trigger_callout("shadow_step")
        rumble(0.28, 0.58, 90)
        audio.play("dash", 0.78)

        # 3A: Detect Sekiro-style Shadow Counter (Mikiri) target on unblockables or lunges
        counter_target = None
        counter_states = ("slam", "slam_windup", "lunge", "lunge_thrust", "charge_active", "plunge_drop")
        if attacker is not None and getattr(attacker, "alive", False):
            if unblockable or getattr(attacker, "state", "") in counter_states:
                counter_target = attacker
        if counter_target is None:
            for cand in gs.all_combat_targets():
                if getattr(cand, "state", "") in counter_states:
                    if math.hypot(cand.rect.centerx - self.rect.centerx, cand.rect.centery - self.rect.centery) <= 230:
                        counter_target = cand
                        break

        base_img = self._base_r if self.facing_r else self._base_l
        for i in range(4):
            ox = int(self.rect.x - self.dash_dir.x * i * 16)
            oy = int(self.rect.y - self.dash_dir.y * i * 10)
            tint = C_GOLD if (counter_target is not None and i % 2 == 0) else (C_PURPLE if i % 2 == 0 else C_RUNEGLOW)
            self.afterimages.append(Afterimage(base_img, ox, oy, tint=tint, alpha=215 - i * 24, decay=11))

        if counter_target is not None:
            is_boss_tier = getattr(counter_target, "is_sovereign_boss", False) or getattr(counter_target, "is_midboss", False)
            c_dmg = max(2, int(round((5 + gs.run_atk_bonus()) * gs.run_dmg_mult())))
            p_chunk = counter_target.posture_max * (0.65 if is_boss_tier else 1.10)
            counter_target.take_damage(c_dmg, self.rect.centerx, unblockable=True, knockback=11.0, posture=p_chunk, dmg_color=C_GOLD, crit=True)
            spawn_blade_trail(counter_target.rect.centerx, counter_target.rect.centery, self.facing_r, style="finisher", life=16.0)
            spawn_shockwave(counter_target.rect.centerx, counter_target.rect.centery, 165, C_GOLD, C_PURPLE, 20.0)
            spawn_particles(counter_target.rect.centerx, counter_target.rect.centery, 22, [C_GOLD, C_PURPLE, C_WHITE, C_CYAN], speed=7.0, streak=True)
            audio.play("parry", 0.95)
            rumble(0.55, 0.85, 140)
            gs.trigger_hit_feel(
                hit_stop=7.0, shake=11.0, zoom=1.05, zoom_hold=10.0,
                flash_col=C_GOLD, flash_alpha=58, flash_dur=6.0,
                recoil_x=-self.dash_dir.x * 11.0,
            )
            self.charge_vessel(VESSEL_GAIN_PARRY)
            gs.add_combo(4)
            if gs.has_synergy("phantom_reign"):
                gs.phantom_reign_empowered = True
            gs.announce("SHADOW COUNTER!", C_GOLD, 105)
        else:
            gs.trigger_hit_feel(
                hit_stop=2.5, shake=5.0, zoom=1.03, zoom_hold=6.0,
                flash_col=C_PURPLE, flash_alpha=38, flash_dur=4.0,
                recoil_x=-self.dash_dir.x * 8.0,
            )
            spawn_shockwave(self.rect.centerx, self.rect.centery, 115, C_PURPLE, C_CYAN, 16.0)
            spawn_particles(self.rect.centerx, self.rect.centery, 16, [C_PURPLE, C_CYAN, C_WHITE], speed=5.5, gravity=-0.05, streak=True)
            gs.add_combo(2)

            if gs.has_synergy("phantom_reign"):
                gs.phantom_reign_empowered = True
                gs.announce("PHANTOM REIGN — NEXT STRIKE +75% DMG!", C_PURPLE, 90)
            else:
                gs.announce("SHADOW STEP!", C_PURPLE, 70)

        if gs.run_has("phantom_cloak"):
            blast_dmg = max(1, int(round(5 * gs.run_dmg_mult())))
            spawn_shockwave(self.rect.centerx, self.rect.centery, 190, C_PURPLE, C_WHITE, 20.0)
            for e in gs.all_combat_targets():
                if math.hypot(e.rect.centerx - self.rect.centerx, e.rect.centery - self.rect.centery) <= 190:
                    e.take_damage(blast_dmg, self.rect.centerx, unblockable=True, knockback=9.0, posture=POSTURE_DMG["slash_1"], dmg_color=C_PURPLE, crit=True)
                    spawn_particles(e.rect.centerx, e.rect.centery, 8, [C_PURPLE, C_CYAN, C_WHITE], speed=5, streak=True)

    def take_damage(self, dmg=None, source_name="", attacker=None, unblockable=False):
        if not self.alive:
            return

        # Perfect Dodge (Shadow Step / Shadow Counter) resolves BEFORE dash i-frames swallow the hit
        if self.dashing and self.shadow_step_t > 0 and not self.shadow_step_triggered:
            self._trigger_shadow_step(attacker=attacker, unblockable=unblockable)
            return

        if self.invincible > 0:
            return

        if dmg is None:
            dmg = ENEMY_DAMAGE_TABLE["grunt"]
        dmg = max(1, int(round(dmg * gs.forge_dmg_taken_mult())))
        if gs.meta.get("assist_reduced_dmg", False):
            dmg = max(1, int(round(dmg * 0.75)))

        rally_dur = float(RALLY_DURATION) + gs.run_rally_duration_bonus()

        if gs.run_has("iron_will") and not gs.run["iron_will_used"] and (self.hp - dmg) <= 0:
            gs.run["iron_will_used"] = True
            self.hp = 1
            self.rally_hp = max(self.rally_hp, 25.0)
            self.rally_timer = rally_dur
            gs.announce("IRON WILL — LETHAL BLOW NEGATED!", C_WHITE, 120)
            spawn_particles(self.rect.centerx, self.rect.centery, 18, [C_WHITE, C_GOLD], speed=5)
            self.invincible = 90.0
            rumble(0.7, 0.9, 180)
            if gs.has_synergy("undying_order"):
                spawn_shockwave(self.rect.centerx, self.rect.centery, 280, C_WHITE, C_GOLD, 24.0)
                gs.trigger_hit_feel(
                    hit_stop=8.0, shake=14.0, zoom=1.05, zoom_hold=10.0,
                    flash_col=C_WHITE, flash_alpha=90, flash_dur=8.0,
                )
                for e in gs.all_combat_targets():
                    if math.hypot(e.rect.centerx - self.rect.centerx, e.rect.centery - self.rect.centery) <= 280:
                        if hasattr(e, "apply_knockback"):
                            e.apply_knockback(self.rect.centerx, 18.0)
                        if hasattr(e, "_trigger_stagger"):
                            e._trigger_stagger(180.0)
                        elif hasattr(e, "state"):
                            e.state = "stunned"
                            e.stun_t = 180.0
                gs.announce("UNDYING ORDER — SHOCKWAVE STUN!", C_GOLD, 150)
            return

        audio.play("hit", 0.8)
        rumble(0.65, 0.45, 140)
        gs.combo_count = 0
        gs.combo_timer = 0.0
        gs.kill_streak = 0
        gs.trigger_hit_feel(
            shake=9.5, flash_col=C_RED, flash_alpha=42, flash_dur=5.0,
            recoil_x=(-10.0 if self.facing_r else 10.0),
        )
        gs.talisman_on_player_hit()

        old_hp = self.hp
        self.hp = max(0, self.hp - dmg)
        self.rally_hp = max(self.rally_hp, float(old_hp))
        self.rally_timer = rally_dur
        gs.run["hits_taken"] = gs.run.get("hits_taken", 0) + 1
        self.invincible = float(HURT_IFRAMES + gs.forge_grace_iframes())
        spawn_dmg_number(self.rect.centerx, self.rect.y - 12, f"-{dmg}", C_RED, crit=(dmg >= 25))
        spawn_particles(self.rect.centerx, self.rect.centery, 22, [C_RED, C_DKRED, C_WHITE, C_STONE], speed=7.5, gravity=0.45, sz=(3, 7), life=(14, 30))
        if self.hp <= 0:
            self.alive = False
            gs.run["killed_by"] = source_name or "THE ABYSS"
            if not gs.rematch_mode:
                gs.finalize_run(victory=False)

    def _execution(self, enemy):
        self.combo_step = 0
        self.combo_reset_t = 0.0
        self.plunging = False
        self.is_atk = False
        recoil_dir = 1.0 if enemy.rect.centerx >= self.rect.centerx else -1.0
        gs.trigger_hit_feel(
            hit_stop=14.0, shake=16.0, zoom=1.07, zoom_hold=15.0,
            flash_col=C_RED, flash_alpha=95, flash_dur=9.0,
            recoil_x=recoil_dir * 15.0,
        )
        rumble(0.75, 0.95, 190)
        self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), enemy.rect.centerx - self.rect.w // 2))
        self.rect.x = int(self.pos.x)
        self.invincible = 38.0
        audio.play("slash", 1.0)
        spawn_decal(enemy.rect.centerx, "execution")
        sw_rad = int(175 * gs.forge_deathblow_radius_mult())
        spawn_shockwave(enemy.rect.centerx, enemy.rect.centery, sw_rad, C_RED, C_GOLD, 22.0)
        spawn_blade_trail(enemy.rect.centerx, enemy.rect.centery, self.facing_r, style="deathblow", life=18.0)
        spawn_particles(enemy.rect.centerx, enemy.rect.centery, 32, [C_RED, C_WHITE, C_GOLD, C_CYAN], speed=10, sz=(3, 9), streak=True)

        # Knock back nearby mobs on Deathblow completion
        for other in gs.all_combat_targets():
            if other is enemy or not other.alive:
                continue
            if math.hypot(other.rect.centerx - enemy.rect.centerx, other.rect.centery - enemy.rect.centery) <= sw_rad:
                if hasattr(other, "apply_knockback"):
                    other.apply_knockback(enemy.rect.centerx, 13.0)

        if hasattr(enemy, "receive_deathblow"):
            enemy.receive_deathblow(self.rect.centerx)
        else:
            fatal_dmg = int(getattr(enemy, "max_hp", 20)) * 2 if not isinstance(enemy, Boss) else 15
            enemy.take_damage(fatal_dmg, self.rect.centerx, unblockable=True, knockback=14.0, posture=0.0, dmg_color=C_GOLD, crit=True)

        gs.record_deathblow()
        self.recover_rally(RALLY_DEATHBLOW_RECOVER_PCT)
        self.charge_vessel(VESSEL_GAIN_DEATHBLOW)
        forge_db_heal = gs.forge_deathblow_heal()
        if forge_db_heal > 0:
            self.heal(forge_db_heal)
        if gs.run_has("ashen_crown"):
            self.heal(20)
            self.ult_cd *= 0.60
            spawn_particles(self.rect.centerx, self.rect.centery, 12, [C_HOLY, C_GOLD, C_RED], speed=4.5, gravity=-0.08)
        if gs.has_synergy("solar_execution") and self.vessel_charges < self.vessel_max_charges:
            self.vessel_charges = self.vessel_charges + 1
            self.vessel_flash_t = 45.0
            spawn_particles(self.rect.centerx, self.rect.centery, 18, [C_GOLD, C_WHITE, C_HOLY], speed=5.5, gravity=-0.1)
            gs.announce("SOLAR EXECUTION — +1 ECLIPSE VESSEL!", C_GOLD, 110)
        self.mana = min(self.max_mana, self.mana + 35)
        gs.add_combo(6)

    def _start_dash(self, keys, pad_dx=0, pad_dy=0):
        if self.dash_charges <= 0:
            return
        self.dash_charges -= 1
        if self.dash_cd <= 0:
            self.dash_cd = float(gs.meta["upg_dash_cd"])

        dx, dy = pad_dx, pad_dy
        if dx == 0 and dy == 0:
            dx = 1 if key_pressed(keys, "right") else (-1 if key_pressed(keys, "left") else 0)
            dy = -1 if key_pressed(keys, "up") else (1 if key_pressed(keys, "down") else 0)
        if dx == 0 and dy == 0:
            dx = 1 if self.facing_r else -1
        ln = max(1.0, math.hypot(dx, dy))
        self.dash_dir = pygame.Vector2(dx / ln, dy / ln)

        if gs.talisman_active("phantom"):
            dist = 200
            old_x, old_y = self.rect.x, self.rect.y
            self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + self.dash_dir.x * dist))
            gy_d = gs.get_ground_y(self.pos.x + self.rect.w * 0.5)
            self.pos.y = max(20.0, min(self.pos.y + self.dash_dir.y * dist, gy_d - self.rect.h))
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            base_img = self._base_r if self.facing_r else self._base_l
            for step_i in range(3):
                t_i = step_i / 3.0
                self.afterimages.append(Afterimage(
                    base_img,
                    int(old_x + (self.rect.x - old_x) * t_i),
                    int(old_y + (self.rect.y - old_y) * t_i),
                    tint=C_PURPLE, alpha=180, decay=15,
                ))
            void_tears.append(VoidTear(self.rect.centerx, self.rect.centery, C_PURPLE))
            spawn_particles(self.rect.centerx, self.rect.centery, 14, [C_PURPLE, C_CYAN, C_RUNEGLOW], speed=5, gravity=-0.05)
            for pe in gs.all_combat_targets():
                if math.hypot(pe.rect.centerx - self.rect.centerx, pe.rect.centery - self.rect.centery) < 80:
                    pe.take_damage(3, self.rect.centerx, unblockable=True, knockback=8.0, posture=POSTURE_DMG["bolt"], dmg_color=C_PURPLE)
                    spawn_particles(pe.rect.centerx, pe.rect.centery, 8, [C_PURPLE, C_WHITE], speed=4, streak=True)
            self.dashing = False
            self.dash_t = 0.0
            self.dash_cd = float(int(gs.meta["upg_dash_cd"] * 1.4))
            return

        self.dashing = True
        self.dash_t = float(self.DASH_DUR)
        self.shadow_step_t = float(self.SHADOW_STEP_WINDOW + gs.forge_shadow_step_bonus())
        self.shadow_step_triggered = False
        self.invincible = float(self.DASH_DUR + 5)
        self.dash_cd = float(gs.meta["upg_dash_cd"])
        for _ in range(3):
            self.afterimages.append(Afterimage(self._base_r if self.facing_r else self._base_l, self.rect.x, self.rect.y, tint=C_RUNEGLOW, alpha=145, decay=18))

    def _do_blink(self, pad_aim_x, pad_aim_y):
        if self.blink_cd > 0:
            return
        audio.play("blink", 0.7)
        if get_active_input_device() == "gamepad" and (abs(pad_aim_x) > 0.0 or abs(pad_aim_y) > 0.0):
            dx, dy = pad_aim_x * self.BLINK_MAX, pad_aim_y * self.BLINK_MAX
        else:
            mx, my = gs.get_world_mouse_pos()
            dx, dy = mx - self.rect.centerx, my - self.rect.centery
        d = math.hypot(dx, dy)
        if d > self.BLINK_MAX:
            dx, dy = dx * (self.BLINK_MAX / d), dy * (self.BLINK_MAX / d)

        old_x, old_y = self.rect.x, self.rect.y
        void_tears.append(VoidTear(self.rect.centerx, self.rect.centery, C_PURPLE))
        spawn_particles(self.rect.centerx, self.rect.centery, 14, [C_PURPLE, C_CYAN, C_RUNEGLOW], speed=5, gravity=-0.05)
        self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + dx))
        gy_b = gs.get_ground_y(self.pos.x + self.rect.w * 0.5)
        self.pos.y = max(20.0, min(self.pos.y + dy, gy_b - self.rect.h))
        self.rect.topleft = (int(self.pos.x), int(self.pos.y))
        void_tears.append(VoidTear(self.rect.centerx, self.rect.centery, C_CYAN))
        spawn_particles(self.rect.centerx, self.rect.centery, 14, [C_CYAN, C_PURPLE, C_WHITE], speed=5, gravity=-0.05)

        base_img = self._base_r if self.facing_r else self._base_l
        for i in range(4):
            t_i = i / 3.0
            gx = int(old_x + (self.rect.x - old_x) * t_i)
            gy = int(old_y + (self.rect.y - old_y) * t_i)
            tint = C_PURPLE if i < 2 else C_CYAN
            self.afterimages.append(Afterimage(base_img, gx, gy, tint=tint, alpha=185, decay=13))

        self.blink_cd = float(gs.forge_blink_cd())
        self.invincible = max(self.invincible, 14.0)
        radius = 180 if gs.run_has("void_echo") else 110
        dmg = max(1, int(round(((4 if gs.run_has("void_echo") else 2) + gs.run_atk_bonus()) * gs.run_dmg_mult())))
        hit_any = False
        synergy = gs.run_has("plague_touch") and gs.run_has("void_echo")
        for e in gs.all_combat_targets():
            if math.hypot(e.rect.centerx - self.rect.centerx, e.rect.centery - self.rect.centery) < radius:
                e.take_damage(dmg + (1 if isinstance(e, Grunt) else 0), self.rect.centerx, unblockable=True, knockback=9.0, posture=POSTURE_DMG["slash_1"], dmg_color=C_PURPLE)
                spawn_particles(e.rect.centerx, e.rect.centery, 10, [C_PURPLE, C_CYAN, C_RUNEGLOW], speed=5, streak=True)
                hit_any = True
                if synergy:
                    e.poison_timer = 200
                    e.fast_poison = True
        if hit_any:
            gs.add_combo(1)
            self.charge_vessel(VESSEL_GAIN_SLASH)
            gs.trigger_hit_feel(hit_stop=2.5, shake=4.0, zoom=1.02, zoom_hold=5.0, recoil_x=(6.0 if dx >= 0 else -6.0))
            if synergy:
                gs.announce("VOID PLAGUE — ACCELERATED TOXIN!", C_PLAGUE, 90)

    def _start_attack(self):
        self.atk_buf_t = 0.0
        check = [
            e for e in gs.all_combat_targets()
            if getattr(e, "posture_broken", False) or getattr(e, "state", "") == "stunned"
        ]
        for e in check:
            if math.hypot(e.rect.centerx - self.rect.centerx, e.rect.centery - self.rect.centery) < 128:
                self._execution(e)
                self.atk_cd = 14.0
                return

        # Unified 3-hit Scythe Combo (slash_1 -> slash_2 -> heavy finisher)
        if self.combo_reset_t <= 0:
            self.combo_step = 0
        self.combo_step = (self.combo_step % 3) + 1
        self.atk_kind = {1: "slash_1", 2: "slash_2", 3: "finisher"}[self.combo_step]
        self.atk_dur = 20.0 if self.combo_step == 3 else (13.0 if self.combo_step == 2 else 12.0)
        step_push = 4.6 if self.combo_step == 3 else (2.2 if self.on_ground else 0.0)
        self.kb_vx = (step_push if self.facing_r else -step_push)
        audio.play("slash", {1: 0.52, 2: 0.62, 3: 0.88}[self.combo_step])

        self.is_atk = True
        if gs.blood_moon_timer > 0:
            self.atk_dur = max(6.0, round(self.atk_dur * 0.78, 1))
        self.atk_t = float(self.atk_dur)
        self.atk_hit = False
        self.atk_facing_r = self.facing_r
        if not self.on_ground and not self.air_stall_used:
            self.vel.y = min(self.vel.y, -2.8)
            self.air_stall_used = True

        # Only draw procedural slash ribbon as a fallback when pixel-art scythe swing sheets aren't loaded
        if not assets.PLAYER_ATK_FRAMES_R:
            trail_ox = 18 if self.facing_r else -18
            spawn_blade_trail(self.rect.centerx + trail_ox, self.rect.centery, self.facing_r, style=self.atk_kind)

        pcols = [C_BLOOD, C_RED, C_WHITE] if gs.blood_moon_timer > 0 else ([C_GOLD, C_RED, C_WHITE] if self.combo_step == 3 else [C_CRIMSON, C_WHITE])
        spawn_particles(
            self.rect.right if self.facing_r else self.rect.left, self.rect.centery, 8 if self.combo_step == 3 else 5,
            pcols, speed=4.8, streak=True,
        )
        if gs.combo_rank()[0] in ("S", "S+") or (self.combo_step == 3 and gs.run_has("executioners_chain")):
            w_col = C_BLOOD if (self.combo_step == 3 and gs.run_has("executioners_chain")) else C_PURPLE
            w_dmg = max(1, int(round((3 if w_col == C_BLOOD else 2 + gs.run_atk_bonus()) * gs.run_dmg_mult())))
            gs.player_projs.append(Proj(
                self.rect.centerx, self.rect.centery, 11 if self.facing_r else -11, 0,
                w_col, 14, speed=9, shooter=self, ptype="player_wave",
                damage=w_dmg, piercing=True,
            ))

    def _start_plunge(self):
        self.is_atk = False
        self.atk_t = 0.0
        self.atk_buf_t = 0.0
        self.plunging = True
        self.plunge_start_y = self.pos.y
        self.plunge_hit_ids.clear()
        self.vel.y = self.PLUNGE_SPEED
        self._trigger_squash(0.76, 1.30, 8.0)
        audio.play("slash", 0.72)
        spawn_particles(self.rect.centerx, self.rect.centery, 10, [C_PURPLE, C_CYAN, C_WHITE], speed=5, direction=-math.pi / 2, spread=math.pi * 0.7, streak=True)

    def _plunge_land(self):
        self.plunging = False
        self.atk_cd = 14.0
        self._trigger_squash(1.38, 0.68, 8.0)
        fall_dist = max(0.0, self.pos.y - self.plunge_start_y)
        height_bonus = 2 if fall_dist >= 160 else 0
        gy_p = gs.get_ground_y(self.rect.centerx)
        if self.rect.bottom >= gy_p - 4:
            spawn_decal(self.rect.centerx, "void_ink", width=86, y=gy_p)
        spawn_shockwave(self.rect.centerx, self.rect.bottom, max_r=195, color=C_PURPLE, secondary=C_CYAN, life=20.0, ground_flat=True)
        spawn_particles(self.rect.centerx, self.rect.bottom, 18, [C_PURPLE, C_CYAN, C_WHITE, C_STONE], speed=6.5, direction=-math.pi / 2, spread=math.pi * 0.9, gravity=0.22, sz=(2, 6), life=(12, 26), streak=True)
        audio.play("plunge", 0.85)
        rumble(0.55, 0.75, 130)
        gs.trigger_hit_feel(
            hit_stop=4.5, shake=11.0, zoom=1.04, zoom_hold=8.0,
            flash_col=C_PURPLE, flash_alpha=40, flash_dur=5.0,
            recoil_x=(8.0 if self.facing_r else -8.0),
        )

        # Smash nearby breakable props on plunge impact
        self._smash_breakables(pygame.Rect(self.rect.centerx - 190, self.rect.bottom - 95, 380, 105))

        base = (5 + height_bonus + gs.run_atk_bonus()) * gs.forge_finisher_mult()
        reign_mult = 1.75 if gs.phantom_reign_empowered else 1.0
        dmg = max(1, int(round(base * gs.run_dmg_mult() * reign_mult))) + (2 if gs.talisman_active("bloodpact") else 0)
        hit_any = False
        for e in gs.all_combat_targets():
            if abs(e.rect.centerx - self.rect.centerx) <= 195 and abs(e.rect.bottom - self.rect.bottom) <= 115:
                instastun = gs.talisman_on_player_hit_enemy()
                e_dmg = dmg
                e_pos = POSTURE_DMG["plunge"]
                if gs.run_has("blight_fang") and getattr(e, "poison_timer", 0) > 0:
                    e_dmg = int(round(e_dmg * 1.25))
                    e_pos *= 1.25
                e.take_damage(e_dmg, self.rect.centerx, knockback=12.5, posture=e_pos, dmg_color=C_PURPLE if gs.phantom_reign_empowered else C_GOLD, crit=True)
                if instastun and hasattr(e, "state") and e.alive:
                    if hasattr(e, "_trigger_stagger"):
                        e._trigger_stagger(200.0)
                    else:
                        e.state = "stunned"
                        e.stun_t = 200.0
                    spawn_particles(e.rect.centerx, e.rect.centery, 14, [C_GOLD, C_WHITE, C_ORANGE], speed=6, gravity=-0.05, streak=True)
                    gs.announce("ECLIPSE STRIKE — POSTURE SHATTERED!", C_GOLD, 100)
                if gs.run_has("plague_touch") and hasattr(e, "poison_timer"):
                    e.poison_timer = 200
                if gs.has_synergy("gilded_wrath") and gs.combo_count >= 15:
                    gs.gilded_wrath_hits += 1
                    if gs.gilded_wrath_hits % 5 == 0:
                        gs.essence_drops.append(EssenceDrop(e.rect.centerx, e.rect.centery, 2))
                hit_any = True
        if hit_any:
            gs.phantom_reign_empowered = False
            gs.add_combo(2)
            self.mana = min(self.max_mana, self.mana + 12)
            self.charge_vessel(VESSEL_GAIN_HEAVY)

    def _atk_damage(self):
        spec = {
            "slash_1":  (94,  96,  1.00, POSTURE_DMG["slash_1"],  4.2, 2.0, 2.4, 1.000, 0.0,  3.5),
            "slash_2":  (102, 100, 1.18, POSTURE_DMG["slash_2"],  5.8, 2.2, 3.4, 1.015, 4.0,  5.0),
            "finisher": (140, 118, 1.65, POSTURE_DMG["finisher"], 14.0, 3.8, 7.8, 1.036, 7.0, 11.0),
        }.get(self.atk_kind, (94, 96, 1.0, POSTURE_DMG["slash_1"], 4.2, 2.0, 2.4, 1.0, 0.0, 3.5))
        hb_w, hb_h, dmg_mult, posture, kb, hs, shake, zoom, zhold, recoil_mag = spec
        hb = pygame.Rect(0, 0, hb_w, hb_h)
        if self.atk_facing_r:
            hb.midleft = self.rect.center
        else:
            hb.midright = self.rect.center

        # Smash breakable urns, crates & bone piles cleanly
        self._smash_breakables(hb)

        is_finisher = (self.atk_kind == "finisher")
        chain_bonus = 1.35 if (is_finisher and gs.run_has("executioners_chain")) else 1.0
        fin_forge = gs.forge_finisher_mult() if is_finisher else 1.0
        empowered = bool(gs.phantom_reign_empowered)
        reign_bonus = 1.75 if empowered else 1.0
        crit_roll = random.random() < gs.forge_crit_chance()
        crit_mult = 1.5 if crit_roll else 1.0

        base_dmg = (3 + gs.run_atk_bonus()) * gs.run_dmg_mult() * dmg_mult * chain_bonus * fin_forge * reign_bonus * crit_mult
        dmg = max(1, int(round(base_dmg)))
        if gs.talisman_active("bloodpact"):
            dmg += 2

        is_heavy = is_finisher or empowered or crit_roll
        dmg_col = C_PURPLE if empowered else (C_GOLD if is_heavy else C_WHITE)

        hit = False
        for e in gs.all_combat_targets():
            if hb.colliderect(e.rect):
                instastun = gs.talisman_on_player_hit_enemy()
                e_dmg = dmg
                e_pos = posture
                if gs.run_has("blight_fang") and getattr(e, "poison_timer", 0) > 0:
                    e_dmg = int(round(e_dmg * 1.25))
                    e_pos *= 1.25
                e.take_damage(e_dmg, self.rect.centerx, knockback=kb, posture=e_pos, dmg_color=dmg_col, crit=is_heavy)
                if instastun and hasattr(e, "state") and e.alive:
                    if hasattr(e, "_trigger_stagger"):
                        e._trigger_stagger(200.0)
                    else:
                        e.state = "stunned"
                        e.stun_t = 200.0
                    spawn_particles(e.rect.centerx, e.rect.centery, 14, [C_GOLD, C_WHITE, C_ORANGE], speed=6, gravity=-0.05, streak=True)
                    gs.announce("ECLIPSE STRIKE — POSTURE SHATTERED!", C_GOLD, 100)
                if gs.run_has("plague_touch") and hasattr(e, "poison_timer"):
                    e.poison_timer = 200
                if gs.has_synergy("gilded_wrath") and gs.combo_count >= 15:
                    gs.gilded_wrath_hits += 1
                    if gs.gilded_wrath_hits % 5 == 0:
                        gs.essence_drops.append(EssenceDrop(e.rect.centerx, e.rect.centery, 2))
                        spawn_particles(e.rect.centerx, e.rect.centery, 8, [C_GOLD, C_WHITE, C_YELLOW], speed=4.5, gravity=-0.08)
                pcol = C_PURPLE if empowered else (C_GOLD if is_heavy else C_RED)
                spawn_particles(e.rect.centerx, e.rect.centery, 7, [pcol, C_WHITE], speed=4.8, streak=True)
                hit = True
        if hit:
            if empowered:
                gs.phantom_reign_empowered = False
            gs.add_combo(1)
            self.mana = min(self.max_mana, self.mana + 12)
            self.charge_vessel(VESSEL_GAIN_HEAVY if is_finisher else VESSEL_GAIN_SLASH)
            if is_heavy:
                rumble(0.30, 0.45, 75)
            recoil_dir = 1.0 if self.atk_facing_r else -1.0
            gs.trigger_hit_feel(hit_stop=hs, shake=shake, zoom=zoom, zoom_hold=zhold, recoil_x=recoil_dir * recoil_mag)
        elif is_finisher:
            self.atk_cd = max(self.atk_cd, 6.0)

    def _ult_damage(self):
        hb = pygame.Rect(0, 0, 1100, 560)
        hb.center = self.rect.center
        self._smash_breakables(hb)
        dmg = max(1, int(round((26 + gs.run_atk_bonus()) * gs.run_dmg_mult() * gs.forge_ult_dmg_mult())))
        targets = gs.all_combat_targets()
        hit_any = False
        spawn_blade_trail(self.rect.centerx + (40 if self.ult_facing_r else -40), self.rect.centery, self.ult_facing_r, style="ult", life=22.0)
        spawn_shockwave(self.rect.centerx, self.rect.centery, 360, C_CRIMSON, C_GOLD, 24.0)
        for e in targets:
            if hb.colliderect(e.rect):
                e.take_damage(dmg, self.rect.centerx, unblockable=True, knockback=16.0, posture=POSTURE_DMG["cleave"] * 1.5, dmg_color=C_GOLD, crit=True)
                spawn_particles(e.rect.centerx, e.rect.centery, 22, [C_RED, C_DKRED, C_WHITE], speed=8.5, streak=True)
                void_tears.append(VoidTear(e.rect.centerx, e.rect.centery, C_RED))
                hit_any = True
        if hit_any:
            rumble(0.8, 0.95, 220)
            self.charge_vessel(VESSEL_GAIN_HEAVY * 2.0)
            gs.trigger_hit_feel(
                hit_stop=12.0, shake=17.0, zoom=1.06, zoom_hold=13.0,
                flash_col=C_RED, flash_alpha=88, flash_dur=9.0,
                recoil_x=(16.0 if self.ult_facing_r else -16.0),
            )
            gs.time_scale = 0.16
            gs.bullet_time_timer = 95
            gs.announce("SOUL REND!", C_DKRED, 140)
        gs.add_combo(10)

    def try_parry(self, proj_lists):
        if self.parry_state != "active":
            return
        pb = pygame.Rect(0, 0, 78, 78)
        pb.centery = self.rect.centery
        if self.facing_r: pb.midleft = self.rect.midright
        else: pb.midright = self.rect.midleft
        for plist in proj_lists:
            for p in plist:
                if not p.alive or p.parried:
                    continue
                if pb.collidepoint(p.pos.x, p.pos.y):
                    p.deflect()
                    self.invincible = max(self.invincible, 22.0)
                    recoil_dir = 1.0 if self.facing_r else -1.0
                    gs.trigger_hit_feel(hit_stop=3.0, shake=6.5, zoom=1.025, zoom_hold=5.0, recoil_x=recoil_dir * 9.0)
                    spawn_parry_vfx(self.rect.centerx, self.rect.centery, self.facing_r)
                    spawn_particles(int(p.pos.x), int(p.pos.y), 14, [C_CYAN, C_WHITE, C_GOLD], speed=5, gravity=-0.05, streak=True)
                    gs.add_combo(1)
                    self.on_parry_success(is_melee=False)
                    audio.play("parry", 0.9)
                    on_successful_parry()

    def _select_sprite(self):
        """Return (surface, x_nudge) using real scythe attack frames during attacks/ult/cleave/plunge."""
        atk_r = assets.PLAYER_ATK_FRAMES_R
        atk_l = assets.PLAYER_ATK_FRAMES_L
        if len(atk_r) >= 5:
            if self.is_ult:
                bank = atk_r if self.ult_facing_r else atk_l
                prog = max(0.0, min(0.999, 1.0 - (self.ult_t / max(1.0, self.ULT_DUR))))
                seq = (0, 1, 1, 2, 2, 3, 4)
                fi = seq[int(prog * len(seq))]
                nudge = (8 if self.ult_facing_r else -8) if fi in (2, 3) else 0
                return bank[fi], nudge
            if self.cleaving:
                facing = self.cleave_dir.x >= 0
                bank = atk_r if facing else atk_l
                prog = max(0.0, min(0.999, 1.0 - (self.cleave_t / max(1.0, self.CLEAVE_DUR))))
                fi = 2 if prog < 0.55 else 3
                return bank[fi], (8 if facing else -8)
            if self.plunging:
                bank = atk_r if self.facing_r else atk_l
                return bank[3], (4 if self.facing_r else -4)
            if self.is_atk:
                bank = atk_r if self.atk_facing_r else atk_l
                prog = max(0.0, min(0.999, 1.0 - (self.atk_t / max(1.0, self.atk_dur))))
                if self.atk_kind == "finisher":
                    seq = (0, 1, 1, 2, 2, 3, 4)
                elif self.atk_kind == "slash_2":
                    seq = (1, 2, 3, 4)
                else:
                    seq = (0, 2, 3, 4)
                fi = seq[int(prog * len(seq))]
                nudge = (7 if self.atk_facing_r else -7) if fi in (2, 3) else 0
                return bank[fi], nudge

        fi = int(self.anim_t) % len(self._frames_r)
        return (self._frames_r[fi] if self.facing_r else self._frames_l[fi]), 0

    def update(self, keys, pad_inputs, cam_x, dt):
        if not self.alive:
            return
        self.sync()
        if not gs.talisman_active("bloodpact"):
            regen_m = 0.40 if gs.curse_active("mana_drain") else 1.0
            self.mana = min(self.max_mana, self.mana + (self.mana_regen * regen_m) * (dt / 60.0))

        # Rally bar decay
        if self.rally_hp < self.hp:
            self.rally_hp = float(self.hp)
        elif self.rally_hp > self.hp:
            if self.rally_timer > 0:
                self.rally_timer = max(0.0, self.rally_timer - dt)
            else:
                self.rally_hp = max(float(self.hp), self.rally_hp - RALLY_DRAIN_RATE * dt)

        # Low-HP danger pulse timer
        if (self.hp / max(1, self.max_hp)) <= LOW_HP_THRESHOLD:
            self.low_hp_pulse_t += dt * 0.11
        else:
            self.low_hp_pulse_t = 0.0

        for attr in ("invincible", "dash_cd", "blink_cd", "parry_cd", "ult_cd", "shoot_cd", "atk_cd", "cleave_cd", "coyote_t", "jump_buf_t", "squash_t", "combo_reset_t", "atk_buf_t", "vessel_flash_t", "shadow_step_t", "water_slow_t", "drop_through_t", "_step_cd"):
            v = getattr(self, attr, 0.0)
            if v > 0:
                setattr(self, attr, max(0.0, v - dt))
        if self.combo_reset_t <= 0 and not self.is_atk:
            self.combo_step = 0

        max_dashes = 2 if gs.run_has("swiftness") else 1
        if self.dash_charges < max_dashes and self.dash_cd <= 0:
            self.dash_charges += 1
            if self.dash_charges < max_dashes:
                self.dash_cd = float(gs.meta["upg_dash_cd"])

        if self.parry_state == "active":
            self.parry_timer -= dt
            if self.parry_timer <= 0:
                self.parry_state = "none"
                self.parry_cd = float(self.PARRY_MAX_CD)

        curr_trinket = key_pressed(keys, "trinket") or bool(pad_inputs.get("trinket"))
        if curr_trinket and not self.prev_trinket and gs.player_trinket is not None:
            self.use_trinket()
        self.prev_trinket = curr_trinket

        # Eclipse Vessel heal (scaled by Forge Solar Marrow)
        curr_r = key_pressed(keys, "flask") or bool(pad_inputs.get("flask"))
        if curr_r and not self.prev_r and self.vessel_charges > 0 and self.hp < self.max_hp:
            self.vessel_charges = self.vessel_charges - 1
            healed = self.heal(VESSEL_HEAL_AMOUNT + gs.forge_vessel_heal_bonus())
            spawn_particles(self.rect.centerx, self.rect.centery, 22, [C_GOLD, C_HOLY, C_RED, C_WHITE], speed=5, gravity=-0.1)
            audio.play("levelup", 0.7)
            rumble(0.25, 0.4, 80)
            gs.announce(f"ECLIPSE VESSEL +{healed} HP ({self.vessel_charges}/{self.vessel_max_charges})", C_GOLD, 110)
        self.prev_r = curr_r

        # Parry (can cleanly cancel an active attack so reading enemy glints is always rewarded)
        if (key_pressed(keys, "parry") or pad_inputs.get("parry")) and self.parry_cd <= 0 and not self.plunging and self.parry_state == "none":
            if self.is_atk:
                self.is_atk = False
                self.atk_t = 0.0
                self.atk_cd = 6.0
            self.parry_state = "active"
            base_parry = float(gs.meta.get("upg_parry_window", 14)) + gs.run_parry_window_bonus()
            if gs.meta.get("assist_parry_bonus", False):
                base_parry *= 1.20
            self.parry_timer = base_parry
            self.parry_cd = float(self.PARRY_MAX_CD)
            spawn_particles(self.rect.centerx, self.rect.centery, 5, [C_CYAN, C_WHITE], speed=2)

        # Attack input + buffer + plunge
        lmb_unbound = MOUSE_LMB not in gs.meta["binds"].values()
        curr_atk = key_pressed(keys, "atk") or bool(pad_inputs.get("atk")) or (lmb_unbound and pygame.mouse.get_pressed()[0])
        atk_just_pressed = curr_atk and not self.prev_atk
        self.prev_atk = curr_atk
        if atk_just_pressed:
            self.atk_buf_t = self.ATK_BUF_MAX
        elif curr_atk and not self.is_atk and self.atk_cd <= 0 and not self.plunging:
            self.atk_buf_t = max(self.atk_buf_t, 1.0)

        down_held = key_pressed(keys, "down") or pad_inputs.get("dir_y", 0) > 0.55
        if not self.on_ground and not self.plunging and not self.dashing and not self.cleaving and not self.is_ult:
            if (atk_just_pressed and down_held) or (self.atk_buf_t > 0 and down_held and not self.is_atk):
                self._start_plunge()

        if self.atk_buf_t > 0 and not self.is_atk and not self.is_ult and not self.cleaving and not self.plunging and not self.dashing and self.parry_state == "none" and self.atk_cd <= 0:
            self._start_attack()

        if self.is_atk:
            self.atk_t -= dt
            if not self.atk_hit and self.atk_t <= self.atk_dur * 0.55:
                self.atk_hit = True
                self._atk_damage()
            if self.atk_t <= 0:
                self.is_atk = False
                self.atk_cd = {"slash_1": 4.0, "slash_2": 5.0, "finisher": 15.0}.get(self.atk_kind, 6.0)
                if gs.blood_moon_timer > 0:
                    self.atk_cd = max(2.0, self.atk_cd * 0.78)
                if self.atk_kind in ("slash_1", "slash_2"):
                    self.combo_reset_t = self.COMBO_RESET_MAX
                else:
                    self.combo_step = 0
                    self.combo_reset_t = 0.0

        # Soul Rend Ultimate (always available once unlocked)
        if (key_pressed(keys, "ult") or pad_inputs.get("ult_just_pressed") or pad_inputs.get("ult")) and gs.meta["upg_ult"] and not self.is_ult and not self.cleaving and not self.plunging and self.ult_cd <= 0:
            self.is_atk = False
            self.atk_t = 0.0
            self.is_ult = True
            self.ult_t = float(self.ULT_DUR)
            self.ult_hit = False
            self.ult_facing_r = self.facing_r
            audio.play("slash", 0.92)
            spawn_particles(self.rect.centerx, self.rect.centery, 20, [C_RED, C_ORANGE, C_GOLD], speed=8, streak=True)

        if self.is_ult:
            self.ult_t -= dt
            if not self.ult_hit and self.ult_t <= self.ULT_DUR * 0.52:
                self.ult_hit = True
                self._ult_damage()
            if self.ult_t <= 0:
                self.is_ult = False
                self.ult_cd = float(gs.forge_ult_cd())

        # Standalone Abyssal Tear Cleave
        if (key_pressed(keys, "cleave") or pad_inputs.get("cleave")) and not self.cleaving and not self.dashing and not self.is_ult and self.cleave_cd <= 0:
            self.plunging = False
            if self.is_atk:
                self.is_atk = False
                self.atk_t = 0.0
            self.cleave_cd = float(self.CLEAVE_MAX_CD)
            self.cleaving = True
            self.cleave_t = float(self.CLEAVE_DUR)
            self.invincible = float(self.CLEAVE_DUR + 10)
            dx, dy = pad_inputs.get("dir_x", 0), pad_inputs.get("dir_y", 0)
            if dx == 0 and dy == 0:
                dx = 1 if key_pressed(keys, "right") else (-1 if key_pressed(keys, "left") else 0)
                dy = -1 if key_pressed(keys, "up") else (1 if key_pressed(keys, "down") else 0)
            if dx == 0 and dy == 0:
                dx = 1 if self.facing_r else -1
            ln = max(1.0, math.hypot(dx, dy))
            self.cleave_dir = pygame.Vector2(dx / ln, dy / ln)
            audio.play("dash", 0.8)
            spawn_blade_trail(self.rect.centerx, self.rect.centery, self.cleave_dir.x >= 0, style="cleave", life=17.0)
            abyssal_tears.append(AbyssalTear(self.rect.centerx, self.rect.centery))
            if gs.run_has("executioners_chain"):
                w_dmg = max(2, int(round((4 + gs.run_atk_bonus()) * gs.run_dmg_mult() * 1.35)))
                gs.player_projs.append(Proj(
                    self.rect.centerx, self.rect.centery, self.cleave_dir.x * 12.0, self.cleave_dir.y * 12.0,
                    C_BLOOD, 15, speed=12.0, shooter=self, ptype="player_wave", damage=w_dmg, piercing=True,
                ))
            gs.announce("— ABYSSAL TEAR —", C_PURPLE, 100)

        if self.cleaving:
            self.cleave_t -= dt
            if int(self.cleave_t) % 2 == 0:
                ai_img, ai_nudge = self._select_sprite()
                ai_x = self.rect.centerx - ai_img.get_width() // 2 + ai_nudge
                ai_y = self.rect.bottom - ai_img.get_height()
                self.afterimages.append(Afterimage(ai_img, ai_x, ai_y, tint=C_PURPLE, alpha=170, decay=16))
            self._smash_breakables(self.rect.inflate(48, 28))
            if self.cleave_t <= 0:
                self.cleaving = False
            self.pos += self.cleave_dir * (380 / self.CLEAVE_DUR) * dt
            self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x))
            gy_c = gs.get_ground_y(self.pos.x + self.rect.w * 0.5)
            self.pos.y = max(20.0, min(float(gy_c - self.rect.h), self.pos.y))
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            return

        # Void Bolt
        if (key_pressed(keys, "bolt") or pad_inputs.get("bolt")) and self.shoot_cd <= 0 and not self.dashing and not self.is_ult and not self.cleaving and not self.plunging:
            runebound = gs.talisman_active("runebound")
            mana_cost = 0 if runebound else 25
            if self.mana >= mana_cost:
                if not runebound:
                    self.mana -= mana_cost
                pad_aim_x, pad_aim_y = pad_inputs.get("aim_x", 0), pad_inputs.get("aim_y", 0)
                if get_active_input_device() == "gamepad" and (abs(pad_aim_x) > 0.0 or abs(pad_aim_y) > 0.0):
                    ang = math.atan2(pad_aim_y, pad_aim_x)
                else:
                    mx, my = gs.get_world_mouse_pos()
                    ang = math.atan2(my - self.rect.centery, mx - self.rect.centerx)
                is_poison = gs.run_has("plague_touch")
                gs.talisman_runebound_count = (gs.talisman_runebound_count + 1) if runebound else 0
                is_runic = runebound and (gs.talisman_runebound_count % 4 == 0)
                dmg_mult = 2 if is_runic else 1
                bolt_color = C_RUNEGLOW if is_runic else (C_PLAGUE if is_poison else (C_CYAN if gs.run_has("astral_lens") else C_PURPLE))
                bolt_r = 10 if is_runic else 6
                all_t = gs.all_combat_targets()
                target = min(all_t, key=lambda e: math.hypot(e.rect.centerx - self.rect.centerx, e.rect.centery - self.rect.centery), default=None) if is_runic else None
                gs.player_projs.append(Proj(
                    self.rect.centerx, self.rect.centery, math.cos(ang) * 12.5, math.sin(ang) * 12.5,
                    bolt_color, bolt_r, homing=is_runic, target=target, shooter=self, ptype="player_bolt",
                    damage=max(1, int(round((2 + gs.run_atk_bonus()) * gs.run_dmg_mult() * dmg_mult))), poison=is_poison,
                ))
                if is_runic:
                    spawn_particles(self.rect.centerx, self.rect.centery, 10, [C_RUNEGLOW, C_WHITE, C_CYAN], speed=5, gravity=-0.05)
                    gs.announce("RUNIC BOLT!", C_RUNEGLOW, 60)
                audio.play("slash", 0.65 if is_runic else 0.45)
                self.shoot_cd = 26.0

        # Void Blink
        if (key_pressed(keys, "blink") or pad_inputs.get("blink_just_pressed") or pad_inputs.get("blink")) and gs.meta["upg_blink"] and self.blink_cd <= 0 and not self.dashing and not self.cleaving:
            self.plunging = False
            self._do_blink(pad_inputs.get("aim_x", 0), pad_inputs.get("aim_y", 0))

        # Dash (can cancel an active attack cleanly)
        if (key_pressed(keys, "dash") or pad_inputs.get("dash")) and not self.dashing and self.dash_charges > 0 and not self.cleaving:
            self.plunging = False
            if self.is_atk:
                self.is_atk = False
                self.atk_t = 0.0
                self.atk_cd = 6.0
            self._start_dash(keys, pad_inputs.get("dir_x", 0), pad_inputs.get("dir_y", 0))
            audio.play("dash", 0.6)

        if self.dashing:
            self.dash_t -= dt
            if int(self.dash_t) % 2 == 0:
                dash_tint = C_PURPLE if self.shadow_step_triggered else C_RUNEGLOW
                self.afterimages.append(Afterimage(self._base_r if self.facing_r else self._base_l, self.rect.x, self.rect.y, tint=dash_tint, alpha=165 if self.shadow_step_triggered else 135, decay=16))
            if self.dash_t <= 0:
                self.dashing = False
                self.shadow_step_t = 0.0
                self.invincible = max(self.invincible, 8.0)

        for ai in self.afterimages:
            ai.update()
        self.afterimages = [ai for ai in self.afterimages if ai.alive]

        if self.dashing:
            self.pos += self.dash_dir * (360 / self.DASH_DUR) * dt
            self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x))
            gy_d = gs.get_ground_y(self.pos.x + self.rect.w * 0.5)
            self.pos.y = max(20.0, min(float(gy_d - self.rect.h), self.pos.y))
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            return

        old_bottom = self.rect.bottom
        self.crouching = (
            self.on_ground and not self.plunging and (
                key_pressed(keys, "down")
                or safe_key(keys, pygame.K_LCTRL)
                or safe_key(keys, pygame.K_RCTRL)
                or pad_inputs.get("dir_y", 0) > 0.65
            )
        )
        self.rect.height = self.target_h // 2 if self.crouching else self.target_h
        self.rect.bottom = old_bottom
        self.pos.y = float(self.rect.y)

        mx = 0.0
        if not self.crouching and not self.plunging:
            water_mult = 0.65 if self.water_slow_t > 0 else 1.0
            move_spd = 5.0 * water_mult * (1.18 if gs.combo_rank()[0] in ("S", "S+") else 1.0) * dt
            pad_dx = pad_inputs.get("dir_x", 0.0)
            if key_pressed(keys, "left") or pad_dx < -0.05:
                mx -= move_spd * (min(1.0, abs(pad_dx)) if not key_pressed(keys, "left") and pad_dx < 0 else 1.0)
                self.facing_r = False
            if key_pressed(keys, "right") or pad_dx > 0.05:
                mx += move_spd * (min(1.0, abs(pad_dx)) if not key_pressed(keys, "right") and pad_dx > 0 else 1.0)
                self.facing_r = True
        if abs(self.kb_vx) > 0.15:
            mx += self.kb_vx * dt
            self.kb_vx *= (0.80 ** dt)
        else:
            self.kb_vx = 0.0

        prev_x = self.pos.x
        prev_bottom = self.rect.bottom
        self.was_on_ground = self.on_ground

        # Elevated platforms are clean one-way ledges — never block walking horizontally past them
        self.pos.x = max(0.0, min(float(gs.floor_w - self.rect.w), self.pos.x + mx))
        self.rect.x = int(self.pos.x)

        # Stepped multi-level terrain horizontal wall / stair step-up handling
        if abs(self.pos.x - prev_x) > 0.01:
            lead_x = (self.rect.right - 2) if (self.pos.x > prev_x) else (self.rect.left + 2)
            lead_gy = gs.get_ground_y(lead_x)
            rise = self.rect.bottom - lead_gy
            if rise > 0:
                if rise <= 32:
                    # Smooth automatic stair climb
                    self.rect.bottom = lead_gy
                    self.pos.y = float(self.rect.y)
                    if self.vel.y > 0:
                        self.vel.y = 0.0
                else:
                    # Solid stone retaining wall (crypt pit / high nave cliff) — jump to ascend
                    self.pos.x = prev_x
                    self.rect.x = int(self.pos.x)

        if self.plunging:
            self.vel.y = self.PLUNGE_SPEED
            if len(self.afterimages) < 6:
                ai_img, ai_nudge = self._select_sprite()
                ai_x = self.rect.centerx - ai_img.get_width() // 2 + ai_nudge
                ai_y = self.rect.bottom - ai_img.get_height()
                self.afterimages.append(Afterimage(ai_img, ai_x, ai_y, tint=C_PURPLE, alpha=150, decay=18))
            for e in gs.all_combat_targets():
                eid = id(e)
                if eid not in self.plunge_hit_ids and self.rect.colliderect(e.rect):
                    self.plunge_hit_ids.add(eid)
                    pdmg = max(1, int(round((2 + gs.run_atk_bonus()) * gs.run_dmg_mult())))
                    e.take_damage(pdmg, self.rect.centerx, knockback=4.0, posture=POSTURE_DMG["slash_1"], dmg_color=C_GOLD)
        else:
            self.vel.y = min(self.vel.y + 0.78 * dt, 20.0)
        self.pos.y += self.vel.y * dt
        self.rect.y = int(self.pos.y)
        self.on_ground = False
        just_plunged = False

        cur_gy = gs.get_ground_y_span(self.rect.left + 4, self.rect.right - 4)
        # Keep grounded players smoothly glued when walking down stone stairs
        if self.was_on_ground and not self.plunging and self.vel.y >= 0 and 0 < (cur_gy - prev_bottom) <= 26 and self.rect.bottom < cur_gy:
            self.rect.bottom = cur_gy
            self.pos.y = float(self.rect.y)
            self.vel.y = 0.0
            self.on_ground = True
            self.dj_used = False
            self.air_stall_used = False
        elif self.rect.bottom >= cur_gy:
            self.rect.bottom = cur_gy
            self.pos.y = float(self.rect.y)
            self.vel.y = 0.0
            self.on_ground = True
            self.dj_used = False
            self.air_stall_used = False
            if self.plunging:
                self._plunge_land()
                just_plunged = True

        # One-way jump-through platform landing + 2A Dead Cells / Blasphemous Ledge Mantle
        if self.drop_through_t <= 0:
            for px, py, pw in gs.platforms:
                pr = pygame.Rect(px, py, pw, 22)
                if self.rect.right > pr.left + 3 and self.rect.left < pr.right - 3:
                    # Standard one-way top landing (can freely jump UP through undersides)
                    if self.vel.y >= 0 and prev_bottom <= pr.top + 12 and self.rect.bottom >= pr.top:
                        self.rect.bottom = pr.top
                        self.pos.y = float(self.rect.y)
                        self.vel.y = 0.0
                        self.on_ground = True
                        self.dj_used = False
                        self.air_stall_used = False
                        if self.plunging:
                            self._plunge_land()
                            just_plunged = True
                        break

            # 2A: Ledge Mantle — barely miss a balcony top by <= 26px? Vault cleanly onto it!
            if not self.on_ground and not self.plunging and self.vel.y >= -3.5:
                pressing_r = key_pressed(keys, "right") or pad_inputs.get("dir_x", 0.0) > 0.25
                pressing_l = key_pressed(keys, "left") or pad_inputs.get("dir_x", 0.0) < -0.25
                for px, py, pw in gs.platforms:
                    if py < self.rect.bottom <= py + 26:
                        near_left = pressing_r and (px - 16 <= self.rect.right <= px + 26)
                        near_right = pressing_l and (px + pw - 26 <= self.rect.left <= px + pw + 16)
                        if near_left or near_right:
                            self.rect.bottom = py
                            self.pos.y = float(self.rect.y)
                            if near_left:
                                self.pos.x = max(self.pos.x, float(px - 4))
                            else:
                                self.pos.x = min(self.pos.x, float(px + pw - self.rect.w + 4))
                            self.rect.x = int(self.pos.x)
                            self.vel.y = 0.0
                            self.on_ground = True
                            self.dj_used = False
                            self.air_stall_used = False
                            self._trigger_squash(1.16, 0.86, 5.0)
                            audio.play("footstep", 0.25)
                            spawn_particles(self.rect.centerx, py, 5, [C_STONE, C_PARCH2], speed=2.2, direction=-math.pi / 2, spread=math.pi * 0.7, gravity=0.1, sz=(2, 4), life=(8, 14))
                            break

        # Safe out-of-bounds void recovery
        if self.pos.y > HEIGHT + 140:
            self.pos.x = max(40.0, min(float(gs.floor_w - 80), self.last_safe_pos.x))
            safe_gy = gs.get_ground_y(self.pos.x + self.rect.w * 0.5)
            self.pos.y = min(self.last_safe_pos.y, safe_gy - self.rect.h)
            self.vel = pygame.Vector2(0, 0)
            self.rect.topleft = (int(self.pos.x), int(self.pos.y))
            self.take_damage(10, "THE ABYSS")

        if self.on_ground:
            self.coyote_t = self.COYOTE_MAX
            if self.water_slow_t <= 0:
                self.last_safe_pos = pygame.Vector2(self.pos.x, self.pos.y)
            if not self.was_on_ground and not just_plunged:
                self._trigger_squash(1.18, 0.84, 5.0)
                audio.play("footstep", 0.22)
                spawn_particles(self.rect.centerx, self.rect.bottom, 4, [C_STONE, C_GREY, C_PURPLE], speed=2.5, spread=math.pi, direction=-math.pi / 2, gravity=0.1, sz=(2, 4), life=(8, 14))

        curr_jump = key_pressed(keys, "jump") or bool(pad_inputs.get("jump"))
        if curr_jump and not self.prev_jump:
            self.jump_buf_t = self.JUMP_BUF_MAX
        self.prev_jump = curr_jump

        if self.jump_buf_t > 0:
            # Down + Jump on an elevated platform drops cleanly through it
            on_elevated = self.on_ground and (self.rect.bottom < cur_gy - 6)
            if on_elevated and (down_held or self.crouching):
                self.drop_through_t = 14.0
                self.coyote_t = 0.0
                self.jump_buf_t = 0.0
                self.on_ground = False
                self.pos.y += 8.0
                self.rect.y = int(self.pos.y)
                self.vel.y = 4.2
                self._trigger_squash(0.90, 1.12, 4.0)
            elif self.coyote_t > 0:
                self.vel.y = -15.5
                self.coyote_t = 0.0
                self.jump_buf_t = 0.0
                self.on_ground = False
                self._trigger_squash(0.84, 1.18, 5.0)
                spawn_particles(self.rect.centerx, self.rect.bottom, 4, [C_STONE, C_GREY], speed=2.2, spread=math.pi, direction=-math.pi / 2, gravity=0.08, sz=(2, 4), life=(8, 14))
            elif gs.meta["upg_double_jump"] and not self.dj_used:
                self.vel.y = -14.0
                self.dj_used = True
                self.jump_buf_t = 0.0
                self._trigger_squash(0.82, 1.2, 5.0)
                spawn_particles(self.rect.centerx, self.rect.bottom, 8, [C_PURPLE, C_CYAN], speed=3, direction=math.pi / 2, spread=math.pi / 2, gravity=-0.1)

        if abs(mx) > 0.2:
            self.anim_t = (self.anim_t + abs(mx) * 0.055) % len(self._frames_r)
            if self.on_ground and self._step_cd <= 0:
                self._step_cd = 16.0
                audio.play("footstep", 0.14)

    def draw(self, surf, cx):
        for ai in self.afterimages:
            ai.draw(surf, cx)
        if (
            self.invincible > 0 and not self.dashing and not self.cleaving
            and not self.plunging and int(self.invincible) % 6 < 3
        ):
            return

        img, x_nudge = self._select_sprite()
        in_action = self.is_atk or self.is_ult or self.cleaving or self.plunging

        rim_col = None
        if gs.phantom_reign_empowered:
            rim_col = C_PURPLE
        elif gs.talisman_eclipse_ready:
            rim_col = C_GOLD
        elif self.water_slow_t > 0:
            rim_col = C_TEAL
        elif gs.meta["upg_ult"] and self.ult_cd <= 0:
            rim_col = C_CRIMSON
        elif gs.combo_rank()[0] in ("S", "S+"):
            rim_col = C_CYAN

        if self.crouching and not in_action:
            c_img = pygame.transform.scale(img, (img.get_width(), max(1, img.get_height() // 2)))
            draw_x = self.rect.centerx - int(cx) - c_img.get_width() // 2
            draw_y = self.rect.bottom - c_img.get_height()
            surf.blit(c_img, (draw_x, draw_y))
        elif self.squash_t > 0 and not in_action:
            t = self.squash_t / 5.0
            sx = 1.0 + (self.squash_x - 1.0) * t
            sy = 1.0 + (self.squash_y - 1.0) * t
            nw = max(1, int(img.get_width() * sx))
            nh = max(1, int(img.get_height() * sy))
            simg = pygame.transform.scale(img, (nw, nh))
            draw_x = self.rect.centerx - int(cx) - nw // 2
            draw_y = self.rect.bottom - nh
            surf.blit(simg, (draw_x, draw_y))
        else:
            draw_x = self.rect.centerx - int(cx) - img.get_width() // 2 + x_nudge
            draw_y = self.rect.bottom - img.get_height()
            if rim_col is not None:
                pulse = 0.55 + 0.45 * math.sin(pygame.time.get_ticks() * 0.009)
                rim = assets.get_rim_silhouette(img, rim_col, thickness=2)
                rim.set_alpha(int(95 + 100 * pulse))
                surf.blit(rim, (draw_x - 3, draw_y - 3))
            surf.blit(img, (draw_x, draw_y))

        if self.plunging:
            pcx = self.rect.centerx - int(cx)
            pcy = self.rect.centery
            glow(surf, C_PURPLE, pcx, pcy, 48, 70)
            cone = [(pcx - 20, self.rect.top - 10), (pcx, self.rect.bottom + 18), (pcx + 20, self.rect.top - 10)]
            pygame.draw.lines(surf, C_CYAN, False, cone, 3)
            pygame.draw.line(surf, C_WHITE, (pcx, self.rect.top - 16), (pcx, self.rect.bottom + 20), 2)

        # Crisp cyan-gold crescent Parry Guard arc
        if self.parry_state == "active":
            pcx = self.rect.centerx - int(cx) + (18 if self.facing_r else -18)
            pcy = self.rect.centery
            arc_r = pygame.Rect(pcx - 28, pcy - 36, 56, 72)
            a0, a1 = (-1.15, 1.15) if self.facing_r else (math.pi - 1.15, math.pi + 1.15)
            pygame.draw.arc(surf, C_CYAN, arc_r, a0, a1, 5)
            pygame.draw.arc(surf, C_WHITE, arc_r.inflate(-6, -6), a0, a1, 2)
            glow(surf, C_CYAN, pcx, pcy, 38, 52)

    def _draw_low_hp_vignette(self, surf):
        if self._vignette_surf is None:
            v = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            border = 95
            for i in range(border):
                alpha = int(115 * ((1.0 - (i / border)) ** 2.2))
                col = (145, 8, 18, alpha)
                pygame.draw.rect(v, col, (i, i, WIDTH - i * 2, HEIGHT - i * 2), 1)
            self._vignette_surf = v
        pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(self.low_hp_pulse_t))
        self._vignette_surf.set_alpha(int(210 * pulse))
        surf.blit(self._vignette_surf, (0, 0))

    def draw_hud(self, surf):
        hp_pct = self.hp / max(1, self.max_hp)
        low_hp = self.alive and hp_pct <= LOW_HP_THRESHOLD
        if low_hp:
            self._draw_low_hp_vignette(surf)

        # ── AAA Obsidian & Tarnished-Gold Top-Left Crest & Vitals Panel ──────
        px, py = 20, 16
        relics = gs.run.get("relics", [])
        relic_rows = max(1, (len(relics) + 8) // 9) if relics else 0
        tali_h = 30 if gs.active_talismans else 0
        panel_w = 472
        panel_h = 136 + (relic_rows * 38 if relic_rows else 0) + tali_h
        accent = C_CRIMSON if low_hp else (C_GOLD if self.vessel_flash_t > 0 else C_TARNISH)
        draw_gothic_frame(surf, pygame.Rect(px, py, panel_w, panel_h), bg_col=(11, 8, 19, 224), border_col=C_TARNISH, accent_col=accent, radius=8)

        # Circular Solar Ring + Eclipse Vessel Crest
        ring_cx = px + 48
        ring_cy = py + 56
        ring_pct = self.vessel_charge_pct / max(1.0, VESSEL_CHARGE_MAX)
        _draw_solar_ring(surf, ring_cx, ring_cy, 30, ring_pct, self.vessel_charges, self.vessel_max_charges, self.vessel_flash_t)
        v_key = get_action_prompt("flask")[:6]
        draw_text(surf, f"[{v_key}]", assets.F_TINY, C_GOLD, ring_cx, ring_cy + 36, center=True)

        # Bladed Crimson HP Bar + Delayed White Rally Bar
        bx = px + 96
        by = py + 24
        bw, bh = 276, 22
        hp_ox = int(math.sin(self.low_hp_pulse_t * 3.5) * 2) if low_hp else 0
        rpct = max(0.0, min(1.0, self.rally_hp / max(1, self.max_hp)))
        if low_hp:
            p = 0.5 + 0.5 * math.sin(self.low_hp_pulse_t * 2.0)
            hp_col = (238, int(24 + 44 * p), int(28 + 30 * p))
        else:
            hp_col = (196, int(30 * hp_pct + 14), int(34 * hp_pct + 16))
        draw_bladed_bar(
            surf, bx + hp_ox, by, bw, bh, hp_pct, hp_col,
            bg_col=(24, 10, 18), border_col=C_CRIMSON if low_hp else C_TARNISH,
            rally_pct=rpct, notch=13, ticks=max(2, int(self.max_hp // 25)),
        )
        draw_text(surf, f"{int(self.hp)}/{int(self.max_hp)}", assets.F_SM, C_RED if low_hp else C_WHITE, bx + bw + 8, by - 1)

        # Bladed Astral-Cyan Mana Bar
        mana_y = by + bh + 8
        draw_bladed_bar(
            surf, bx, mana_y, bw - 10, 12, self.mana / max(1.0, self.max_mana), C_CYAN,
            bg_col=(12, 20, 34), border_col=C_STONE2, notch=8, ticks=4,
        )
        draw_text(surf, f"{int(self.mana)}", assets.F_TINY, C_CYAN, bx + bw - 2, mana_y - 3)

        # Meta Stats Row
        info_y = mana_y + 21
        draw_text(surf, f"FL {gs.run['floor']}/5", assets.F_SM, C_PARCH, bx, info_y)
        draw_text(surf, f"KILLS {gs.run['kills']}", assets.F_SM, C_SILVER, bx + 86, info_y)
        draw_text(surf, f"✦ {gs.meta['divine_essence']}", assets.F_SM, C_CYAN, bx + 194, info_y)
        asc_n = gs.ascension_count()
        if asc_n > 0:
            draw_text(surf, f"ASC {asc_n}", assets.F_SM, C_CRIMSON, bx + 290, info_y)

        # Trinket Row
        tr_y = info_y + 26
        tri_rect = pygame.Rect(bx, tr_y, 32, 32)
        if gs.player_trinket:
            d2 = TRINKET_DEFS[gs.player_trinket]
            surf.blit(assets.get_trinket_icon(gs.player_trinket, size=32, framed=True), tri_rect.topleft)
            draw_text(surf, f"[{get_action_prompt('trinket')}] {d2['name'].upper()}", assets.F_TINY, d2["color"], bx + 40, tr_y + 7)
        else:
            pygame.draw.rect(surf, (18, 14, 28), tri_rect, border_radius=5)
            pygame.draw.rect(surf, C_STONE2, tri_rect, 1, border_radius=5)
            draw_text(surf, f"[{get_action_prompt('trinket')}] NO TRINKET", assets.F_TINY, C_GREY, bx + 40, tr_y + 7)

        # Procedural Relic Icon Strip
        cur_y = py + 130
        if relics:
            pygame.draw.line(surf, C_BRONZE, (px + 14, cur_y - 4), (px + panel_w - 14, cur_y - 4), 1)
            for i, rid in enumerate(relics):
                row = i // 9
                col_i = i % 9
                rx = px + 18 + col_i * 47
                ry = cur_y + 4 + row * 38
                surf.blit(assets.get_relic_icon(rid, size=32, framed=True), (rx, ry))
            cur_y += relic_rows * 38 + 4

        # Equipped Talismans
        if gs.active_talismans:
            for ti, tkey in enumerate(gs.active_talismans):
                td = TALISMAN_DEFS[tkey]
                tr = pygame.Rect(px + 18 + ti * 144, cur_y, 136, 24)
                bg3 = pygame.Surface(tr.size, pygame.SRCALPHA)
                bg3.fill((*td["color"], 32))
                surf.blit(bg3, tr.topleft)
                pygame.draw.rect(surf, td["color"], tr, 1, border_radius=4)
                lbl3 = assets.F_TINY.render(f"{td['icon']} {td['short']}", True, td["color"])
                surf.blit(lbl3, (tr.x + 8, tr.y + 4))

        # Active Synergy / Vow Buff Pills below HUD frame
        buff_y = py + panel_h + 8
        if gs.blood_moon_timer > 0:
            draw_text(surf, f"† BLOOD MOON  {gs.blood_moon_timer / 60.0:.1f}s (+22% ATK SPD)", assets.F_TINY, C_BLOOD, px + 8, buff_y)
            buff_y += 20
        if gs.phantom_reign_empowered:
            draw_text(surf, "☽ PHANTOM REIGN READY (+75% NEXT STRIKE)", assets.F_TINY, C_PURPLE, px + 8, buff_y)
            buff_y += 20
        if gs.has_vow("covenant_posture"):
            draw_text(surf, "❖ VOW OF IRON POISE (+30% POSTURE)", assets.F_TINY, C_ORANGE, px + 8, buff_y)
            buff_y += 20
        if self.water_slow_t > 0:
            draw_text(surf, "≈ CURSED TIDE (SLOWED)", assets.F_TINY, C_TEAL, px + 8, buff_y)

        # ── Bottom-Center Beveled Ability Dock (Unified Moveset — Zero Stances) ─
        def get_lbl(action):
            return get_action_prompt(action)[:7]

        abilities = [
            (get_lbl("dash"),   "DSH", self.dash_cd,   gs.meta["upg_dash_cd"], C_CYAN,     False, False),
            (get_lbl("parry"),  "PRY", self.parry_cd,  self.PARRY_MAX_CD,      C_GOLD,     False, self.parry_state == "active"),
            (get_lbl("bolt"),   "BLT", self.shoot_cd,  26.0,                   C_PURPLE,   self.mana < 25 and not gs.talisman_active("runebound"), False),
            (get_lbl("cleave"), "TEAR", self.cleave_cd, self.CLEAVE_MAX_CD,    C_RUNEGLOW, False, False),
        ]
        if gs.meta["upg_blink"]:
            abilities.append((get_lbl("blink"), "BLK", self.blink_cd, gs.forge_blink_cd(), C_TEAL, False, False))
        if gs.meta["upg_ult"]:
            abilities.append((get_lbl("ult"), "REND", self.ult_cd, gs.forge_ult_cd(), C_CRIMSON, False, False))

        ab_sq, ab_sp = 52, 22
        total_w = len(abilities) * ab_sq + (len(abilities) - 1) * ab_sp
        start_x = WIDTH // 2 - total_w // 2
        start_y = HEIGHT - 76

        dock_rect = pygame.Rect(start_x - 24, start_y - 28, total_w + 48, 92)
        draw_gothic_frame(surf, dock_rect, bg_col=(11, 8, 19, 200), border_col=C_TARNISH, accent_col=C_GOLD, radius=8, filigree=False)

        for i, (k_lbl, nm, cd, mcd, col, low_m, act) in enumerate(abilities):
            tile_r = pygame.Rect(start_x + (ab_sq + ab_sp) * i, start_y, ab_sq, ab_sq)
            draw_ability_tile(surf, tile_r, k_lbl, nm, cd, mcd, col, low_mana=low_m, active=act)

        # ── Top-Right Floor Progress Bar, Curse Badge & Combo Rank ───────────
        _draw_floor_progress_bar(surf, self)
        tr_y_off = 68

        if gs.current_floor_curse != "none":
            cd_info = FLOOR_CURSES[gs.current_floor_curse]
            badge = pygame.Rect(WIDTH - 306, tr_y_off, 286, 34)
            draw_gothic_frame(surf, badge, bg_col=(18, 10, 22, 210), border_col=cd_info["color"], accent_col=cd_info["color"], radius=5, filigree=False)
            cl = assets.F_TINY.render(f"⚠ {cd_info['name']}: {cd_info['desc']}", True, cd_info["color"])
            surf.blit(cl, (badge.x + 10, badge.y + 9))
            tr_y_off += 42

        if gs.combo_timer > 0:
            rnk, rcol = gs.combo_rank()
            draw_text(surf, f"RANK {rnk}", assets.F_BIG, rcol, WIDTH - 165, tr_y_off + 2, center=True)
            cw = 114
            pygame.draw.rect(surf, (35, 35, 45), (WIDTH - 165 - cw // 2, tr_y_off + 58, cw, 5), border_radius=2)
            pygame.draw.rect(surf, rcol, (WIDTH - 165 - cw // 2, tr_y_off + 58, int(cw * (gs.combo_timer / COMBO_WINDOW)), 5), border_radius=2)
            draw_text(surf, f"×{gs.combo_count}", assets.F_SM, rcol, WIDTH - 165, tr_y_off + 66, center=True)
        if gs.kill_streak >= 5:
            draw_text(surf, f"STREAK  ×{gs.kill_streak}", assets.F_SM, C_RUNEGLOW if gs.kill_streak >= 10 else C_ORANGE, WIDTH - 165, tr_y_off + 98, center=True)

        if gs.save_flash_t > 0:
            a = min(255, int(255 * (gs.save_flash_t / 60)))
            txt = assets.F_SM.render("✓ GAME SAVED", True, C_PLAGUE)
            txt.set_alpha(a)
            surf.blit(txt, (WIDTH - txt.get_width() - 22, HEIGHT - 46))
            gs.save_flash_t = max(0, gs.save_flash_t - 1)

        if gs.meta.get("show_speedrun_timer", False) and gs.state == "game":
            t_s = gs.run.get("run_time_s", 0.0)
            best_t = gs.meta.get("best_run_time", 0.0)
            t_col = C_GOLD if (best_t <= 0 or t_s <= best_t) else C_CYAN
            t_rect = pygame.Rect(WIDTH // 2 - 96, 14, 192, 34)
            draw_gothic_frame(surf, t_rect, bg_col=(11, 8, 19, 210), border_col=t_col, accent_col=t_col, radius=6, filigree=False)
            draw_text(surf, format_speedrun_time(t_s), assets.F_SM, t_col, t_rect.centerx, t_rect.y + 7, center=True)


class CatCompanion:
    LEAP_CD_MAX = 720
    RING_CD_MAX = 480
    GIFT_CD_MAX = 4800
    RING_RADIUS = 120

    def __init__(self):
        self.is_champa = random.choice([True, False])
        self.x = 200.0
        self.y = float(gs.get_ground_y(200.0))
        self.col = (240, 130, 20) if self.is_champa else (35, 35, 40)
        self.name = "Champa" if self.is_champa else "Pepper"
        self.facing_r = True
        self.vel_y = 0.0
        self.anim_t = 0.0
        self.moving = False
        self.leap_cd = float(random.randint(180, self.LEAP_CD_MAX))
        self.leap_t = 0.0
        self.leap_target_x = 0.0
        self.leap_target_y = 0.0
        self.hiss_marks = []
        self.ring_cd = float(random.randint(120, self.RING_CD_MAX))
        self.ring_ready = False
        self.ring_flash = 0.0
        self.gift_cd = float(random.randint(2400, self.GIFT_CD_MAX))
        self.flash = 0.0
        trait = "pounces on enemies & marks them!" if self.is_champa else "shields you from projectiles!"
        gs.announce(f"{self.name} joined you — {trait}", self.col, 140)

    def _champa_try_leap(self, dt):
        self.leap_cd -= dt
        for hm in self.hiss_marks:
            hm["tick_cd"] -= dt
            if hm["tick_cd"] <= 0 and hm["ticks_left"] > 0:
                hm["tick_cd"] = 60.0
                hm["ticks_left"] -= 1
                if hm["enemy"].alive:
                    hm["enemy"].take_damage(1, hm["enemy"].rect.centerx, unblockable=True, posture=0.0)
                    spawn_particles(hm["enemy"].rect.centerx, hm["enemy"].rect.centery, 4, [C_ORANGE, C_GOLD], speed=3, sz=(2, 4), life=(6, 14))
        self.hiss_marks = [hm for hm in self.hiss_marks if hm["ticks_left"] > 0 and hm["enemy"].alive]

        if self.leap_t > 0:
            self.leap_t -= dt
            dx, dy = self.leap_target_x - self.x, self.leap_target_y - self.y
            d = max(1.0, math.hypot(dx, dy))
            speed = min(d, 14 * dt)
            self.x += dx / d * speed
            self.y += dy / d * speed
            self.facing_r = dx > 0
            self.moving = True
            self.anim_t = (self.anim_t + 0.28 * dt) % 4.0
            if d < 20 or self.leap_t <= 0:
                self.leap_t = 0.0
                targets = gs.all_combat_targets()
                if targets:
                    tgt = min(targets, key=lambda e: math.hypot(e.rect.centerx - self.x, e.rect.centery - self.y))
                    if math.hypot(tgt.rect.centerx - self.x, tgt.rect.centery - self.y) < 90:
                        self.hiss_marks.append({"enemy": tgt, "ticks_left": 6, "tick_cd": 60.0})
                        spawn_particles(int(self.x), int(self.y), 14, [C_ORANGE, C_GOLD, C_WHITE], speed=5, gravity=-0.05, sz=(2, 6), life=(8, 20))
                        gs.announce("Champa's HISS MARK — 6 extra hits incoming!", C_ORANGE, 90)
                        audio.play("parry", 0.35)
            return

        if self.leap_cd <= 0:
            self.leap_cd = float(self.LEAP_CD_MAX)
            targets = gs.all_combat_targets()
            if not targets:
                return
            tgt = min(targets, key=lambda e: math.hypot(e.rect.centerx - self.x, e.rect.centery - self.y))
            self.leap_target_x = float(tgt.rect.centerx)
            self.leap_target_y = float(tgt.rect.centery)
            self.leap_t = 28.0

    def _pepper_try_intercept(self, dt):
        self.ring_cd -= dt
        if self.ring_cd <= 0:
            self.ring_cd = float(self.RING_CD_MAX)
            self.ring_ready = True
        if not self.ring_ready or not gs.player or not gs.player.alive:
            return
        all_proj_lists = [e.projs for e in gs.enemies] + ([gs.boss_obj.projs] if gs.boss_obj else [])
        for plist in all_proj_lists:
            for proj in plist:
                if not proj.alive or proj.parried:
                    continue
                if math.hypot(proj.pos.x - gs.player.rect.centerx, proj.pos.y - gs.player.rect.centery) < self.RING_RADIUS:
                    proj.alive = False
                    self.ring_ready = False
                    self.ring_flash = 40.0
                    gs.player.mana = min(gs.player.max_mana, gs.player.mana + 10)
                    spawn_particles(int(proj.pos.x), int(proj.pos.y), 12, [(35, 35, 40), C_PURPLE, C_WHITE], speed=5, gravity=-0.05, sz=(2, 6), life=(8, 20))
                    gs.announce("Pepper blocked it — +10 Mana!", (160, 160, 200), 80)
                    audio.play("parry", 0.5)
                    return

    def update(self, pl, dt):
        if not pl or not pl.alive:
            return
        self.gift_cd -= dt
        if self.gift_cd <= 0:
            self.gift_cd = float(self.GIFT_CD_MAX)
            gs.essence_drops.append(EssenceDrop(self.x, self.y, 4))
            spawn_particles(int(self.x), int(self.y), 10, [self.col, C_WHITE, C_CYAN], speed=4, gravity=-0.1)
            gs.announce(f"{self.name} found some essence!", self.col, 100)

        if self.is_champa:
            self._champa_try_leap(dt)
        else:
            self._pepper_try_intercept(dt)

        if self.flash > 0: self.flash -= dt
        if self.ring_flash > 0: self.ring_flash -= dt

        if self.leap_t <= 0:
            tx = pl.rect.centerx - (50 if pl.facing_r else -50)
            dx = tx - self.x
            if abs(dx) > 15:
                self.x += dx * 0.06 * dt
                self.facing_r = dx > 0
                self.moving = True
                self.anim_t = (self.anim_t + 0.16 * dt) % 4.0
            else:
                self.moving = False
                self.anim_t = 0.0
            cat_gy = gs.get_ground_y(self.x)
            if pl.vel.y < -5 and self.y >= cat_gy - 5:
                self.vel_y = -12.5
            self.vel_y = min(self.vel_y + 0.75 * dt, 18.0)
            self.y += self.vel_y * dt
            if self.y >= cat_gy:
                self.y = float(cat_gy)
                self.vel_y = 0.0

    def draw(self, surf, cx):
        sx, sy = int(self.x - cx), int(self.y)
        walk_frames = (
            (assets.CAT_CHAMPA_WALK_R if self.facing_r else assets.CAT_CHAMPA_WALK_L)
            if self.is_champa
            else (assets.CAT_PEPPER_WALK_R if self.facing_r else assets.CAT_PEPPER_WALK_L)
        )
        idle_img = assets.CAT_CHAMPA_IMG if self.is_champa else assets.CAT_PEPPER_IMG
        use_walk = bool(walk_frames and (self.moving or self.leap_t > 0))
        bob = 0 if (use_walk or idle_img) else (abs(math.sin(self.anim_t) * 5) if self.moving else 0)

        if self.is_champa and self.leap_t > 0:
            trail_alpha = int(160 * (self.leap_t / 28))
            trail = pygame.Surface((20, 20), pygame.SRCALPHA)
            pygame.draw.circle(trail, (*C_ORANGE, trail_alpha), (10, 10), 9)
            surf.blit(trail, (sx - 10, sy - 25 - bob))

        for hm in self.hiss_marks:
            if hm["enemy"].alive:
                ex = hm["enemy"].rect.centerx - int(cx)
                ey = hm["enemy"].rect.y - 8
                mark = assets.F_TINY.render(f"✦{hm['ticks_left']}", True, C_ORANGE)
                surf.blit(mark, (ex - mark.get_width() // 2, ey))

        if not self.is_champa:
            if self.ring_ready and gs.player:
                px = gs.player.rect.centerx - int(cx)
                py = gs.player.rect.centery
                ring_alpha = 30 + int(20 * math.sin(pygame.time.get_ticks() * 0.004))
                ring = pygame.Surface((self.RING_RADIUS * 2, self.RING_RADIUS * 2), pygame.SRCALPHA)
                pygame.draw.circle(ring, (120, 120, 200, ring_alpha), (self.RING_RADIUS, self.RING_RADIUS), self.RING_RADIUS, 2)
                surf.blit(ring, (px - self.RING_RADIUS, py - self.RING_RADIUS))
            if self.ring_flash > 0:
                pct = self.ring_flash / 40.0
                burst = pygame.Surface((160, 160), pygame.SRCALPHA)
                for r in (70, 50, 30):
                    pygame.draw.circle(burst, (120, 120, 200, int(90 * pct * (r / 70))), (80, 80), r, 3)
                surf.blit(burst, (sx - 80, sy - 95 - bob), special_flags=pygame.BLEND_RGBA_ADD)

        spr_h = 34
        if use_walk:
            ci = walk_frames[int(self.anim_t) % len(walk_frames)]
            spr_h = ci.get_height()
            surf.blit(ci, (sx - ci.get_width() // 2, sy - spr_h))
        elif idle_img:
            ci = idle_img if self.facing_r else pygame.transform.flip(idle_img, True, False)
            spr_h = ci.get_height()
            surf.blit(ci, (sx - ci.get_width() // 2, sy - spr_h))
        else:
            pygame.draw.ellipse(surf, self.col, (sx - 12, sy - 15 - bob, 24, 15))
            hx = sx + (10 if self.facing_r else -10)
            pygame.draw.circle(surf, self.col, (hx, sy - 18 - bob), 9)
            pygame.draw.polygon(surf, self.col, [(hx - 7, sy - 22 - bob), (hx - 2, sy - 28 - bob), (hx - 1, sy - 20 - bob)])
            pygame.draw.polygon(surf, self.col, [(hx + 1, sy - 20 - bob), (hx + 2, sy - 28 - bob), (hx + 7, sy - 22 - bob)])
            eye_col = (255, 165, 0) if self.is_champa else (160, 0, 255)
            pygame.draw.circle(surf, eye_col, (hx + (3 if self.facing_r else -3), sy - 20 - bob), 2)
            pygame.draw.circle(surf, eye_col, (hx + (7 if self.facing_r else -7), sy - 20 - bob), 2)
            tail_x = sx - (12 if self.facing_r else -12)
            pygame.draw.line(surf, self.col, (tail_x, sy - 10 - bob), (tail_x - (8 if self.facing_r else -8), sy - 20 - bob), 3)

        name_surf = assets.F_TINY.render(self.name, True, self.col)
        surf.blit(name_surf, (sx - name_surf.get_width() // 2, sy - spr_h - 18 - bob))
