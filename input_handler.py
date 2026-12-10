"""Keyboard, bindable mouse (LMB-Mouse 5), and SDL2 gamepad input helpers + menu & tab navigation."""
import math
import pygame
from audio import audio
from config import (
    LEGACY_PAD_INT_TO_TOKEN,
    MOUSE_BIND_TO_PRESSED_IDX,
    PAD_BIND_LABELS,
    STICK_DEADZONE,
    TRIGGER_THRESHOLD,
    format_bind_name,
    is_mouse_bind,
    mouse_button_to_bind,
)
from state import gs

try:
    from pygame._sdl2 import controller as sdl2_controller
    HAS_SDL2_CONTROLLER = True
except ImportError:
    sdl2_controller = None
    HAS_SDL2_CONTROLLER = False


# Standardized SDL2 button token -> pygame.CONTROLLER_BUTTON_* constant
SDL2_TOKEN_TO_BUTTON = {
    "A":          getattr(pygame, "CONTROLLER_BUTTON_A", 0),
    "B":          getattr(pygame, "CONTROLLER_BUTTON_B", 1),
    "X":          getattr(pygame, "CONTROLLER_BUTTON_X", 2),
    "Y":          getattr(pygame, "CONTROLLER_BUTTON_Y", 3),
    "BACK":       getattr(pygame, "CONTROLLER_BUTTON_BACK", 4),
    "START":      getattr(pygame, "CONTROLLER_BUTTON_START", 6),
    "L3":         getattr(pygame, "CONTROLLER_BUTTON_LEFTSTICK", 7),
    "R3":         getattr(pygame, "CONTROLLER_BUTTON_RIGHTSTICK", 8),
    "LB":         getattr(pygame, "CONTROLLER_BUTTON_LEFTSHOULDER", 9),
    "RB":         getattr(pygame, "CONTROLLER_BUTTON_RIGHTSHOULDER", 10),
    "DPAD_UP":    getattr(pygame, "CONTROLLER_BUTTON_DPAD_UP", 11),
    "DPAD_DOWN":  getattr(pygame, "CONTROLLER_BUTTON_DPAD_DOWN", 12),
    "DPAD_LEFT":  getattr(pygame, "CONTROLLER_BUTTON_DPAD_LEFT", 13),
    "DPAD_RIGHT": getattr(pygame, "CONTROLLER_BUTTON_DPAD_RIGHT", 14),
}

SDL2_BUTTON_TO_TOKEN = {v: k for k, v in SDL2_TOKEN_TO_BUTTON.items()}


# Module-level controller & edge-trigger runtime state
_controllers = {}          # device_index -> sdl2_controller.Controller
_active_controller = None  # Primary sdl2_controller.Controller
_prev_pad_state = {}       # action -> bool (previous frame)
_curr_pad_state = {}       # action -> bool (current frame)
_prev_pad_confirm = False
_prev_pad_back = False
_prev_pad_lb = False
_prev_pad_rb = False
_last_input_device = "kbm"  # "kbm" or "gamepad"


# ---------------------------------------------------------------------------
# Input Device Tracking (Dynamic HUD Prompts) & Focus-Loss Reset
# ---------------------------------------------------------------------------
def record_kbm_input():
    global _last_input_device
    _last_input_device = "kbm"
    if hasattr(gs, "last_input_device"):
        gs.last_input_device = "kbm"


def record_gamepad_input():
    global _last_input_device
    _last_input_device = "gamepad"
    if hasattr(gs, "last_input_device"):
        gs.last_input_device = "gamepad"


def get_active_input_device():
    return getattr(gs, "last_input_device", _last_input_device)


def clear_held_inputs():
    """Clear held KBM/Mouse states and pad edge triggers safely on Alt-Tab or state transition."""
    global _prev_pad_confirm, _prev_pad_back, _prev_pad_lb, _prev_pad_rb
    gs.held_keys.clear()
    gs.held_mouse_buttons.clear()
    _prev_pad_state.clear()
    _curr_pad_state.clear()
    _prev_pad_confirm = False
    _prev_pad_back = False
    _prev_pad_lb = False
    _prev_pad_rb = False


def normalize_pad_bind(bind_val):
    """Normalize legacy integer pad_binds or lowercase tokens into standard SDL2 tokens."""
    if isinstance(bind_val, int):
        return LEGACY_PAD_INT_TO_TOKEN.get(bind_val, "A")
    if isinstance(bind_val, str):
        return bind_val.upper()
    return None


def get_action_prompt(action):
    """Return the active display prompt for an action based on last-used input device."""
    if get_active_input_device() == "gamepad" and has_controller():
        token = normalize_pad_bind(gs.meta.get("pad_binds", {}).get(action))
        if token:
            return PAD_BIND_LABELS.get(token, token)
    code = gs.meta.get("binds", {}).get(action, -1)
    return format_bind_name(code)


# ---------------------------------------------------------------------------
# SDL2 Controller Lifecycle, Hot-Plug & Rumble
# ---------------------------------------------------------------------------
def has_controller():
    return _active_controller is not None or bool(gs.joysticks)


def _sync_active_controller():
    global _active_controller
    _active_controller = next(iter(_controllers.values()), None)
    if hasattr(gs, "active_controller"):
        gs.active_controller = _active_controller


def init_controllers():
    """Initialize SDL2 GameController subsystem (with legacy Joystick fallback)."""
    global _controllers
    _controllers.clear()

    if not pygame.joystick.get_init():
        pygame.joystick.init()

    gs.joysticks.clear()
    for i in range(pygame.joystick.get_count()):
        try:
            joy = pygame.joystick.Joystick(i)
            if not joy.get_init():
                joy.init()
            gs.joysticks.append(joy)
        except pygame.error:
            pass

    if HAS_SDL2_CONTROLLER:
        try:
            if not sdl2_controller.get_init():
                sdl2_controller.init()
            for i in range(sdl2_controller.get_count()):
                if sdl2_controller.is_controller(i):
                    try:
                        ctrl = sdl2_controller.Controller(i)
                        _controllers[i] = ctrl
                    except pygame.error:
                        pass
        except pygame.error:
            pass

    _sync_active_controller()
    return _active_controller is not None or bool(gs.joysticks)


def handle_controller_event(event):
    """Handle hot-plug controller events and device tracking.

    Returns:
        "connected"    if a new controller was attached,
        "disconnected" if the active controller was removed (caller should auto-pause),
        None           otherwise.
    """
    etype = event.type

    if etype in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
        record_kbm_input()
        return None

    if etype in (
        pygame.JOYBUTTONDOWN,
        pygame.JOYHATMOTION,
        getattr(pygame, "CONTROLLERBUTTONDOWN", -1),
    ):
        record_gamepad_input()
        return None

    if etype == getattr(pygame, "CONTROLLERAXISMOTION", -1):
        if abs(event.value) > int(32767 * max(STICK_DEADZONE, 0.35)):
            record_gamepad_input()
        return None

    if etype in (
        getattr(pygame, "CONTROLLERDEVICEADDED", -1),
        pygame.JOYDEVICEADDED,
    ):
        init_controllers()
        record_gamepad_input()
        return "connected"

    if etype in (
        getattr(pygame, "CONTROLLERDEVICEREMOVED", -1),
        pygame.JOYDEVICEREMOVED,
    ):
        was_using_pad = (get_active_input_device() == "gamepad") or has_controller()
        for ctrl in list(_controllers.values()):
            try:
                if not ctrl.attached():
                    ctrl.quit()
            except pygame.error:
                pass
        init_controllers()
        if was_using_pad and not has_controller():
            return "disconnected"
        return None

    return None


def rumble(low_freq=0.35, high_freq=0.55, duration_ms=90):
    """Trigger gamepad haptics safely if enabled in settings."""
    if not gs.meta.get("rumble_enabled", True):
        return
    if get_active_input_device() != "gamepad":
        return

    low = max(0.0, min(1.0, float(low_freq)))
    high = max(0.0, min(1.0, float(high_freq)))
    dur = max(10, int(duration_ms))

    if _active_controller is not None:
        try:
            _active_controller.rumble(low, high, dur)
            return
        except (pygame.error, AttributeError):
            pass

    if gs.joysticks:
        try:
            gs.joysticks[0].rumble(low, high, dur)
        except (pygame.error, AttributeError):
            pass


# ---------------------------------------------------------------------------
# Deadzone & Analog Helpers
# ---------------------------------------------------------------------------
def _apply_radial_deadzone(x, y, deadzone=STICK_DEADZONE):
    """Apply a smooth rescaled radial deadzone to a 2D analog stick."""
    mag = math.hypot(x, y)
    if mag < deadzone:
        return 0.0, 0.0
    clamped = min(1.0, mag)
    scaled = (clamped - deadzone) / (1.0 - deadzone)
    nx = (x / mag) * scaled
    ny = (y / mag) * scaled
    return nx, ny


def _norm_sdl2_axis(raw_val):
    return max(-1.0, min(1.0, raw_val / 32767.0))


def _norm_sdl2_trigger(raw_val):
    return max(0.0, min(1.0, raw_val / 32767.0))


# ---------------------------------------------------------------------------
# Mouse & Keyboard Helpers (Bindable Mouse Buttons Supported)
# ---------------------------------------------------------------------------
def mouse_button_held(bind_code):
    """Return True if the encoded mouse bind (LMB..MOUSE_5) is currently held."""
    idx = MOUSE_BIND_TO_PRESSED_IDX.get(bind_code)
    if idx is None:
        return False
    held_map = getattr(gs, "held_mouse_buttons", None)
    if held_map and held_map.get(bind_code, False):
        return True
    try:
        pressed = pygame.mouse.get_pressed(5)
        return bool(pressed[idx])
    except (pygame.error, IndexError):
        return False


def key_pressed(keys, action):
    """Check if an action's keyboard or mouse bind is currently held down."""
    code = gs.meta["binds"].get(action, -1)
    if is_mouse_bind(code):
        return mouse_button_held(code)
    if gs.held_keys.get(code, False):
        return True
    try:
        return bool(keys[code])
    except IndexError:
        return False


def safe_key(keys, keycode):
    """Safely check any keycode or encoded mouse bind without IndexError."""
    if is_mouse_bind(keycode):
        return mouse_button_held(keycode)
    if gs.held_keys.get(keycode, False):
        return True
    try:
        return bool(keys[keycode])
    except IndexError:
        return False


def capture_rebind_event(event):
    """Extract a valid keyboard key or bindable mouse button code from a Pygame event."""
    if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
            return None
        record_kbm_input()
        return event.key
    if event.type == pygame.MOUSEBUTTONDOWN:
        mbind = mouse_button_to_bind(event.button)
        if mbind is not None:
            record_kbm_input()
            return mbind
    return None


def is_action_pressed(action_key, event=None):
    """Check if an action was triggered by a Keyboard, Mouse, or Gamepad event."""
    bind_code = gs.meta["binds"].get(action_key)

    if event is not None:
        if event.type == pygame.KEYDOWN and not is_mouse_bind(bind_code):
            if event.key == bind_code:
                record_kbm_input()
                return True

        if event.type == pygame.MOUSEBUTTONDOWN and is_mouse_bind(bind_code):
            if mouse_button_to_bind(event.button) == bind_code:
                record_kbm_input()
                return True

        pad_token = normalize_pad_bind(gs.meta.get("pad_binds", {}).get(action_key))
        if event.type == getattr(pygame, "CONTROLLERBUTTONDOWN", -1):
            if SDL2_BUTTON_TO_TOKEN.get(event.button) == pad_token:
                record_gamepad_input()
                return True
        elif event.type == pygame.JOYBUTTONDOWN:
            if _active_controller is None:
                raw_bind = gs.meta.get("pad_binds", {}).get(action_key)
                if event.button == raw_bind or LEGACY_PAD_INT_TO_TOKEN.get(event.button) == pad_token:
                    record_gamepad_input()
                    return True

    if event is None:
        if action_key == "interact" and gs.frame_interact_pressed:
            return True
        if action_key == "jump" and gs.frame_jump_pressed:
            return True
        if is_action_just_pressed(action_key):
            return True

    return False


# ---------------------------------------------------------------------------
# Gamepad Polling & Edge-Triggered State
# ---------------------------------------------------------------------------
def _poll_sdl2_controller(ctrl):
    """Read standardized buttons, triggers, and deadzoned sticks via SDL2."""
    inputs = {}
    if not ctrl.attached():
        return inputs

    lt_val = _norm_sdl2_trigger(ctrl.get_axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT))
    rt_val = _norm_sdl2_trigger(ctrl.get_axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT))
    lt_pressed = lt_val >= TRIGGER_THRESHOLD
    rt_pressed = rt_val >= TRIGGER_THRESHOLD

    for action, raw_bind in gs.meta.get("pad_binds", {}).items():
        token = normalize_pad_bind(raw_bind)
        if token == "LT":
            inputs[action] = lt_pressed
        elif token == "RT":
            inputs[action] = rt_pressed
        elif token in SDL2_TOKEN_TO_BUTTON:
            inputs[action] = bool(ctrl.get_button(SDL2_TOKEN_TO_BUTTON[token]))

    d_x = 0.0
    d_y = 0.0
    if ctrl.get_button(pygame.CONTROLLER_BUTTON_DPAD_LEFT):
        d_x -= 1.0
    if ctrl.get_button(pygame.CONTROLLER_BUTTON_DPAD_RIGHT):
        d_x += 1.0
    if ctrl.get_button(pygame.CONTROLLER_BUTTON_DPAD_UP):
        d_y -= 1.0
    if ctrl.get_button(pygame.CONTROLLER_BUTTON_DPAD_DOWN):
        d_y += 1.0

    lx = _norm_sdl2_axis(ctrl.get_axis(pygame.CONTROLLER_AXIS_LEFTX))
    ly = _norm_sdl2_axis(ctrl.get_axis(pygame.CONTROLLER_AXIS_LEFTY))
    lx, ly = _apply_radial_deadzone(lx, ly, STICK_DEADZONE)

    if abs(lx) > 0.0:
        inputs["dir_x"] = lx
    elif d_x != 0.0:
        inputs["dir_x"] = d_x

    if abs(ly) > 0.0:
        inputs["dir_y"] = ly
    elif d_y != 0.0:
        inputs["dir_y"] = d_y

    rx = _norm_sdl2_axis(ctrl.get_axis(pygame.CONTROLLER_AXIS_RIGHTX))
    ry = _norm_sdl2_axis(ctrl.get_axis(pygame.CONTROLLER_AXIS_RIGHTY))
    rx, ry = _apply_radial_deadzone(rx, ry, STICK_DEADZONE)
    if rx != 0.0 or ry != 0.0:
        inputs["aim_x"] = rx
        inputs["aim_y"] = ry

    if (
        any(bool(v) for k, v in inputs.items() if k not in ("dir_x", "dir_y", "aim_x", "aim_y"))
        or abs(inputs.get("dir_x", 0.0)) > 0.0
        or abs(inputs.get("dir_y", 0.0)) > 0.0
        or abs(inputs.get("aim_x", 0.0)) > 0.0
        or abs(inputs.get("aim_y", 0.0)) > 0.0
    ):
        record_gamepad_input()

    return inputs


def _poll_legacy_joystick(joy):
    """Fallback polling for non-SDL2-mapped generic joysticks."""
    inputs = {}
    try:
        num_btn = joy.get_numbuttons()
        num_axes = joy.get_numaxes()
        for action, raw_bind in gs.meta.get("pad_binds", {}).items():
            token = normalize_pad_bind(raw_bind)
            if token == "LT":
                if (num_axes > 4 and joy.get_axis(4) > TRIGGER_THRESHOLD) or (num_axes > 2 and joy.get_axis(2) > TRIGGER_THRESHOLD):
                    inputs[action] = True
            elif token == "RT":
                if (num_axes > 5 and joy.get_axis(5) > TRIGGER_THRESHOLD) or (num_axes > 2 and joy.get_axis(2) < -TRIGGER_THRESHOLD):
                    inputs[action] = True
            elif isinstance(raw_bind, int) and raw_bind < num_btn:
                inputs[action] = bool(joy.get_button(raw_bind))

        if joy.get_numhats() > 0:
            hat = joy.get_hat(0)
            if hat[0] != 0:
                inputs["dir_x"] = float(hat[0])
            if hat[1] != 0:
                inputs["dir_y"] = float(-hat[1])

        if num_axes >= 2:
            lx, ly = _apply_radial_deadzone(joy.get_axis(0), joy.get_axis(1), STICK_DEADZONE)
            if lx != 0.0:
                inputs["dir_x"] = lx
            if ly != 0.0:
                inputs["dir_y"] = ly

        if num_axes >= 4:
            rx, ry = _apply_radial_deadzone(joy.get_axis(2), joy.get_axis(3), STICK_DEADZONE)
            if rx != 0.0 or ry != 0.0:
                inputs["aim_x"] = rx
                inputs["aim_y"] = ry

        if (
            any(bool(v) for k, v in inputs.items() if k not in ("dir_x", "dir_y", "aim_x", "aim_y"))
            or abs(inputs.get("dir_x", 0.0)) > 0.0
            or abs(inputs.get("dir_y", 0.0)) > 0.0
        ):
            record_gamepad_input()
    except pygame.error:
        pass
    return inputs


def get_gamepad_inputs():
    """Poll the active controller and update edge-triggered press states."""
    global _prev_pad_state, _curr_pad_state
    _prev_pad_state = dict(_curr_pad_state)
    inputs = {}

    if _active_controller is not None:
        try:
            inputs = _poll_sdl2_controller(_active_controller)
        except pygame.error:
            inputs = {}
    elif gs.joysticks:
        inputs = _poll_legacy_joystick(gs.joysticks[0])

    _curr_pad_state = {
        k: bool(v)
        for k, v in inputs.items()
        if k not in ("dir_x", "dir_y", "aim_x", "aim_y")
    }

    for action, is_down in _curr_pad_state.items():
        if is_down and not _prev_pad_state.get(action, False):
            inputs[f"{action}_just_pressed"] = True

    return inputs


def is_action_just_pressed(action):
    """Return True on the single frame a gamepad button/trigger transitions Up -> Down."""
    return bool(_curr_pad_state.get(action, False)) and not bool(_prev_pad_state.get(action, False))


def get_pad_tab_delta():
    """Return -1 (LB) or +1 (RB) on a fresh shoulder-button press for switching Forge/Codex tabs."""
    global _prev_pad_lb, _prev_pad_rb
    if not has_controller():
        _prev_pad_lb = False
        _prev_pad_rb = False
        return 0

    lb = False
    rb = False
    if _active_controller is not None:
        try:
            if _active_controller.attached():
                lb = bool(_active_controller.get_button(pygame.CONTROLLER_BUTTON_LEFTSHOULDER))
                rb = bool(_active_controller.get_button(pygame.CONTROLLER_BUTTON_RIGHTSHOULDER))
        except pygame.error:
            return 0
    elif gs.joysticks:
        joy = gs.joysticks[0]
        try:
            nb = joy.get_numbuttons()
            lb = nb > 4 and bool(joy.get_button(4))
            rb = nb > 5 and bool(joy.get_button(5))
        except pygame.error:
            return 0

    delta = 0
    if lb and not _prev_pad_lb:
        record_gamepad_input()
        delta = -1
    elif rb and not _prev_pad_rb:
        record_gamepad_input()
        delta = 1
    _prev_pad_lb = lb
    _prev_pad_rb = rb
    return delta


# ---------------------------------------------------------------------------
# Gamepad Menu Navigation (SDL2 + Legacy Fallback)
# ---------------------------------------------------------------------------
def handle_gamepad_menu_nav(dt_mult):
    """Navigate any active menu rect list using D-Pad/Left Stick, edge-triggered A (confirm), and B (back)."""
    global _prev_pad_confirm, _prev_pad_back
    if not has_controller() or not gs.current_menu_rects:
        return

    if gs.pad_menu_cooldown > 0:
        gs.pad_menu_cooldown = max(0.0, gs.pad_menu_cooldown - dt_mult)

    nav_x = 0.0
    nav_y = 0.0
    confirm = False
    back = False

    if _active_controller is not None:
        try:
            if not _active_controller.attached():
                return
            if _active_controller.get_button(pygame.CONTROLLER_BUTTON_DPAD_UP):
                nav_y = -1.0
            elif _active_controller.get_button(pygame.CONTROLLER_BUTTON_DPAD_DOWN):
                nav_y = 1.0
            else:
                ly = _norm_sdl2_axis(_active_controller.get_axis(pygame.CONTROLLER_AXIS_LEFTY))
                if abs(ly) >= 0.50:
                    nav_y = ly

            if _active_controller.get_button(pygame.CONTROLLER_BUTTON_DPAD_LEFT):
                nav_x = -1.0
            elif _active_controller.get_button(pygame.CONTROLLER_BUTTON_DPAD_RIGHT):
                nav_x = 1.0
            else:
                lx = _norm_sdl2_axis(_active_controller.get_axis(pygame.CONTROLLER_AXIS_LEFTX))
                if abs(lx) >= 0.55:
                    nav_x = lx

            confirm = bool(_active_controller.get_button(pygame.CONTROLLER_BUTTON_A))
            back = bool(_active_controller.get_button(pygame.CONTROLLER_BUTTON_B))
        except pygame.error:
            return
    elif gs.joysticks:
        joy = gs.joysticks[0]
        try:
            hat = joy.get_hat(0) if joy.get_numhats() > 0 else (0, 0)
            ax = joy.get_axis(0) if joy.get_numaxes() > 0 else 0.0
            ay = joy.get_axis(1) if joy.get_numaxes() > 1 else 0.0
            if hat[1] == 1 or ay < -0.5:
                nav_y = -1.0
            elif hat[1] == -1 or ay > 0.5:
                nav_y = 1.0
            if hat[0] == -1 or ax < -0.55:
                nav_x = -1.0
            elif hat[0] == 1 or ax > 0.55:
                nav_x = 1.0
            confirm = joy.get_numbuttons() > 0 and bool(joy.get_button(0))
            back = joy.get_numbuttons() > 1 and bool(joy.get_button(1))
        except pygame.error:
            return

    if gs.pad_menu_cooldown <= 0:
        if nav_y < -0.45 or nav_x < -0.55:
            record_gamepad_input()
            gs.pad_menu_idx = (gs.pad_menu_idx - 1) % len(gs.current_menu_rects)
            gs.pad_menu_cooldown = 10.5
            audio.play("hit", 0.12, category="ui", pitch_var=False)
        elif nav_y > 0.45 or nav_x > 0.55:
            record_gamepad_input()
            gs.pad_menu_idx = (gs.pad_menu_idx + 1) % len(gs.current_menu_rects)
            gs.pad_menu_cooldown = 10.5
            audio.play("hit", 0.12, category="ui", pitch_var=False)

    if confirm and not _prev_pad_confirm:
        record_gamepad_input()
        idx = gs.pad_menu_idx % len(gs.current_menu_rects)
        vx, vy = gs.current_menu_rects[idx].center
        wx, wy = gs.virtual_to_window(vx, vy)
        pygame.mouse.set_pos((wx, wy))
        ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": pygame.BUTTON_LEFT, "pos": (wx, wy)})
        pygame.event.post(ev)
        gs.pad_menu_cooldown = 12.0
    elif back and not _prev_pad_back:
        record_gamepad_input()
        ev = pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE, "mod": 0, "unicode": ""})
        pygame.event.post(ev)
        gs.pad_menu_cooldown = 12.0

    _prev_pad_confirm = confirm
    _prev_pad_back = back