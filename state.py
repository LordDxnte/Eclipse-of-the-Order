"""Centralized GameState container: 1.35x camera, Eclipse-Iris transitions, 20-upgrade Forge, Feats, Ascensions & Save Slots."""
import json
import os
import random
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, CAMERA_ZOOM, IRIS_TRANSITION_DUR,
    RESOLUTIONS, DEFAULT_FLOOR_W, COMBO_WINDOW, SAVE_SLOTS, TOTAL_FLOORS,
    BASE_MAX_HP, HP_PER_SANCTUM_UPGRADE, VESSEL_BASE_MAX_CHARGES, VESSEL_MAX_CAP,
    LEGACY_PAD_INT_TO_TOKEN, is_mouse_bind,
    META_DEFAULTS, FLOOR_CURSES, BIOME_DEFS, STORY_DIALOGUE,
    SPEAKER_DEFS, LORE_FRAGMENTS_BY_ID, RELIC_DEFS, TRINKET_DEFS, TALISMAN_DEFS,
    SYNERGY_DEFS, GRADE_ORDER,
    FORGE_TABS, FORGE_UPGRADES, FORGE_UPGRADES_BY_ID,
    SHRINE_VOWS, ASCENSION_DEFS, ORDER_FEATS_BY_ID, FIRST_TIME_CALLOUTS,
    MERCHANT_SHOP_ITEMS, MERCHANT_REROLL_BASE, MERCHANT_REROLL_STEP,
    MERCHANT_RELIC_COST, MERCHANT_TRINKET_COST, MERCHANT_BLOOD_TITHE_HP_RATIO,
    BOSS_INTRO_TITLE, BOSS_INTRO_SUBTITLE, get_save_path,
    C_GOLD, C_PURPLE, C_CYAN, C_ORANGE, C_GREY, C_BLOOD, C_RED, C_WHITE, C_TEAL, C_HOLY,
)


def format_speedrun_time(seconds):
    s = max(0.0, float(seconds))
    mins = int(s // 60)
    rem = s - mins * 60
    secs = int(rem)
    ms = int(round((rem - secs) * 1000))
    if ms >= 1000:
        secs += 1
        ms -= 1000
    if secs >= 60:
        mins += 1
        secs -= 60
    return f"{mins:02d}:{secs:02d}.{ms:03d}"


def _fresh_meta():
    m = dict(META_DEFAULTS)
    m["binds"] = dict(META_DEFAULTS["binds"])
    m["pad_binds"] = dict(META_DEFAULTS["pad_binds"])
    m["run_history"] = list(META_DEFAULTS["run_history"])
    m["discovered_synergies"] = list(META_DEFAULTS["discovered_synergies"])
    m["lore_discovered"] = list(META_DEFAULTS["lore_discovered"])
    m["forge_ranks"] = dict(META_DEFAULTS.get("forge_ranks", {}))
    m["active_ascensions"] = list(META_DEFAULTS.get("active_ascensions", []))
    m["unlocked_talismans"] = list(META_DEFAULTS.get("unlocked_talismans", []))
    m["feats_unlocked"] = list(META_DEFAULTS.get("feats_unlocked", []))
    m["callouts_seen"] = list(META_DEFAULTS.get("callouts_seen", []))
    m["bestiary_kills"] = dict(META_DEFAULTS.get("bestiary_kills", {}))
    m["breakables_smashed"] = 0
    return m


def _fresh_run():
    return {
        "floor": 1,
        "kills": 0,
        "relics": [],
        "relic_offered": [],
        "bonus_max_hp": 0,
        "curse_active": False,
        "iron_will_used": False,
        "double_jump_used": False,
        "sanctum_return_floor": None,
        "parries_this_run": 0,
        "deathblows_this_run": 0,
        "killed_by": "",
        "trinket": None,
        "flasks": VESSEL_BASE_MAX_CHARGES,
        "max_flasks": VESSEL_BASE_MAX_CHARGES,
        "floor_curse_shown": False,
        "parry_heal_counter": 0,
        "treasure_rooms_found": 0,
        "wraiths_killed": 0,
        "slayer_spawned": False,
        "announced_clear_floor": None,
        "_bloodlust_used": False,
        "path_type": "normal",
        "synergies_active": [],
        "floor_vows": [],
        "hits_taken": 0,
        "max_combo_run": 0,
        "run_time_s": 0.0,
        "victory": False,
        "victory_shown": False,
        "final_grade": None,
        "final_score": 0,
        "true_phase3_triggered": False,
    }


def _valid_bind_code(code):
    if is_mouse_bind(code):
        return True
    return isinstance(code, int) and 0 <= code < 1073742367


class GameState:
    def __init__(self):
        self.meta = _fresh_meta()
        self.run = _fresh_run()

        # Display
        self.curr_res_idx = 3
        self.window_w, self.window_h = RESOLUTIONS[self.curr_res_idx]
        self.is_fullscreen = False
        self.screen = None
        self.display_surf = None

        # Game state machine
        self.state = "main_menu"
        self.menu_view = "main"
        self.prev_state = "main_menu"
        self.binding_action = None

        # World & Entities
        self.floor_w = DEFAULT_FLOOR_W
        self.run_seed = 1
        self.current_floor_curse = "none"
        self.current_biome = "outer_keep"
        self.player = None
        self.companion = None
        self.boss_obj = None
        self.terrain_segments = []       # [(x0, x1, y), ...] sorted by x0
        self.platforms = []
        self.platform_styles = {}        # (px, py, pw) -> "columns" | "chains"
        self.gatehouse_x = None          # Start X of solid stone exit gatehouse wall
        self.in_side_room = False
        self.side_room_type = None       # "merchant" | "blood_altar" | "relic_vault"
        self.side_room_id = None
        self.side_room_title = ""
        self.side_room_return_snapshot = None
        self.side_room_states = {}       # room_id -> {"spent": bool, "cleared": bool}
        self.pending_side_room_action = None
        self.in_vaelor_arena = False
        self.show_floor_map = False
        self.enemies = []
        self.player_projs = []
        self.env_objects = []
        self.breakables = []
        self.soul_orbs = []
        self.torches = []
        self.doors = []
        self.essence_drops = []
        self.relic_pickups = []
        self.treasure_chests = []
        self.player_trinket = None
        self.rematch_mode = None

        # 1.35x Camera, Look-Ahead, Juice & Eclipse-Iris Transitions
        self.camera_x = 0.0
        self.camera_y = 186.0
        self.cam_lookahead_x = 0.0
        self.cam_recoil_x = 0.0
        self.menu_cam_x = 0.0
        self.hit_stop_timer = 0.0
        self.time_scale = 1.0
        self.bullet_time_timer = 0
        self.screen_shake = 0.0
        self.transition_t = 0
        self.iris_state = "none"         # "none" | "closing" | "opening"
        self.iris_t = 0.0
        self.iris_dur = float(IRIS_TRANSITION_DUR)
        self.iris_callback = None
        self.save_flash_t = 0
        self.cam_zoom = 1.0
        self.cam_zoom_target = 1.0
        self.cam_zoom_hold = 0.0
        self.impact_flash_t = 0.0
        self.impact_flash_max = 1.0
        self.impact_flash_col = (238, 232, 255)
        self.impact_flash_alpha = 60

        # Boss Intro Cinema
        self.boss_intro_active = False
        self.boss_intro_t = 0.0
        self.boss_intro_dur = 132.0
        self.boss_intro_start_cam = 0.0
        self.boss_intro_target_cam = 0.0
        self.boss_intro_title = BOSS_INTRO_TITLE
        self.boss_intro_subtitle = BOSS_INTRO_SUBTITLE
        self.boss_intro_speaker = "aetheria"
        self.boss_intro_line = STORY_DIALOGUE["boss_greet"]

        # Combat stats, anti-gank tokens, announcements, toasts & callouts
        self.combo_count = 0
        self.combo_timer = 0.0
        self.kill_streak = 0
        self.kill_streak_best = 0
        self.floor_time_s = 0.0
        self.attack_token_holders = set()
        self.announce_queue = []
        self.pickup_toasts = []
        self.feat_banners = []
        self.active_callout = None
        self.blood_moon_timer = 0.0
        self.gilded_wrath_hits = 0
        self.phantom_reign_empowered = False
        self.victory_summary_active = False
        self.run_card_saved_msg = ""
        self.run_card_saved_t = 0.0
        self.run_card_btn_rect = None

        # Forge, Shrine Vows, Merchant, Codex & Sanctum UI state
        self.forge_tab_idx = 0
        self.codex_tab = "controls"
        self.active_shrine = None
        self.shrine_vow_choices = []
        self.merchant_stock = []
        self.merchant_stock_floor = None
        self.merchant_rerolls = 0
        self.inv_selected_relic = None
        self.pets_petted = set()

        # Cinematic Dialogue Box
        self.dialogue_queue = []
        self.dialogue_cur = None
        self.dialogue_active = False
        self.dialogue_chars = 0.0
        self.dialogue_hold_t = 0.0
        self.dialogue_blocking = False
        self.dialogue_on_finish = None
        self.dialogue_box_rect = pygame.Rect(420, 824, 1080, 192)
        self.sanctum_spoke_this_visit = False

        # Talismans
        self.active_talismans = []
        self.talisman_bloodpact_timer = 0.0
        self.talisman_eclipse_hits = 0
        self.talisman_eclipse_ready = False
        self.talisman_runebound_count = 0
        self.talisman_slow_timer = 0.0

        # Input & Menu Nav
        self.joysticks = []
        self.active_controller = None
        self.last_input_device = "kbm"
        self.current_menu_rects = []
        self.pad_menu_idx = 0
        self.pad_menu_cooldown = 0.0
        self.using_gamepad = False
        self.held_keys = {}
        self.held_mouse_buttons = {}
        self.frame_interact_pressed = False
        self.frame_jump_pressed = False

    # ── Stepped Multi-Level Terrain Height Lookup ────────────────────────────
    def set_flat_terrain(self, floor_w=None, y=GROUND_Y):
        w = int(self.floor_w if floor_w is None else floor_w)
        self.terrain_segments = [(0, max(1, w), int(y))]

    def set_terrain_segments(self, segments):
        if not segments:
            self.set_flat_terrain()
            return
        self.terrain_segments = sorted(
            [(int(x0), int(x1), int(y)) for (x0, x1, y) in segments],
            key=lambda seg: seg[0],
        )

    def get_ground_y(self, x):
        """Return terrain ground Y at world x (falls back to GROUND_Y when flat)."""
        segs = self.terrain_segments
        if not segs:
            return GROUND_Y
        xi = float(x)
        if xi <= segs[0][0]:
            return segs[0][2]
        for x0, x1, gy in segs:
            if x0 <= xi < x1:
                return gy
        return segs[-1][2]

    def get_ground_y_span(self, x0, x1):
        """Return highest (visually topmost / smallest Y) terrain surface overlapping [x0, x1]."""
        segs = self.terrain_segments
        if not segs:
            return GROUND_Y
        a = min(float(x0), float(x1))
        b = max(float(x0), float(x1))
        best = None
        for sx0, sx1, gy in segs:
            if sx1 > a and sx0 <= b:
                if best is None or gy < best:
                    best = gy
        return self.get_ground_y((a + b) * 0.5) if best is None else best

    # ── Camera Viewport & Zoomed Mouse Mapping ───────────────────────────────
    def world_view_size(self):
        """Return (view_w, view_h) of the 1.35x zoomed gameplay camera in world coordinates."""
        vw = WIDTH / CAMERA_ZOOM
        vh = HEIGHT / CAMERA_ZOOM
        return vw, vh

    def get_mouse_pos(self, cam_x=None, cam_y=None):
        """Return 1:1 virtual UI coords when cam_x is None, or zoomed world coords when cam_x is given."""
        mx, my = pygame.mouse.get_pos()
        sw, sh = self.screen.get_size() if self.screen else (self.window_w, self.window_h)
        if sw <= 0 or sh <= 0:
            sw, sh = self.window_w, self.window_h
        vx = mx * WIDTH / sw
        vy = my * HEIGHT / sh
        if cam_x is None:
            return vx, vy
        cy = self.camera_y if cam_y is None else cam_y
        return cam_x + (vx / CAMERA_ZOOM), cy + (vy / CAMERA_ZOOM)

    def get_world_mouse_pos(self):
        cx = self.camera_x + self.cam_recoil_x
        return self.get_mouse_pos(cx, self.camera_y)

    def world_to_screen(self, wx, wy, cam_x=None, cam_y=None):
        cx = (self.camera_x + self.cam_recoil_x) if cam_x is None else cam_x
        cy = self.camera_y if cam_y is None else cam_y
        return (wx - cx) * CAMERA_ZOOM, (wy - cy) * CAMERA_ZOOM

    def virtual_to_window(self, vx, vy):
        sw, sh = self.screen.get_size() if self.screen else (self.window_w, self.window_h)
        return int(vx * sw / WIDTH), int(vy * sh / HEIGHT)

    # ── Eclipse-Iris Transitions (0.25s) ─────────────────────────────────────
    def start_iris_transition(self, callback=None):
        """Contract an Eclipse-Iris wipe to black, fire callback() at midpoint, then open."""
        self.iris_state = "closing"
        self.iris_t = 0.0
        self.iris_callback = callback
        try:
            from audio import audio
            audio.play("iris", 0.55)
        except Exception:
            pass

    def update_iris(self, dt):
        if self.iris_state == "none":
            return
        self.iris_t += dt
        if self.iris_state == "closing":
            if self.iris_t >= self.iris_dur:
                cb = self.iris_callback
                self.iris_callback = None
                if callable(cb):
                    cb()
                self.iris_state = "opening"
                self.iris_t = 0.0
        elif self.iris_state == "opening":
            if self.iris_t >= self.iris_dur:
                self.iris_state = "none"
                self.iris_t = 0.0

    def iris_open_ratio(self):
        """Return 0.0 when fully black, 1.0 when fully open."""
        if self.iris_state == "closing":
            return max(0.0, 1.0 - (self.iris_t / max(1.0, self.iris_dur)))
        if self.iris_state == "opening":
            return min(1.0, self.iris_t / max(1.0, self.iris_dur))
        return 1.0

    # ── Anti-Gank Enemy Attack Tokens ────────────────────────────────────────
    def max_attack_tokens(self):
        return 2 if (self.run.get("floor", 1) >= 2 or self.ascension_active("asc_elites")) else 1

    def prune_attack_tokens(self):
        alive_ids = {id(e) for e in self.all_combat_targets()}
        self.attack_token_holders.intersection_update(alive_ids)

    def request_attack_token(self, enemy):
        """Prevent surrounding mobs from swinging on the exact same frame."""
        if getattr(enemy, "is_sovereign_boss", False) or getattr(enemy, "is_midboss", False):
            return True
        self.prune_attack_tokens()
        eid = id(enemy)
        if eid in self.attack_token_holders:
            return True
        if len(self.attack_token_holders) < self.max_attack_tokens():
            self.attack_token_holders.add(eid)
            return True
        return False

    def release_attack_token(self, enemy):
        self.attack_token_holders.discard(id(enemy))

    # ── Save / Load, Migration & Save Slots ──────────────────────────────────
    def _sync_forge_from_legacy(self):
        """Backwards-compat: populate forge_ranks from legacy upg_* keys if missing."""
        fr = self.meta.setdefault("forge_ranks", {})
        if not isinstance(fr, dict):
            fr = {}
            self.meta["forge_ranks"] = fr

        hp_ranks = max(0, (int(self.meta.get("upg_max_hp", BASE_MAX_HP)) - BASE_MAX_HP) // HP_PER_SANCTUM_UPGRADE)
        fr.setdefault("forge_hp", min(6, hp_ranks))
        dash_ranks = max(0, (90 - int(self.meta.get("upg_dash_cd", 90))) // 8)
        fr.setdefault("forge_dash", min(5, dash_ranks))
        fr.setdefault("forge_double_jump", 1 if self.meta.get("upg_double_jump", False) else 0)
        fr.setdefault("forge_blink", 1 if self.meta.get("upg_blink", False) else 0)
        fr.setdefault("forge_ult", 1 if self.meta.get("upg_ult", False) else 0)
        parry_ranks = max(0, (int(self.meta.get("upg_parry_window", 14)) - 14) // 2)
        fr.setdefault("forge_parry", min(4, parry_ranks))
        slot_ranks = max(0, int(self.meta.get("upg_relic_slots", 2)) - 2)
        fr.setdefault("forge_relic_slots", min(6, slot_ranks))
        fr.setdefault("forge_edge", min(5, int(self.meta.get("reforge_bonus", 0))))
        self._sync_legacy_from_forge()

    def _sync_legacy_from_forge(self):
        """Mirror forge_ranks back into legacy upg_* keys so all readers stay 100% synced."""
        self.meta["upg_max_hp"] = BASE_MAX_HP + self.forge_rank("forge_hp") * HP_PER_SANCTUM_UPGRADE
        self.meta["upg_dash_cd"] = max(42, 90 - self.forge_rank("forge_dash") * 8)
        self.meta["upg_double_jump"] = self.forge_rank("forge_double_jump") >= 1
        self.meta["upg_blink"] = self.forge_rank("forge_blink") >= 1
        self.meta["upg_ult"] = self.forge_rank("forge_ult") >= 1
        self.meta["upg_parry_window"] = 14 + self.forge_rank("forge_parry") * 2
        self.meta["upg_relic_slots"] = min(8, 2 + self.forge_rank("forge_relic_slots"))
        self.meta["reforge_bonus"] = self.forge_rank("forge_edge")

    def save_meta(self, slot=None):
        target_slot = self.meta.get("save_slot", 0) if slot is None else int(slot)
        target_slot = max(0, min(SAVE_SLOTS - 1, target_slot))
        self.meta["save_slot"] = target_slot
        path = get_save_path(target_slot)
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.meta, f, indent=2)
            os.replace(tmp, path)
            self.save_flash_t = 80
        except Exception:
            pass

    def load_meta(self, slot=None):
        target_slot = self.meta.get("save_slot", 0) if slot is None else int(slot)
        target_slot = max(0, min(SAVE_SLOTS - 1, target_slot))
        self.meta["save_slot"] = target_slot
        path = get_save_path(target_slot)
        if not os.path.exists(path):
            self._sync_forge_from_legacy()
            return
        migrated = False
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                was_v2_hp = bool(data.get("hp_migrated_v2", False))
                for k, v in data.items():
                    if k == "save_slot":
                        continue
                    elif k == "binds" and isinstance(v, dict):
                        for action, keycode in v.items():
                            if action in self.meta["binds"] and _valid_bind_code(keycode):
                                self.meta["binds"][action] = keycode
                    elif k == "pad_binds" and isinstance(v, dict):
                        for action, pval in v.items():
                            if action not in self.meta["pad_binds"]:
                                continue
                            if isinstance(pval, int):
                                self.meta["pad_binds"][action] = LEGACY_PAD_INT_TO_TOKEN.get(pval, "A")
                                migrated = True
                            elif isinstance(pval, str):
                                self.meta["pad_binds"][action] = pval.upper()
                    elif k in ("best_run_time", "master_vol", "bgm_vol", "sfx_vol") and isinstance(v, (int, float)):
                        self.meta[k] = float(v)
                    elif k == "discovered_synergies" and isinstance(v, list):
                        self.meta[k] = [s for s in v if isinstance(s, str) and s in SYNERGY_DEFS]
                    elif k == "lore_discovered" and isinstance(v, list):
                        self.meta[k] = [lid for lid in v if isinstance(lid, str) and lid in LORE_FRAGMENTS_BY_ID]
                    elif k == "forge_ranks" and isinstance(v, dict):
                        self.meta[k] = {
                            uid: max(0, min(FORGE_UPGRADES_BY_ID[uid]["max_rank"], int(rk)))
                            for uid, rk in v.items()
                            if uid in FORGE_UPGRADES_BY_ID and isinstance(rk, (int, float))
                        }
                    elif k == "bestiary_kills" and isinstance(v, dict):
                        self.meta[k] = {str(bk): max(0, int(bv)) for bk, bv in v.items() if isinstance(bv, (int, float))}
                    elif k in ("active_ascensions", "unlocked_talismans", "feats_unlocked", "callouts_seen") and isinstance(v, list):
                        self.meta[k] = [str(x) for x in v]
                    elif k == "breakables_smashed" and isinstance(v, (int, float)):
                        self.meta[k] = max(0, int(v))
                    elif k in META_DEFAULTS and type(v) is type(META_DEFAULTS[k]):
                        self.meta[k] = v

                # Ensure default 5 talismans are always unlocked
                ut = self.meta.setdefault("unlocked_talismans", [])
                for base_t in ("phantom", "bloodpact", "eclipse", "voidwarden", "runebound"):
                    if base_t not in ut:
                        ut.append(base_t)

                # Backwards-compatible v1.1 -> v2.0 numeric HP migration
                if not was_v2_hp or self.meta.get("upg_max_hp", BASE_MAX_HP) < 50:
                    old_hp = int(self.meta.get("upg_max_hp", 5))
                    if old_hp < 50:
                        extra_upgrades = max(0, old_hp - 5)
                        self.meta["upg_max_hp"] = BASE_MAX_HP + extra_upgrades * HP_PER_SANCTUM_UPGRADE
                    self.meta["hp_migrated_v2"] = True
                    migrated = True
        except Exception:
            pass

        self._sync_forge_from_legacy()
        self.meta["save_slot"] = target_slot
        core_actions = ("left", "right", "jump", "atk")
        for a in core_actions:
            code = self.meta["binds"].get(a, -1)
            if not is_mouse_bind(code) and (not isinstance(code, int) or code < 0 or code > 1073742367):
                self.meta["binds"] = dict(META_DEFAULTS["binds"])
                break

        if migrated:
            self.save_meta(target_slot)

    def switch_save_slot(self, slot_idx):
        slot_idx = max(0, min(SAVE_SLOTS - 1, int(slot_idx)))
        cur_slot = int(self.meta.get("save_slot", 0))
        if slot_idx == cur_slot:
            return
        self.save_meta(cur_slot)
        kept_prefs = {
            k: self.meta.get(k)
            for k in ("fullscreen", "resolution_idx", "master_vol", "bgm_vol", "sfx_vol", "screen_shake_level", "rumble_enabled")
        }
        self.meta.clear()
        self.meta.update(_fresh_meta())
        self.meta.update(kept_prefs)
        self.meta["save_slot"] = slot_idx
        self.load_meta(slot_idx)
        self.save_meta(slot_idx)

    def get_save_slot_summary(self, slot_idx):
        slot_idx = max(0, min(SAVE_SLOTS - 1, int(slot_idx)))
        if slot_idx == int(self.meta.get("save_slot", 0)):
            return {
                "exists": True,
                "essence": int(self.meta.get("divine_essence", 0)),
                "runs": int(self.meta.get("total_runs", 0)),
                "bosses": int(self.meta.get("bosses_defeated", 0)),
                "curse": int(self.meta.get("curse_level", 0)),
                "grade": self.meta.get("best_grade", "") or "—",
                "feats": len(self.meta.get("feats_unlocked", [])),
            }
        path = get_save_path(slot_idx)
        if not os.path.exists(path):
            return {"exists": False, "essence": 0, "runs": 0, "bosses": 0, "curse": 0, "grade": "—", "feats": 0}
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {
                "exists": True,
                "essence": int(data.get("divine_essence", 0)),
                "runs": int(data.get("total_runs", 0)),
                "bosses": int(data.get("bosses_defeated", 0)),
                "curse": int(data.get("curse_level", 0)),
                "grade": data.get("best_grade", "") or "—",
                "feats": len(data.get("feats_unlocked", [])) if isinstance(data.get("feats_unlocked"), list) else 0,
            }
        except Exception:
            return {"exists": False, "essence": 0, "runs": 0, "bosses": 0, "curse": 0, "grade": "—", "feats": 0}

    def reset_meta(self):
        cur_slot = int(self.meta.get("save_slot", 0))
        self.meta.clear()
        self.meta.update(_fresh_meta())
        self.meta["save_slot"] = cur_slot
        self.save_meta(cur_slot)

    def reset_run(self, keep_loadout=False):
        saved_relics = list(self.run["relics"]) if keep_loadout else []
        saved_talismans = list(self.active_talismans) if keep_loadout else []
        self.run = _fresh_run()
        self.run["curse_active"] = self.meta["curse_level"] > 0 or bool(self.meta.get("active_ascensions"))
        start_cap = max(1, min(VESSEL_MAX_CAP, VESSEL_BASE_MAX_CHARGES + self.forge_vessel_cap_bonus()))
        start_charges = max(1, start_cap - (1 if self.ascension_active("asc_scarce") else 0))
        self.run["max_flasks"] = start_cap
        self.run["flasks"] = start_charges

        if keep_loadout:
            self.run["relics"] = saved_relics
            self.run["relic_offered"] = list(saved_relics)
            self.active_talismans[:] = saved_talismans
            self.run["synergies_active"] = [sid for sid in SYNERGY_DEFS if self.has_synergy(sid)]
        self.kill_streak = 0
        self.kill_streak_best = 0
        self.combo_count = 0
        self.combo_timer = 0.0
        self.floor_time_s = 0.0
        self.attack_token_holders.clear()
        self.player_trinket = None
        self.blood_moon_timer = 0.0
        self.gilded_wrath_hits = 0
        self.phantom_reign_empowered = False
        self.victory_summary_active = False
        self.pickup_toasts.clear()
        self.active_shrine = None
        self.shrine_vow_choices = []
        self.merchant_stock.clear()
        self.merchant_stock_floor = None
        self.merchant_rerolls = 0
        self.inv_selected_relic = None
        self.run_card_saved_msg = ""
        self.run_card_saved_t = 0.0
        self.rematch_mode = None
        self.terrain_segments = []
        self.platform_styles = {}
        self.gatehouse_x = None
        self.in_side_room = False
        self.side_room_type = None
        self.side_room_id = None
        self.side_room_title = ""
        self.side_room_return_snapshot = None
        self.side_room_states = {}
        self.pending_side_room_action = None
        self.in_vaelor_arena = False
        self.show_floor_map = False
        self.cam_zoom = 1.0
        self.cam_zoom_target = 1.0
        self.cam_zoom_hold = 0.0
        self.cam_recoil_x = 0.0
        self.cam_lookahead_x = 0.0
        self.camera_y = 186.0
        self.impact_flash_t = 0.0
        self.current_biome = "outer_keep"
        self.boss_intro_active = False
        self.boss_intro_t = 0.0
        self.sanctum_spoke_this_visit = False
        self.close_dialogue(run_callback=False)

    # ── 20-Upgrade Inevitable's Forge Helpers ────────────────────────────────
    def forge_rank(self, uid):
        return int(self.meta.get("forge_ranks", {}).get(uid, 0))

    def forge_tab_invested(self, tab_id):
        return sum(self.forge_rank(u["id"]) for u in FORGE_UPGRADES if u["tab"] == tab_id)

    def forge_upgrade_unlocked(self, uid):
        u = FORGE_UPGRADES_BY_ID.get(uid)
        if not u:
            return False
        if u.get("tier", 1) <= 1:
            return True
        return self.forge_tab_invested(u["tab"]) >= 2

    def forge_upgrade_cost(self, uid):
        u = FORGE_UPGRADES_BY_ID.get(uid)
        if not u:
            return 99999
        rk = self.forge_rank(uid)
        return int(u["base_cost"] + rk * u["cost_step"])

    def buy_forge_upgrade(self, uid):
        u = FORGE_UPGRADES_BY_ID.get(uid)
        if not u or not self.forge_upgrade_unlocked(uid):
            return False
        rk = self.forge_rank(uid)
        if rk >= u["max_rank"]:
            return False
        cost = self.forge_upgrade_cost(uid)
        if self.meta.get("divine_essence", 0) < cost:
            return False
        self.meta["divine_essence"] -= cost
        self.meta.setdefault("forge_ranks", {})[uid] = rk + 1
        self._sync_legacy_from_forge()
        if self.player:
            self.player.sync()
            if uid == "forge_hp":
                self.player.heal(HP_PER_SANCTUM_UPGRADE)
            elif uid == "forge_vessel_cap":
                self.player.vessel_charges = min(self.player.vessel_max_charges, self.player.vessel_charges + 1)
        self.save_meta()
        try:
            from audio import audio
            audio.play("relic", 0.85)
        except Exception:
            pass
        return True

    def forge_crit_chance(self):
        return 0.07 * self.forge_rank("forge_crit")

    def forge_finisher_mult(self):
        return 1.0 + 0.12 * self.forge_rank("forge_finisher")

    def forge_vessel_heal_bonus(self):
        return 8 * self.forge_rank("forge_vessel_heal")

    def forge_vessel_cap_bonus(self):
        return self.forge_rank("forge_vessel_cap")

    def forge_grace_iframes(self):
        return 4 * self.forge_rank("forge_grace")

    def forge_dmg_taken_mult(self):
        return max(0.70, 1.0 - 0.04 * self.forge_rank("forge_grace"))

    def forge_shadow_step_bonus(self):
        return float(self.forge_rank("forge_dash"))

    def forge_blink_cd(self):
        return max(60.0, 130.0 - 22.0 * max(0, self.forge_rank("forge_blink") - 1))

    def forge_ult_cd(self):
        return max(360.0, 600.0 - 90.0 * max(0, self.forge_rank("forge_ult") - 1))

    def forge_ult_dmg_mult(self):
        return 1.0 + 0.20 * max(0, self.forge_rank("forge_ult") - 1)

    def forge_parry_mana_bonus(self):
        return 5.0 * self.forge_rank("forge_parry")

    def forge_merchant_discount(self):
        return max(0.65, 1.0 - 0.08 * self.forge_rank("forge_discount"))

    def forge_blood_tithe_discount(self):
        return max(0.55, 1.0 - 0.10 * self.forge_rank("forge_discount"))

    def forge_free_rerolls(self):
        return self.forge_rank("forge_reroll")

    def forge_relic_drop_bonus(self):
        return 0.08 * self.forge_rank("forge_fortune")

    def forge_orb_heal_mult(self):
        return 1.0 + 0.15 * self.forge_rank("forge_fortune")

    def forge_deathblow_radius_mult(self):
        return 1.0 + 0.25 * self.forge_rank("forge_deathblow")

    def forge_deathblow_heal(self):
        return 8 * self.forge_rank("forge_deathblow")

    # ── Order Feats & First-Time Callouts ────────────────────────────────────
    def unlock_feat(self, feat_id):
        feat = ORDER_FEATS_BY_ID.get(feat_id)
        if not feat:
            return False
        unlocked = self.meta.setdefault("feats_unlocked", [])
        if feat_id in unlocked:
            return False
        unlocked.append(feat_id)
        self.save_meta()
        self.feat_banners.append({
            "id": feat_id,
            "name": feat["name"],
            "desc": feat["desc"],
            "icon": feat["icon"],
            "color": feat["color"],
            "life": 260.0,
            "max_life": 260.0,
        })
        if len(self.feat_banners) > 3:
            self.feat_banners.pop(0)
        try:
            from audio import audio
            audio.play("feat", 0.85)
        except Exception:
            pass
        return True

    def trigger_callout(self, callout_id):
        spec = FIRST_TIME_CALLOUTS.get(callout_id)
        if not spec:
            return False
        seen = self.meta.setdefault("callouts_seen", [])
        if callout_id in seen:
            return False
        seen.append(callout_id)
        self.save_meta()
        title, body, col = spec
        self.active_callout = {
            "title": title,
            "body": body,
            "color": col,
            "life": 300.0,
            "max_life": 300.0,
        }
        return True

    def record_bestiary_kill(self, kind_id):
        bk = self.meta.setdefault("bestiary_kills", {})
        bk[kind_id] = int(bk.get(kind_id, 0)) + 1
        self.unlock_feat("first_blood")
        if kind_id == "order_champion":
            self.unlock_feat("slay_champion")
        elif kind_id == "vaelor":
            self.meta["vaelor_defeated"] = self.meta.get("vaelor_defeated", 0) + 1
            self.unlock_feat("slay_vaelor")
        elif kind_id == "aetheria":
            self.unlock_feat("slay_aetheria")
            if self.run.get("true_phase3_triggered", False):
                self.unlock_feat("true_aetheria")

    def record_breakable_smashed(self):
        self.meta["breakables_smashed"] = int(self.meta.get("breakables_smashed", 0)) + 1
        if self.meta["breakables_smashed"] >= 15:
            self.unlock_feat("smash_20")

    def unlock_talisman(self, tkey):
        ut = self.meta.setdefault("unlocked_talismans", [])
        if tkey in TALISMAN_DEFS and tkey not in ut:
            ut.append(tkey)
            self.save_meta()
            td = TALISMAN_DEFS[tkey]
            self.push_toast(td["name"].upper(), td["desc"], color=td["color"], tag="BOSS TALISMAN UNLOCKED", dur=260.0)
            return True
        return False

    # ── Eclipse Ascensions ───────────────────────────────────────────────────
    def ascension_active(self, asc_id):
        return asc_id in self.meta.get("active_ascensions", [])

    def toggle_ascension(self, asc_id):
        if self.meta.get("bosses_defeated", 0) <= 0:
            return False
        act = self.meta.setdefault("active_ascensions", [])
        if asc_id in act:
            act.remove(asc_id)
        else:
            act.append(asc_id)
        self.meta["curse_level"] = len(act)
        self.save_meta()
        return True

    def ascension_count(self):
        return max(len(self.meta.get("active_ascensions", [])), int(self.meta.get("curse_level", 0)))

    def ascension_essence_mult(self):
        bonus = 0.0
        for ad in ASCENSION_DEFS:
            if self.ascension_active(ad["id"]):
                bonus += 0.40 if ad["level"] == 5 else (0.25 if ad["level"] >= 3 else 0.20)
        return 1.0 + bonus

    def true_aetheria_unlocked(self):
        """Secret True Phase 3 unlocks on Ascension 1+ OR Relic Mastery (5+ relics after 1st win)."""
        if self.ascension_active("asc_unbound") or self.ascension_count() >= 1:
            return True
        return self.meta.get("bosses_defeated", 0) >= 1 and len(self.run.get("relics", [])) >= 5

    # ── Slide-In Pickup Toasts & Banners ─────────────────────────────────────
    def push_toast(self, title, subtitle, color=C_GOLD, icon_kind=None, icon_id=None, tag="ACQUIRED", dur=210.0):
        self.pickup_toasts.append({
            "title": str(title),
            "subtitle": str(subtitle),
            "color": color,
            "icon_kind": icon_kind,
            "icon_id": icon_id,
            "tag": str(tag),
            "life": float(dur),
            "max_life": float(dur),
        })
        if len(self.pickup_toasts) > 4:
            self.pickup_toasts.pop(0)
        try:
            from audio import audio
            audio.play("toast", 0.65)
        except Exception:
            pass

    def update_toasts(self, dt):
        for t in self.pickup_toasts:
            t["life"] -= dt
        self.pickup_toasts[:] = [t for t in self.pickup_toasts if t["life"] > 0]
        for fb in self.feat_banners:
            fb["life"] -= dt
        self.feat_banners[:] = [fb for fb in self.feat_banners if fb["life"] > 0]
        if self.active_callout is not None:
            self.active_callout["life"] -= dt
            if self.active_callout["life"] <= 0:
                self.active_callout = None
        if self.run_card_saved_t > 0:
            self.run_card_saved_t = max(0.0, self.run_card_saved_t - dt)

    # ── Rotating Merchant Stock + Free Rerolls + Blood Tithe ─────────────────
    def merchant_reroll_cost(self):
        if self.merchant_rerolls < self.forge_free_rerolls():
            return 0
        paid_rerolls = max(0, self.merchant_rerolls - self.forge_free_rerolls())
        raw = MERCHANT_REROLL_BASE + paid_rerolls * MERCHANT_REROLL_STEP
        return max(5, int(round(raw * self.forge_merchant_discount())))

    def ensure_merchant_stock(self, floor_num=None, force_reroll=False):
        fl = self.run.get("floor", 1) if floor_num is None else int(floor_num)
        if not force_reroll and self.merchant_stock and self.merchant_stock_floor == fl:
            return self.merchant_stock

        prev_relics = {
            it["item_id"] for it in self.merchant_stock
            if it.get("kind") == "relic" and not it.get("sold", False)
        }
        if force_reroll:
            self.merchant_rerolls += 1
        elif self.merchant_stock_floor != fl:
            self.merchant_rerolls = 0
        self.merchant_stock_floor = fl

        rng = random.Random(self.run_seed * 131 + fl * 37 + self.merchant_rerolls * 97)
        owned = set(self.run.get("relics", []))
        avail_relics = [rid for rid in RELIC_DEFS if rid not in owned]
        fresh_relics = [rid for rid in avail_relics if rid not in prev_relics]
        relic_pool = fresh_relics if len(fresh_relics) >= 2 else avail_relics
        rng.shuffle(relic_pool)

        disc = self.forge_merchant_discount()
        tithe_disc = self.forge_blood_tithe_discount()

        stock = []
        for rid in relic_pool[:2]:
            rd = RELIC_DEFS[rid]
            rarity_bump = {"common": 0, "rare": 10, "cursed": 5, "boss": 20}.get(rd.get("rarity", "common"), 0)
            ec = max(15, int(round((MERCHANT_RELIC_COST + rarity_bump) * disc)))
            stock.append({
                "id": f"relic:{rid}",
                "kind": "relic",
                "item_id": rid,
                "name": rd["name"].upper(),
                "cost": ec,
                "blood_hp": max(12, int(round(ec * MERCHANT_BLOOD_TITHE_HP_RATIO * tithe_disc))),
                "color": rd["color"],
                "desc": rd["desc"],
                "lore": rd["lore"],
                "rarity": rd.get("rarity", "common"),
                "sold": False,
            })

        trinket_pool = [tid for tid in TRINKET_DEFS if tid != self.player_trinket] or list(TRINKET_DEFS.keys())
        tid = rng.choice(trinket_pool)
        td = TRINKET_DEFS[tid]
        tc = max(10, int(round(MERCHANT_TRINKET_COST * disc)))
        stock.append({
            "id": f"trinket:{tid}",
            "kind": "trinket",
            "item_id": tid,
            "name": td["name"].upper(),
            "cost": tc,
            "blood_hp": max(10, int(round(tc * MERCHANT_BLOOD_TITHE_HP_RATIO * tithe_disc))),
            "color": td["color"],
            "desc": td["desc"],
            "lore": td["lore"],
            "rarity": "common",
            "sold": False,
        })

        for key, label, cost, col, desc, lore in MERCHANT_SHOP_ITEMS:
            sc = max(10, int(round(cost * disc)))
            stock.append({
                "id": f"service:{key}",
                "kind": "service",
                "item_id": key,
                "name": label,
                "cost": sc,
                "blood_hp": 0,
                "color": col,
                "desc": desc,
                "lore": lore,
                "rarity": "common",
                "sold": False,
            })

        self.merchant_stock = stock
        return self.merchant_stock

    def record_deathblow(self):
        self.run["deathblows_this_run"] = self.run.get("deathblows_this_run", 0) + 1
        self.meta["total_deathblows"] = self.meta.get("total_deathblows", 0) + 1
        self.unlock_feat("first_deathblow")

    def record_run_history(self):
        hist = self.meta.get("run_history", [])
        hist.insert(0, {
            "floor": self.run.get("floor", 1),
            "kills": self.run.get("kills", 0),
            "relics": len(self.run.get("relics", [])),
            "parries": self.run.get("parries_this_run", 0),
            "deathblows": self.run.get("deathblows_this_run", 0),
            "curse": self.current_floor_curse,
            "grade": self.run.get("final_grade", "D"),
            "time_s": round(self.run.get("run_time_s", 0.0), 2),
        })
        self.meta["run_history"] = hist[:5]
        self.meta["best_floor"] = max(self.meta.get("best_floor", 0), self.run.get("floor", 1))

    # ── Combat & Progression Helpers ─────────────────────────────────────────
    def announce(self, text, color=C_GOLD, dur=130):
        self.announce_queue.append([text, color, float(dur), float(dur)])

    def add_combo(self, n=1):
        self.combo_count += n
        self.combo_timer = COMBO_WINDOW
        self.run["max_combo_run"] = max(self.run.get("max_combo_run", 0), self.combo_count)
        if self.combo_count > self.meta["best_combo"]:
            self.meta["best_combo"] = self.combo_count
        if self.combo_count >= 25:
            self.unlock_feat("combo_25")

    def combo_rank(self):
        c = self.combo_count
        if c >= 40: return "S+", C_GOLD
        if c >= 25: return "S",  C_GOLD
        if c >= 15: return "A",  C_PURPLE
        if c >= 8:  return "B",  C_CYAN
        if c >= 4:  return "C",  C_ORANGE
        return "D", C_GREY

    def pick_floor_curse(self, floor_num, rng):
        if floor_num == 1:
            self.current_floor_curse = "none"
            return
        pool = list(FLOOR_CURSES.keys())
        hostile = [k for k in pool if FLOOR_CURSES[k]["hostile"]]
        benign = [k for k in pool if not FLOOR_CURSES[k]["hostile"]]
        self.current_floor_curse = rng.choice(hostile) if rng.random() < 0.50 + floor_num * 0.04 else rng.choice(benign)

    def curse_active(self, name):
        return self.current_floor_curse == name

    def run_has(self, relic):
        return relic in self.run["relics"]

    def has_vow(self, vow_id):
        return vow_id in self.run.get("floor_vows", [])

    def has_synergy(self, syn_id):
        sd = SYNERGY_DEFS.get(syn_id)
        if not sd:
            return False
        return all(self.run_has(r) for r in sd["relics"])

    def check_new_synergies(self):
        activated = []
        disc = self.meta.setdefault("discovered_synergies", [])
        meta_dirty = False
        for syn_id, sd in SYNERGY_DEFS.items():
            if self.has_synergy(syn_id) and syn_id not in self.run["synergies_active"]:
                self.run["synergies_active"].append(syn_id)
                activated.append(syn_id)
                if syn_id not in disc:
                    disc.append(syn_id)
                    meta_dirty = True
                self.unlock_feat("first_synergy")
                self.announce(f"★ SYNERGY: {sd['name'].upper()} — {sd['desc']}", C_GOLD, 210)
                self.push_toast(
                    sd["name"].upper(),
                    sd["desc"],
                    color=sd["color"],
                    icon_kind="relic",
                    icon_id=sd["relics"][0],
                    tag="SYNERGY UNLOCKED",
                    dur=250.0,
                )
        if meta_dirty:
            self.save_meta()
        return activated

    def tick_synergies(self, dt):
        if self.blood_moon_timer > 0:
            self.blood_moon_timer = max(0.0, self.blood_moon_timer - dt)

    def on_enemy_killed_synergy(self):
        if self.has_synergy("blood_moon"):
            self.blood_moon_timer = 240.0

    def assists_active(self):
        return bool(self.meta.get("assist_parry_bonus", False) or self.meta.get("assist_reduced_dmg", False))

    def calculate_run_grade(self, victory=False):
        prog = self.run.get("floor", 1) * 110 + (360 if victory else 0)
        t_s = max(0.1, float(self.run.get("run_time_s", 0.0)))
        if victory:
            speed = max(0, int(300 * max(0.0, min(1.0, (900.0 - t_s) / 600.0))))
        else:
            speed = max(0, int(120 * max(0.0, min(1.0, (360.0 - t_s) / 260.0))))
        parry = min(220, self.run.get("parries_this_run", 0) * 18)
        deathblow = min(160, self.run.get("deathblows_this_run", 0) * 14)
        combo = min(220, self.run.get("max_combo_run", 0) * 8)
        precision = max(0, 200 - self.run.get("hits_taken", 0) * 18)
        score = prog + speed + parry + deathblow + combo + precision

        assists = self.assists_active()
        if not assists and victory and (self.ascension_count() > 0 or self.run.get("true_phase3_triggered", False)) and score >= 1150:
            return "S++", C_GOLD, score
        if not assists and score >= 1050 and victory:
            return "S+", C_GOLD, score
        if score >= 860:
            return "S", C_GOLD, score
        if score >= 680:
            return "A", C_PURPLE, score
        if score >= 500:
            return "B", C_CYAN, score
        if score >= 320:
            return "C", C_ORANGE, score
        return "D", C_GREY, score

    def finalize_run(self, victory=False):
        if self.run.get("final_grade") is not None:
            return self.run["final_grade"], self.run["final_score"]
        grade, _col, score = self.calculate_run_grade(victory=victory)
        self.run["victory"] = bool(victory)
        self.run["final_grade"] = grade
        self.run["final_score"] = score
        if grade in ("S", "S+", "S++"):
            self.unlock_feat("rank_s")
        best_g = self.meta.get("best_grade", "")
        if not best_g or best_g not in GRADE_ORDER or GRADE_ORDER.index(grade) > GRADE_ORDER.index(best_g):
            self.meta["best_grade"] = grade
        if victory and self.run.get("run_time_s", 0.0) > 0:
            best_t = self.meta.get("best_run_time", 0.0)
            if best_t <= 0 or self.run["run_time_s"] < best_t:
                self.meta["best_run_time"] = round(self.run["run_time_s"], 3)
        self.record_run_history()
        self.save_meta()
        return grade, score

    # ── Relic, Forge, Vow & Ascension Stat Calculators ───────────────────────
    def run_atk_bonus(self):
        return (
            (1 if self.run_has("obsidian_edge") else 0)
            + (2 if self.run_has("momentum_stone") and self.combo_count >= 10 else 0)
            + self.forge_rank("forge_edge")
        )

    def run_dmg_mult(self):
        mult = 1.5 if self.run_has("cursed_blade") else 1.0
        if self.run_has("martyr_ring") and self.player and (self.player.hp / max(1, self.player.max_hp)) <= 0.40:
            mult *= 1.35
        return mult

    def run_hp_bonus(self):
        return (
            (25 if self.run_has("void_heart") else 0)
            - (20 if self.run_has("cursed_blade") else 0)
            + self.run.get("bonus_max_hp", 0)
        )

    def run_essence_mult(self):
        mult = 1.0 + 0.15 * self.forge_rank("forge_essence")
        if self.run_has("gilded_soul"):
            mult *= 1.25
        if self.curse_active("double_drops"):
            mult *= 2.0
        if self.has_vow("covenant_greed"):
            mult *= 1.25
        mult *= self.ascension_essence_mult()
        return mult

    def run_posture_mult(self):
        mult = 1.0 + 0.10 * self.forge_rank("forge_posture")
        if self.run_has("shatter_seal"):
            mult *= 1.35
        if self.has_vow("covenant_posture"):
            mult *= 1.30
        if self.talisman_active("inquisitor"):
            mult *= 1.20
        return mult

    def run_vessel_charge_mult(self):
        mult = 1.0 + 0.10 * self.forge_rank("forge_vessel_heal")
        if self.run_has("solar_chalice"):
            mult *= 1.35
        if self.has_vow("covenant_posture"):
            mult *= 1.20
        if self.run_has("martyr_ring") and self.player and (self.player.hp / max(1, self.player.max_hp)) <= 0.40:
            mult *= 1.20
        return mult

    def run_vessel_max_bonus(self):
        return (1 if self.run_has("solar_chalice") else 0) + self.forge_vessel_cap_bonus()

    def run_parry_window_bonus(self):
        return 3.0 if self.run_has("eclipse_shard") else 0.0

    def run_rally_duration_bonus(self):
        return (90.0 if self.run_has("crimson_vow") else 0.0) + 24.0 * self.forge_rank("forge_rally")

    def run_rally_recover_bonus(self):
        return (0.25 if self.run_has("crimson_vow") else 0.0) + 0.08 * self.forge_rank("forge_rally")

    def get_diff(self):
        base = 0.55 if self.meta["bosses_defeated"] == 0 else 0.85 + (self.meta["bosses_defeated"] * 0.05)
        return base + ((self.run.get("floor", 1) - 1) * 0.12) + (self.ascension_count() * 0.18)

    def all_combat_targets(self):
        targets = [e for e in self.enemies if e.alive]
        if self.boss_obj:
            if self.boss_obj.alive:
                targets.append(self.boss_obj)
            if hasattr(self.boss_obj, "adds"):
                targets.extend(a for a in self.boss_obj.adds if a.alive)
        return targets

    def get_active_boss_bar_target(self):
        if self.boss_obj and self.boss_obj.alive:
            return self.boss_obj
        for e in self.enemies:
            if e.alive and getattr(e, "is_midboss", False):
                return e
        return None

    # ── Camera Juice & Boss Intro ────────────────────────────────────────────
    def trigger_cam_zoom(self, zoom=1.04, hold=6.0):
        self.cam_zoom_target = max(self.cam_zoom_target, float(zoom))
        self.cam_zoom_hold = max(self.cam_zoom_hold, float(hold))

    def trigger_cam_recoil(self, dx):
        lvl = self.meta.get("screen_shake_level", 2)
        mult = 0.0 if lvl == 0 else (0.5 if lvl == 1 else 1.0)
        if mult <= 0.0:
            return
        self.cam_recoil_x = max(-24.0, min(24.0, self.cam_recoil_x + float(dx) * mult))

    def trigger_impact_flash(self, color=(238, 232, 255), alpha=60, dur=6.0):
        self.impact_flash_col = color
        self.impact_flash_alpha = int(alpha)
        self.impact_flash_t = float(dur)
        self.impact_flash_max = max(1.0, float(dur))

    def trigger_hit_feel(
        self, hit_stop=0.0, shake=0.0, zoom=1.0, zoom_hold=0.0,
        flash_col=None, flash_alpha=0, flash_dur=0.0, recoil_x=0.0,
    ):
        if hit_stop > 0:
            self.hit_stop_timer = max(self.hit_stop_timer, float(hit_stop))
        if shake > 0:
            lvl = self.meta.get("screen_shake_level", 2)
            shake_mult = 0.0 if lvl == 0 else (0.45 if lvl == 1 else 1.0)
            if shake_mult > 0:
                self.screen_shake = max(self.screen_shake, float(shake) * shake_mult)
        if recoil_x != 0.0:
            self.trigger_cam_recoil(recoil_x)
        if zoom > 1.0:
            self.trigger_cam_zoom(zoom, zoom_hold)
        if flash_col is not None and flash_dur > 0:
            self.trigger_impact_flash(flash_col, flash_alpha, flash_dur)

    def update_camera_juice(self, dt):
        if self.cam_zoom_hold > 0:
            self.cam_zoom_hold = max(0.0, self.cam_zoom_hold - dt)
            self.cam_zoom += (self.cam_zoom_target - self.cam_zoom) * min(1.0, 0.35 * dt)
        else:
            self.cam_zoom_target = 1.0
            self.cam_zoom += (1.0 - self.cam_zoom) * min(1.0, 0.18 * dt)
            if abs(self.cam_zoom - 1.0) < 0.001:
                self.cam_zoom = 1.0
        if abs(self.cam_recoil_x) > 0.15:
            self.cam_recoil_x *= (0.72 ** dt)
        else:
            self.cam_recoil_x = 0.0
        if self.impact_flash_t > 0:
            self.impact_flash_t = max(0.0, self.impact_flash_t - dt)

    def update_camera_tracking(self, dt):
        """Smooth Dead Cells 1.35x X/Y camera tracking with directional look-ahead."""
        if not self.player:
            return
        vw, vh = self.world_view_size()
        target_la = 115.0 if self.player.facing_r else -115.0
        self.cam_lookahead_x += (target_la - self.cam_lookahead_x) * min(1.0, 0.065 * dt)

        desired_x = self.player.rect.centerx + self.cam_lookahead_x - vw * 0.5
        max_x = max(0.0, float(self.floor_w) - vw)
        desired_x = max(0.0, min(max_x, desired_x))
        self.camera_x += (desired_x - self.camera_x) * min(1.0, 0.12 * dt)

        desired_y = self.player.rect.centery - vh * 0.62
        max_y = max(0.0, float(HEIGHT) - vh)
        desired_y = max(0.0, min(max_y, desired_y))
        self.camera_y += (desired_y - self.camera_y) * min(1.0, 0.10 * dt)

    def get_biome(self):
        return BIOME_DEFS.get(self.current_biome, BIOME_DEFS["outer_keep"])

    def start_boss_intro(self, boss_x, title=None, subtitle=None, speaker="aetheria", greet_line=None):
        vw, _vh = self.world_view_size()
        self.boss_intro_active = True
        self.boss_intro_t = 0.0
        self.boss_intro_dur = 132.0
        self.boss_intro_start_cam = float(self.camera_x)
        self.boss_intro_target_cam = max(0.0, min(float(max(0.0, self.floor_w - vw)), float(boss_x - vw * 0.5)))
        self.boss_intro_title = title or BOSS_INTRO_TITLE
        self.boss_intro_subtitle = subtitle or BOSS_INTRO_SUBTITLE
        self.boss_intro_speaker = speaker or "aetheria"
        self.boss_intro_line = greet_line if greet_line is not None else STORY_DIALOGUE["boss_greet"]

    def finish_boss_intro(self):
        if not self.boss_intro_active:
            return
        vw, _vh = self.world_view_size()
        self.boss_intro_active = False
        self.boss_intro_t = self.boss_intro_dur
        if self.player:
            self.camera_x = max(0.0, min(float(max(0.0, self.floor_w - vw)), float(self.player.rect.centerx - vw * 0.5)))
        else:
            self.camera_x = self.boss_intro_start_cam
        if self.boss_intro_line:
            self.start_dialogue(self.boss_intro_speaker, self.boss_intro_line, blocking=True)

    # ── Cinematic Dialogue Box ────────────────────────────────────────────────
    def start_dialogue(
        self, speaker_id, lines, blocking=True, title_override=None,
        auto_close_t=210.0, on_finish=None, replace=True,
    ):
        if isinstance(lines, str):
            norm = [lines] if lines.strip() else []
        else:
            norm = [str(ln) for ln in lines if str(ln).strip()]
        if not norm:
            return
        sd = SPEAKER_DEFS.get(speaker_id, SPEAKER_DEFS["monolith"])
        if replace:
            self.dialogue_queue.clear()
            self.dialogue_cur = None
            self.dialogue_on_finish = on_finish
        elif on_finish is not None and self.dialogue_on_finish is None:
            self.dialogue_on_finish = on_finish
        for ln in norm:
            self.dialogue_queue.append({
                "speaker_id": speaker_id,
                "name": sd["name"],
                "title": title_override or sd["title"],
                "text": ln,
                "color": sd["color"],
                "border": sd["border"],
                "bg": sd["bg"],
                "blocking": bool(blocking),
                "auto_close_t": float(auto_close_t),
            })
        if self.dialogue_cur is None and self.dialogue_queue:
            self.dialogue_cur = self.dialogue_queue.pop(0)
            self.dialogue_chars = 0.0
            self.dialogue_hold_t = 0.0
            self.dialogue_active = True
            self.dialogue_blocking = self.dialogue_cur["blocking"]

    def dialogue_text_complete(self):
        if not self.dialogue_cur:
            return True
        return int(self.dialogue_chars) >= len(self.dialogue_cur["text"])

    def update_dialogue(self, dt):
        if not self.dialogue_active or not self.dialogue_cur:
            return
        total = len(self.dialogue_cur["text"])
        if self.dialogue_chars < total:
            self.dialogue_chars = min(float(total), self.dialogue_chars + 0.90 * dt)
        elif not self.dialogue_blocking:
            self.dialogue_hold_t += dt
            if self.dialogue_hold_t >= self.dialogue_cur["auto_close_t"]:
                self.advance_dialogue()

    def advance_dialogue(self):
        if not self.dialogue_active or not self.dialogue_cur:
            return False
        if not self.dialogue_text_complete():
            self.dialogue_chars = float(len(self.dialogue_cur["text"]))
            return True
        if self.dialogue_queue:
            self.dialogue_cur = self.dialogue_queue.pop(0)
            self.dialogue_chars = 0.0
            self.dialogue_hold_t = 0.0
            self.dialogue_blocking = self.dialogue_cur["blocking"]
            return True
        self.close_dialogue(run_callback=True)
        return True

    def close_dialogue(self, run_callback=False):
        cb = self.dialogue_on_finish
        self.dialogue_queue.clear()
        self.dialogue_cur = None
        self.dialogue_active = False
        self.dialogue_chars = 0.0
        self.dialogue_hold_t = 0.0
        self.dialogue_blocking = False
        self.dialogue_on_finish = None
        if self.player is not None:
            self.player.prev_jump = True
            self.player.prev_atk = True
            self.player.jump_buf_t = 0.0
            self.player.atk_buf_t = 0.0
        if run_callback and callable(cb):
            cb()

    def update_boss_intro(self, dt):
        if not self.boss_intro_active:
            return
        vw, _vh = self.world_view_size()
        self.boss_intro_t += dt
        t = self.boss_intro_t
        end_cam = self.boss_intro_start_cam
        if self.player:
            end_cam = max(0.0, min(float(max(0.0, self.floor_w - vw)), float(self.player.rect.centerx - vw * 0.5)))
        if t < 33.0:
            u = max(0.0, min(1.0, t / 33.0))
            ease = u * u * (3.0 - 2.0 * u)
            self.camera_x = self.boss_intro_start_cam + (self.boss_intro_target_cam - self.boss_intro_start_cam) * ease
        elif t < 99.0:
            self.camera_x = self.boss_intro_target_cam
            self.trigger_cam_zoom(1.03, 2.0)
        else:
            u = max(0.0, min(1.0, (t - 99.0) / 33.0))
            ease = u * u * (3.0 - 2.0 * u)
            self.camera_x = self.boss_intro_target_cam + (end_cam - self.boss_intro_target_cam) * ease
        if self.boss_intro_t >= self.boss_intro_dur:
            self.finish_boss_intro()

    # ── Talismans ────────────────────────────────────────────────────────────
    def talisman_active(self, key):
        return key in self.active_talismans

    def equip_talisman(self, key):
        if key not in self.meta.get("unlocked_talismans", []):
            return False
        if key in self.active_talismans:
            self.active_talismans.remove(key)
        elif len(self.active_talismans) < 2:
            self.active_talismans.append(key)
        else:
            self.active_talismans[0] = key
        return True

    def talisman_slow_active(self):
        return self.talisman_slow_timer > 0

    def tick_talismans(self, dt, spawn_particles_fn):
        if self.talisman_active("bloodpact") and self.player and self.player.alive:
            self.talisman_bloodpact_timer += dt
            if self.talisman_bloodpact_timer >= 900:
                self.talisman_bloodpact_timer = 0.0
                if self.player.hp > 1:
                    self.player.hp = max(1, self.player.hp - 10)
                    spawn_particles_fn(
                        self.player.rect.centerx, self.player.rect.centery, 10,
                        [C_BLOOD, C_RED], speed=4, gravity=0.05, sz=(2, 5), life=(10, 25)
                    )
                    self.announce("BLOOD PACT — HP DRAINED", C_BLOOD, 70)
        if self.talisman_slow_timer > 0:
            self.talisman_slow_timer = max(0.0, self.talisman_slow_timer - dt)

    def talisman_on_player_hit(self):
        if self.talisman_active("eclipse"):
            self.talisman_eclipse_hits = 0
            self.talisman_eclipse_ready = False

    def talisman_on_player_hit_enemy(self):
        if not self.talisman_active("eclipse"):
            return False
        if self.talisman_eclipse_ready:
            self.talisman_eclipse_ready = False
            self.talisman_eclipse_hits = 0
            return True
        self.talisman_eclipse_hits += 1
        if self.talisman_eclipse_hits >= 5:
            self.talisman_eclipse_hits = 0
            self.talisman_eclipse_ready = True
            self.announce("ECLIPSE — NEXT STRIKE SHATTERS POSTURE!", C_GOLD, 100)
        return False

    def talisman_bloodpact_kill_reset(self):
        if self.talisman_active("bloodpact"):
            self.talisman_bloodpact_timer = 0.0

    def talisman_voidwarden_on_parry(self):
        if self.talisman_active("voidwarden"):
            self.talisman_slow_timer = 120.0


gs = GameState()