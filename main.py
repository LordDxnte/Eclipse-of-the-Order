"""
ECLIPSE OF THE ORDER — v2.0 (The Definitive Cut)
────────────────────────────────────────────────────────────────────────────────
Run this file from inside the project folder (next to your assets/ folder):
    python main.py
"""
import ctypes
import random
import sys
import pygame

from config import (
    WIDTH, HEIGHT, GROUND_Y, TOTAL_FLOORS, RESOLUTIONS, STORY_DIALOGUE,
    LOW_HP_THRESHOLD, RELIC_DEFS, mouse_button_to_bind, asset,
    C_CYAN, C_GOLD, C_BLOOD, C_RUNEGLOW, C_WHITE, C_PURPLE, C_GREY,
)
from state import gs
from audio import audio
from assets import assets, draw_text
from vfx import (
    init_motes, motes, void_tears, abyssal_tears,
    spawn_particles, update_particles, update_blade_trails, update_parry_vfx,
    update_shockwaves, update_decals, update_dmg_numbers,
)
from interactables import Door, EssenceDrop, RelicPickup
from enemies import (
    Grunt, Bulwark, Wraith, Seraph, AshStalker,
    OrderChampion, WardenVaelor, TrainingDummy,
)
from input_handler import (
    clear_held_inputs,
    get_action_prompt,
    get_active_input_device,
    get_gamepad_inputs,
    handle_controller_event,
    init_controllers,
    is_action_pressed,
)
from world import (
    init_world_surfaces, build_floor, build_vaelor_room, build_boss_room, build_sanctum,
    enter_side_room, exit_side_room, update_weather,
    start_new_run, draw_game, draw_iris_overlay, export_run_summary_png,
)
from menus import handle_menu_click, handle_rebind_event, draw_menus


def _open_display(w, h, fullscreen):
    """Create display surface safely on Windows, macOS Retina, and Linux."""
    if fullscreen:
        if sys.platform == "darwin":
            try:
                surf = pygame.display.set_mode((w, h), pygame.FULLSCREEN | pygame.SCALED)
                return surf
            except Exception:
                pass
        return pygame.display.set_mode((w, h), pygame.FULLSCREEN)
    return pygame.display.set_mode((w, h), 0)


def _pick_fitting_res_idx(native_w, native_h):
    """Pick the largest preset resolution that fits inside the current monitor (handles 14"/13" MacBooks cleanly)."""
    fitting = [i for i, (rw, rh) in enumerate(RESOLUTIONS) if rw <= native_w and rh <= native_h]
    pool = fitting if fitting else list(range(len(RESOLUTIONS)))
    return min(
        pool,
        key=lambda i: abs(RESOLUTIONS[i][0] - native_w) + abs(RESOLUTIONS[i][1] - native_h),
    )


def init_game():
    if sys.platform == "win32" and hasattr(ctypes, "windll"):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("lorddxnte.eclipseoftheorder.v2")
        except Exception:
            pass

    pygame.init()
    audio.init_channels()
    init_controllers()

    gs.load_meta()
    audio.set_master_vol(gs.meta.get("master_vol", 1.0))
    audio.set_bgm_vol(gs.meta.get("bgm_vol", 0.35))
    audio.set_sfx_vol(gs.meta.get("sfx_vol", 0.9))

    gs.is_fullscreen = gs.meta.get("fullscreen", False)
    info = pygame.display.Info()
    native_w, native_h = info.current_w, info.current_h
    if "resolution_idx" in gs.meta:
        gs.curr_res_idx = max(0, min(int(gs.meta["resolution_idx"]), len(RESOLUTIONS) - 1))
        if RESOLUTIONS[gs.curr_res_idx][0] > native_w or RESOLUTIONS[gs.curr_res_idx][1] > native_h:
            gs.curr_res_idx = _pick_fitting_res_idx(native_w, native_h)
            gs.meta["resolution_idx"] = gs.curr_res_idx
    else:
        gs.curr_res_idx = _pick_fitting_res_idx(native_w, native_h)
        gs.meta["resolution_idx"] = gs.curr_res_idx

    pygame.display.set_caption("Eclipse of the Order")
    for icon_name in ("icon.png", "icon.jpg", "icon.ico"):
        try:
            icon_surf = pygame.image.load(asset(icon_name))
            icon_surf = pygame.transform.smoothscale(icon_surf, (64, 64))
            pygame.display.set_icon(icon_surf)
            break
        except Exception as e:
            print(f"Icon load skipped ({icon_name}): {e}")

    req_w, req_h = RESOLUTIONS[gs.curr_res_idx]
    gs.screen = _open_display(req_w, req_h, gs.is_fullscreen)
    gs.window_w, gs.window_h = gs.screen.get_size()
    gs.display_surf = pygame.Surface((WIDTH, HEIGHT))

    assets.load_all()
    audio.load_all()
    init_world_surfaces()
    init_motes(90)
    audio.bgm("bgm_menu", audio.bgm_vol)


def _execute_door_transition(tgt):
    def _reset_pos():
        gy0 = gs.get_ground_y(200.0)
        if gs.player:
            gs.player.pos.x = 200.0
            gs.player.rect.x = 200
            gs.player.pos.y = float(gy0 - gs.player.rect.h)
            gs.player.rect.y = int(gs.player.pos.y)
            gs.player.vel = pygame.Vector2(0, 0)
            gs.player.last_safe_pos = pygame.Vector2(200.0, float(gy0 - gs.player.rect.h))
        gs.camera_x = 0.0
        gs.camera_y = 186.0
        gs.cam_lookahead_x = 0.0

    if tgt.startswith("floor"):
        raw_fl = tgt.replace("floor", "")
        if ":" in raw_fl:
            fl_s, path_type = raw_fl.split(":", 1)
        else:
            fl_s, path_type = raw_fl, "normal"
        fl = int(fl_s)
        gs.run["floor"] = fl
        gs.floor_time_s = 0.0
        _reset_pos()
        build_floor(fl, path_type=path_type)
        gs.state = "game"
    elif tgt == "vaelor_room":
        gs.run["floor"] = 3
        gs.floor_time_s = 0.0
        _reset_pos()
        build_vaelor_room()
        gs.state = "game"
    elif tgt == "boss_room":
        gs.run["floor"] = TOTAL_FLOORS
        gs.floor_time_s = 0.0
        _reset_pos()
        build_boss_room()
        gs.state = "game"
    elif tgt == "new_run":
        start_new_run()
    elif tgt == "master_loop":
        if not gs.meta.get("active_ascensions"):
            gs.meta["curse_level"] = min(5, gs.meta.get("curse_level", 0) + 1)
        gs.save_meta()
        gs.reset_run(keep_loadout=True)
        if gs.player:
            gs.player.sync()
            gs.player.heal(gs.player.max_hp)
            gs.player.refill_vessel()
        _reset_pos()
        build_floor(1)
        gs.start_dialogue("inevitable", STORY_DIALOGUE["opening_master"], blocking=True)
        gs.state = "game"
        asc_n = gs.ascension_count()
        gs.announce(f"ASCENSION CLIMB — LEVEL {asc_n} ACTIVE", C_BLOOD, 220)
    elif tgt == "sanctum_midrun":
        gs.run["sanctum_return_floor"] = gs.run["floor"]
        _reset_pos()
        build_sanctum(midrun=True)
        gs.state = "sanctum"
    elif tgt == "sanctum_enter":
        _reset_pos()
        if gs.player:
            gs.player.alive = True
            gs.player.sync()
            gs.player.heal(gs.player.max_hp)
            gs.player.refill_vessel()
        build_sanctum(midrun=False)
        gs.state = "sanctum"
    elif tgt == "return_to_floor":
        fl = (gs.run.get("sanctum_return_floor") or 1) + 1
        gs.run["floor"] = fl
        gs.run["sanctum_return_floor"] = None
        _reset_pos()
        if fl < TOTAL_FLOORS:
            build_floor(fl)
        else:
            build_boss_room()
        gs.state = "game"
    elif tgt == "return_menu":
        gs.close_dialogue(run_callback=False)
        gs.state = "main_menu"
        gs.menu_view = "main"
        audio.bgm("bgm_menu", audio.bgm_vol)


def _handle_door_transition(door):
    if gs.iris_state != "none":
        return
    tgt = door.target
    door.is_open = False
    door.opening = False
    door.open_t = 0.0
    gs.start_iris_transition(lambda target=tgt: _execute_door_transition(target))


def main():
    init_game()
    clock = pygame.time.Clock()
    action_event_types = (
        pygame.KEYDOWN,
        pygame.MOUSEBUTTONDOWN,
        pygame.JOYBUTTONDOWN,
        getattr(pygame, "CONTROLLERBUTTONDOWN", -1),
    )

    while True:
        raw_dt = clock.tick(60)
        dt_mult = min(raw_dt / (1000.0 / 60.0), 2.8)
        gs.frame_interact_pressed = False
        gs.frame_jump_pressed = False
        gs.current_menu_rects.clear()

        audio.update(dt_mult)
        gs.update_iris(dt_mult)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                gs.save_meta()
                pygame.quit()
                sys.exit()

            # Auto-pause & clear held inputs on Alt-Tab / focus loss
            if event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
                clear_held_inputs()
                if gs.state in ("game", "sanctum", "training") and gs.binding_action is None:
                    gs.prev_state = gs.state
                    gs.state = "paused"
                    gs.menu_view = "pause_main"
                    gs.pad_menu_idx = 0
                continue

            if event.type == pygame.KEYDOWN:
                gs.held_keys[event.key] = True
            elif event.type == pygame.KEYUP:
                gs.held_keys[event.key] = False
            elif event.type == pygame.MOUSEBUTTONDOWN:
                mbind = mouse_button_to_bind(event.button)
                if mbind is not None:
                    gs.held_mouse_buttons[mbind] = True
            elif event.type == pygame.MOUSEBUTTONUP:
                mbind = mouse_button_to_bind(event.button)
                if mbind is not None:
                    gs.held_mouse_buttons[mbind] = False

            # SDL2 controller hot-plug & active input tracking
            ctrl_status = handle_controller_event(event)
            if ctrl_status == "disconnected" and gs.state in ("game", "sanctum", "training"):
                clear_held_inputs()
                gs.prev_state = gs.state
                gs.state = "paused"
                gs.menu_view = "pause_main"
                gs.pad_menu_idx = 0
                gs.announce("CONTROLLER DISCONNECTED — PAUSED", C_GOLD, 140)
            elif event.type == pygame.JOYAXISMOTION and gs.active_controller is None and abs(event.value) > 0.5:
                gs.last_input_device = "gamepad"

            gs.using_gamepad = (get_active_input_device() == "gamepad")

            # Active rebind listener consumes Keyboard, Mouse 1-5, and Gamepad inputs first
            if gs.binding_action is not None:
                if handle_rebind_event(event):
                    continue

            if event.type in action_event_types:
                if is_action_pressed("interact", event):
                    gs.frame_interact_pressed = True
                if is_action_pressed("jump", event):
                    gs.frame_jump_pressed = True

                k_hit = getattr(event, "key", None) if event.type == pygame.KEYDOWN else None
                summary_showing = bool(
                    gs.state == "game"
                    and ((gs.player and not gs.player.alive) or gs.victory_summary_active)
                )

                mod_hit = getattr(event, "mod", 0) if event.type == pygame.KEYDOWN else 0
                is_cmd = bool(mod_hit & getattr(pygame, "KMOD_META", 0))
                if sys.platform == "darwin" and is_cmd and k_hit == pygame.K_q:
                    gs.save_meta()
                    pygame.quit()
                    sys.exit()
                if k_hit == pygame.K_F11 or (sys.platform == "darwin" and is_cmd and k_hit == pygame.K_f):
                    gs.is_fullscreen = not gs.is_fullscreen
                    req_w, req_h = RESOLUTIONS[gs.curr_res_idx]
                    gs.screen = _open_display(req_w, req_h, gs.is_fullscreen)
                    gs.window_w, gs.window_h = gs.screen.get_size()
                    gs.meta["fullscreen"] = gs.is_fullscreen
                    gs.save_meta()
                elif k_hit == pygame.K_F12 and summary_showing:
                    export_run_summary_png(victory=bool(gs.victory_summary_active and gs.player and gs.player.alive))
                    continue
                elif k_hit in (pygame.K_TAB, pygame.K_m) and not gs.boss_intro_active and not gs.dialogue_active and not summary_showing:
                    if gs.state in ("game", "sanctum") and gs.player and gs.player.alive:
                        gs.show_floor_map = not gs.show_floor_map
                        audio.play("hit", 0.16, category="ui", pitch_var=False)
                        continue
                elif k_hit == pygame.K_i and not gs.boss_intro_active and not gs.dialogue_active and not summary_showing:
                    gs.show_floor_map = False
                    if gs.state in ("game", "sanctum", "training") and gs.player and gs.player.alive:
                        gs.prev_state = gs.state
                        gs.state = "paused"
                        gs.menu_view = "inventory"
                        gs.pad_menu_idx = 0
                        continue
                    elif gs.state == "paused" and gs.menu_view == "inventory":
                        gs.state = gs.prev_state
                        gs.menu_view = "pause_main"
                        continue
                elif gs.state in ("game", "sanctum", "training") and gs.dialogue_active and not gs.boss_intro_active:
                    if k_hit == pygame.K_ESCAPE:
                        gs.close_dialogue(run_callback=True)
                        gs.frame_interact_pressed = False
                        gs.frame_jump_pressed = False
                        continue
                    if (
                        k_hit in (pygame.K_SPACE, pygame.K_RETURN)
                        or is_action_pressed("interact", event)
                        or is_action_pressed("jump", event)
                    ):
                        gs.advance_dialogue()
                        gs.frame_interact_pressed = False
                        gs.frame_jump_pressed = False
                        continue
                elif k_hit in (pygame.K_ESCAPE, pygame.K_p) or is_action_pressed("start", event):
                    if gs.show_floor_map:
                        gs.show_floor_map = False
                        continue
                    if gs.state == "main_menu" and gs.menu_view != "main":
                        gs.menu_view = "main"
                        gs.pad_menu_idx = 0
                    elif gs.state in ("game", "sanctum", "training"):
                        gs.prev_state = gs.state
                        gs.state = "paused"
                        gs.menu_view = "pause_main"
                        gs.pad_menu_idx = 0
                    elif gs.state == "paused":
                        if gs.menu_view in ("sanctum_shop", "merchant_shop", "talisman_select", "shrine_vow", "boss_rematch", "ascensions"):
                            if gs.menu_view == "shrine_vow":
                                gs.active_shrine = None
                            gs.state = gs.prev_state if gs.prev_state in ("game", "sanctum", "training") else "sanctum"
                            gs.menu_view = "pause_main"
                        elif gs.menu_view in ("settings", "inventory", "controls", "codex"):
                            gs.menu_view = "pause_main"
                            gs.pad_menu_idx = 0
                        else:
                            gs.state = gs.prev_state
                elif gs.state == "game" and gs.boss_intro_active:
                    if k_hit in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE) or is_action_pressed("jump", event):
                        gs.finish_boss_intro()
                        continue
                elif gs.state == "game" and gs.victory_summary_active:
                    if k_hit in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_ESCAPE) or is_action_pressed("jump", event):
                        gs.victory_summary_active = False
                        continue
                elif gs.state == "game" and gs.player and not gs.player.alive:
                    if k_hit == pygame.K_SPACE or is_action_pressed("jump", event):
                        if gs.rematch_mode:
                            gs.start_iris_transition(lambda: _execute_door_transition("sanctum_enter"))
                        else:
                            gs.start_iris_transition(lambda: _execute_door_transition("return_menu"))
                elif gs.state in ("game", "sanctum", "training") and gs.player and gs.player.alive:
                    if is_action_pressed("interact", event):
                        for d in gs.doors:
                            if not d.locked and d.rect.colliderect(gs.player.rect):
                                d.try_open()
                        if gs.state == "sanctum" and not gs.dialogue_active and pygame.Rect(785, GROUND_Y - 160, 110, 160).colliderect(gs.player.rect):
                            def _open_sanctum_shop():
                                gs.prev_state = "sanctum"
                                gs.state = "paused"
                                gs.menu_view = "sanctum_shop"
                                gs.pad_menu_idx = 0

                            if not gs.sanctum_spoke_this_visit:
                                gs.sanctum_spoke_this_visit = True
                                if gs.run.get("sanctum_return_floor") is not None:
                                    line = STORY_DIALOGUE["inevitable_talk_midrun"]
                                elif gs.meta.get("bosses_defeated", 0) > 0:
                                    line = STORY_DIALOGUE["inevitable_talk_post_boss"]
                                else:
                                    line = STORY_DIALOGUE["inevitable_talk_first"]
                                gs.start_dialogue("inevitable", line, blocking=True, on_finish=_open_sanctum_shop)
                            else:
                                _open_sanctum_shop()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == pygame.BUTTON_LEFT and gs.binding_action is None:
                mx, my = gs.get_mouse_pos()
                if (
                    gs.state == "game"
                    and gs.run_card_btn_rect is not None
                    and ((gs.player and not gs.player.alive) or gs.victory_summary_active)
                    and gs.run_card_btn_rect.collidepoint(mx, my)
                ):
                    export_run_summary_png(victory=bool(gs.victory_summary_active and gs.player and gs.player.alive))
                    continue
                if gs.state in ("game", "sanctum", "training") and gs.dialogue_active and not gs.boss_intro_active:
                    gs.advance_dialogue()
                    continue
                handle_menu_click(mx, my)

        # ── UPDATE & RENDER ──────────────────────────────────────────────────
        if gs.state in ("main_menu", "paused"):
            draw_menus(gs.display_surf, dt_mult)

        elif gs.state in ("game", "sanctum", "training"):
            keys = pygame.key.get_pressed()
            pad_inputs = get_gamepad_inputs()
            gs.using_gamepad = (get_active_input_device() == "gamepad")
            gs.update_camera_juice(dt_mult)
            gs.update_toasts(dt_mult)
            if not gs.boss_intro_active:
                gs.update_dialogue(dt_mult)

            if gs.boss_intro_active:
                gs.update_boss_intro(dt_mult)
                for m in motes: m.update(dt_mult)
                for t in gs.torches: t.update(dt_mult)
                update_particles(dt_mult)
                update_decals(dt_mult)
                if gs.boss_obj and gs.boss_obj.alive:
                    gs.boss_obj._land_on_floor(dt_mult)
                    gs.boss_obj.anim_t = (gs.boss_obj.anim_t + 0.06 * dt_mult) % len(gs.boss_obj._frames[gs.boss_obj.ph])
                else:
                    mid = gs.get_active_boss_bar_target()
                    if mid and mid.alive:
                        mid._land_on_floor(dt_mult)
            elif gs.dialogue_active:
                for m in motes: m.update(dt_mult)
                for t in gs.torches: t.update(dt_mult)
                update_particles(dt_mult)
                update_decals(dt_mult)
                update_dmg_numbers(dt_mult)
            elif gs.hit_stop_timer > 0:
                gs.hit_stop_timer = max(0.0, gs.hit_stop_timer - dt_mult)
            else:
                if gs.bullet_time_timer > 0:
                    gs.bullet_time_timer -= 1
                    if gs.bullet_time_timer <= 0:
                        gs.time_scale = 1.0

                edt = dt_mult * gs.time_scale
                for m in motes: m.update(edt)
                for t in gs.torches: t.update(edt)
                update_weather(edt)
                update_blade_trails(edt)
                update_parry_vfx(edt)
                update_shockwaves(edt)
                update_decals(edt)
                gs.tick_talismans(edt, spawn_particles)
                gs.tick_synergies(edt)

                for e in gs.enemies:
                    if isinstance(e, (Grunt, Bulwark, Wraith, AshStalker, OrderChampion, WardenVaelor, TrainingDummy)):
                        e.update(gs.player, gs.platforms, edt)
                    elif isinstance(e, Seraph):
                        e.update(gs.player, edt)
                gs.enemies[:] = [e for e in gs.enemies if e.alive]

                if gs.boss_obj: gs.boss_obj.update(gs.player, edt)
                if gs.companion and gs.state != "sanctum": gs.companion.update(gs.player, edt)

                if gs.player and gs.player.alive:
                    gs.player.update(keys, pad_inputs, int(gs.camera_x), dt_mult)
                    plists = [e.projs for e in gs.enemies]
                    if gs.boss_obj:
                        plists.append(gs.boss_obj.projs)
                        for add in getattr(gs.boss_obj, "adds", []):
                            if add.alive and hasattr(add, "projs"):
                                plists.append(add.projs)
                    gs.player.try_parry(plists)

                for p in gs.player_projs: p.update(gs.player, dt_mult)
                gs.player_projs[:] = [p for p in gs.player_projs if p.alive]

                for d in gs.essence_drops: d.update(gs.player, dt_mult)
                gs.essence_drops[:] = [d for d in gs.essence_drops if not d.collected and d.life > 0]

                for orb in gs.soul_orbs: orb.update(gs.player, dt_mult)
                gs.soul_orbs[:] = [orb for orb in gs.soul_orbs if not orb.collected and orb.life > 0]

                gs.breakables[:] = [b for b in gs.breakables if b.alive]

                for r in gs.relic_pickups: r.update(gs.player, dt_mult)
                gs.relic_pickups[:] = [r for r in gs.relic_pickups if r.alive]

                for tc in gs.treasure_chests: tc.update(gs.player, edt)
                gs.treasure_chests[:] = [tc for tc in gs.treasure_chests if tc.alive]

                for vt in void_tears: vt.update(edt)
                void_tears[:] = [vt for vt in void_tears if vt.alive]

                for at in abyssal_tears: at.update(edt)
                abyssal_tears[:] = [at for at in abyssal_tears if at.alive]

                update_particles(edt)
                update_dmg_numbers(edt)

                if gs.state == "game":
                    gs.floor_time_s += raw_dt / 1000.0
                    if gs.player and gs.player.alive and not gs.run.get("victory", False) and not gs.rematch_mode:
                        gs.run["run_time_s"] = gs.run.get("run_time_s", 0.0) + raw_dt / 1000.0

                for eo in gs.env_objects: eo.update(gs.player, edt)
                gs.env_objects[:] = [eo for eo in gs.env_objects if eo.alive]

                if gs.pending_side_room_action is not None and gs.iris_state == "none":
                    sr_act, sr_arg = gs.pending_side_room_action
                    gs.pending_side_room_action = None
                    if sr_act == "enter":
                        gs.start_iris_transition(lambda arch=sr_arg: enter_side_room(arch))
                    elif sr_act == "exit":
                        gs.start_iris_transition(exit_side_room)

                all_alive = [e for e in gs.enemies if e.alive]
                # Cursed Trial Arena victory: unlock return doorway & grant Relic + Essence payout!
                if gs.in_side_room and gs.side_room_type == "trial_arena" and gs.side_room_id and len(all_alive) == 0:
                    rstate = gs.side_room_states.setdefault(gs.side_room_id, {})
                    if not rstate.get("cleared", False):
                        rstate["cleared"] = True
                        for eo in gs.env_objects:
                            if getattr(eo, "is_side_room_arch", False) and eo.room_type == "exit":
                                eo.locked = False
                        for _ in range(10):
                            gs.essence_drops.append(EssenceDrop(960, GROUND_Y - 40, amount=3))
                        pool = [k for k in RELIC_DEFS if k not in gs.run["relics"] + gs.run["relic_offered"]]
                        if pool and gs.player and gs.player.can_pickup_relic():
                            rid = random.choice(pool)
                            gs.run["relic_offered"].append(rid)
                            gs.relic_pickups.append(RelicPickup(960, GROUND_Y - 65, rid))
                            gs.announce("CURSED TRIAL CONQUERED — RELIC CLAIMED!", C_GOLD, 165)
                        else:
                            gs.meta["divine_essence"] += 45
                            gs.announce("CURSED TRIAL CONQUERED — +45 ESSENCE!", C_GOLD, 165)
                        audio.play("levelup", 0.85)
                        spawn_particles(960, GROUND_Y - 60, 28, [C_GOLD, C_WHITE, C_CYAN], speed=6.5, gravity=-0.06, streak=True)

                for d in gs.doors:
                    d.update(edt)
                    if d.locked and len(all_alive) == 0 and (not gs.boss_obj or not gs.boss_obj.alive):
                        d.unlock()

                if not gs.in_side_room and gs.player and gs.player.alive and len(all_alive) == 0 and (not gs.boss_obj or not gs.boss_obj.alive):
                    if any(not d.locked for d in gs.doors):
                        if gs.run.get("announced_clear_floor") != gs.run["floor"] and gs.state == "game" and not gs.rematch_mode:
                            gs.run["announced_clear_floor"] = gs.run["floor"]
                            msg = STORY_DIALOGUE["path_cleared"] if gs.meta["bosses_defeated"] == 0 else STORY_DIALOGUE["path_cleared_sanctum"]
                            gs.announce(msg, C_CYAN, 150)
                            spawn_particles(gs.player.rect.centerx, gs.player.rect.centery, 28, [C_CYAN, C_RUNEGLOW, C_WHITE, C_PURPLE], speed=6, gravity=-0.08, sz=(2, 7), life=(18, 42))

                door_triggered = next((d for d in gs.doors if d.is_open), None)
                if door_triggered:
                    _handle_door_transition(door_triggered)

                if gs.boss_obj and not gs.boss_obj.alive and gs.boss_obj.death_t <= 0:
                    if not gs.rematch_mode and not gs.run.get("victory_shown", False):
                        gs.run["victory_shown"] = True
                        gs.victory_summary_active = True
                    if not any(d.target == "sanctum_enter" for d in gs.doors):
                        ik = get_action_prompt("interact")
                        vd = Door(2500, gs.get_ground_y(2500) - 170, C_GOLD, f"ENTER SANCTUM [{ik}]", "sanctum_enter")
                        vd.locked = False
                        gs.doors.append(vd)
                        gs.announce(STORY_DIALOGUE["aetheria_death"], C_GOLD, 220)
                        audio.bgm("bgm_explore", audio.bgm_vol)

                if gs.combo_timer > 0:
                    gs.combo_timer -= dt_mult
                    if gs.combo_timer <= 0:
                        gs.combo_count = 0

                for ann in gs.announce_queue:
                    ann[2] -= dt_mult
                gs.announce_queue[:] = [a for a in gs.announce_queue if a[2] > 0]

                # Smooth 1.35x Dead Cells X/Y camera tracking with directional look-ahead
                gs.update_camera_tracking(dt_mult)

                audio.update_heartbeat(bool(
                    gs.player and gs.player.alive
                    and (gs.player.hp / max(1, gs.player.max_hp)) <= LOW_HP_THRESHOLD
                ))

            draw_game(gs.display_surf)

        # Rebinding overlay
        if gs.binding_action is not None:
            ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            ov.fill((0, 0, 0, 210))
            gs.display_surf.blit(ov, (0, 0))
            draw_text(
                gs.display_surf,
                f"PRESS KEY, MOUSE (1-5), OR GAMEPAD INPUT: {gs.binding_action.upper()}",
                assets.F_BIG,
                C_GOLD,
                WIDTH // 2,
                HEIGHT // 2,
                center=True,
            )
            draw_text(gs.display_surf, "PRESS [ESC] TO CANCEL", assets.F_SM, C_GREY, WIDTH // 2, HEIGHT // 2 + 60, center=True)

        # 0.25s Eclipse-Iris Wipe Transition (plus legacy fade fallback)
        if gs.iris_state != "none":
            draw_iris_overlay(gs.display_surf)
        elif gs.transition_t > 0:
            a = int(255 * min(1.0, gs.transition_t / 28.0))
            ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            ov.fill((0, 0, 0, a))
            gs.display_surf.blit(ov, (0, 0))
            gs.transition_t = max(0, gs.transition_t - 1)

        # Screen shake & present
        shake_x, shake_y = 0, 0
        if gs.screen_shake > 0:
            shake_x = random.randint(-int(gs.screen_shake), int(gs.screen_shake))
            shake_y = random.randint(-int(gs.screen_shake), int(gs.screen_shake))
            gs.screen_shake = max(0.0, gs.screen_shake - dt_mult * 0.8)
            gs.screen.fill((0, 0, 0))

        sw, sh = gs.screen.get_size()
        if (sw, sh) == (WIDTH, HEIGHT):
            gs.screen.blit(gs.display_surf, (shake_x, shake_y))
        else:
            gs.screen.blit(pygame.transform.scale(gs.display_surf, (sw, sh)), (shake_x, shake_y))
        pygame.display.flip()


if __name__ == "__main__":
    main()