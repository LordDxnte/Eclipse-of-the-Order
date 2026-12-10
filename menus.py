"""All menu rendering and click handling (Live Title, 4-Tab Forge, Shrine Vows, Peddler + Blood Tithe, Reliquary, Codex, Rematch, Ascensions, Settings & Keybinds)."""
import math
import random
import sys
import pygame
from config import (
    WIDTH, HEIGHT, GROUND_Y, RESOLUTIONS, VERSION, SAVE_SLOTS,
    ACTION_LABELS, CODEX_ENTRIES, RELIC_DEFS, TRINKET_DEFS, TALISMAN_DEFS,
    SYNERGY_DEFS, RARITY_COLORS,
    FORGE_TABS, FORGE_UPGRADES, FORGE_UPGRADES_BY_ID,
    SHRINE_VOWS, ASCENSION_DEFS, ORDER_FEATS, BESTIARY_DEFS, LORE_FRAGMENTS_BY_ID,
    META_DEFAULTS, HP_PER_SANCTUM_UPGRADE, VESSEL_BASE_MAX_CHARGES,
    PAD_BIND_LABELS, LEGACY_PAD_INT_TO_TOKEN, TRIGGER_THRESHOLD, format_bind_name,
    C_CYAN, C_TEAL, C_ORANGE, C_PARCH, C_PARCH2, C_TARNISH, C_BRONZE, C_GREY,
    C_GOLD, C_YELLOW, C_RED, C_CRIMSON, C_DKRED, C_WHITE, C_STONE, C_STONE2,
    C_RUNEGLOW, C_PURPLE, C_PLAGUE, C_BLOOD, C_SILVER, C_HOLY,
)
from assets import (
    assets, draw_text, draw_text_wrapped, draw_gothic_frame,
    draw_bladed_bar, menu_btn, draw_btn, glow,
)
from audio import audio
from state import gs
from input_handler import (
    SDL2_BUTTON_TO_TOKEN,
    capture_rebind_event,
    get_active_input_device,
    get_pad_tab_delta,
    handle_gamepad_menu_nav,
    has_controller,
    is_action_pressed,
    normalize_pad_bind,
    rumble,
)
from world import draw_bg, draw_mg, start_new_run, build_training_room

_TITLE_EMBERS = []
_CODEX_TABS = [
    ("controls", "COMBAT",   C_PARCH),
    ("bestiary", "BESTIARY", C_ORANGE),
    ("lore",     "LORE",     C_CYAN),
    ("feats",    "FEATS",    C_GOLD),
]


def _apply_video_settings():
    req_w, req_h = RESOLUTIONS[gs.curr_res_idx]
    if gs.is_fullscreen:
        if sys.platform == "darwin":
            try:
                gs.screen = pygame.display.set_mode((req_w, req_h), pygame.FULLSCREEN | pygame.SCALED)
            except Exception:
                gs.screen = pygame.display.set_mode((req_w, req_h), pygame.FULLSCREEN)
        else:
            gs.screen = pygame.display.set_mode((req_w, req_h), pygame.FULLSCREEN)
    else:
        gs.screen = pygame.display.set_mode((req_w, req_h), 0)
    gs.window_w, gs.window_h = gs.screen.get_size()
    gs.meta["resolution_idx"] = gs.curr_res_idx
    gs.meta["fullscreen"] = gs.is_fullscreen
    gs.save_meta()


def _get_vessel_counts():
    if gs.player and hasattr(gs.player, "vessel_charges"):
        return (
            int(gs.player.vessel_charges),
            int(getattr(gs.player, "vessel_max_charges", VESSEL_BASE_MAX_CHARGES)),
            float(getattr(gs.player, "vessel_charge_pct", 0.0)),
        )
    max_c = int(gs.run.get("max_flasks", VESSEL_BASE_MAX_CHARGES))
    cur_c = int(gs.run.get("flasks", max_c))
    return cur_c, max_c, 0.0


# ── Merchant Purchase, Blood Tithe & Reroll Logic ────────────────────────────
def _merchant_item_avail(item):
    if item.get("sold", False):
        return False, "[SOLD]"
    kind = item.get("kind")
    iid = item.get("item_id")
    if kind == "relic":
        if iid in gs.run.get("relics", []):
            return False, "[OWNED]"
        if gs.player and not gs.player.can_pickup_relic():
            return False, "[SLOTS FULL]"
        return True, f"[{item.get('rarity', 'common').upper()}]"
    if kind == "trinket":
        return True, "[REPLACES]" if gs.player_trinket else "[TRINKET]"
    if kind == "service":
        if iid == "flasks":
            cur_v, max_v, _ = _get_vessel_counts()
            return (cur_v < max_v), f"[{cur_v}/{max_v}]"
        if iid == "max_hp":
            cur_hp = int(gs.player.max_hp) if gs.player else 100
            return True, f"[CUR: {cur_hp}]"
        if iid == "ult":
            if gs.player and gs.player.ult_cd <= 0 and gs.player.cleave_cd <= 0:
                return False, "[READY]"
            return True, "[RECHARGE]"
    return True, ""


def _grant_merchant_item(item, tag_prefix="PURCHASED"):
    kind = item["kind"]
    iid = item["item_id"]
    if kind == "relic":
        item["sold"] = True
        gs.run["relics"].append(iid)
        if iid not in gs.run["relic_offered"]:
            gs.run["relic_offered"].append(iid)
        if gs.player:
            gs.player.apply_relic(iid)
        rd = RELIC_DEFS[iid]
        gs.push_toast(rd["name"].upper(), rd["desc"], color=rd["color"], icon_kind="relic", icon_id=iid, tag=f"{tag_prefix} RELIC")
    elif kind == "trinket":
        item["sold"] = True
        gs.player_trinket = iid
        td = TRINKET_DEFS[iid]
        gs.push_toast(td["name"].upper(), td["desc"], color=td["color"], icon_kind="trinket", icon_id=iid, tag=f"{tag_prefix} TRINKET")
    elif kind == "service":
        if iid == "flasks":
            if gs.player and hasattr(gs.player, "refill_vessel"):
                gs.player.refill_vessel()
            else:
                _, max_c, _ = _get_vessel_counts()
                gs.run["flasks"] = max_c
        elif iid == "max_hp":
            gs.run["bonus_max_hp"] = gs.run.get("bonus_max_hp", 0) + HP_PER_SANCTUM_UPGRADE
            if gs.player:
                gs.player.sync()
                gs.player.heal(HP_PER_SANCTUM_UPGRADE)
        elif iid == "ult" and gs.player:
            gs.player.ult_cd = 0.0
            gs.player.cleave_cd = 0.0


def _buy_merchant_entry(item, blood_tithe=False):
    avail, _ = _merchant_item_avail(item)
    if not avail:
        return False
    if blood_tithe:
        bhp = int(item.get("blood_hp", 0))
        if bhp <= 0 or not gs.player or gs.player.hp <= bhp:
            return False
        gs.player.hp = max(1, int(gs.player.hp - bhp))
        gs.player.rally_hp = float(gs.player.hp)
        _grant_merchant_item(item, tag_prefix="BLOOD TITHE")
        gs.unlock_feat("blood_tithe")
        audio.play("hit", 0.55)
        audio.play("relic", 0.8)
        gs.save_meta()
        return True

    cost = int(item["cost"])
    if gs.meta["divine_essence"] < cost:
        return False
    gs.meta["divine_essence"] -= cost
    _grant_merchant_item(item, tag_prefix="PURCHASED")
    audio.play("relic", 0.8)
    gs.save_meta()
    return True


def _reroll_merchant_stock():
    cost = gs.merchant_reroll_cost()
    if gs.meta["divine_essence"] < cost:
        return False
    gs.meta["divine_essence"] -= cost
    gs.ensure_merchant_stock(gs.run.get("floor", 1), force_reroll=True)
    audio.play("reroll", 0.8)
    gs.save_meta()
    return True


# ── Shrine Vow Resolution ("Vows of the Eclipse") ────────────────────────────
def _vow_affordable(vow_id):
    pl = gs.player
    if not pl:
        return False, "UNAVAILABLE"
    if vow_id == "sanctuary_mend":
        return True, "FREE RESPITE"
    if vow_id == "covenant_posture":
        cost = max(1, int(round(pl.hp * 0.15)))
        return (pl.hp > cost), f"COSTS {cost} HP"
    if vow_id == "covenant_cleanse":
        return (gs.meta.get("divine_essence", 0) >= 25), "COSTS 25 ESSENCE"
    if vow_id == "covenant_greed":
        return (pl.vessel_charges >= 1), "COSTS 1 VESSEL CHARGE"
    return True, ""


def _apply_shrine_vow(vow_id):
    pl = gs.player
    can, _ = _vow_affordable(vow_id)
    if not can or not pl:
        audio.play("hit", 0.3)
        return False

    if vow_id == "sanctuary_mend":
        pl.heal(pl.max_hp)
        pl.refill_vessel()
        gs.announce("SANCTUARY VOW — FULL HP & VESSEL REFILLED", C_GOLD, 150)
    elif vow_id == "covenant_posture":
        cost = max(1, int(round(pl.hp * 0.15)))
        pl.hp = max(1, int(pl.hp - cost))
        pl.rally_hp = float(pl.hp)
        gs.run.setdefault("floor_vows", []).append("covenant_posture")
        gs.announce("VOW OF IRON POISE — +30% POSTURE & +20% SOLAR GAIN!", C_ORANGE, 160)
    elif vow_id == "covenant_cleanse":
        gs.meta["divine_essence"] -= 25
        gs.current_floor_curse = "none"
        gs.run["bonus_max_hp"] = gs.run.get("bonus_max_hp", 0) + 15
        pl.sync()
        pl.heal(15)
        gs.announce("VOW OF SEVERANCE — CURSE PURGED & +15 MAX HP!", C_CYAN, 160)
    elif vow_id == "covenant_greed":
        pl.vessel_charges = max(0, pl.vessel_charges - 1)
        gs.meta["divine_essence"] += 45
        gs.run.setdefault("floor_vows", []).append("covenant_greed")
        gs.announce("VOW OF GILDED ASH — +45 ESSENCE & +25% DROPS!", C_RUNEGLOW, 160)

    if gs.active_shrine is not None:
        gs.active_shrine.used = True
        gs.active_shrine = None
    gs.unlock_feat("shrine_vow")
    audio.play("vow", 0.88)
    gs.save_meta()
    gs.state = gs.prev_state if gs.prev_state in ("game", "sanctum", "training") else "game"
    gs.menu_view = "pause_main"
    return True


def _launch_rematch(target_boss):
    """Launch a Sanctum Boss Rematch via Eclipse-Iris wipe."""
    def _do_launch():
        try:
            from world import start_boss_rematch
            start_boss_rematch(target_boss)
        except Exception:
            pass

    gs.state = "game"
    gs.menu_view = "pause_main"
    gs.start_iris_transition(_do_launch)


# ── Shared Geometry Helpers (rendering + click hitboxes stay 100% synced) ────
def _controls_layout():
    bind_list = list(gs.meta["binds"].items())
    cols = 2
    n_rows = (len(bind_list) + cols - 1) // cols
    title_y = HEIGHT // 6 - 45
    start_y = max(title_y + 105, HEIGHT // 2 - (n_rows * 54) // 2 - 10)
    return bind_list, cols, title_y, start_y


def _settings_rects():
    lx = 240
    rx = 1000
    return {
        "panel":        pygame.Rect(160, 100, 1600, 880),
        "master_dec":   pygame.Rect(lx, 260, 52, 44),
        "master_inc":   pygame.Rect(lx + 548, 260, 52, 44),
        "bgm_dec":      pygame.Rect(lx, 355, 52, 44),
        "bgm_inc":      pygame.Rect(lx + 548, 355, 52, 44),
        "sfx_dec":      pygame.Rect(lx, 450, 52, 44),
        "sfx_inc":      pygame.Rect(lx + 548, 450, 52, 44),
        "res_dec":      pygame.Rect(lx, 565, 52, 44),
        "res_inc":      pygame.Rect(lx + 548, 565, 52, 44),
        "fullscreen":   pygame.Rect(lx, 645, 290, 48),
        "apply_video":  pygame.Rect(lx + 310, 645, 290, 48),
        "shake":        pygame.Rect(rx, 260, 325, 48),
        "rumble":       pygame.Rect(rx + 345, 260, 325, 48),
        "timer":        pygame.Rect(rx, 330, 670, 48),
        "assist_parry": pygame.Rect(rx, 435, 325, 52),
        "assist_dmg":   pygame.Rect(rx + 345, 435, 325, 52),
        "slots":        [pygame.Rect(rx + i * 228, 595, 214, 118) for i in range(SAVE_SLOTS)],
        "back":         pygame.Rect(240, 885, 220, 55),
        "reset":        pygame.Rect(1420, 885, 250, 55),
    }


def _merchant_rects(stock_len):
    rows = []
    tithes = []
    for i in range(stock_len):
        ry = 205 + i * 90
        rows.append(pygame.Rect(70, ry, 635, 76))
        tithes.append(pygame.Rect(718, ry, 185, 76))
    return {
        "rows":   rows,
        "tithes": tithes,
        "leave":  pygame.Rect(70, 885, 220, 55),
        "reroll": pygame.Rect(320, 885, 390, 55),
    }


def _forge_rects():
    tabs = [pygame.Rect(70 + i * 220, 178, 206, 50) for i in range(len(FORGE_TABS))]
    rows = [pygame.Rect(70, 255 + i * 112, 866, 98) for i in range(5)]
    leave = pygame.Rect(70, 875, 220, 55)
    return {"tabs": tabs, "rows": rows, "leave": leave}


def _shrine_rects():
    return {
        "cards": [pygame.Rect(270, 240, 640, 550), pygame.Rect(1010, 240, 640, 550)],
        "leave": pygame.Rect(WIDTH // 2 - 130, 845, 260, 55),
    }


def _codex_rects():
    tabs = [pygame.Rect(330 + i * 320, 148, 296, 48) for i in range(len(_CODEX_TABS))]
    back = pygame.Rect(WIDTH // 2 - 120, HEIGHT - 84, 240, 52)
    return {"tabs": tabs, "back": back}


def _rematch_rects():
    return {
        "vaelor":   pygame.Rect(320, 275, 580, 440),
        "aetheria": pygame.Rect(1020, 275, 580, 440),
        "back":     pygame.Rect(WIDTH // 2 - 120, 800, 240, 55),
    }


def _ascension_rects():
    return {
        "rows": [pygame.Rect(260, 240 + i * 104, 1400, 88) for i in range(len(ASCENSION_DEFS))],
        "back": pygame.Rect(WIDTH // 2 - 120, 815, 240, 55),
    }


def _inventory_layout():
    slots = max(5, int(gs.meta.get("upg_relic_slots", 2)), len(gs.run.get("relics", [])))
    cols = 4
    tile = 94
    gap = 16
    gx, gy = 70, 445
    relic_rects = [
        pygame.Rect(gx + (i % cols) * (tile + gap), gy + (i // cols) * (tile + gap), tile, tile)
        for i in range(slots)
    ]
    rows = (slots + cols - 1) // cols
    trinket_y = gy + rows * (tile + gap) + 22
    trinket_rect = pygame.Rect(70, min(830, trinket_y), 438, 70)
    back_rect = pygame.Rect(70, 940, 220, 55)
    return relic_rects, trinket_rect, back_rect


def _pause_btn(index):
    return menu_btn(index, 7, btn_w=280, btn_h=52, spacing=62)


# ── Rebind Listener ──────────────────────────────────────────────────────────
def handle_rebind_event(event):
    act = gs.binding_action
    if act is None:
        return False

    if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
            gs.binding_action = None
            audio.play("hit", 0.15, category="ui", pitch_var=False)
            return True
        gs.meta["binds"][act] = event.key
        gs.binding_action = None
        gs.save_meta()
        audio.play("hit", 0.3, category="ui", pitch_var=False)
        return True

    if event.type == pygame.MOUSEBUTTONDOWN:
        mbind = capture_rebind_event(event)
        if mbind is not None:
            gs.meta["binds"][act] = mbind
            gs.binding_action = None
            gs.save_meta()
            audio.play("hit", 0.3, category="ui", pitch_var=False)
            return True
        return True

    if event.type == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
        token = SDL2_BUTTON_TO_TOKEN.get(event.button)
        if token is not None:
            gs.meta["pad_binds"][act] = token
            gs.binding_action = None
            gs.save_meta()
            rumble(0.2, 0.4, 60)
            audio.play("hit", 0.3, category="ui", pitch_var=False)
            return True

    if event.type == getattr(pygame, "CONTROLLERAXISMOTION", -1):
        val = event.value / 32767.0
        if event.axis == getattr(pygame, "CONTROLLER_AXIS_TRIGGERLEFT", 4) and val >= TRIGGER_THRESHOLD:
            gs.meta["pad_binds"][act] = "LT"
            gs.binding_action = None
            gs.save_meta()
            rumble(0.2, 0.4, 60)
            audio.play("hit", 0.3, category="ui", pitch_var=False)
            return True
        if event.axis == getattr(pygame, "CONTROLLER_AXIS_TRIGGERRIGHT", 5) and val >= TRIGGER_THRESHOLD:
            gs.meta["pad_binds"][act] = "RT"
            gs.binding_action = None
            gs.save_meta()
            rumble(0.2, 0.4, 60)
            audio.play("hit", 0.3, category="ui", pitch_var=False)
            return True

    if event.type == pygame.JOYBUTTONDOWN:
        if getattr(gs, "active_controller", None) is None:
            token = LEGACY_PAD_INT_TO_TOKEN.get(event.button, event.button)
            gs.meta["pad_binds"][act] = token
            gs.binding_action = None
            gs.save_meta()
            audio.play("hit", 0.3, category="ui", pitch_var=False)
            return True

    return False


# ── Click Routing ────────────────────────────────────────────────────────────
def handle_menu_click(mx, my):
    if gs.binding_action is not None:
        return

    if gs.state == "main_menu":
        if gs.menu_view == "main":
            if menu_btn(0, 6).collidepoint(mx, my):
                gs.start_iris_transition(start_new_run)
            elif menu_btn(1, 6).collidepoint(mx, my):
                def _enter_training():
                    gs.state = "training"
                    build_training_room()
                    audio.bgm("bgm_explore", audio.bgm_vol)
                gs.start_iris_transition(_enter_training)
            elif menu_btn(2, 6).collidepoint(mx, my): gs.menu_view = "codex"; gs.pad_menu_idx = 0
            elif menu_btn(3, 6).collidepoint(mx, my): gs.menu_view = "settings"; gs.pad_menu_idx = 0
            elif menu_btn(4, 6).collidepoint(mx, my): gs.menu_view = "controls"; gs.pad_menu_idx = 0
            elif menu_btn(5, 6).collidepoint(mx, my): gs.save_meta(); pygame.quit(); sys.exit()
        elif gs.menu_view == "settings":
            _handle_settings_click(mx, my, back_view="main", allow_slot_switch=True, reset_to_menu=False)
        elif gs.menu_view == "controls":
            _handle_controls_click(mx, my, back_view="main")
        elif gs.menu_view == "codex":
            _handle_codex_click(mx, my, back_view="main")

    elif gs.state == "paused":
        if gs.menu_view == "pause_main":
            if _pause_btn(0).collidepoint(mx, my): gs.state = gs.prev_state
            elif _pause_btn(1).collidepoint(mx, my): gs.menu_view = "inventory"; gs.pad_menu_idx = 0
            elif _pause_btn(2).collidepoint(mx, my): gs.menu_view = "codex"; gs.pad_menu_idx = 0
            elif _pause_btn(3).collidepoint(mx, my): gs.menu_view = "settings"; gs.pad_menu_idx = 0
            elif _pause_btn(4).collidepoint(mx, my): gs.menu_view = "controls"; gs.pad_menu_idx = 0
            elif _pause_btn(5).collidepoint(mx, my):
                gs.state, gs.menu_view = "main_menu", "main"
                gs.pad_menu_idx = 0
                audio.bgm("bgm_menu", audio.bgm_vol)
            elif _pause_btn(6).collidepoint(mx, my): gs.save_meta(); pygame.quit(); sys.exit()
        elif gs.menu_view == "codex":
            _handle_codex_click(mx, my, back_view="pause_main")
        elif gs.menu_view == "inventory":
            relic_rects, trinket_rect, back_rect = _inventory_layout()
            relics = gs.run.get("relics", [])
            for idx, r in enumerate(relic_rects):
                if idx < len(relics) and r.collidepoint(mx, my):
                    gs.inv_selected_relic = ("relic", relics[idx])
                    return
            if gs.player_trinket and trinket_rect.collidepoint(mx, my):
                gs.inv_selected_relic = ("trinket", gs.player_trinket)
                return
            if back_rect.collidepoint(mx, my):
                gs.menu_view = "pause_main"
                gs.pad_menu_idx = 0
        elif gs.menu_view == "merchant_shop":
            stock = gs.ensure_merchant_stock(gs.run.get("floor", 1))
            mrects = _merchant_rects(len(stock))
            for idx, r in enumerate(mrects["rows"]):
                if r.collidepoint(mx, my):
                    _buy_merchant_entry(stock[idx], blood_tithe=False)
                    return
            for idx, tr in enumerate(mrects["tithes"]):
                if stock[idx].get("blood_hp", 0) > 0 and tr.collidepoint(mx, my):
                    _buy_merchant_entry(stock[idx], blood_tithe=True)
                    return
            if mrects["reroll"].collidepoint(mx, my):
                _reroll_merchant_stock()
                return
            if mrects["leave"].collidepoint(mx, my):
                gs.state = gs.prev_state
                gs.menu_view = "pause_main"
        elif gs.menu_view == "sanctum_shop":
            frects = _forge_rects()
            for ti, tr in enumerate(frects["tabs"]):
                if tr.collidepoint(mx, my):
                    gs.forge_tab_idx = ti
                    gs.pad_menu_idx = 0
                    audio.play("hit", 0.15, category="ui", pitch_var=False)
                    return
            tab_id = FORGE_TABS[gs.forge_tab_idx % len(FORGE_TABS)][0]
            tab_items = [u for u in FORGE_UPGRADES if u["tab"] == tab_id]
            for idx, u in enumerate(tab_items[:5]):
                if frects["rows"][idx].collidepoint(mx, my):
                    gs.buy_forge_upgrade(u["id"])
                    return
            if frects["leave"].collidepoint(mx, my):
                gs.state = gs.prev_state if gs.prev_state in ("game", "sanctum", "training") else "sanctum"
                gs.menu_view = "pause_main"
        elif gs.menu_view == "shrine_vow":
            srects = _shrine_rects()
            for idx, r in enumerate(srects["cards"]):
                if idx < len(gs.shrine_vow_choices) and r.collidepoint(mx, my):
                    _apply_shrine_vow(gs.shrine_vow_choices[idx])
                    return
            if srects["leave"].collidepoint(mx, my):
                gs.active_shrine = None
                gs.state = gs.prev_state if gs.prev_state in ("game", "sanctum", "training") else "game"
                gs.menu_view = "pause_main"
        elif gs.menu_view == "talisman_select":
            for bi, tkey in enumerate(TALISMAN_DEFS.keys()):
                if pygame.Rect(90, 210 + bi * 86, 560, 68).collidepoint(mx, my):
                    if gs.equip_talisman(tkey):
                        audio.play("relic", 0.45)
                    return
            if pygame.Rect(90, 860, 220, 55).collidepoint(mx, my):
                gs.state = gs.prev_state
                gs.menu_view = "pause_main" if gs.state == "paused" else "main"
        elif gs.menu_view == "boss_rematch":
            rr = _rematch_rects()
            if rr["vaelor"].collidepoint(mx, my) and gs.meta.get("vaelor_defeated", 0) > 0:
                _launch_rematch("vaelor")
                return
            if rr["aetheria"].collidepoint(mx, my) and gs.meta.get("bosses_defeated", 0) > 0:
                _launch_rematch("aetheria")
                return
            if rr["back"].collidepoint(mx, my):
                gs.state = "sanctum"
                gs.menu_view = "pause_main"
        elif gs.menu_view == "ascensions":
            ar = _ascension_rects()
            for idx, ad in enumerate(ASCENSION_DEFS):
                if ar["rows"][idx].collidepoint(mx, my):
                    if gs.toggle_ascension(ad["id"]):
                        audio.play("vow", 0.55)
                    return
            if ar["back"].collidepoint(mx, my):
                gs.state = "sanctum"
                gs.menu_view = "pause_main"
        elif gs.menu_view == "settings":
            _handle_settings_click(mx, my, back_view="pause_main", allow_slot_switch=False, reset_to_menu=True)
        elif gs.menu_view == "controls":
            _handle_controls_click(mx, my, back_view="pause_main")


def _handle_codex_click(mx, my, back_view):
    cr = _codex_rects()
    for i, tr in enumerate(cr["tabs"]):
        if tr.collidepoint(mx, my):
            gs.codex_tab = _CODEX_TABS[i][0]
            gs.pad_menu_idx = 0
            audio.play("hit", 0.15, category="ui", pitch_var=False)
            return
    if cr["back"].collidepoint(mx, my):
        gs.menu_view = back_view
        gs.pad_menu_idx = 0


def _handle_settings_click(mx, my, back_view, allow_slot_switch, reset_to_menu):
    r = _settings_rects()
    if r["master_dec"].collidepoint(mx, my):
        audio.set_master_vol(audio.master_vol - 0.1); gs.meta["master_vol"] = audio.master_vol; gs.save_meta()
    elif r["master_inc"].collidepoint(mx, my):
        audio.set_master_vol(audio.master_vol + 0.1); gs.meta["master_vol"] = audio.master_vol; gs.save_meta()
    elif r["bgm_dec"].collidepoint(mx, my):
        audio.set_bgm_vol(audio.bgm_vol - 0.1); gs.meta["bgm_vol"] = audio.bgm_vol; gs.save_meta()
    elif r["bgm_inc"].collidepoint(mx, my):
        audio.set_bgm_vol(audio.bgm_vol + 0.1); gs.meta["bgm_vol"] = audio.bgm_vol; gs.save_meta()
    elif r["sfx_dec"].collidepoint(mx, my):
        audio.set_sfx_vol(audio.sfx_vol - 0.1); audio.play("slash", 0.5); gs.meta["sfx_vol"] = audio.sfx_vol; gs.save_meta()
    elif r["sfx_inc"].collidepoint(mx, my):
        audio.set_sfx_vol(audio.sfx_vol + 0.1); audio.play("slash", 0.5); gs.meta["sfx_vol"] = audio.sfx_vol; gs.save_meta()
    elif r["res_dec"].collidepoint(mx, my):
        gs.curr_res_idx = (gs.curr_res_idx - 1) % len(RESOLUTIONS)
    elif r["res_inc"].collidepoint(mx, my):
        gs.curr_res_idx = (gs.curr_res_idx + 1) % len(RESOLUTIONS)
    elif r["fullscreen"].collidepoint(mx, my):
        gs.is_fullscreen = not gs.is_fullscreen
    elif r["apply_video"].collidepoint(mx, my):
        _apply_video_settings()
    elif r["shake"].collidepoint(mx, my):
        gs.meta["screen_shake_level"] = (int(gs.meta.get("screen_shake_level", 2)) + 1) % 3
        gs.save_meta()
    elif r["rumble"].collidepoint(mx, my):
        gs.meta["rumble_enabled"] = not gs.meta.get("rumble_enabled", True)
        gs.save_meta()
        if gs.meta["rumble_enabled"]:
            rumble(0.3, 0.5, 80)
    elif r["timer"].collidepoint(mx, my):
        gs.meta["show_speedrun_timer"] = not gs.meta.get("show_speedrun_timer", False)
        gs.save_meta()
    elif r["assist_parry"].collidepoint(mx, my):
        gs.meta["assist_parry_bonus"] = not gs.meta.get("assist_parry_bonus", False)
        gs.save_meta()
    elif r["assist_dmg"].collidepoint(mx, my):
        gs.meta["assist_reduced_dmg"] = not gs.meta.get("assist_reduced_dmg", False)
        gs.save_meta()
    elif r["back"].collidepoint(mx, my):
        gs.menu_view = back_view; gs.pad_menu_idx = 0
    elif r["reset"].collidepoint(mx, my):
        gs.reset_meta()
        gs.menu_view = "main"
        if reset_to_menu:
            gs.state = "main_menu"
            audio.bgm("bgm_menu", audio.bgm_vol)
    elif allow_slot_switch:
        for idx, srect in enumerate(r["slots"]):
            if srect.collidepoint(mx, my):
                gs.switch_save_slot(idx)
                audio.set_master_vol(gs.meta.get("master_vol", 1.0))
                audio.set_bgm_vol(gs.meta.get("bgm_vol", 0.35))
                audio.set_sfx_vol(gs.meta.get("sfx_vol", 0.9))
                audio.play("relic", 0.6)
                break


def _handle_controls_click(mx, my, back_view):
    bind_list, cols, _title_y, start_y = _controls_layout()
    for idx, (act, _key_val) in enumerate(bind_list):
        cx = WIDTH // 2 - 390 + (idx % cols) * 420
        cy = start_y + (idx // cols) * 54
        if pygame.Rect(cx, cy, 360, 45).collidepoint(mx, my):
            gs.binding_action = act
            return
    if pygame.Rect(WIDTH // 2 - 240, HEIGHT - 90, 220, 55).collidepoint(mx, my):
        gs.menu_view = back_view
        gs.pad_menu_idx = 0
    elif pygame.Rect(WIDTH // 2 + 20, HEIGHT - 90, 220, 55).collidepoint(mx, my):
        gs.meta["binds"] = dict(META_DEFAULTS["binds"])
        gs.meta["pad_binds"] = dict(META_DEFAULTS["pad_binds"])
        gs.save_meta()
        audio.play("hit", 0.25, category="ui", pitch_var=False)


# ── Live Animated Sanctum Title Backdrop ─────────────────────────────────────
def _init_title_embers():
    if _TITLE_EMBERS:
        return
    rng = random.Random(77)
    for _ in range(52):
        _TITLE_EMBERS.append({
            "x": rng.uniform(0, WIDTH),
            "y": rng.uniform(80, GROUND_Y + 40),
            "vx": rng.uniform(-0.35, 0.45),
            "vy": rng.uniform(-0.95, -0.25),
            "r": rng.randint(2, 4),
            "ph": rng.uniform(0.0, math.pi * 2.0),
            "col": rng.choice([C_GOLD, C_ORANGE, C_RUNEGLOW, C_HOLY]),
        })


def _draw_title_cat(surf, x, y, is_champa, phase):
    """Scaled-up lounging Sanctum cat (Champa / Pepper) on the live Title Screen."""
    breathe = int(round(math.sin(phase) * 1.6))
    col = (240, 130, 20) if is_champa else (44, 40, 58)
    eye_col = (255, 175, 30) if is_champa else (175, 85, 255)
    d = 1 if is_champa else -1
    cat_img = assets.CAT_CHAMPA_IMG if is_champa else assets.CAT_PEPPER_IMG
    sh = pygame.Surface((84, 18), pygame.SRCALPHA)
    pygame.draw.ellipse(sh, (4, 2, 10, 145), (0, 0, 84, 18))
    surf.blit(sh, (x - 42, y - 9))
    glow(surf, C_ORANGE if is_champa else C_PURPLE, x, y - 28, 78, 30)
    lbl_y = y - 62
    if cat_img:
        scale_h = 74
        nw = max(1, int(round(cat_img.get_width() * (scale_h / max(1, cat_img.get_height())))))
        big = pygame.transform.scale(cat_img, (nw, scale_h))
        ci = big if is_champa else pygame.transform.flip(big, True, False)
        surf.blit(ci, (x - ci.get_width() // 2, y - ci.get_height()))
        lbl_y = y - ci.get_height() - 22
    else:
        pygame.draw.ellipse(surf, col, (x - 28, y - 28 - breathe, 56, 28 + breathe))
        hx, hy = x + d * 18, y - 32
        pygame.draw.circle(surf, col, (hx, hy), 15)
        pygame.draw.polygon(surf, col, [(hx - 12, hy - 6), (hx - 5, hy - 22), (hx - 2, hy - 9)])
        pygame.draw.polygon(surf, col, [(hx + 2, hy - 9), (hx + 5, hy - 22), (hx + 12, hy - 6)])
        if math.sin(phase * 0.35 + (0.0 if is_champa else 2.2)) > -0.88:
            pygame.draw.circle(surf, eye_col, (hx + d * 3, hy - 2), 3)
            pygame.draw.circle(surf, eye_col, (hx + d * 9, hy - 2), 3)
        sway = math.sin(phase * 1.3) * 8
        tx = x - d * 24
        pygame.draw.line(surf, col, (tx, y - 12), (tx - d * 18, y - 24 + int(sway)), 4)
        lbl_y = y - 72
    lbl = assets.F_SM.render("Champa" if is_champa else "Pepper", True, col if is_champa else C_SILVER)
    surf.blit(lbl, (x - lbl.get_width() // 2, lbl_y))


def _draw_menu_bg(surf, dt_mult=1.0):
    _init_title_embers()
    gs.menu_cam_x += 0.28 * dt_mult
    draw_bg(surf, gs.menu_cam_x * 0.16)
    draw_mg(surf, gs.menu_cam_x * 0.36)

    # Live Sanctum flagstones & ambient dawn/twilight wash
    won_before = gs.meta.get("bosses_defeated", 0) > 0
    biome_id = "sanctum_dawn" if won_before else "outer_keep"
    ftile = assets.get_floor_tile(biome_id)
    tw, th = ftile.get_width(), ftile.get_height()
    floor_y = GROUND_Y + 70
    for ix in range(-1, int(WIDTH / tw) + 2):
        surf.blit(ftile, (ix * tw, floor_y))
    if floor_y + th < HEIGHT:
        pygame.draw.rect(surf, (14, 10, 22), (0, floor_y + th, WIDTH, HEIGHT - (floor_y + th)))

    # Glowing Sanctum torches flanking the menu
    ticks = pygame.time.get_ticks() * 0.004
    for tx in (310, 1610):
        flk = 0.8 + 0.2 * math.sin(ticks * 1.8 + tx)
        glow(surf, C_GOLD if won_before else C_RUNEGLOW, tx, floor_y - 68, int(130 * flk), 46)
        pygame.draw.rect(surf, C_STONE2, (tx - 5, floor_y - 60, 10, 60), border_radius=2)
        pygame.draw.polygon(surf, C_GOLD if won_before else C_RUNEGLOW, [(tx - 9, floor_y - 60), (tx, floor_y - 84 - int(4 * flk)), (tx + 9, floor_y - 60)])
        pygame.draw.circle(surf, C_WHITE, (tx, floor_y - 68), 4)

    # Lounging Champa & Pepper on the Sanctum floor
    _draw_title_cat(surf, 430, floor_y, is_champa=True, phase=ticks)
    _draw_title_cat(surf, 1490, floor_y, is_champa=False, phase=ticks + 1.5)

    # Drifting Sanctum embers
    for em in _TITLE_EMBERS:
        em["ph"] += 0.05 * dt_mult
        em["x"] = (em["x"] + (em["vx"] + math.sin(em["ph"]) * 0.25) * dt_mult) % WIDTH
        em["y"] += em["vy"] * dt_mult
        if em["y"] < 40:
            em["y"] = float(floor_y + 10)
            em["x"] = random.uniform(40, WIDTH - 40)
        pygame.draw.circle(surf, em["col"], (int(em["x"]), int(em["y"])), em["r"])

    # Subtle obsidian vignette so menu typography pops cleanly
    ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    ov.fill((8, 5, 16, 118 if gs.state == "main_menu" and gs.menu_view == "main" else 178))
    surf.blit(ov, (0, 0))
    ver = assets.F_TINY.render(VERSION, True, C_TARNISH)
    surf.blit(ver, (WIDTH - ver.get_width() - 14, HEIGHT - ver.get_height() - 10))


# ── Main Menu & Pause Dispatcher ─────────────────────────────────────────────
def draw_menus(surf, dt_mult):
    if (gs.using_gamepad or has_controller()) and gs.binding_action is None:
        handle_gamepad_menu_nav(dt_mult)
        tab_d = get_pad_tab_delta()
        if tab_d != 0:
            if gs.menu_view == "sanctum_shop":
                gs.forge_tab_idx = (gs.forge_tab_idx + tab_d) % len(FORGE_TABS)
                gs.pad_menu_idx = 0
                audio.play("hit", 0.15, category="ui", pitch_var=False)
            elif gs.menu_view == "codex":
                cur_i = next((i for i, t in enumerate(_CODEX_TABS) if t[0] == gs.codex_tab), 0)
                gs.codex_tab = _CODEX_TABS[(cur_i + tab_d) % len(_CODEX_TABS)][0]
                gs.pad_menu_idx = 0
                audio.play("hit", 0.15, category="ui", pitch_var=False)

    _draw_menu_bg(surf, dt_mult)

    if gs.state == "main_menu":
        if gs.menu_view == "main":
            # Ornate Solar Eclipse crest behind the title
            ex, ey = WIDTH // 2, 198
            glow(surf, C_GOLD, ex, ey, 160, 42)
            pygame.draw.circle(surf, C_TARNISH, (ex, ey), 64, 3)
            pygame.draw.circle(surf, C_GOLD, (ex, ey), 58, 2)
            pygame.draw.circle(surf, (8, 5, 16), (ex, ey), 54)
            draw_text(surf, "ECLIPSE OF THE ORDER", assets.F_TITLE, C_PARCH, WIDTH // 2, 162, center=True)
            draw_text(surf, "— THE DEFINITIVE CUT —", assets.F_SM, C_TARNISH, WIDTH // 2, 256, center=True)

            for i, (lbl, col) in enumerate([
                ("NEW RUN", C_GOLD),
                ("TRAINING GROUNDS", C_ORANGE),
                ("CODEX & FEATS", C_PARCH),
                ("SETTINGS", C_SILVER),
                ("KEYBINDS", C_CYAN),
                ("QUIT", C_CRIMSON),
            ]):
                draw_btn(surf, lbl, assets.F_MED, col, menu_btn(i, 6), gs)

            slot_i = int(gs.meta.get("save_slot", 0)) + 1
            best_g = gs.meta.get("best_grade", "") or "—"
            feats_n = len(gs.meta.get("feats_unlocked", []))
            slot_txt = f"SLOT {slot_i}  •  ✦ {gs.meta['divine_essence']} ESSENCE  •  BOSSES {gs.meta['bosses_defeated']}  •  FEATS {feats_n}/{len(ORDER_FEATS)}  •  BEST {best_g}"
            draw_text(surf, slot_txt, assets.F_TINY, C_PARCH2, 24, HEIGHT - 32)
        elif gs.menu_view == "settings":
            _draw_settings_view(surf, "RESET SLOT", allow_slot_switch=True)
        elif gs.menu_view == "controls":
            _draw_controls_view(surf)
        elif gs.menu_view == "codex":
            _draw_codex_view(surf)

    elif gs.state == "paused":
        if gs.menu_view == "pause_main":
            draw_gothic_frame(surf, pygame.Rect(WIDTH // 2 - 220, HEIGHT // 2 - 280, 440, 560), bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=C_GOLD, radius=10)
            draw_text(surf, "PAUSED", assets.F_BIG, C_PARCH, WIDTH // 2, HEIGHT // 2 - 252, center=True)
            for i, (lbl, col) in enumerate([
                ("RESUME", C_GOLD),
                ("RELIQUARY", C_PARCH),
                ("CODEX & FEATS", C_CYAN),
                ("SETTINGS", C_SILVER),
                ("KEYBINDS", C_RUNEGLOW),
                ("MAIN MENU", C_ORANGE),
                ("QUIT", C_CRIMSON),
            ]):
                draw_btn(surf, lbl, assets.F_MED, col, _pause_btn(i), gs)
        elif gs.menu_view == "codex":
            _draw_codex_view(surf)
        elif gs.menu_view == "inventory":
            _draw_inventory(surf)
        elif gs.menu_view == "talisman_select":
            _draw_talisman_select(surf)
        elif gs.menu_view == "merchant_shop":
            _draw_merchant_shop(surf)
        elif gs.menu_view == "sanctum_shop":
            _draw_sanctum_shop(surf)
        elif gs.menu_view == "shrine_vow":
            _draw_shrine_vow(surf)
        elif gs.menu_view == "boss_rematch":
            _draw_boss_rematch(surf)
        elif gs.menu_view == "ascensions":
            _draw_ascensions(surf)
        elif gs.menu_view == "settings":
            _draw_settings_view(surf, "RESET & QUIT", allow_slot_switch=False)
        elif gs.menu_view == "controls":
            _draw_controls_view(surf)


# ── Settings & Save Slots ────────────────────────────────────────────────────
def _draw_settings_view(surf, reset_lbl, allow_slot_switch=True):
    r = _settings_rects()
    draw_gothic_frame(surf, r["panel"], bg_col=(11, 8, 19, 235), border_col=C_TARNISH, accent_col=C_GOLD, radius=10)
    draw_text(surf, "— SETTINGS —", assets.F_BIG, C_PARCH, WIDTH // 2, 126, center=True)

    pygame.draw.line(surf, C_BRONZE, (945, 205), (945, 845), 1)

    lx = 240
    draw_text(surf, "AUDIO & VIDEO", assets.F_MED, C_GOLD, lx, 205)

    for label, dec_k, inc_k, val, col, y_lbl, y_bar in (
        ("MASTER VOLUME", "master_dec", "master_inc", audio.master_vol, C_GOLD,     236, 274),
        ("MUSIC VOLUME",  "bgm_dec",    "bgm_inc",    audio.bgm_vol,    C_CYAN,     331, 369),
        ("SFX VOLUME",    "sfx_dec",    "sfx_inc",    audio.sfx_vol,    C_RUNEGLOW, 426, 464),
    ):
        draw_text(surf, f"{label}: {int(round(val * 100))}%", assets.F_SM, C_PARCH, lx + 68, y_lbl)
        draw_btn(surf, "<", assets.F_MED, col, r[dec_k], gs)
        draw_bladed_bar(surf, lx + 68, y_bar, 464, 16, val, col, bg_col=(20, 14, 30), border_col=C_STONE2, notch=10)
        draw_btn(surf, ">", assets.F_MED, col, r[inc_k], gs)

    draw_text(surf, "RESOLUTION", assets.F_SM, C_PARCH, lx + 68, 540)
    draw_btn(surf, "<", assets.F_MED, C_CYAN, r["res_dec"], gs)
    rw, rh = RESOLUTIONS[gs.curr_res_idx]
    draw_text(surf, f"{rw} x {rh}", assets.F_MED, C_WHITE, lx + 300, 570, center=True)
    draw_btn(surf, ">", assets.F_MED, C_CYAN, r["res_inc"], gs)

    fscol = C_CYAN if gs.is_fullscreen else C_GREY
    draw_btn(surf, f"FULLSCREEN: {'ON' if gs.is_fullscreen else 'OFF'}", assets.F_SM, fscol, r["fullscreen"], gs)
    draw_btn(surf, "APPLY VIDEO", assets.F_SM, C_GOLD, r["apply_video"], gs)
    draw_text(surf, "Click APPLY VIDEO to confirm resolution or fullscreen changes.", assets.F_TINY, C_STONE2, lx, 706)

    rx = 1000
    draw_text(surf, "GAMEPLAY & ASSISTS", assets.F_MED, C_GOLD, rx, 205)

    shake_names = {0: "OFF", 1: "LOW", 2: "HIGH"}
    shake_lvl = int(gs.meta.get("screen_shake_level", 2))
    shake_col = C_GREY if shake_lvl == 0 else (C_CYAN if shake_lvl == 1 else C_GOLD)
    draw_btn(surf, f"SCREEN SHAKE: {shake_names.get(shake_lvl, 'HIGH')}", assets.F_SM, shake_col, r["shake"], gs)

    r_on = gs.meta.get("rumble_enabled", True)
    draw_btn(surf, f"RUMBLE: {'ON' if r_on else 'OFF'}", assets.F_SM, C_RUNEGLOW if r_on else C_GREY, r["rumble"], gs)

    t_on = gs.meta.get("show_speedrun_timer", False)
    draw_btn(surf, f"SPEEDRUN TIMER: {'ON' if t_on else 'OFF'}", assets.F_SM, C_GOLD if t_on else C_GREY, r["timer"], gs)

    draw_text(surf, "ASSIST MODE (DISABLES S+ / S++ RANKS WHILE ACTIVE)", assets.F_TINY, C_ORANGE, rx, 405)
    ap_on = gs.meta.get("assist_parry_bonus", False)
    ad_on = gs.meta.get("assist_reduced_dmg", False)
    draw_btn(surf, f"+20% PARRY: {'ON' if ap_on else 'OFF'}", assets.F_SM, C_PLAGUE if ap_on else C_GREY, r["assist_parry"], gs)
    draw_btn(surf, f"-25% DMG TAKEN: {'ON' if ad_on else 'OFF'}", assets.F_SM, C_PLAGUE if ad_on else C_GREY, r["assist_dmg"], gs)

    draw_text(
        surf,
        "SAVE SLOTS" if allow_slot_switch else "SAVE SLOTS (RETURN TO MAIN MENU TO SWITCH)",
        assets.F_SM,
        C_PARCH if allow_slot_switch else C_GREY,
        rx,
        560,
    )
    active_slot = int(gs.meta.get("save_slot", 0))
    mx, my = gs.get_mouse_pos()
    for i, srect in enumerate(r["slots"]):
        info = gs.get_save_slot_summary(i)
        is_cur = (i == active_slot)
        hov = allow_slot_switch and srect.collidepoint(mx, my)
        b_col = C_GOLD if is_cur else (C_CYAN if hov else C_STONE2)
        draw_gothic_frame(surf, srect, bg_col=(20, 14, 32, 224) if is_cur else (13, 9, 22, 195), border_col=b_col, accent_col=b_col, radius=6, filigree=False)
        hdr = f"SLOT {i + 1}" + (" ★" if is_cur else "")
        draw_text(surf, hdr, assets.F_SM, C_GOLD if is_cur else C_WHITE, srect.x + 14, srect.y + 10)
        if info["exists"]:
            draw_text(surf, f"✦ {info['essence']} ESSENCE", assets.F_TINY, C_CYAN, srect.x + 14, srect.y + 38)
            draw_text(surf, f"BOSSES: {info['bosses']}  •  FEATS: {info.get('feats', 0)}", assets.F_TINY, C_PARCH2, srect.x + 14, srect.y + 62)
            draw_text(surf, f"RUNS: {info['runs']}  •  BEST: {info['grade']}", assets.F_TINY, C_SILVER, srect.x + 14, srect.y + 86)
        else:
            draw_text(surf, "EMPTY SLOT", assets.F_TINY, C_GREY, srect.x + 14, srect.y + 54)

    draw_btn(surf, "◄ BACK", assets.F_MED, C_GREY, r["back"], gs)
    draw_btn(surf, reset_lbl, assets.F_SM, C_CRIMSON, r["reset"], gs)


# ── Keybinds ─────────────────────────────────────────────────────────────────
def _draw_controls_view(surf):
    bind_list, cols, title_y, start_y = _controls_layout()
    draw_text(surf, "— KEYBINDS —", assets.F_BIG, C_GOLD, WIDTH // 2, title_y, center=True)
    draw_text(
        surf,
        "Click any action to rebind (Keyboard, Mouse 1-5, or Gamepad)  •  ESC to cancel",
        assets.F_SM,
        C_PARCH2,
        WIDTH // 2,
        title_y + 56,
        center=True,
    )
    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"
    for idx, (act, key_val) in enumerate(bind_list):
        col_x = WIDTH // 2 - 390 + (idx % cols) * 420
        row_y = start_y + (idx // cols) * 54
        label = ACTION_LABELS.get(act, act.upper())
        key_name = format_bind_name(key_val)
        pad_raw = gs.meta.get("pad_binds", {}).get(act)
        pad_token = normalize_pad_bind(pad_raw) if pad_raw is not None else None
        pad_lbl = PAD_BIND_LABELS.get(pad_token, pad_token) if pad_token else None
        pad_str = f" / {pad_lbl}" if pad_lbl else ""

        r = pygame.Rect(col_x, row_y, 360, 45)
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        rect_idx = gs.current_menu_rects.index(r)
        is_hovered = r.collidepoint(mx, my) or (
            pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
        )
        is_active = gs.binding_action == act
        if is_action_pressed("interact") and is_hovered and gs.pad_menu_cooldown <= 0 and gs.binding_action is None:
            gs.binding_action = act
            gs.pad_menu_cooldown = 20.0

        border_col = C_GOLD if is_active else (C_RUNEGLOW if is_hovered else C_STONE2)
        bg_col = (42, 30, 6, 225) if is_active else ((20, 14, 34, 215) if is_hovered else (11, 8, 19, 200))
        draw_gothic_frame(surf, r, bg_col=bg_col, border_col=border_col, accent_col=border_col, radius=5, filigree=False)
        draw_text(surf, label, assets.F_SM, C_PARCH if not is_active else C_GOLD, col_x + 14, row_y + 11)
        bind_text = "[PRESS INPUT...]" if is_active else f"[{key_name}{pad_str}]"
        key_surf = assets.F_TINY.render(bind_text, True, C_GOLD if is_active else C_CYAN)
        surf.blit(key_surf, (col_x + 360 - key_surf.get_width() - 12, row_y + 13))

    draw_btn(surf, "◄ BACK", assets.F_MED, C_GREY, pygame.Rect(WIDTH // 2 - 240, HEIGHT - 90, 220, 55), gs)
    draw_btn(surf, "RESET DEFAULTS", assets.F_SM, C_CRIMSON, pygame.Rect(WIDTH // 2 + 20, HEIGHT - 90, 220, 55), gs)


# ── 4-Tab Sanctum Codex (Controls, Bestiary, Lore, 18 Order Feats) ───────────
def _draw_codex_view(surf):
    cr = _codex_rects()
    panel = pygame.Rect(140, 82, 1640, 895)
    draw_gothic_frame(surf, panel, bg_col=(11, 8, 19, 236), border_col=C_TARNISH, accent_col=C_GOLD, radius=10)
    draw_text(surf, "— SANCTUM CODEX —", assets.F_BIG, C_PARCH, WIDTH // 2, 92, center=True)

    for i, (tid, lbl, col) in enumerate(_CODEX_TABS):
        active = (gs.codex_tab == tid)
        draw_btn(surf, f"✦ {lbl}" if active else lbl, assets.F_SM, C_GOLD if active else col, cr["tabs"][i], gs, hover_color=C_WHITE)

    body_y = 225
    if gs.codex_tab == "controls":
        for i, (lbl, desc, col) in enumerate(CODEX_ENTRIES):
            cx = 210 + (i // 6) * 760
            ry = body_y + (i % 6) * 104
            card = pygame.Rect(cx, ry, 710, 88)
            draw_gothic_frame(surf, card, bg_col=(16, 12, 26, 200), border_col=C_STONE2, accent_col=col, radius=6, filigree=False)
            draw_text(surf, lbl, assets.F_SM, col, card.x + 18, card.y + 14)
            draw_text_wrapped(surf, desc, assets.F_TINY, C_SILVER, card.x + 18, card.y + 44, 670, center=False)

    elif gs.codex_tab == "bestiary":
        kills = gs.meta.get("bestiary_kills", {})
        for i, entry in enumerate(BESTIARY_DEFS):
            cx = 210 + (i // 4) * 760
            ry = body_y + (i % 4) * 162
            kcount = int(kills.get(entry["id"], 0))
            seen = kcount > 0
            card = pygame.Rect(cx, ry, 710, 144)
            bcol = C_GOLD if entry["id"] in ("vaelor", "aetheria") else (C_TARNISH if seen else C_STONE)
            draw_gothic_frame(surf, card, bg_col=(16, 12, 26, 210), border_col=bcol, accent_col=bcol, radius=6, filigree=False)
            title = f"{entry['name'].upper()}   [{entry['floor']}]"
            draw_text(surf, title, assets.F_SM, C_GOLD if entry["id"] in ("vaelor", "aetheria") else (C_PARCH if seen else C_GREY), card.x + 20, card.y + 16)
            k_lbl = f"SLAIN: {kcount}" if seen else "UNENCOUNTERED"
            draw_text(surf, k_lbl, assets.F_TINY, C_CYAN if seen else C_GREY, card.right - 165, card.y + 18)
            desc_txt = entry["desc"] if seen else "Slay this foe in the Order's halls to record its dossier."
            draw_text_wrapped(surf, desc_txt, assets.F_TINY, C_WHITE if seen else C_GREY, card.x + 20, card.y + 54, 665, center=False)

    elif gs.codex_tab == "lore":
        disc = set(gs.meta.get("lore_discovered", []))
        all_frags = list(LORE_FRAGMENTS_BY_ID.values())
        draw_text(surf, f"MONOLITH INSCRIPTIONS DISCOVERED: {len(disc)} / {len(all_frags)}", assets.F_SM, C_CYAN, WIDTH // 2, 212, center=True)
        for i, frag in enumerate(all_frags[:8]):
            cx = 210 + (i // 4) * 760
            ry = 250 + (i % 4) * 154
            unlocked = frag["id"] in disc
            card = pygame.Rect(cx, ry, 710, 138)
            draw_gothic_frame(surf, card, bg_col=(15, 12, 26, 205), border_col=C_CYAN if unlocked else C_STONE, accent_col=C_CYAN if unlocked else C_STONE2, radius=6, filigree=False)
            draw_text(surf, frag["title"] if unlocked else "UNDISCOVERED INSCRIPTION", assets.F_SM, C_CYAN if unlocked else C_GREY, card.x + 20, card.y + 14)
            txt = " ".join(frag["lines"]) if unlocked else "Inspect glowing Order Monoliths across Floors 1-4 to uncover this memory."
            draw_text_wrapped(surf, txt, assets.F_TINY, C_PARCH if unlocked else C_GREY, card.x + 20, card.y + 46, 670, center=False)

    elif gs.codex_tab == "feats":
        unlocked = set(gs.meta.get("feats_unlocked", []))
        draw_text(surf, f"ORDER FEATS UNLOCKED: {len(unlocked)} / {len(ORDER_FEATS)}", assets.F_SM, C_GOLD, WIDTH // 2, 210, center=True)
        for i, feat in enumerate(ORDER_FEATS):
            col_i = i % 3
            row_i = i // 3
            fx = 195 + col_i * 518
            fy = 248 + row_i * 104
            got = feat["id"] in unlocked
            card = pygame.Rect(fx, fy, 496, 90)
            bcol = feat["color"] if got else C_STONE
            draw_gothic_frame(surf, card, bg_col=(20, 14, 32, 215) if got else (12, 9, 20, 175), border_col=bcol, accent_col=bcol, radius=6, filigree=False)
            badge_r = pygame.Rect(card.x + 14, card.y + 18, 52, 52)
            pygame.draw.rect(surf, (18, 12, 28), badge_r, border_radius=6)
            pygame.draw.rect(surf, bcol, badge_r, 2, border_radius=6)
            ic = assets.F_MED.render(feat["icon"] if got else "?", True, bcol if got else C_GREY)
            surf.blit(ic, (badge_r.centerx - ic.get_width() // 2, badge_r.centery - ic.get_height() // 2))
            draw_text(surf, feat["name"] if got else "LOCKED FEAT", assets.F_SM, feat["color"] if got else C_GREY, card.x + 80, card.y + 16)
            draw_text_wrapped(surf, feat["desc"], assets.F_TINY, C_WHITE if got else C_STONE2, card.x + 80, card.y + 44, 400, center=False)

    draw_btn(surf, "◄ BACK", assets.F_MED, C_GREY, cr["back"], gs)


# ── Reliquary & Live Build Sheet (Inventory) ─────────────────────────────────
def _draw_inventory(surf):
    draw_text(surf, "— RELIQUARY & BUILD SHEET —", assets.F_BIG, C_PARCH, WIDTH // 2, 42, center=True)
    relic_rects, trinket_rect, back_rect = _inventory_layout()
    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"

    stats_rect = pygame.Rect(70, 118, 830, 275)
    draw_gothic_frame(surf, stats_rect, bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=C_GOLD, radius=8)
    draw_text(surf, "COMBAT ATTRIBUTES", assets.F_SM, C_GOLD, 96, 138)
    if gs.player:
        cur_v, max_v, pct_v = _get_vessel_counts()
        eff_atk = int(round((3 + gs.run_atk_bonus()) * gs.run_dmg_mult()))
        parry_fr = int(round(gs.meta.get("upg_parry_window", 14) + gs.run_parry_window_bonus()))
        posture_pct = int(round(gs.run_posture_mult() * 100))
        vessel_pct = int(round(gs.run_vessel_charge_mult() * 100))
        ess_pct = int(round(gs.run_essence_mult() * 100))
        crit_pct = int(round(gs.forge_crit_chance() * 100))

        left_rows = [
            (f"VITALITY:  {int(gs.player.hp)} / {int(gs.player.max_hp)} HP", C_RED),
            (f"MANA:      {int(gs.player.mana)} / {int(gs.player.max_mana)}", C_CYAN),
            (f"VESSEL:    {cur_v}/{max_v} CHARGES  (SOLAR {int(pct_v)}%)", C_GOLD),
            (f"ESSENCE:   ✦ {gs.meta['divine_essence']}   (GAIN {ess_pct}%)", C_CYAN),
            (f"FL {gs.run['floor']}/5  •  KILLS {gs.run['kills']}  •  EX {gs.run.get('deathblows_this_run', 0)}", C_SILVER),
        ]
        right_rows = [
            (f"BASE STRIKE:   {eff_atk} DMG  (×{gs.run_dmg_mult():.2f})", C_ORANGE),
            (f"CRIT CHANCE:   {crit_pct}%  (+50% DMG)", C_YELLOW),
            (f"POSTURE DMG:   {posture_pct}%", C_GOLD),
            (f"PARRY WINDOW:  {parry_fr} FRAMES", C_WHITE),
            (f"SOLAR GAIN:    {vessel_pct}%", C_GOLD),
        ]
        for i, (txt, col) in enumerate(left_rows):
            draw_text(surf, txt, assets.F_SM, col, 96, 174 + i * 39)
        for i, (txt, col) in enumerate(right_rows):
            draw_text(surf, txt, assets.F_SM, col, 515, 174 + i * 39)

    relics = gs.run.get("relics", [])
    draw_text(surf, f"RELICS ({len(relics)}/{gs.meta['upg_relic_slots']})", assets.F_MED, C_GOLD, 70, 405)
    hovered_entry = None
    for idx, r in enumerate(relic_rects):
        if idx < len(relics):
            rid = relics[idx]
            rd = RELIC_DEFS[rid]
            if r not in gs.current_menu_rects:
                gs.current_menu_rects.append(r)
            rect_idx = gs.current_menu_rects.index(r)
            hov = r.collidepoint(mx, my) or (
                pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
            )
            sel = (gs.inv_selected_relic == ("relic", rid))
            rar_col = RARITY_COLORS.get(rd.get("rarity", "common"), rd["color"])
            bcol = C_WHITE if (hov or sel) else rar_col
            draw_gothic_frame(surf, r, bg_col=(24, 16, 38, 225) if (hov or sel) else (13, 9, 22, 205), border_col=bcol, accent_col=rd["color"], radius=8, filigree=False)
            ic = assets.get_relic_icon(rid, size=62, framed=False)
            surf.blit(ic, (r.centerx - ic.get_width() // 2, r.centery - ic.get_height() // 2))
            if hov:
                hovered_entry = ("relic", rid)
        else:
            locked = idx >= gs.meta["upg_relic_slots"]
            pygame.draw.rect(surf, (13, 9, 20), r, border_radius=8)
            pygame.draw.rect(surf, (38, 32, 48) if locked else C_STONE2, r, 2, border_radius=8)
            draw_text(surf, "LOCKED" if locked else "EMPTY", assets.F_TINY, (52, 46, 62) if locked else C_GREY, r.centerx, r.centery - 8, center=True)

    draw_text(surf, "TRINKET", assets.F_MED, C_CYAN, 70, trinket_rect.y - 34)
    if gs.player_trinket:
        tid = gs.player_trinket
        td = TRINKET_DEFS[tid]
        if trinket_rect not in gs.current_menu_rects:
            gs.current_menu_rects.append(trinket_rect)
        hov_t = trinket_rect.collidepoint(mx, my)
        draw_gothic_frame(surf, trinket_rect, bg_col=(18, 16, 30, 224), border_col=C_WHITE if hov_t else td["color"], accent_col=td["color"], radius=8, filigree=False)
        surf.blit(assets.get_trinket_icon(tid, size=50, framed=True), (trinket_rect.x + 12, trinket_rect.y + 10))
        draw_text(surf, td["name"].upper(), assets.F_SM, td["color"], trinket_rect.x + 76, trinket_rect.y + 12)
        draw_text(surf, td["desc"], assets.F_TINY, C_WHITE, trinket_rect.x + 76, trinket_rect.y + 38)
        if hov_t:
            hovered_entry = ("trinket", tid)
    else:
        draw_gothic_frame(surf, trinket_rect, bg_col=(13, 9, 20, 175), border_col=C_STONE, accent_col=C_STONE2, radius=8, filigree=False)
        draw_text(surf, "No Trinket Equipped", assets.F_SM, C_GREY, trinket_rect.x + 22, trinket_rect.y + 22)

    draw_btn(surf, "◄ BACK", assets.F_MED, C_GREY, back_rect, gs)

    insp_rect = pygame.Rect(960, 118, 890, 452)
    draw_gothic_frame(surf, insp_rect, bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=C_PARCH2, radius=8)
    inspect_target = hovered_entry or gs.inv_selected_relic
    if inspect_target is None and relics:
        inspect_target = ("relic", relics[0])

    if inspect_target:
        kind, iid = inspect_target
        d = RELIC_DEFS.get(iid) if kind == "relic" else TRINKET_DEFS.get(iid)
        if d:
            icon = assets.get_relic_icon(iid, size=92, framed=True) if kind == "relic" else assets.get_trinket_icon(iid, size=92, framed=True)
            surf.blit(icon, (insp_rect.x + 28, insp_rect.y + 28))
            rar = d.get("rarity", "common").upper()
            tag = d.get("tag", kind.upper())
            draw_text(surf, f"[{rar} • {tag}]", assets.F_TINY, RARITY_COLORS.get(d.get("rarity", "common"), d["color"]), insp_rect.x + 140, insp_rect.y + 28)
            draw_text(surf, d["name"].upper(), assets.F_BIG, d["color"], insp_rect.x + 140, insp_rect.y + 50)
            draw_text_wrapped(surf, d["desc"], assets.F_MED, C_WHITE, insp_rect.x + 30, insp_rect.y + 146, 825, center=False)
            if "lore" in d:
                draw_text_wrapped(surf, f'"{d["lore"]}"', assets.F_SM, C_PARCH2, insp_rect.x + 30, insp_rect.y + 215, 825, center=False)

            if kind == "relic":
                syn_y = insp_rect.y + 310
                for sid, sd in SYNERGY_DEFS.items():
                    if iid in sd["relics"]:
                        partner = sd["relics"][1] if sd["relics"][0] == iid else sd["relics"][0]
                        active = sid in gs.run.get("synergies_active", [])
                        p_name = RELIC_DEFS[partner]["name"]
                        st_lbl = f"★ ACTIVE SYNERGY: {sd['name'].upper()}" if active else f"SYNERGY WITH {p_name.upper()}: {sd['name'].upper()}"
                        draw_text(surf, st_lbl, assets.F_SM, sd["color"] if active else C_GREY, insp_rect.x + 30, syn_y)
                        draw_text(surf, sd["desc"], assets.F_TINY, C_WHITE if active else C_STONE2, insp_rect.x + 30, syn_y + 26)
                        syn_y += 58
    else:
        draw_text(surf, "Hover or click any Relic or Trinket to inspect it.", assets.F_MED, C_GREY, insp_rect.centerx, insp_rect.centery - 12, center=True)

    syn_box = pygame.Rect(960, 595, 890, 395)
    draw_gothic_frame(surf, syn_box, bg_col=(11, 8, 19, 224), border_col=C_STONE2, accent_col=C_RUNEGLOW, radius=8)
    draw_text(surf, "ACTIVE SYNERGIES", assets.F_SM, C_GOLD, syn_box.x + 28, syn_box.y + 22)
    syns = gs.run.get("synergies_active", [])
    if not syns:
        draw_text(surf, "None active yet — pair matching Relics to unlock Synergies.", assets.F_TINY, C_GREY, syn_box.x + 28, syn_box.y + 56)
    else:
        for i, sid in enumerate(syns[:4]):
            sd = SYNERGY_DEFS[sid]
            draw_text(surf, f"★ {sd['name'].upper()} — {sd['desc']}", assets.F_TINY, sd["color"], syn_box.x + 28, syn_box.y + 56 + i * 28)

    tali_top = syn_box.y + 188
    pygame.draw.line(surf, C_BRONZE, (syn_box.x + 24, tali_top - 12), (syn_box.right - 24, tali_top - 12), 1)
    draw_text(surf, "EQUIPPED TALISMANS", assets.F_SM, C_PURPLE, syn_box.x + 28, tali_top)
    if not gs.active_talismans:
        draw_text(surf, "No Talismans equipped — visit the Talisman Stone in the Sanctum.", assets.F_TINY, C_GREY, syn_box.x + 28, tali_top + 34)
    else:
        for i, tkey in enumerate(gs.active_talismans):
            td = TALISMAN_DEFS[tkey]
            draw_text(surf, f"{td['icon']} {td['name']}", assets.F_SM, td["color"], syn_box.x + 28, tali_top + 34 + i * 74)
            draw_text_wrapped(surf, td["desc"], assets.F_TINY, C_SILVER, syn_box.x + 42, tali_top + 60 + i * 74, 815, center=False)


# ── The Inevitable's 4-Tab, 20-Upgrade Forge ─────────────────────────────────
def _draw_sanctum_shop(surf):
    frects = _forge_rects()
    draw_text(surf, "— THE INEVITABLE'S FORGE —", assets.F_BIG, C_RUNEGLOW, 505, 58, center=True)
    draw_text(
        surf,
        f"DIVINE ESSENCE: ✦ {gs.meta['divine_essence']}   •   [LB / RB] SWITCH DISCIPLINE",
        assets.F_SM,
        C_GOLD,
        505,
        128,
        center=True,
    )

    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"

    # 4 Discipline Tabs
    for ti, (tid, tlbl, tcol) in enumerate(FORGE_TABS):
        active = (ti == (gs.forge_tab_idx % len(FORGE_TABS)))
        inv = gs.forge_tab_invested(tid)
        draw_btn(
            surf,
            f"{tlbl} ({inv})",
            assets.F_SM,
            C_GOLD if active else tcol,
            frects["tabs"][ti],
            gs,
            hover_color=C_WHITE,
        )

    tab_id, tab_lbl, tab_col = FORGE_TABS[gs.forge_tab_idx % len(FORGE_TABS)]
    tab_items = [u for u in FORGE_UPGRADES if u["tab"] == tab_id]
    hovered_u = None

    for idx, u in enumerate(tab_items[:5]):
        r = frects["rows"][idx]
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        rect_idx = gs.current_menu_rects.index(r)
        hov = r.collidepoint(mx, my) or (
            pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
        )

        rk = gs.forge_rank(u["id"])
        max_rk = u["max_rank"]
        unlocked = gs.forge_upgrade_unlocked(u["id"])
        cost = gs.forge_upgrade_cost(u["id"])
        maxed = rk >= max_rk
        can = unlocked and (not maxed) and (gs.meta.get("divine_essence", 0) >= cost)

        bcol = C_WHITE if (hov and can) else (C_GOLD if maxed else (u["color"] if can else (C_STONE2 if unlocked else C_STONE)))
        draw_gothic_frame(
            surf, r,
            bg_col=(24, 16, 38, 232) if hov else (13, 9, 22, 206),
            border_col=bcol,
            accent_col=u["color"] if unlocked else C_STONE,
            radius=7,
            filigree=False,
        )

        tier_tag = f"T{u['tier']}"
        draw_text(surf, f"[{tier_tag}] {u['name']}", assets.F_MED, C_WHITE if (hov and can) else (u["color"] if unlocked else C_GREY), r.x + 22, r.y + 12)
        draw_text(surf, u["desc"], assets.F_TINY, C_SILVER if unlocked else C_GREY, r.x + 22, r.y + 48)

        # Multi-rank pips (■■■□□)
        pip_x = r.x + 22
        pip_y = r.y + 74
        for p_i in range(max_rk):
            pr = pygame.Rect(pip_x + p_i * 22, pip_y, 16, 10)
            if p_i < rk:
                pygame.draw.rect(surf, u["color"], pr, border_radius=2)
                pygame.draw.rect(surf, C_WHITE, pr, 1, border_radius=2)
            else:
                pygame.draw.rect(surf, (24, 18, 34), pr, border_radius=2)
                pygame.draw.rect(surf, C_STONE2, pr, 1, border_radius=2)
        draw_text(surf, f"RANK {rk}/{max_rk}", assets.F_TINY, C_PARCH2 if unlocked else C_GREY, pip_x + max_rk * 22 + 10, pip_y - 4)

        # Right-aligned cost / lock / maxed badge
        if not unlocked:
            status = "LOCKED (2 RANKS IN TAB)"
            s_col = C_GREY
        elif maxed:
            status = "★ MAXED"
            s_col = C_GOLD
        else:
            status = f"✦ {cost}"
            s_col = C_GOLD if can else C_CRIMSON
        st_surf = assets.F_SM.render(status, True, s_col)
        surf.blit(st_surf, (r.right - st_surf.get_width() - 20, r.y + 18))

        if hov:
            hovered_u = (u, rk, unlocked, maxed, can, cost)

    draw_btn(surf, "◄ LEAVE FORGE", assets.F_MED, C_GREY, frects["leave"], gs)

    # Right Inspection Panel
    panel = pygame.Rect(975, 118, 875, 812)
    draw_gothic_frame(surf, panel, bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=tab_col, radius=10)
    draw_text(surf, f"{tab_lbl} DISCIPLINE", assets.F_SM, tab_col, panel.x + 36, panel.y + 28)
    draw_text(surf, f"INVESTED RANKS: {gs.forge_tab_invested(tab_id)}", assets.F_TINY, C_PARCH2, panel.right - 220, panel.y + 30)
    pygame.draw.line(surf, C_BRONZE, (panel.x + 32, panel.y + 62), (panel.right - 32, panel.y + 62), 1)

    if hovered_u:
        u, rk, unlocked, maxed, can, cost = hovered_u
        draw_text(surf, u["name"], assets.F_BIG, u["color"], panel.x + 36, panel.y + 92)
        draw_text(surf, f"TIER {u['tier']}  •  RANK {rk} / {u['max_rank']}", assets.F_SM, C_PARCH, panel.x + 36, panel.y + 158)
        draw_text_wrapped(surf, u["desc"], assets.F_MED, C_WHITE, panel.x + 36, panel.y + 220, 800, center=False)
        draw_text_wrapped(surf, f'"{u["lore"]}"', assets.F_SM, C_PARCH2, panel.x + 36, panel.y + 330, 800, center=False)

        box = pygame.Rect(panel.x + 36, panel.y + 465, 800, 128)
        draw_gothic_frame(surf, box, bg_col=(18, 13, 30, 220), border_col=C_GOLD if can else C_STONE2, accent_col=u["color"], radius=6, filigree=False)
        if not unlocked:
            draw_text(surf, "TIER 2 LOCKED", assets.F_MED, C_ORANGE, box.x + 24, box.y + 22)
            draw_text(surf, f"Invest at least 2 total ranks in {tab_lbl} to unlock this rite.", assets.F_SM, C_SILVER, box.x + 24, box.y + 66)
        elif maxed:
            draw_text(surf, "DISCIPLINE MASTERED", assets.F_MED, C_GOLD, box.x + 24, box.y + 22)
            draw_text(surf, "This permanent Forge upgrade has reached its highest rank.", assets.F_SM, C_SILVER, box.x + 24, box.y + 66)
        else:
            draw_text(surf, f"NEXT RANK COST:  ✦ {cost} DIVINE ESSENCE", assets.F_MED, C_GOLD if can else C_CRIMSON, box.x + 24, box.y + 22)
            draw_text(surf, "Click to permanently temper your Executioner across all runs." if can else "Slay foes or break urns to gather more Divine Essence.", assets.F_SM, C_WHITE if can else C_GREY, box.x + 24, box.y + 66)
    else:
        draw_text(surf, "Hover an upgrade to inspect its discipline.", assets.F_MED, C_GREY, panel.centerx, panel.centery - 20, center=True)
        draw_text(surf, "20 permanent multi-rank rites across 4 Forge tabs.", assets.F_SM, C_STONE2, panel.centerx, panel.centery + 24, center=True)


# ── Original Shrine Modal — "Vows of the Eclipse" ────────────────────────────
def _draw_shrine_vow(surf):
    srects = _shrine_rects()
    draw_text(surf, "— VOWS OF THE ECLIPSE —", assets.F_BIG, C_GOLD, WIDTH // 2, 92, center=True)
    draw_text(surf, "Each shrine grants a single oath. Weigh Sanctuary respite against Covenant power.", assets.F_SM, C_PARCH2, WIDTH // 2, 162, center=True)

    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"

    for idx, vow_id in enumerate(gs.shrine_vow_choices[:2]):
        vd = SHRINE_VOWS[vow_id]
        r = srects["cards"][idx]
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        rect_idx = gs.current_menu_rects.index(r)
        hov = r.collidepoint(mx, my) or (
            pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
        )
        can, cost_tag = _vow_affordable(vow_id)
        bcol = C_WHITE if (hov and can) else (vd["color"] if can else C_GREY)

        draw_gothic_frame(
            surf, r,
            bg_col=(22, 15, 34, 238) if (hov and can) else (12, 9, 21, 224),
            border_col=bcol,
            accent_col=vd["accent"] if can else C_STONE,
            radius=10,
        )

        # Crest emblem at top of pillar
        cx, cy = r.centerx, r.y + 92
        glow(surf, vd["color"], cx, cy, 62, 48 if can else 16)
        pygame.draw.circle(surf, (16, 12, 28), (cx, cy), 42)
        pygame.draw.circle(surf, bcol, (cx, cy), 42, 3)
        sym = "☀" if idx == 0 else "❖"
        ic = assets.F_BIG.render(sym, True, bcol)
        surf.blit(ic, (cx - ic.get_width() // 2, cy - ic.get_height() // 2 - 2))

        draw_text(surf, vd["pillar"], assets.F_SM, vd["accent"], r.centerx, r.y + 156, center=True)
        draw_text(surf, vd["name"], assets.F_BIG, vd["color"] if can else C_GREY, r.centerx, r.y + 194, center=True)
        pygame.draw.line(surf, C_BRONZE, (r.x + 54, r.y + 266), (r.right - 54, r.y + 266), 1)
        draw_text_wrapped(surf, vd["desc"], assets.F_MED, C_WHITE if can else C_GREY, r.centerx, r.y + 292, 540, center=True)
        draw_text_wrapped(surf, vd["tradeoff"], assets.F_SM, C_ORANGE if idx == 1 else C_HOLY, r.centerx, r.y + 408, 540, center=True)

        pill = pygame.Rect(r.centerx - 150, r.bottom - 76, 300, 44)
        draw_gothic_frame(surf, pill, bg_col=(24, 16, 36, 220), border_col=bcol, accent_col=bcol, radius=6, filigree=False)
        draw_text(surf, cost_tag if can else f"CANNOT PAY ({cost_tag})", assets.F_SM, bcol if can else C_CRIMSON, pill.centerx, pill.y + 10, center=True)

    draw_btn(surf, "◄ STEP AWAY", assets.F_MED, C_GREY, srects["leave"], gs)


# ── The Ash Peddler's Ledger (Rotating Stock + Free Rerolls + Blood Tithe) ───
def _draw_merchant_shop(surf):
    draw_text(surf, "— ASH PEDDLER'S LEDGER —", assets.F_BIG, C_CYAN, 485, 62, center=True)
    if not gs.player:
        return
    draw_text(
        surf,
        f"ESSENCE: ✦ {gs.meta['divine_essence']}   •   HP: {int(gs.player.hp)}/{int(gs.player.max_hp)}   •   FLOOR {gs.run.get('floor', 1)}",
        assets.F_SM,
        C_GOLD,
        485,
        134,
        center=True,
    )

    stock = gs.ensure_merchant_stock(gs.run.get("floor", 1))
    mrects = _merchant_rects(len(stock))
    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"
    hovered_item = None

    for idx, item in enumerate(stock):
        r = mrects["rows"][idx]
        tr = mrects["tithes"][idx]
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        rect_idx = gs.current_menu_rects.index(r)
        hov = r.collidepoint(mx, my) or (
            pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
        )
        avail, tag = _merchant_item_avail(item)
        can = avail and gs.meta["divine_essence"] >= item["cost"]
        col = item["color"] if can else C_GREY

        draw_gothic_frame(
            surf, r,
            bg_col=(22, 16, 36, 232) if hov else (13, 9, 22, 206),
            border_col=C_WHITE if (hov and can) else col,
            accent_col=item["color"] if avail else C_STONE,
            radius=6,
            filigree=False,
        )

        ix, iy = r.x + 14, r.y + 14
        if item["kind"] == "relic":
            surf.blit(assets.get_relic_icon(item["item_id"], size=48, framed=True), (ix, iy))
        elif item["kind"] == "trinket":
            surf.blit(assets.get_trinket_icon(item["item_id"], size=48, framed=True), (ix, iy))
        else:
            badge = pygame.Rect(ix, iy, 48, 48)
            pygame.draw.rect(surf, (20, 15, 30), badge, border_radius=6)
            pygame.draw.rect(surf, col, badge, 2, border_radius=6)
            sym = {"flasks": "☀", "max_hp": "♥", "ult": "✦"}.get(item["item_id"], "◆")
            ic = assets.F_MED.render(sym, True, col)
            surf.blit(ic, (badge.centerx - ic.get_width() // 2, badge.centery - ic.get_height() // 2))

        draw_text(surf, item["name"], assets.F_SM, C_WHITE if (hov and can) else col, r.x + 74, r.y + 14)
        draw_text(surf, item["desc"][:44], assets.F_TINY, C_SILVER if avail else C_GREY, r.x + 74, r.y + 42)

        price_str = f"✦ {item['cost']}  {tag}" if avail else tag
        p_col = C_GOLD if can else (C_CRIMSON if avail else C_GREY)
        ps = assets.F_SM.render(price_str, True, p_col)
        surf.blit(ps, (r.right - ps.get_width() - 14, r.centery - ps.get_height() // 2))

        # Blood Tithe side button for Relics & Trinkets (pay HP instead of Essence!)
        bhp = int(item.get("blood_hp", 0))
        if bhp > 0 and avail:
            can_tithe = gs.player.hp > bhp
            if tr not in gs.current_menu_rects:
                gs.current_menu_rects.append(tr)
            t_hov = tr.collidepoint(mx, my)
            t_col = C_WHITE if (t_hov and can_tithe) else (C_CRIMSON if can_tithe else C_STONE2)
            draw_gothic_frame(
                surf, tr,
                bg_col=(36, 10, 18, 225) if (t_hov and can_tithe) else (22, 8, 14, 200),
                border_col=t_col,
                accent_col=C_BLOOD,
                radius=6,
                filigree=False,
            )
            draw_text(surf, "BLOOD TITHE", assets.F_TINY, C_PARCH2 if can_tithe else C_GREY, tr.centerx, tr.y + 14, center=True)
            draw_text(surf, f"♥ -{bhp} HP", assets.F_SM, C_RED if can_tithe else C_GREY, tr.centerx, tr.y + 38, center=True)
            if t_hov:
                hovered_item = (item, tag, can, avail)

        if hov:
            hovered_item = (item, tag, can, avail)

    reroll_cost = gs.merchant_reroll_cost()
    can_reroll = gs.meta["divine_essence"] >= reroll_cost
    reroll_lbl = "↻ FREE REROLL (ASTRAL DICE)" if reroll_cost == 0 else f"↻ REROLL STOCK  ✦ {reroll_cost}"
    draw_btn(surf, "◄ LEAVE", assets.F_MED, C_GREY, mrects["leave"], gs)
    draw_btn(surf, reroll_lbl, assets.F_SM, C_GOLD if reroll_cost > 0 else C_RUNEGLOW, mrects["reroll"], gs, hover_color=C_WHITE, disabled=not can_reroll)

    # Right Detail Panel
    panel = pygame.Rect(940, 118, 910, 822)
    draw_gothic_frame(surf, panel, bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=C_CYAN, radius=8)
    if hovered_item:
        item, tag, can, avail = hovered_item
        if item["kind"] == "relic":
            surf.blit(assets.get_relic_icon(item["item_id"], size=96, framed=True), (panel.x + 34, panel.y + 36))
            tx = panel.x + 150
        elif item["kind"] == "trinket":
            surf.blit(assets.get_trinket_icon(item["item_id"], size=96, framed=True), (panel.x + 34, panel.y + 36))
            tx = panel.x + 150
        else:
            tx = panel.x + 36
        draw_text(surf, item["name"], assets.F_BIG, item["color"], tx, panel.y + 42)
        cost_txt = f"Essence: ✦ {item['cost']}   {tag}" if avail else tag
        draw_text(surf, cost_txt, assets.F_MED, C_GOLD if can else C_CRIMSON, tx, panel.y + 108)
        draw_text_wrapped(surf, item["desc"], assets.F_MED, C_WHITE, panel.x + 36, panel.y + 185, 830, center=False)
        draw_text_wrapped(surf, f'"{item["lore"]}"', assets.F_SM, C_PARCH2, panel.x + 36, panel.y + 290, 830, center=False)
        if item.get("blood_hp", 0) > 0 and avail:
            draw_text(surf, f"BLOOD TITHE OPTION: Pay {item['blood_hp']} HP instead of Essence if you're short on coin.", assets.F_SM, C_CRIMSON, panel.x + 36, panel.y + 430)
    else:
        draw_text(surf, "Hover over wares to inspect.", assets.F_MED, C_GREY, panel.centerx, panel.centery - 20, center=True)
        draw_text(surf, "Use BLOOD TITHE on Relics/Trinkets to pay in HP when short on Essence.", assets.F_SM, C_STONE2, panel.centerx, panel.centery + 24, center=True)


# ── Talisman Loadout (2 Sockets + Vaelor Boss Talisman) ──────────────────────
def _draw_talisman_select(surf):
    draw_text(surf, "— TALISMAN LOADOUT —", assets.F_BIG, C_PURPLE, 380, 80, center=True)
    draw_text(surf, f"EQUIPPED SOCKETS: {len(gs.active_talismans)} / 2", assets.F_SM, C_PARCH2, 380, 146, center=True)
    hovered_item = None
    mx, my = gs.get_mouse_pos()
    pad_active = gs.using_gamepad or get_active_input_device() == "gamepad"
    unlocked_set = set(gs.meta.get("unlocked_talismans", []))

    for bi, (tkey, td) in enumerate(TALISMAN_DEFS.items()):
        unlocked = tkey in unlocked_set
        equipped = tkey in gs.active_talismans
        border_col = td["color"] if (equipped or unlocked) else C_STONE
        r = pygame.Rect(90, 210 + bi * 86, 560, 68)
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        rect_idx = gs.current_menu_rects.index(r)
        is_hovered = r.collidepoint(mx, my) or (
            pad_active and gs.current_menu_rects and rect_idx == (gs.pad_menu_idx % len(gs.current_menu_rects))
        )
        if is_hovered:
            hovered_item = (td, unlocked)
        draw_gothic_frame(
            surf, r,
            bg_col=(24, 16, 38, 228) if equipped else ((18, 12, 30, 210) if is_hovered else (12, 9, 21, 195)),
            border_col=C_WHITE if (is_hovered and unlocked) else border_col,
            accent_col=td["color"] if unlocked else C_STONE,
            radius=6,
            filigree=False,
        )
        status = "[EQUIPPED]" if equipped else ("" if unlocked else "[DEFEAT VAELOR]")
        title = f"{td['icon']} {td['name']}  {status}"
        draw_text(surf, title, assets.F_SM, C_WHITE if (is_hovered and unlocked) else (td["color"] if unlocked else C_GREY), r.x + 20, r.y + 22)

    draw_btn(surf, "◄ BACK", assets.F_MED, C_GREY, pygame.Rect(90, 860, 220, 55), gs)

    panel = pygame.Rect(700, 125, 1140, 790)
    draw_gothic_frame(surf, panel, bg_col=(11, 8, 19, 232), border_col=C_TARNISH, accent_col=C_PURPLE, radius=8)
    if hovered_item:
        td, unlocked = hovered_item
        draw_text(surf, f"{td['icon']} {td['name']}", assets.F_BIG, td["color"] if unlocked else C_GREY, panel.x + 42, panel.y + 84)
        if not unlocked:
            draw_text(surf, "LOCKED BOSS TALISMAN — Defeat Vaelor, The Hollow Inquisitor on Floor 3.", assets.F_SM, C_ORANGE, panel.x + 42, panel.y + 158)
        draw_text_wrapped(surf, td["desc"], assets.F_MED, C_WHITE if unlocked else C_GREY, panel.x + 42, panel.y + 220, 1040, center=False)
        draw_text_wrapped(surf, f'"{td["lore"]}"', assets.F_SM, C_PARCH2, panel.x + 42, panel.y + 340, 1040, center=False)
    else:
        draw_text(surf, "Hover over a Talisman to inspect its vow.", assets.F_MED, C_GREY, panel.centerx, panel.centery, center=True)


# ── Boss Rematch Portal (Sanctum Endgame) ────────────────────────────────────
def _draw_boss_rematch(surf):
    rr = _rematch_rects()
    draw_text(surf, "— ECLIPSE REMATCH RIFT —", assets.F_BIG, C_GOLD, WIDTH // 2, 110, center=True)
    draw_text(surf, "Re-enter the arena against vanquished guardians with your current Forge & Talismans.", assets.F_SM, C_PARCH2, WIDTH // 2, 182, center=True)

    mx, my = gs.get_mouse_pos()
    cards = [
        ("vaelor",   "VAELOR",             "THE HOLLOW INQUISITOR", "vaelor",   gs.meta.get("vaelor_defeated", 0) > 0,  C_TEAL, C_ORANGE, "Fast 1v1 sword-and-censer duel with 3-beat parryable combos & P2 plunges."),
        ("aetheria", "SOVEREIGN AETHERIA", "THE GILDED ECLIPSE",    "aetheria", gs.meta.get("bosses_defeated", 0) > 0,  C_GOLD, C_CRIMSON, "Full 3-phase throne battle. True Phase 3 activates if Ascensions are enabled!"),
    ]
    for key, name, sub, spk, unlocked, col, acc, desc in cards:
        r = rr[key]
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        hov = r.collidepoint(mx, my) and unlocked
        bcol = C_WHITE if hov else (col if unlocked else C_STONE)
        draw_gothic_frame(surf, r, bg_col=(20, 14, 30, 234) if hov else (12, 9, 21, 218), border_col=bcol, accent_col=acc if unlocked else C_STONE, radius=10)
        port = assets.get_portrait(spk)
        surf.blit(port, (r.centerx - port.get_width() // 2, r.y + 34))
        draw_text(surf, name, assets.F_BIG, col if unlocked else C_GREY, r.centerx, r.y + 174, center=True)
        draw_text(surf, sub, assets.F_SM, acc if unlocked else C_STONE2, r.centerx, r.y + 234, center=True)
        draw_text_wrapped(surf, desc if unlocked else "Defeat this boss in a standard run to unlock Rematch.", assets.F_SM, C_WHITE if unlocked else C_GREY, r.centerx, r.y + 286, 510, center=True)
        draw_text(surf, "[CLICK / A TO CHALLENGE]" if unlocked else "[LOCKED]", assets.F_SM, C_GOLD if unlocked else C_GREY, r.centerx, r.bottom - 48, center=True)

    draw_btn(surf, "◄ LEAVE RIFT", assets.F_MED, C_GREY, rr["back"], gs)


# ── Eclipse Ascensions (Sanctum Endgame) ─────────────────────────────────────
def _draw_ascensions(surf):
    ar = _ascension_rects()
    draw_text(surf, "— ECLIPSE ASCENSIONS —", assets.F_BIG, C_CRIMSON, WIDTH // 2, 86, center=True)
    ess_pct = int(round((gs.ascension_essence_mult() - 1.0) * 100))
    draw_text(
        surf,
        f"ACTIVE ASCENSIONS: {len(gs.meta.get('active_ascensions', []))} / 5   •   BONUS ESSENCE: +{ess_pct}%   •   TRUE PHASE 3: {'UNLOCKED' if gs.true_aetheria_unlocked() else 'LOCKED'}",
        assets.F_SM,
        C_GOLD,
        WIDTH // 2,
        158,
        center=True,
    )
    mx, my = gs.get_mouse_pos()
    for i, ad in enumerate(ASCENSION_DEFS):
        r = ar["rows"][i]
        if r not in gs.current_menu_rects:
            gs.current_menu_rects.append(r)
        active = gs.ascension_active(ad["id"])
        hov = r.collidepoint(mx, my)
        bcol = C_WHITE if hov else (ad["color"] if active else C_STONE2)
        draw_gothic_frame(surf, r, bg_col=(28, 12, 22, 232) if active else (13, 9, 22, 204), border_col=bcol, accent_col=ad["color"] if active else C_STONE, radius=7, filigree=False)
        draw_text(surf, ad["name"], assets.F_MED, ad["color"] if active else C_PARCH, r.x + 26, r.y + 14)
        draw_text(surf, ad["desc"], assets.F_TINY, C_WHITE if active else C_SILVER, r.x + 26, r.y + 50)
        st = "★ ACTIVE" if active else "INACTIVE"
        draw_text(surf, st, assets.F_SM, C_GOLD if active else C_GREY, r.right - 150, r.centery - 10)

    draw_btn(surf, "◄ LEAVE MONOLITH", assets.F_MED, C_GREY, ar["back"], gs)