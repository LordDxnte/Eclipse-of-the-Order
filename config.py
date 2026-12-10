"""Configuration, constants, dark-gothic palette, 5-floor biomes, 20-upgrade Forge, Relics, Feats & Ascensions."""
import os
import sys
import pygame

# Virtual internal resolution (HUD & Menus render crisp at 1:1; gameplay world zooms at CAMERA_ZOOM)
WIDTH, HEIGHT = 1920, 1080
CAMERA_ZOOM = 1.35
IRIS_TRANSITION_DUR = 16       # ~0.25s Eclipse-Iris room transition at 60 FPS

RESOLUTIONS = [
    (1280, 720), (1366, 768), (1600, 900), (1920, 1080),
    (1920, 1200), (2560, 1440), (2560, 1600), (3840, 2160),
    (1280, 800), (1440, 900),
]

DEFAULT_FLOOR_W = 6400
GROUND_Y = 810
COMBO_WINDOW = 200
VERSION = "v2.0"
SAVE_SLOTS = 3
TOTAL_FLOORS = 5               # F1 Keep, F2 Nave, F3 Ossuary (Vaelor), F4 Spire, F5 Throne (Aetheria)

# ---------------------------------------------------------------------------
# Bindable Mouse Button Encoding (negative IDs avoid K_* collisions)
# ---------------------------------------------------------------------------
MOUSE_LMB = -101
MOUSE_MMB = -102
MOUSE_RMB = -103
MOUSE_4   = -106
MOUSE_5   = -107

PYGAME_BTN_TO_MOUSE_BIND = {
    pygame.BUTTON_LEFT:   MOUSE_LMB,
    pygame.BUTTON_MIDDLE: MOUSE_MMB,
    pygame.BUTTON_RIGHT:  MOUSE_RMB,
    pygame.BUTTON_X1:     MOUSE_4,
    pygame.BUTTON_X2:     MOUSE_5,
}

MOUSE_BIND_TO_PYGAME_BTN = {v: k for k, v in PYGAME_BTN_TO_MOUSE_BIND.items()}

MOUSE_BIND_TO_PRESSED_IDX = {
    MOUSE_LMB: 0,
    MOUSE_MMB: 1,
    MOUSE_RMB: 2,
    MOUSE_4:   3,
    MOUSE_5:   4,
}

MOUSE_BIND_LABELS = {
    MOUSE_LMB: "LMB",
    MOUSE_MMB: "MMB",
    MOUSE_RMB: "RMB",
    MOUSE_4:   "MOUSE 4",
    MOUSE_5:   "MOUSE 5",
}


def is_mouse_bind(code):
    return isinstance(code, int) and code in MOUSE_BIND_TO_PYGAME_BTN


def mouse_button_to_bind(pygame_btn):
    """Convert a Pygame MOUSEBUTTONDOWN button int to our bind code (None for scroll wheel)."""
    return PYGAME_BTN_TO_MOUSE_BIND.get(pygame_btn)


def bind_to_mouse_button(code):
    """Convert our encoded mouse bind code back to a Pygame button int."""
    return MOUSE_BIND_TO_PYGAME_BTN.get(code)


def format_bind_name(code):
    """Return a clean human-readable label for any keyboard key or mouse button bind."""
    if is_mouse_bind(code):
        return MOUSE_BIND_LABELS.get(code, "MOUSE")
    if isinstance(code, int) and code >= 0:
        name = pygame.key.name(code).upper()
        replacements = {
            "LEFT SHIFT": "LSHIFT",
            "RIGHT SHIFT": "RSHIFT",
            "LEFT CTRL": "LCTRL",
            "RIGHT CTRL": "RCTRL",
            "LEFT ALT": "LALT",
            "RIGHT ALT": "RALT",
            "LEFT META": "CMD",
            "RIGHT META": "RCMD",
            "LEFT SUPER": "CMD",
            "RIGHT SUPER": "RCMD",
            "RETURN": "ENTER",
            "ESCAPE": "ESC",
        }
        return replacements.get(name, name)
    return "NONE"


# ---------------------------------------------------------------------------
# Controller Constants
# ---------------------------------------------------------------------------
STICK_DEADZONE = 0.20
TRIGGER_THRESHOLD = 0.50

PAD_BIND_LABELS = {
    "A":          "A",
    "B":          "B",
    "X":          "X",
    "Y":          "Y",
    "LB":         "LB",
    "RB":         "RB",
    "LT":         "LT",
    "RT":         "RT",
    "BACK":       "BACK",
    "START":      "START",
    "L3":         "L3",
    "R3":         "R3",
    "DPAD_UP":    "D-UP",
    "DPAD_DOWN":  "D-DOWN",
    "DPAD_LEFT":  "D-LEFT",
    "DPAD_RIGHT": "D-RIGHT",
}

LEGACY_PAD_INT_TO_TOKEN = {
    0: "A",
    1: "B",
    2: "X",
    3: "Y",
    4: "LB",
    5: "RB",
    6: "BACK",
    7: "START",
    8: "L3",
    9: "R3",
    10: "DPAD_UP",
}


# ---------------------------------------------------------------------------
# Numeric HP, Rally, Eclipse Vessel & Sekiro Posture Constants
# ---------------------------------------------------------------------------
BASE_MAX_HP = 100
HP_PER_SANCTUM_UPGRADE = 15
LOW_HP_THRESHOLD = 0.25         # <= 25% HP triggers crimson vignette & heartbeat
HURT_IFRAMES = 27               # ~0.45s at 60 FPS (anti-stunlock grace window)

# Rally (delayed white damage bar recoverable via Parries / Deathblows)
RALLY_DURATION = 120            # 2.0s at 60 FPS before white bar begins draining
RALLY_DRAIN_RATE = 0.75         # HP drained per frame after timer expires
RALLY_PARRY_RECOVER_PCT = 0.50  # Recover 50% of active rally pool on Parry
RALLY_DEATHBLOW_RECOVER_PCT = 0.65

# Eclipse Vessel (combat-charged healing system)
VESSEL_BASE_MAX_CHARGES = 2
VESSEL_MAX_CAP = 4
VESSEL_HEAL_AMOUNT = 38
VESSEL_CHARGE_MAX = 100.0
VESSEL_GAIN_SLASH = 6.5
VESSEL_GAIN_HEAVY = 11.0
VESSEL_GAIN_PARRY = 24.0
VESSEL_GAIN_DODGE = 18.0
VESSEL_GAIN_DEATHBLOW = 32.0
VESSEL_GAIN_KILL = 12.0

# Sekiro-Style Posture System (0% - 100%)
POSTURE_MAX = 100.0
POSTURE_REGEN_DELAY = 150       # 2.5s at 60 FPS without hit/parry before posture decays
POSTURE_BASE_REGEN = 0.28       # Base posture recovered per frame at 100% HP
POSTURE_MIN_REGEN_MULT = 0.25   # At very low HP, posture recovers at 25% normal speed
POSTURE_DEATHBLOW_WINDOW = 180  # 3.0s window to execute once broken before partial recovery

POSTURE_DMG = {
    "slash_1":     14.0,
    "slash_2":     17.0,
    "finisher":    28.0,
    "reaper":      14.0,        # Backwards-compat alias
    "executioner": 26.0,        # Backwards-compat alias
    "parry":       44.0,
    "bolt":        11.0,
    "deflect":     50.0,
    "plunge":      32.0,
    "cleave":      36.0,
}

# Numeric damage dealt by enemies & hazards to the player (100 base HP scale)
ENEMY_DAMAGE_TABLE = {
    "grunt":          14,
    "stalker":        18,
    "bulwark":        26,
    "wraith":         16,
    "wraith_bolt":    16,
    "seraph":         20,
    "champion":       28,
    "vaelor":         26,
    "aetheria":       30,
    "aetheria_heavy": 38,
    "hazard_spike":   15,
    "hazard_fire":    18,
    "hazard_water":   8,
    "hazard_void":    20,
}

# Effective Posture pool multiplier per enemy archetype (1.0 = 100 posture)
ENEMY_POSTURE_MULT = {
    "grunt":    1.0,
    "wraith":   0.85,
    "stalker":  1.10,
    "seraph":   1.15,
    "bulwark":  1.45,
    "elite":    1.35,
    "champion": 1.85,
    "vaelor":   2.60,
    "aetheria": 3.20,
}

# ---------------------------------------------------------------------------
# Economy, Rotating Merchant, Blood Tithe & Blood Altar Constants
# ---------------------------------------------------------------------------
MERCHANT_REROLL_BASE = 20
MERCHANT_REROLL_STEP = 15
MERCHANT_RELIC_COST = 55
MERCHANT_TRINKET_COST = 35
MERCHANT_BLOOD_TITHE_HP_RATIO = 0.45   # Pay ~45% of Essence cost as HP when broke
BLOOD_ALTAR_MAX_HP_PCT = 0.20          # Sacrifice 20% Max HP for a guaranteed high-tier Relic
BLOOD_ALTAR_HP_COST = 20               # Minimum / fallback HP floor
BLOOD_ALTAR_ESSENCE_REWARD = 65

# Dark-Gothic Color Palette
BG         = (4, 2, 10)
C_OBSIDIAN = (11, 8, 19)
C_VOID     = (20, 0, 45)
C_STONE    = (48, 42, 58)
C_STONE2   = (72, 64, 86)
C_TARNISH  = (178, 146, 86)
C_BRONZE   = (124, 94, 52)
C_PARCH    = (216, 200, 166)
C_PARCH2   = (170, 148, 112)
C_SEPIA    = (115, 85, 45)
C_RUNEGLOW = (178, 118, 255)
C_WHITE    = (242, 236, 255)
C_RED      = (205, 36, 44)
C_CRIMSON  = (176, 20, 38)
C_DKRED    = (88, 8, 12)
C_ORANGE   = (255, 138, 0)
C_YELLOW   = (252, 218, 0)
C_CYAN     = (75, 215, 252)
C_TEAL     = (64, 212, 188)
C_PURPLE   = (155, 55, 252)
C_GREY     = (82, 80, 96)
C_GOLD     = (248, 204, 56)
C_HOLY     = (252, 242, 175)
C_PLAGUE   = (68, 208, 92)
C_BLOOD    = (158, 12, 32)
C_SILVER   = (188, 190, 212)

RARITY_COLORS = {
    "common": C_SILVER,
    "rare":   C_CYAN,
    "cursed": C_CRIMSON,
    "boss":   C_GOLD,
}


def get_base_dir():
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def asset(filename):
    return os.path.join(get_base_dir(), "assets", filename)


def get_user_data_dir():
    """Return a writable directory for saves & Run Cards across Windows, macOS (.app safe), and Linux."""
    if getattr(sys, "frozen", False):
        if sys.platform == "darwin":
            d = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Eclipse of the Order")
            os.makedirs(d, exist_ok=True)
            return d
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_save_path(slot=0):
    save_dir = get_user_data_dir()
    if slot == 0:
        return os.path.join(save_dir, "eclipse_save.json")
    return os.path.join(save_dir, f"eclipse_save_slot{slot}.json")


def get_run_cards_dir():
    out_dir = os.path.join(get_user_data_dir(), "run_cards")
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


STORY_DIALOGUE = {
    "floor_1_start": "FLOOR {floor}  — {entities} ENTITIES DETECTED",
    "path_cleared": "PATH CLEARED — PROCEED",
    "path_cleared_sanctum": "PATH CLEARED — PROCEED • OR VISIT THE INEVITABLE",
    "opening_first": "Rise, last Executioner. Sovereign Aetheria chained the Eclipse to seize eternity and cast our Order into the Abyss—take up the scythe.",
    "opening_loop": "The Abyss returns you to the Outer Keep, Executioner. Carry every scar of the previous loop—Aetheria still drinks our stolen sun.",
    "opening_master": "Even shattered, Aetheria's usurped Eclipse twists the loop deeper. Walk the Keep once more—let the Order's last vow outlive her.",
    "sanctum_welcome": "I am the fractured echo of the Order's Founder, bound between loops. Bring me Divine Essence and we will reforge every discipline we lost.",
    "sanctum_midrun": "You bleed, yet the scythe still sings. Strengthen your Forge vows—Floor {next_f} answers directly to Aetheria's gilded choir.",
    "sanctum_boss_ready": "Beyond the Astral Spire lies the Eclipse Throne. Aetheria hijacked our convergence to become undying—sever her light at the root.",
    "sanctum_master_mode": "Her false divinity broke, yet the Eclipse remembers its usurper. Ascension {curse} thickens the Abyss—endure, last Executioner.",
    "inevitable_talk_first": "Every drop of Essence remembers the Order we swore to guard. Step to my Forge—choose your path of Offense, Vitality, Void, or Fate.",
    "inevitable_talk_midrun": "The Spire watches your climb. Temper your blade well before stepping back into her light.",
    "inevitable_talk_post_boss": "You proved a god can bleed. Let us sharpen that verdict for the Ascensions ahead.",
    "vaelor_greet": "Halt, Executioner. I am Vaelor, Inquisitor of the Sunken Ossuary. None pass these flooded vaults unless their parry answers my censer.",
    "vaelor_p2": "Magnificent! My blade remembers the old rhythm—let the eclipse-fire rain down upon the ossuary!",
    "vaelor_defeat": "Well parried, brother... Take my Inquisitor's Seal and climb the Spire. End her stolen dawn...",
    "boss_greet": "The last Executioner crawls from the Abyss... Did the Founder's ghost truly send a broken blade to unseat an immortal?",
    "boss_p2": "Enough! Four Astral Seals bind the Eclipse to my heart—shatter my Runic Barrier if you dare!",
    "boss_p3": "My seals... shattered?! Then witness the price of stolen eternity—I AM THE ECLIPSE! KNEEL!",
    "boss_true_p3": "No... the chains break ENTIRELY! Behold the Eclipse Unbound—let your Order burn in pure starlight!",
    "boss_defeat": "Impossible... the sun slips my grasp... Even in my ruin, Executioner, the Order will never wake...",
    "boss_keys_found": "RUNIC BARRIER SHATTERED — STRIKE NOW!",
    "aetheria_death": "AETHERIA SLAIN — THE SANCTUM OPENS",
    "inevitable_prompt": "Press {key} to open The Inevitable's Forge",
    "training_welcome": "TRAINING GROUNDS — LIVE DPS & POSTURE LAB",
}

SPEAKER_DEFS = {
    "inevitable": {
        "name": "THE INEVITABLE",
        "title": "ECHO OF THE ORDER'S FOUNDER",
        "color": C_RUNEGLOW,
        "border": C_PURPLE,
        "bg": (14, 10, 28),
    },
    "vaelor": {
        "name": "VAELOR",
        "title": "THE HOLLOW INQUISITOR",
        "color": C_TEAL,
        "border": C_ORANGE,
        "bg": (12, 20, 26),
    },
    "aetheria": {
        "name": "SOVEREIGN AETHERIA",
        "title": "THE GILDED ECLIPSE",
        "color": C_GOLD,
        "border": C_RED,
        "bg": (26, 10, 14),
    },
    "monolith": {
        "name": "ORDER MONOLITH",
        "title": "INSCRIBED REMEMBRANCE",
        "color": C_CYAN,
        "border": C_PARCH2,
        "bg": (12, 16, 28),
    },
    "merchant": {
        "name": "VEILED PEDDLER",
        "title": "COLLECTOR OF ASH",
        "color": C_CYAN,
        "border": C_CYAN,
        "bg": (10, 16, 26),
    },
}

LORE_FRAGMENTS = {
    1: [
        {
            "id": "keep_vow",
            "title": "OATH OF THE DARK SUN",
            "lines": [
                "Before Aetheria wore the crown, the Order swore by scythe and veil never to let the Eclipse blaze unbridled.",
                "We kept the sun slumbering in obsidian chains so mortals might dream without turning to ash.",
            ],
        },
        {
            "id": "keep_exile",
            "title": "NIGHT OF THE RED CONVERGENCE",
            "lines": [
                "When she severed the High Warden's throat, Aetheria turned the Eclipse inward and drank its golden marrow.",
                "Her former brothers were hurled into the Outer Abyss—only the Executioner's bell still calls you upward.",
            ],
        },
    ],
    2: [
        {
            "id": "nave_usurpation",
            "title": "ASHES OF THE CHOIR",
            "lines": [
                "These vaulted stones once echoed with silver hymns; Aetheria drowned them in sacred flame to feed her ascent.",
                "Even now, the Crimson Nave bleeds whenever the usurped sun crosses zenith.",
            ],
        },
        {
            "id": "nave_stalkers",
            "title": "THE HOLLOWED LANCERS",
            "lines": [
                "Watch the Ash Stalkers closely—once they were swift scouts of the Order, sworn to shadow and steel.",
                "When they crouch and their blade catches a crimson glint, meet their lunge head-on to shatter their poise.",
            ],
        },
    ],
    3: [
        {
            "id": "ossuary_flood",
            "title": "THE DROWNED CATACOMBS",
            "lines": [
                "When the Order fell, the Ossuary's aqueducts burst with black ink and cursed groundwater.",
                "Step out of the flooded basins quickly—its cold tide bites bone and drags both hunter and prey alike.",
            ],
        },
        {
            "id": "ossuary_inquisitor",
            "title": "VAELOR'S VIGIL",
            "lines": [
                "Inquisitor Vaelor refused to flee the Ossuary when Aetheria sealed its gates. His swinging censer still tests every challenger.",
                "Read his three-beat cadence and deflect the censer sparks back to crack his stance.",
            ],
        },
    ],
    4: [
        {
            "id": "spire_founder",
            "title": "SHARD OF THE FOUNDER",
            "lines": [
                "Before his flesh turned to salt, the First Founder tore his waking echo free and hid it in the Sanctum between loops.",
                "Call him The Inevitable: he remembers every Executioner who fell climbing back toward the Throne.",
            ],
        },
        {
            "id": "spire_throne",
            "title": "THE FOUR ASTRAL SEALS",
            "lines": [
                "High in the Eclipse Throne, four Astral Keys tether Sovereign Aetheria's Runic Barrier to her beating heart.",
                "Claim each suspended Seal to shatter her golden shield and bring the false dawn crashing down.",
            ],
        },
    ],
}

LORE_FRAGMENTS_BY_ID = {
    frag["id"]: frag
    for frags in LORE_FRAGMENTS.values()
    for frag in frags
}

META_DEFAULTS = {
    "divine_essence": 0,
    "total_runs": 0,
    "bosses_defeated": 0,
    "vaelor_defeated": 0,
    "total_kills": 0,
    "best_combo": 0,
    "best_floor": 0,
    "total_parries": 0,
    "total_deathblows": 0,
    "upg_max_hp": BASE_MAX_HP,
    "hp_migrated_v2": True,
    "upg_dash_cd": 90,
    "upg_double_jump": False,
    "upg_blink": False,
    "upg_ult": False,
    "upg_parry_window": 14,
    "upg_relic_slots": 2,
    "curse_level": 0,
    "active_ascensions": [],
    "reforge_bonus": 0,
    "forge_ranks": {},
    "unlocked_talismans": ["phantom", "bloodpact", "eclipse", "voidwarden", "runebound"],
    "feats_unlocked": [],
    "callouts_seen": [],
    "bestiary_kills": {},
    "fullscreen": False,
    "show_speedrun_timer": False,
    "best_run_time": 0.0,
    "best_grade": "",
    "discovered_synergies": [],
    "lore_discovered": [],
    "run_history": [],
    "resolution_idx": 3,
    "master_vol": 1.0,
    "bgm_vol": 0.35,
    "sfx_vol": 0.9,
    "screen_shake_level": 2,    # 0=Off, 1=Low, 2=High
    "rumble_enabled": True,
    "assist_parry_bonus": False,
    "assist_reduced_dmg": False,
    "save_slot": 0,
    "binds": {
        "left": pygame.K_a,
        "right": pygame.K_d,
        "up": pygame.K_w,
        "down": pygame.K_s,
        "jump": pygame.K_SPACE,
        "dash": pygame.K_LSHIFT,
        "atk": pygame.K_f,
        "parry": MOUSE_RMB,
        "bolt": pygame.K_g,
        "blink": pygame.K_q,
        "ult": pygame.K_c,
        "flask": pygame.K_r,
        "interact": pygame.K_e,
        "trinket": pygame.K_t,
        "cleave": pygame.K_x,
    },
    "pad_binds": {
        "jump": "A",
        "bolt": "B",
        "flask": "X",
        "atk": "Y",
        "parry": "LB",
        "dash": "RB",
        "blink": "LT",
        "ult": "RT",
        "interact": "A",
        "trinket": "L3",
        "cleave": "R3",
        "start": "START",
    },
}

ACTION_LABELS = {
    "left": "MOVE LEFT",
    "right": "MOVE RIGHT",
    "up": "LOOK UP",
    "down": "CROUCH / PLUNGE",
    "jump": "JUMP",
    "dash": "DASH / SHADOW STEP",
    "atk": "ATTACK / EXECUTE",
    "parry": "PARRY / DEFLECT",
    "bolt": "VOID BOLT",
    "blink": "VOID BLINK",
    "ult": "SOUL REND ULT",
    "flask": "ECLIPSE VESSEL",
    "interact": "INTERACT",
    "trinket": "USE TRINKET",
    "cleave": "ABYSSAL TEAR",
}

FLOOR_CURSES = {
    "none":         {"name": "Blessed Path",     "desc": "No modifier",               "color": C_CYAN,     "hostile": False},
    "haste":        {"name": "Enemy Haste",      "desc": "Enemies move 35% faster",   "color": C_RED,      "hostile": True},
    "bulwark_tide": {"name": "Bulwark Tide",     "desc": "All grunts are bulwarks",   "color": C_GOLD,     "hostile": True},
    "wraith_storm": {"name": "Wraith Storm",     "desc": "Wraiths haunt this floor",  "color": C_PURPLE,   "hostile": True},
    "mana_drain":   {"name": "Mana Drain",       "desc": "Mana regen -60%",           "color": C_CYAN,     "hostile": True},
    "double_drops": {"name": "Gilded Floor",     "desc": "Essence drops ×2",          "color": C_GOLD,     "hostile": False},
    "elite_surge":  {"name": "Elite Surge",      "desc": "Elites drop bonus relic",   "color": C_RUNEGLOW, "hostile": False},
    "bloodlust":    {"name": "Bloodlust",        "desc": "Kill restores 25 HP (×1)",  "color": C_RED,      "hostile": False},
    "iron_curse":   {"name": "Iron Curse",       "desc": "Begin floor at 65% HP",     "color": C_DKRED,    "hostile": True},
    "parry_boon":   {"name": "Parry Boon",       "desc": "Parries restore full mana", "color": C_SILVER,   "hostile": False},
    "darkness":     {"name": "Encroaching Dark", "desc": "Reduced torchlight radius", "color": (55, 52, 82), "hostile": True},
}

TRINKET_DEFS = {
    "time_shard":  {"name": "Time Shard",  "desc": "Bullet time 5 sec",     "lore": "A crystallized moment from a dying star.",  "color": C_CYAN,     "icon": "◈"},
    "soul_bomb":   {"name": "Soul Bomb",   "desc": "Blast all weak enemies","lore": "Compressed agony. Handle with care.",       "color": C_PURPLE,   "icon": "✺"},
    "essence_jar": {"name": "Essence Jar", "desc": "+35 essence",           "lore": "Greed incarnate, sealed in glass.",         "color": C_GOLD,     "icon": "○"},
    "relic_shard": {"name": "Relic Shard", "desc": "Forge a random relic",  "lore": "A broken piece of a forgotten god's armory.","color": C_RUNEGLOW,"icon": "◆"},
}

# 22 Lore-Rooted Relics across 4 Archetypes (PARRY, VENOM, VOID, VITALITY/OFFENSE)
RELIC_DEFS = {
    "void_heart":         {"name": "Void Heart",          "desc": "+25 Max HP this run",                       "lore": "Carved from the chest of a fallen Void-Walker. It beats still.",        "color": C_BLOOD,    "icon": "♥", "tag": "VITALITY", "rarity": "common"},
    "obsidian_edge":      {"name": "Obsidian Edge",       "desc": "All strikes deal +1 base dmg",              "lore": "Ground from the eye-tooth of a dead god. Nothing withstands its edge.",  "color": C_SILVER,   "icon": "◆", "tag": "OFFENSE",  "rarity": "common"},
    "swiftness":          {"name": "Wraith's Grace",      "desc": "Dash gains 2 charges",                      "lore": "Stolen from a Wraith mid-vanish. It smells of cold graves.",             "color": C_CYAN,     "icon": "»", "tag": "VOID",     "rarity": "rare"},
    "soulsucker":         {"name": "Soul Siphon",         "desc": "Kills restore 8 HP",                        "lore": "A hollow needle that drinks what the dying no longer need.",             "color": C_PURPLE,   "icon": "★", "tag": "VITALITY", "rarity": "common"},
    "thorn_mantle":       {"name": "Thorn Mantle",        "desc": "Parrying melee strikes deals 3 dmg back",   "lore": "Woven from barbed roots that hunger for blood.",                         "color": C_PLAGUE,   "icon": "✦", "tag": "PARRY",    "rarity": "common"},
    "void_echo":          {"name": "Void Echo",           "desc": "Void Blink detonates for heavy AoE dmg",    "lore": "Your passage tears external fabric. The void remembers.",                "color": C_RUNEGLOW, "icon": "◉", "tag": "VOID",     "rarity": "rare"},
    "cursed_blade":       {"name": "Cursed Blade",        "desc": "+50% dmg, -20 Max HP",                      "lore": "It whispers promises. The cost is always flesh.",                        "color": C_RED,      "icon": "†", "tag": "OFFENSE",  "rarity": "cursed"},
    "gilded_soul":        {"name": "Gilded Soul",         "desc": "+25% Divine Essence gain",                  "lore": "A merchant's soul, pressed into coin. Greed outlasts the body.",         "color": C_GOLD,     "icon": "⊕", "tag": "OFFENSE",  "rarity": "common"},
    "iron_will":          {"name": "Iron Will",           "desc": "First lethal blow leaves you at 1 HP",      "lore": "The Order's last vow: not yet. Not today. Not ever.",                    "color": C_WHITE,    "icon": "⊗", "tag": "VITALITY", "rarity": "rare"},
    "plague_touch":       {"name": "Plague Touch",        "desc": "Attacks inflict lingering Plague venom",    "lore": "A vial of the Black Bloom. One drop ends dynasties.",                    "color": C_PLAGUE,   "icon": "⚗", "tag": "VENOM",    "rarity": "common"},
    "parry_master":       {"name": "Parry Master",        "desc": "Every 3rd parry restores 15 HP",            "lore": "To turn the blade is to drink from it.",                                 "color": C_SILVER,   "icon": "⚔", "tag": "PARRY",    "rarity": "rare"},
    "momentum_stone":     {"name": "Momentum Stone",      "desc": "At 10+ combo, attacks gain +2 dmg",         "lore": "Ancient war-relic. It grows heavier with each kill.",                    "color": C_ORANGE,   "icon": "◎", "tag": "OFFENSE",  "rarity": "common"},
    "solar_chalice":      {"name": "Solar Chalice",       "desc": "+35% Vessel charge & +1 max charge",        "lore": "Forged from a splinter of the chained sun. It drinks battle heat.",      "color": C_GOLD,     "icon": "☀", "tag": "VITALITY", "rarity": "rare"},
    "shatter_seal":       {"name": "Shatter Seal",        "desc": "+35% Posture dmg on strikes & parries",     "lore": "An inquisitor's iron stamp that cracks resolve before bone.",            "color": C_ORANGE,   "icon": "❖", "tag": "PARRY",    "rarity": "rare"},
    "crimson_vow":        {"name": "Crimson Vow",         "desc": "Rally lasts +1.5s & recovers +25% more",    "lore": "An oath written in wet arterial ink. Refuse the wound.",                 "color": C_RED,      "icon": "♦", "tag": "VITALITY", "rarity": "rare"},
    "phantom_cloak":      {"name": "Phantom Cloak",       "desc": "Shadow Step blasts nearby foes for 5 dmg",  "lore": "Woven from the shadow left behind when a god blinks.",                   "color": C_PURPLE,   "icon": "☽", "tag": "VOID",     "rarity": "rare"},
    "ashen_crown":        {"name": "Ashen Crown",         "desc": "Executes heal 20 HP & -40% Ult CD",         "lore": "Crowned in cold cinders; each execution feeds the scythe.",              "color": C_HOLY,     "icon": "♛", "tag": "OFFENSE",  "rarity": "boss"},
    "astral_lens":        {"name": "Astral Lens",         "desc": "Void Bolts pierce & refund 10 mana",        "lore": "Ground from observatory glass cracked during the Red Convergence.",      "color": C_CYAN,     "icon": "◈", "tag": "VOID",     "rarity": "rare"},
    "executioners_chain": {"name": "Executioner's Chain", "desc": "Finishers & Abyssal Tear +35% dmg & wave",  "lore": "Weighted iron links dragged behind the High Warden's scythe.",           "color": C_BLOOD,    "icon": "⛓", "tag": "OFFENSE",  "rarity": "boss"},
    "eclipse_shard":      {"name": "Eclipse Shard",       "desc": "+3 parry frames & deflects deal +4 dmg",    "lore": "A jagged sliver of obsidian twilight that hungers for incoming fire.",   "color": C_SILVER,   "icon": "✧", "tag": "PARRY",    "rarity": "boss"},
    "blight_fang":        {"name": "Blight Fang",         "desc": "Poisoned foes take +25% melee & Posture dmg","lore": "Drawn from an Ossuary leviathan; venom softens steel like tallow.",     "color": C_TEAL,     "icon": "♠", "tag": "VENOM",    "rarity": "rare"},
    "martyr_ring":        {"name": "Martyr's Signet",     "desc": "Below 40% HP, deal +35% dmg & +20% Vessel", "lore": "Worn by Order oathkeepers who fought sharpest at death's door.",         "color": C_CRIMSON,  "icon": "❂", "tag": "VITALITY", "rarity": "cursed"},
}

SYNERGY_DEFS = {
    "void_plague":     {"name": "Void Plague",     "relics": ("plague_touch", "void_echo"),           "desc": "Void Blink inflicts accelerated lethal Plague.",                 "color": C_PLAGUE},
    "blood_moon":      {"name": "Blood Moon",      "relics": ("cursed_blade", "soulsucker"),          "desc": "Kills grant +25% attack speed & crimson trails.",                "color": C_BLOOD},
    "temporal_edge":   {"name": "Temporal Edge",   "relics": ("swiftness", "parry_master"),           "desc": "Perfect parries immediately refund 1 Dash charge.",              "color": C_CYAN},
    "gilded_wrath":    {"name": "Gilded Wrath",    "relics": ("gilded_soul", "momentum_stone"),       "desc": "At 15+ combo, every 5th hit spawns bonus Divine Essence.",       "color": C_GOLD},
    "undying_order":   {"name": "Undying Order",   "relics": ("iron_will", "void_heart"),             "desc": "Iron Will unleashes a shockwave that stuns nearby foes.",        "color": C_WHITE},
    "solar_execution": {"name": "Solar Execution", "relics": ("solar_chalice", "ashen_crown"),        "desc": "Executes immediately forge +1 Eclipse Vessel charge.",           "color": C_GOLD},
    "shattering_veil": {"name": "Shattering Veil", "relics": ("shatter_seal", "eclipse_shard"),       "desc": "Deflected projectiles instantly break enemy Posture.",           "color": C_CYAN},
    "phantom_reign":   {"name": "Phantom Reign",   "relics": ("phantom_cloak", "executioners_chain"), "desc": "Shadow Step empowers your next strike for +75% damage.",         "color": C_PURPLE},
    "ossuary_rot":     {"name": "Ossuary Rot",     "relics": ("plague_touch", "blight_fang"),         "desc": "Plague ticks shred enemy Posture & spread on Execute.",          "color": C_TEAL},
}

GRADE_ORDER = ["D", "C", "B", "A", "S", "S+", "S++"]

TALISMAN_DEFS = {
    "phantom":    {"name": "Talisman of the Phantom",     "short": "PHANTOM",    "desc": "Dash teleports through enemies, leaving a void tear for 3 dmg (+40% CD).",                 "lore": "They say the first Phantom stepped through a dying star. He never stepped back out.", "color": C_PURPLE,   "icon": "◈", "boss_drop": False},
    "bloodpact":  {"name": "Talisman of the Blood Pact",  "short": "BLOODPACT",  "desc": "+2 dmg on all strikes; lose 10 HP every 15s unless refreshed by a kill.",                  "lore": "Signed in a language with no word for mercy. The ink was not ink.",                   "color": C_BLOOD,    "icon": "†", "boss_drop": False},
    "eclipse":    {"name": "Talisman of the Eclipse",     "short": "ECLIPSE",    "desc": "After 5 consecutive unhit strikes, your next blow breaks enemy Posture instantly.",        "lore": "When the sun was devoured, the survivors learned to strike in perfect darkness.",     "color": C_GOLD,     "icon": "◉", "boss_drop": False},
    "voidwarden": {"name": "Talisman of the Void Warden", "short": "VOIDWARDEN", "desc": "Parrying restores +8 mana AND slows all enemies by 40% for 2 seconds.",                    "lore": "A sentinel who holds the gate between worlds. Its patience is absolute.",             "color": C_CYAN,     "icon": "⊗", "boss_drop": False},
    "runebound":  {"name": "Talisman of the Runebound",   "short": "RUNEBOUND",  "desc": "Void Bolts cost 0 mana. Every 4th bolt is a homing Runic Bolt dealing 2× damage.",         "lore": "The runes were carved by someone who had already forgotten their own name.",          "color": C_RUNEGLOW, "icon": "✺", "boss_drop": False},
    "inquisitor": {"name": "Seal of the Hollow Inquisitor","short": "INQUISITOR","desc": "Defeating Vaelor's seal: Parries unleash an eclipse-fire arc & +20% Posture dmg.",         "lore": "Torn from Vaelor's swinging censer. It hums whenever steel meets steel.",             "color": C_TEAL,     "icon": "❖", "boss_drop": True},
}

# ---------------------------------------------------------------------------
# The Inevitable's Forge — 4 Tabs x 5 Multi-Rank Upgrades (20 Upgrades Total)
# ---------------------------------------------------------------------------
FORGE_TABS = [
    ("OFFENSE",  "OFFENSE",  C_RED),
    ("VITALITY", "VITALITY", C_GOLD),
    ("VOID",     "VOID",     C_RUNEGLOW),
    ("FATE",     "FATE",     C_CYAN),
]

FORGE_UPGRADES = [
    # ── TAB 1: OFFENSE ───────────────────────────────────────────────────────
    {"id": "forge_edge",      "tab": "OFFENSE",  "name": "REFORGED SCYTHE",    "max_rank": 5, "base_cost": 30, "cost_step": 22, "tier": 1, "color": C_RED,      "desc": "+1 base melee & Void Bolt damage per rank.",                       "lore": "Bathe the crescent blade in molten Essence until it remembers its edge."},
    {"id": "forge_finisher",  "tab": "OFFENSE",  "name": "EXECUTIONER'S EDGE", "max_rank": 4, "base_cost": 35, "cost_step": 25, "tier": 1, "color": C_ORANGE,   "desc": "+12% damage on 3rd-hit Finishers, Plunges & Abyssal Tear.",       "lore": "Weight the backswing so every final arc splits iron plate."},
    {"id": "forge_posture",   "tab": "OFFENSE",  "name": "SHATTERING BLOWS",   "max_rank": 4, "base_cost": 35, "cost_step": 25, "tier": 1, "color": C_GOLD,     "desc": "+10% Posture damage on all strikes, parries & deflections.",      "lore": "Break the spirit before the flesh—Sekiro discipline of the Order."},
    {"id": "forge_crit",      "tab": "OFFENSE",  "name": "ECLIPSE PRECISION",  "max_rank": 4, "base_cost": 45, "cost_step": 30, "tier": 2, "color": C_YELLOW,   "desc": "+7% Critical Strike chance (+50% dmg) per rank.",                 "lore": "Strike the seam where golden armor meets hollow bone."},
    {"id": "forge_deathblow", "tab": "OFFENSE",  "name": "REAPER'S VERDICT",   "max_rank": 3, "base_cost": 55, "cost_step": 40, "tier": 2, "color": C_BLOOD,    "desc": "Execute shockwave +25% radius & restores +8 HP per rank.",        "lore": "Every execution rings like a funeral bell across the hall."},

    # ── TAB 2: VITALITY ──────────────────────────────────────────────────────
    {"id": "forge_hp",          "tab": "VITALITY", "name": "SANGUINE VESSEL",  "max_rank": 6, "base_cost": 20, "cost_step": 18, "tier": 1, "color": C_RED,      "desc": "Permanently +15 Max HP per rank.",                                 "lore": "Vitality distilled from fallen lesser deities. It warms the blood."},
    {"id": "forge_vessel_heal", "tab": "VITALITY", "name": "SOLAR MARROW",     "max_rank": 4, "base_cost": 30, "cost_step": 24, "tier": 1, "color": C_GOLD,     "desc": "+8 HP restored per Eclipse Vessel drink (+10% Solar charge).",    "lore": "Concentrated golden embers bottled inside obsidian glass."},
    {"id": "forge_vessel_cap",  "tab": "VITALITY", "name": "TWIN CHALICE",     "max_rank": 2, "base_cost": 60, "cost_step": 55, "tier": 2, "color": C_HOLY,     "desc": "+1 maximum Eclipse Vessel charge capacity per rank (up to 4).",   "lore": "Solder a second sun-ring onto your belt."},
    {"id": "forge_rally",       "tab": "VITALITY", "name": "DEFIANT PULSE",    "max_rank": 4, "base_cost": 35, "cost_step": 22, "tier": 1, "color": C_CRIMSON,  "desc": "+0.4s Rally window & +8% Rally HP recovered on Parry/Execute.",   "lore": "Refuse the wound until your counterstrike settles the debt."},
    {"id": "forge_grace",       "tab": "VITALITY", "name": "OBSIDIAN WARD",    "max_rank": 3, "base_cost": 45, "cost_step": 35, "tier": 2, "color": C_SILVER,   "desc": "+4 mercy i-frames on hit & -4% incoming damage per rank.",        "lore": "Tempered darksteel plates sewn quietly beneath your cloak."},

    # ── TAB 3: VOID & MOBILITY ───────────────────────────────────────────────
    {"id": "forge_dash",        "tab": "VOID",     "name": "WRAITH STEP",      "max_rank": 5, "base_cost": 22, "cost_step": 18, "tier": 1, "color": C_CYAN,     "desc": "-8 frames Dash cooldown & +1 Shadow Step frame per rank.",        "lore": "The wind's whisper trapped inside a silver vial."},
    {"id": "forge_double_jump", "tab": "VOID",     "name": "ASCENDANT LEAP",   "max_rank": 1, "base_cost": 35, "cost_step": 0,  "tier": 1, "color": C_PURPLE,   "desc": "Unlock Double Jump to master vertical belfries & plunges.",       "lore": "Defy gravity. Defy the Order. Ascend."},
    {"id": "forge_blink",       "tab": "VOID",     "name": "VOID BLINK",       "max_rank": 3, "base_cost": 40, "cost_step": 35, "tier": 1, "color": C_RUNEGLOW, "desc": "R1 unlocks Void Blink to cursor; R2-3 cut cooldown by 22f each.", "lore": "Space is merely a polite suggestion to the Abyss."},
    {"id": "forge_ult",         "tab": "VOID",     "name": "SOUL REND",        "max_rank": 3, "base_cost": 60, "cost_step": 45, "tier": 2, "color": C_RED,      "desc": "R1 unlocks Soul Rend Ult; R2-3 cut CD by 90f & +20% damage.",     "lore": "A devastation rite forbidden by the First Council."},
    {"id": "forge_parry",       "tab": "VOID",     "name": "BLADE DISCIPLINE", "max_rank": 4, "base_cost": 28, "cost_step": 22, "tier": 1, "color": C_SILVER,   "desc": "+2 active Parry frames & +5 Mana gained on parry per rank.",      "lore": "A charm that stretches the heartbeat before steel collides."},

    # ── TAB 4: GREED & FATE ──────────────────────────────────────────────────
    {"id": "forge_relic_slots", "tab": "FATE",     "name": "RELIQUARY SLOTS",  "max_rank": 6, "base_cost": 30, "cost_step": 22, "tier": 1, "color": C_PLAGUE,   "desc": "+1 Relic capacity slot per rank (start 2 → up to 8).",            "lore": "Stitch another folded pocket of void-cloth into your mantle."},
    {"id": "forge_essence",     "tab": "FATE",     "name": "GILDED TITHE",     "max_rank": 5, "base_cost": 28, "cost_step": 22, "tier": 1, "color": C_GOLD,     "desc": "+15% Divine Essence gained from all kills, urns & shrines.",      "lore": "Claim every stray mote the usurped sun drops."},
    {"id": "forge_discount",    "tab": "FATE",     "name": "PEDDLER'S FAVOR",  "max_rank": 4, "base_cost": 32, "cost_step": 24, "tier": 1, "color": C_CYAN,     "desc": "-8% Merchant Essence prices & -10% Blood Tithe HP cost.",         "lore": "The Veiled Peddler respects only blades that survive the Nave."},
    {"id": "forge_reroll",      "tab": "FATE",     "name": "ASTRAL DICE",      "max_rank": 3, "base_cost": 40, "cost_step": 30, "tier": 2, "color": C_RUNEGLOW, "desc": "+1 FREE Merchant Reroll per floor per rank.",                     "lore": "Carved from knucklebones found beneath the Astral Spire."},
    {"id": "forge_fortune",     "tab": "FATE",     "name": "ECLIPSE FORTUNE",  "max_rank": 4, "base_cost": 45, "cost_step": 35, "tier": 2, "color": C_TEAL,     "desc": "+8% Relic drop chance from chests/elites & +15% Soul Orb heal.",  "lore": "Even a chained sun occasionally favors its executioner."},
]

FORGE_UPGRADES_BY_ID = {u["id"]: u for u in FORGE_UPGRADES}

# Legacy flat list preserved for backwards safety
SANCTUM_SHOP_ITEMS = [
    ("upg_max_hp",       "+15 MAX HP",              20, C_RED,      "Permanently increase maximum health by 15.",  "Vitality drained from a lesser deity. It warms the blood."),
    ("upg_dash_cd",      "FASTER DASH",             18, C_CYAN,     "Reduce dash cooldown by 8 frames.",           "The wind's whisper trapped in a glass bottle."),
    ("upg_double_jump",  "DOUBLE JUMP",             35, C_PURPLE,   "Leap a second time in mid-air.",              "Defy gravity. Defy the Order. Ascend."),
    ("upg_blink",        "VOID BLINK",              40, C_RUNEGLOW, "Teleport instantly to your cursor.",          "Space is merely a suggestion to the Abyss."),
    ("upg_ult",          "SOUL REND ULT",           60, C_RED,      "Unlock the Soul Rend ultimate ability.",      "A devastation technique forbidden by the elders."),
    ("upg_parry_window", "WIDER PARRY",             25, C_SILVER,   "Increase parry active frames by 2.",          "A charm that slows down time in the critical moment."),
    ("upg_relic_slots",  "+1 RELIC SLOT",           30, C_PLAGUE,   "Carry one additional relic.",                 "Sew an extra dimensional pocket into your cloak."),
    ("reforge",          "REFORGE SCYTHE (+1 DMG)", 50, C_DKRED,    "Increase base attack damage by 1.",           "Bathe your blade in the blood of the fallen."),
]

MERCHANT_SHOP_ITEMS = [
    ("flasks", "REFILL VESSEL",   30, C_GOLD,   "Restores all Eclipse Vessel charges.",        "A golden brew that tastes of sun-ash and iron."),
    ("max_hp", "+15 MAX HP",      75, C_RED,    "Increases your maximum health for this run.", "A crystallized shard of a martyr's soul."),
    ("ult",    "CHARGE ULTIMATE", 40, C_PURPLE, "Fully resets Soul Rend & Abyssal Tear CDs.",  "Swirling ether that hums with destructive potential."),
]

# ---------------------------------------------------------------------------
# Original Shrine System — "Vows of the Eclipse" (Sanctuary vs. Covenant)
# ---------------------------------------------------------------------------
SHRINE_VOWS = {
    "sanctuary_mend": {
        "pillar": "SANCTUARY VOW",
        "name": "VOW OF STILLNESS",
        "desc": "Restore 100% HP and refill all Eclipse Vessel charges.",
        "tradeoff": "No penalty — pure respite for the climb ahead.",
        "color": C_GOLD,
        "accent": C_HOLY,
    },
    "covenant_posture": {
        "pillar": "COVENANT VOW",
        "name": "VOW OF IRON POISE",
        "desc": "+30% Posture damage & +20% Vessel charge for this floor.",
        "tradeoff": "Costs 15% current HP to seal the oath.",
        "color": C_ORANGE,
        "accent": C_RED,
    },
    "covenant_cleanse": {
        "pillar": "COVENANT VOW",
        "name": "VOW OF SEVERANCE",
        "desc": "Purge the active Floor Curse & gain +15 Max HP this run.",
        "tradeoff": "Costs 25 Divine Essence.",
        "color": C_CYAN,
        "accent": C_TEAL,
    },
    "covenant_greed": {
        "pillar": "COVENANT VOW",
        "name": "VOW OF THE GILDED ASH",
        "desc": "Gain +45 Divine Essence immediately & +25% drop rate.",
        "tradeoff": "Sacrifices 1 Eclipse Vessel charge.",
        "color": C_RUNEGLOW,
        "accent": C_GOLD,
    },
}

# ---------------------------------------------------------------------------
# Environmental Hazards (Damage BOTH Player and Enemies!) & Breakables
# ---------------------------------------------------------------------------
HAZARD_DEFS = {
    "spike_trap": {
        "name": "SPIKED IRON GRATE",
        "damage": ENEMY_DAMAGE_TABLE["hazard_spike"],
        "enemy_damage": 3,
        "color": C_SILVER,
        "accent": C_RED,
        "biomes": ("outer_keep", "crimson_nave"),
    },
    "fire_brazier": {
        "name": "BLOOD-FIRE VENT",
        "damage": ENEMY_DAMAGE_TABLE["hazard_fire"],
        "enemy_damage": 4,
        "color": C_ORANGE,
        "accent": C_GOLD,
        "biomes": ("crimson_nave", "eclipse_throne"),
    },
    "cursed_water": {
        "name": "CURSED OSSUARY TIDE",
        "damage": ENEMY_DAMAGE_TABLE["hazard_water"],
        "enemy_damage": 2,
        "color": C_TEAL,
        "accent": C_PURPLE,
        "biomes": ("sunken_ossuary",),
    },
    "void_rift": {
        "name": "ABYSSAL RIFT",
        "damage": ENEMY_DAMAGE_TABLE["hazard_void"],
        "enemy_damage": 4,
        "color": C_PURPLE,
        "accent": C_CYAN,
        "biomes": ("astral_spire", "outer_keep"),
    },
}

BREAKABLE_DEFS = {
    "urn":       {"name": "Ashen Urn",   "color": C_PARCH2, "accent": C_GOLD,   "hp": 1, "essence": (2, 5), "heal_chance": 0.28},
    "crate":     {"name": "Order Crate", "color": C_SEPIA,  "accent": C_PARCH,  "hp": 1, "essence": (3, 6), "heal_chance": 0.22},
    "bone_pile": {"name": "Ossuary Bones","color": C_SILVER,"accent": C_TEAL,   "hp": 1, "essence": (2, 6), "heal_chance": 0.32},
}

# ---------------------------------------------------------------------------
# Eclipse Ascensions (Unlocked post-victory; toggleable in Sanctum)
# ---------------------------------------------------------------------------
ASCENSION_DEFS = [
    {"id": "asc_swift",    "level": 1, "name": "ASCENSION I — RELENTLESS PACE", "desc": "Enemies move +18% faster & windup 10% quicker. (+20% Essence)",      "color": C_ORANGE},
    {"id": "asc_poise",    "level": 2, "name": "ASCENSION II — IRON RESOLVE",   "desc": "Enemy Posture pools +25% & faster recovery. (+20% Essence)",         "color": C_GOLD},
    {"id": "asc_scarce",   "level": 3, "name": "ASCENSION III — DRY CHALICE",   "desc": "Start with 1 less Vessel charge; Blood Altars cost +5% HP. (+25%)",  "color": C_CRIMSON},
    {"id": "asc_elites",   "level": 4, "name": "ASCENSION IV — GILDED CHOIR",   "desc": "Extra Elites patrol every floor with dual threat pressure. (+25%)",  "color": C_PURPLE},
    {"id": "asc_unbound",  "level": 5, "name": "ASCENSION V — ECLIPSE UNBOUND", "desc": "Unlocks Sovereign Aetheria's TRUE PHASE 3 & S++ mastery. (+40%)",    "color": C_RED},
]

# ---------------------------------------------------------------------------
# 18 Order Feats (Achievements — 1:1 Steamworks-ready)
# ---------------------------------------------------------------------------
ORDER_FEATS = [
    {"id": "first_blood",     "name": "FIRST SEVERANCE",     "desc": "Slay your first enemy in the Keep.",                      "icon": "†", "color": C_RED},
    {"id": "first_deathblow", "name": "EXECUTIONER'S VOW",   "desc": "Break enemy Posture and land an Execute.",                "icon": "❖", "color": C_GOLD},
    {"id": "parry_10",        "name": "STEEL ANSWERS STEEL", "desc": "Land 10 successful Parries across runs.",                 "icon": "⚔", "color": C_CYAN},
    {"id": "parry_50",        "name": "UNBREAKABLE GUARD",   "desc": "Land 50 successful Parries across runs.",                 "icon": "✧", "color": C_SILVER},
    {"id": "shadow_step",     "name": "GHOST OF THE ORDER",  "desc": "Trigger a Perfect Dodge (Shadow Step).",                  "icon": "☽", "color": C_PURPLE},
    {"id": "vessel_forged",   "name": "SUN-FORGED",          "desc": "Fill the Solar Ring in combat to forge a Vessel charge.", "icon": "☀", "color": C_GOLD},
    {"id": "first_synergy",   "name": "CONVERGENCE",         "desc": "Activate a Relic Synergy during a run.",                  "icon": "★", "color": C_RUNEGLOW},
    {"id": "blood_tithe",     "name": "PAID IN MARROW",      "desc": "Offer blood at a Blood Altar or Peddler Blood Tithe.",    "icon": "♥", "color": C_BLOOD},
    {"id": "shrine_vow",      "name": "OATHKEEPER",          "desc": "Swear a Vow at an Eclipse Shrine.",                       "icon": "◈", "color": C_HOLY},
    {"id": "smash_20",        "name": "ICONOCLAST",          "desc": "Shatter 15 dungeon urns, crates, or bone piles.",         "icon": "◆", "color": C_PARCH},
    {"id": "combo_25",        "name": "RELENTLESS RHYTHM",   "desc": "Reach a ×25 Combo Rank (S).",                             "icon": "◎", "color": C_ORANGE},
    {"id": "slay_champion",   "name": "BANNER BREAKER",      "desc": "Defeat an Oathbound Champion.",                           "icon": "♛", "color": C_GOLD},
    {"id": "slay_vaelor",     "name": "INQUISITOR FELLED",   "desc": "Defeat Vaelor, The Hollow Inquisitor on Floor 3.",        "icon": "❖", "color": C_TEAL},
    {"id": "slay_aetheria",   "name": "ECLIPSE SEVERED",     "desc": "Defeat Sovereign Aetheria on Floor 5.",                   "icon": "☀", "color": C_GOLD},
    {"id": "true_aetheria",   "name": "SUNSLAYER",           "desc": "Conquer Sovereign Aetheria's True Phase 3 Unbound.",      "icon": "✺", "color": C_CRIMSON},
    {"id": "rank_s",          "name": "MASTER EXECUTIONER",  "desc": "Complete a run with Grade S or higher.",                  "icon": "★", "color": C_GOLD},
    {"id": "pet_cats",        "name": "SANCTUM COMPANIONS",  "desc": "Pet both Champa and Pepper in the Sanctum.",              "icon": "♥", "color": (255, 145, 185)},
    {"id": "lore_scholar",    "name": "KEEPER OF ASH",       "desc": "Discover 4 Order Monolith lore inscriptions.",            "icon": "◈", "color": C_CYAN},
]
ORDER_FEATS_BY_ID = {f["id"]: f for f in ORDER_FEATS}

# Smart Non-Blocking First-Time Callouts
FIRST_TIME_CALLOUTS = {
    "posture_break": ("POSTURE BROKEN", "Strike now with [ATK] for an instant Execute & shockwave!", C_GOLD),
    "vessel_full":   ("ECLIPSE VESSEL FORGED", "Combat fills the Solar Ring. Press [FLASK] to heal +38 HP.", C_GOLD),
    "shadow_step":   ("SHADOW STEP", "Last-frame dashes trigger slow-mo & refund 50% Dash cooldown.", C_PURPLE),
    "blood_altar":   ("CURSED BLOOD ALTAR", "Trade 20% Max HP for a guaranteed high-tier Relic.", C_BLOOD),
    "shrine_vow":    ("ECLIPSE SHRINE", "Choose between a free Sanctuary Vow or a risk/reward Covenant Vow.", C_CYAN),
}

BESTIARY_DEFS = [
    {"id": "grunt",          "name": "Hollow Grunt",           "floor": "F1+", "desc": "Foot soldier of the fallen Order. Telegraphs a single golden overhead swing."},
    {"id": "bulwark",        "name": "Iron Bulwark",           "floor": "F1+", "desc": "Tower-shield sentinel. Blocks frontal blows—parry its swing or flank behind."},
    {"id": "wraith",         "name": "Void Wraith",            "floor": "F2+", "desc": "Blinking specter firing void bolts. Deflect bolts back for massive Posture damage."},
    {"id": "ash_stalker",    "name": "Ash Stalker",            "floor": "F2+", "desc": "Crouches with a crimson glint before lunging. Parrying the lunge instantly breaks Posture."},
    {"id": "seraph",         "name": "Gilded Seraph",          "floor": "F3+", "desc": "Winged choir hunter casting Holy Pillars and aerial spears."},
    {"id": "order_champion", "name": "Oathbound Champion",     "floor": "F2 & F4", "desc": "Halberd mini-boss guarding floor gates with rhythmic sweeps and shockwave slams."},
    {"id": "vaelor",         "name": "Vaelor, Hollow Inquisitor", "floor": "F3 Boss", "desc": "Fast sword-and-censer duelist. Parry his 3-beat combo & deflect censer sparks."},
    {"id": "aetheria",       "name": "Sovereign Aetheria",     "floor": "F5 Boss", "desc": "Usurper of the Eclipse. Shatter her Phase 2 Runic Barrier via the 4 Astral Seals."},
]

CODEX_ENTRIES = [
    ("ATTACK [LMB / ATK]", "3-hit scythe combo; strike a Posture-Broken foe to Execute",         C_ORANGE),
    ("PARRY [RMB]",        "Deflect strikes/bolts; deals heavy Posture dmg & heals Rally HP",    C_CYAN),
    ("SHADOW COUNTER",     "Shadow-Step into lunges/unblockables for a massive Posture shatter", C_PURPLE),
    ("POSTURE & EXECUTE",  "Break Posture to 1-shot mobs/elites or Phase-Break bosses",          C_GOLD),
    ("ECLIPSE VESSEL",     "Fill the Solar Ring through combat to forge +38 HP Heal charges",    C_GOLD),
    ("ABYSSAL TEAR [X]",   "Heavy void-rift dash cleave that shreds Posture (standalone CD)",    C_RED),
    ("VOID BLINK & BOLT",  "Teleport to cursor (Q) / fire ranged Void Bolts (G)",                C_RUNEGLOW),
    ("SOUL REND ULT [C]",  "Screen-wide devastation whenever unlocked and off cooldown",         C_DKRED),
    ("SHRINE VOWS",        "Choose between Sanctuary healing or high-impact Covenant boons",     C_HOLY),
    ("BLOOD ALTARS",       "Sacrifice 20% Max HP for a guaranteed high-tier Eclipse Relic",      C_BLOOD),
    ("FLOOR HAZARDS",      "Iron Grates, Blood-Fire Vents, Cursed Water & Void Rifts hurt ALL",  C_TEAL),
    ("ASTRAL SEALS",       "Claim 4 Keys in Floor 5 to shatter Aetheria's Runic Barrier",        C_GOLD),
]

# 5-Floor Run Structure
FLOOR_BIOMES = {
    1: "outer_keep",
    2: "crimson_nave",
    3: "sunken_ossuary",
    4: "astral_spire",
    5: "eclipse_throne",
}

BIOME_DEFS = {
    "outer_keep": {
        "name": "THE OUTER KEEP",
        "sky_top": (4, 6, 22),
        "sky_bot": (18, 22, 52),
        "celestial": "moon",
        "tower_col": (14, 14, 28),
        "tower_win": (165, 180, 235),
        "ruin_col": (24, 22, 44),
        "floor_tint": ((22, 16, 36), (40, 32, 64), (62, 50, 92), (118, 96, 175)),
        "ambient_light": (156, 160, 196),
        "dark_ambient": (36, 38, 66),
        "torch_outer": C_PURPLE,
        "torch_inner": C_RUNEGLOW,
        "torch_flame": [C_RUNEGLOW, C_PURPLE, (215, 200, 255)],
        "mist_cols": [(45, 22, 82, 18), (20, 14, 48, 22), (82, 48, 130, 14)],
        "fg_col": (6, 4, 14, 165),
        "fg_rim": (24, 18, 48, 120),
        "mote_style": "rune_mote",
        "mote_cols": [C_PURPLE, C_RUNEGLOW, C_SILVER, (110, 75, 190)],
    },
    "crimson_nave": {
        "name": "THE CRIMSON NAVE",
        "sky_top": (14, 2, 6),
        "sky_bot": (52, 10, 18),
        "celestial": "blood_moon",
        "tower_col": (22, 8, 14),
        "tower_win": (195, 32, 42),
        "ruin_col": (38, 14, 20),
        "floor_tint": ((32, 12, 18), (48, 22, 30), (74, 34, 44), (165, 55, 65)),
        "ambient_light": (198, 138, 132),
        "dark_ambient": (52, 22, 24),
        "torch_outer": (255, 120, 20),
        "torch_inner": (255, 210, 85),
        "torch_flame": [C_GOLD, C_ORANGE, C_RED],
        "mist_cols": [(78, 12, 20, 20), (42, 6, 12, 24), (120, 28, 28, 14)],
        "fg_col": (12, 3, 6, 165),
        "fg_rim": (48, 14, 22, 120),
        "mote_style": "ember",
        "mote_cols": [C_GOLD, C_ORANGE, C_RED, (255, 195, 90)],
    },
    "sunken_ossuary": {
        "name": "THE SUNKEN OSSUARY",
        "sky_top": (3, 12, 16),
        "sky_bot": (10, 34, 40),
        "celestial": "ossuary_vault",
        "tower_col": (10, 20, 24),
        "tower_win": (72, 220, 196),
        "ruin_col": (16, 30, 34),
        "floor_tint": ((12, 24, 28), (22, 42, 46), (38, 66, 70), (74, 205, 185)),
        "ambient_light": (136, 182, 184),
        "dark_ambient": (20, 42, 46),
        "torch_outer": (48, 196, 178),
        "torch_inner": (165, 248, 235),
        "torch_flame": [C_TEAL, C_CYAN, (215, 255, 248)],
        "mist_cols": [(18, 68, 66, 20), (10, 36, 40, 24), (58, 155, 148, 14)],
        "fg_col": (4, 10, 12, 170),
        "fg_rim": (24, 68, 66, 125),
        "mote_style": "starlight",
        "mote_cols": [C_TEAL, C_CYAN, C_WHITE, (130, 235, 215)],
    },
    "astral_spire": {
        "name": "THE ASTRAL SPIRE",
        "sky_top": (2, 2, 8),
        "sky_bot": (8, 18, 36),
        "celestial": "sky_rifts",
        "tower_col": (8, 10, 20),
        "tower_win": (75, 215, 252),
        "ruin_col": (14, 20, 36),
        "floor_tint": ((12, 16, 28), (24, 34, 54), (42, 56, 86), (75, 205, 245)),
        "ambient_light": (144, 178, 212),
        "dark_ambient": (22, 34, 52),
        "torch_outer": (55, 215, 255),
        "torch_inner": (180, 140, 255),
        "torch_flame": [C_CYAN, C_RUNEGLOW, C_WHITE],
        "mist_cols": [(18, 52, 78, 18), (10, 24, 48, 22), (65, 135, 185, 12)],
        "fg_col": (3, 5, 12, 170),
        "fg_rim": (24, 58, 86, 120),
        "mote_style": "starlight",
        "mote_cols": [C_CYAN, C_WHITE, C_RUNEGLOW, (140, 240, 255)],
    },
    "eclipse_throne": {
        "name": "THE ECLIPSE THRONE",
        "sky_top": (6, 3, 10),
        "sky_bot": (48, 24, 10),
        "celestial": "eclipse",
        "tower_col": (18, 12, 14),
        "tower_win": (252, 212, 0),
        "ruin_col": (32, 22, 18),
        "floor_tint": ((28, 20, 16), (48, 36, 28), (72, 54, 40), (210, 168, 68)),
        "ambient_light": (198, 174, 138),
        "dark_ambient": (48, 36, 24),
        "torch_outer": (252, 185, 30),
        "torch_inner": (255, 240, 175),
        "torch_flame": [C_GOLD, C_HOLY, C_ORANGE],
        "mist_cols": [(65, 42, 16, 18), (30, 18, 10, 22), (120, 82, 28, 14)],
        "fg_col": (10, 6, 6, 165),
        "fg_rim": (68, 48, 20, 120),
        "mote_style": "golden_ash",
        "mote_cols": [C_GOLD, C_HOLY, C_ORANGE, (185, 155, 105)],
    },
    "sanctum_dawn": {
        "name": "THE AWAKENED SANCTUM",
        "sky_top": (18, 14, 38),
        "sky_bot": (78, 48, 68),
        "celestial": "dawn",
        "tower_col": (26, 20, 38),
        "tower_win": (255, 218, 130),
        "ruin_col": (38, 28, 52),
        "floor_tint": ((26, 20, 38), (48, 36, 66), (76, 58, 96), (220, 182, 112)),
        "ambient_light": (212, 194, 188),
        "dark_ambient": (82, 68, 86),
        "torch_outer": C_GOLD,
        "torch_inner": C_HOLY,
        "torch_flame": [C_GOLD, C_HOLY, C_ORANGE],
        "mist_cols": [(98, 68, 96, 16), (62, 42, 78, 18), (155, 112, 92, 12)],
        "fg_col": (14, 10, 22, 155),
        "fg_rim": (86, 64, 92, 110),
        "mote_style": "golden_ash",
        "mote_cols": [C_GOLD, C_HOLY, (255, 185, 195), C_WHITE],
    },
}

BOSS_INTRO_TITLE = "SOVEREIGN AETHERIA"
BOSS_INTRO_SUBTITLE = "THE GILDED ECLIPSE"
TRUE_BOSS_TITLE = "SOVEREIGN AETHERIA"
TRUE_BOSS_SUBTITLE = "THE ECLIPSE UNBOUND"
VAELOR_INTRO_TITLE = "VAELOR"
VAELOR_INTRO_SUBTITLE = "THE HOLLOW INQUISITOR"

ELITE_MODIFIERS = {
    "frenzied": {"name": "FRENZIED", "color": C_RED,      "desc": "+30% speed & faster attacks"},
    "vampiric": {"name": "VAMPIRIC", "color": C_BLOOD,    "desc": "Restores HP on hitting player"},
    "arcane":   {"name": "ARCANE",   "color": C_RUNEGLOW, "desc": "Fires tracking arcane bolts"},
}