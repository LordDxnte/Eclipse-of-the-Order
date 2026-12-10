"""Audio manager with dedicated mixer channels, ±8% pitch/volume variance, BGM ducking, and procedural fallbacks."""
import array
import math
import os
import random
import pygame
from config import asset

_VARIANCE_SOUNDS = frozenset({
    "slash", "hit", "dash", "parry", "footstep", "breakable", "hazard",
})

_UI_SOUNDS = frozenset({
    "toast", "reroll", "feat", "vow", "relic", "levelup", "purr", "iris",
})

_VOICE_BOSS_SOUNDS = frozenset({
    "deathblow", "posture_break", "phase_shift", "barrier_shatter", "telegraph",
})

_AUTO_DUCK_SOUNDS = {
    "deathblow":       (26.0, 0.38),
    "phase_shift":     (34.0, 0.35),
    "barrier_shatter": (28.0, 0.40),
}


def _build_pcm_sound(samples, freq=44100, channels=1):
    """Build a pygame.mixer.Sound from normalized float samples [-1.0, 1.0]."""
    pcm = array.array("h")
    for s in samples:
        v = max(-32767, min(32767, int(s * 32767.0)))
        if channels >= 2:
            for _ in range(channels):
                pcm.append(v)
        else:
            pcm.append(v)
    return pygame.mixer.Sound(buffer=pcm)


def _resample_pitch(sound, ratio):
    """Return a pitch-shifted copy of a short 16-bit PCM Sound via linear interpolation."""
    try:
        init = pygame.mixer.get_init()
        if not init or abs(ratio - 1.0) < 0.005:
            return sound
        freq, fmt, channels = init
        if fmt != -16 or channels not in (1, 2):
            return sound
        raw = sound.get_raw()
        src = array.array("h")
        src.frombytes(raw)
        n_frames = len(src) // channels
        # Skip pitch baking on long clips (>1.2s) to keep startup instant
        if n_frames < 16 or n_frames > int(freq * 1.2):
            return sound
        out_frames = max(8, int(n_frames / ratio))
        out = array.array("h", [0]) * (out_frames * channels)
        max_idx = n_frames - 2
        if channels == 1:
            for i in range(out_frames):
                pos = i * ratio
                idx = int(pos)
                if idx > max_idx:
                    idx = max_idx
                frac = pos - idx
                out[i] = int(src[idx] + (src[idx + 1] - src[idx]) * frac)
        else:
            for i in range(out_frames):
                pos = i * ratio
                idx = int(pos)
                if idx > max_idx:
                    idx = max_idx
                frac = pos - idx
                s0 = idx * 2
                s1 = s0 + 2
                d0 = i * 2
                out[d0] = int(src[s0] + (src[s1] - src[s0]) * frac)
                out[d0 + 1] = int(src[s0 + 1] + (src[s1 + 1] - src[s0 + 1]) * frac)
        return pygame.mixer.Sound(buffer=out)
    except Exception:
        return sound


def _synth_telegraph_shing():
    """Synthesize a crisp 0.16s metallic weapon-glint *shing* cue."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.16
        n = max(1, int(freq * dur))
        samples = []
        phase_sweep = 0.0
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.004) * math.exp(-5.5 * u)
            f_sweep = 2650.0 + 800.0 * min(1.0, u * 3.0)
            phase_sweep += 2.0 * math.pi * f_sweep / freq
            sig = (
                0.50 * math.sin(phase_sweep)
                + 0.30 * math.sin(2.0 * math.pi * 4180.0 * t)
                + 0.20 * math.sin(2.0 * math.pi * 5850.0 * t)
            )
            samples.append(sig * env * 0.55)
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_plunge_impact():
    """Synthesize a 0.22s heavy bass shockwave thump for Abyssal Plunge landings."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.22
        n = max(1, int(freq * dur))
        samples = []
        phase = 0.0
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.003) * math.exp(-4.8 * u)
            f_bass = 150.0 - 108.0 * (u ** 0.65)
            phase += 2.0 * math.pi * f_bass / freq
            transient = math.sin(2.0 * math.pi * 340.0 * t) * math.sin(2.0 * math.pi * 890.0 * t) * math.exp(-26.0 * u)
            sig = 0.78 * math.sin(phase) + 0.35 * transient
            samples.append(sig * env * 0.7)
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_cat_purr_chime():
    """Synthesize a cozy 0.38s warm purr + gentle triad chime for petting Sanctum cats."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.38
        n = max(1, int(freq * dur))
        samples = []
        notes = [(0.0, 523.25), (0.07, 659.25), (0.14, 783.99)]
        for i in range(n):
            t = i / freq
            u = i / n
            chime = 0.0
            for t0, f0 in notes:
                if t >= t0:
                    lt = t - t0
                    env_n = min(1.0, lt / 0.012) * math.exp(-6.2 * lt)
                    chime += 0.24 * (math.sin(2.0 * math.pi * f0 * lt) + 0.25 * math.sin(4.0 * math.pi * f0 * lt)) * env_n
            purr_env = min(1.0, t / 0.03) * (1.0 - max(0.0, (u - 0.72) / 0.28))
            purr = 0.22 * math.sin(2.0 * math.pi * 112.0 * t) * (0.5 + 0.5 * math.sin(2.0 * math.pi * 26.0 * t)) * purr_env
            samples.append(max(-0.95, min(0.95, (chime + purr) * 0.8)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_posture_break():
    """Synthesize a 0.28s resonant golden crack/bell when enemy Posture shatters."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.28
        n = max(1, int(freq * dur))
        samples = []
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.002) * math.exp(-5.0 * u)
            bell = (
                0.45 * math.sin(2.0 * math.pi * 880.0 * t)
                + 0.30 * math.sin(2.0 * math.pi * 1318.5 * t)
                + 0.20 * math.sin(2.0 * math.pi * 2217.5 * t)
            )
            crack = math.sin(2.0 * math.pi * 520.0 * t) * math.sin(2.0 * math.pi * 1490.0 * t) * math.exp(-22.0 * u)
            samples.append(max(-0.95, min(0.95, (bell * 0.65 + crack * 0.45) * env)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_deathblow():
    """Synthesize a 0.36s heavy crimson bass gong + blade sever for Deathblows."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.36
        n = max(1, int(freq * dur))
        samples = []
        phase = 0.0
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.003) * math.exp(-4.2 * u)
            f_sub = 118.0 - 74.0 * (u ** 0.55)
            phase += 2.0 * math.pi * f_sub / freq
            gong = 0.68 * math.sin(phase) + 0.22 * math.sin(phase * 2.0)
            sever = (
                0.35 * math.sin(2.0 * math.pi * (1850.0 - 900.0 * u) * t)
                * math.exp(-12.0 * u)
            )
            samples.append(max(-0.95, min(0.95, (gong + sever) * env * 0.85)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_toast_chime():
    """Synthesize a crisp 0.24s two-note gothic chime for Relic/Synergy pickup toasts."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.24
        n = max(1, int(freq * dur))
        samples = []
        notes = [(0.0, 587.33), (0.065, 880.0)]
        for i in range(n):
            t = i / freq
            sig = 0.0
            for t0, f0 in notes:
                if t >= t0:
                    lt = t - t0
                    env = min(1.0, lt / 0.008) * math.exp(-8.5 * lt)
                    sig += (0.42 * math.sin(2.0 * math.pi * f0 * lt) + 0.16 * math.sin(4.0 * math.pi * f0 * lt)) * env
            samples.append(max(-0.9, min(0.9, sig * 0.75)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_reroll_clink():
    """Synthesize a 0.18s metallic coin/relic clink for Merchant Rerolls."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.18
        n = max(1, int(freq * dur))
        samples = []
        clinks = [(0.0, 1760.0), (0.045, 2349.3), (0.095, 2793.8)]
        for i in range(n):
            t = i / freq
            sig = 0.0
            for t0, f0 in clinks:
                if t >= t0:
                    lt = t - t0
                    env = min(1.0, lt / 0.003) * math.exp(-18.0 * lt)
                    sig += 0.35 * math.sin(2.0 * math.pi * f0 * lt) * env
            samples.append(max(-0.9, min(0.9, sig * 0.8)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_hazard_snap():
    """Synthesize a 0.16s sharp snap/crackle cue for floor hazards."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.16
        n = max(1, int(freq * dur))
        samples = []
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.002) * math.exp(-10.0 * u)
            sig = (
                0.55 * math.sin(2.0 * math.pi * (420.0 - 240.0 * u) * t)
                + 0.35 * math.sin(2.0 * math.pi * 1140.0 * t) * math.sin(2.0 * math.pi * 290.0 * t)
            )
            samples.append(max(-0.9, min(0.9, sig * env * 0.72)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_footstep():
    """Synthesize a subtle 0.06s muted stone footstep tap."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.06
        n = max(1, int(freq * dur))
        samples = []
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.002) * math.exp(-18.0 * u)
            sig = 0.55 * math.sin(2.0 * math.pi * (165.0 - 70.0 * u) * t) + 0.25 * math.sin(2.0 * math.pi * 430.0 * t) * math.exp(-26.0 * u)
            samples.append(max(-0.85, min(0.85, sig * env * 0.45)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_breakable_shatter():
    """Synthesize a 0.18s ceramic/wood/bone shatter crunch for dungeon props."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.18
        n = max(1, int(freq * dur))
        samples = []
        rng = random.Random(1337)
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.002) * math.exp(-9.0 * u)
            noise = rng.uniform(-1.0, 1.0) * 0.50
            clink = 0.30 * math.sin(2.0 * math.pi * 1680.0 * t) * math.exp(-14.0 * u)
            thud = 0.35 * math.sin(2.0 * math.pi * (210.0 - 95.0 * u) * t)
            samples.append(max(-0.95, min(0.95, (noise + clink + thud) * env * 0.72)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_shrine_vow():
    """Synthesize a 0.42s solemn harmonic shrine chord."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.42
        n = max(1, int(freq * dur))
        samples = []
        freqs = (293.66, 440.0, 587.33, 880.0)
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.025) * math.exp(-4.0 * u)
            sig = sum(0.24 * math.sin(2.0 * math.pi * f * t) for f in freqs)
            samples.append(max(-0.95, min(0.95, sig * env * 0.78)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_feat_fanfare():
    """Synthesize a 0.48s ascending gothic bell fanfare for Order Feats."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.48
        n = max(1, int(freq * dur))
        samples = []
        notes = [(0.0, 440.0), (0.09, 554.37), (0.18, 659.25), (0.27, 880.0)]
        for i in range(n):
            t = i / freq
            sig = 0.0
            for t0, f0 in notes:
                if t >= t0:
                    lt = t - t0
                    env = min(1.0, lt / 0.008) * math.exp(-6.5 * lt)
                    sig += (0.32 * math.sin(2.0 * math.pi * f0 * lt) + 0.14 * math.sin(4.0 * math.pi * f0 * lt)) * env
            samples.append(max(-0.95, min(0.95, sig * 0.8)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_iris_whoosh():
    """Synthesize a 0.22s soft low-frequency Eclipse-Iris transition sweep."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.22
        n = max(1, int(freq * dur))
        samples = []
        phase = 0.0
        for i in range(n):
            u = i / n
            env = math.sin(math.pi * u)
            f_cur = 90.0 + 180.0 * math.sin(math.pi * u)
            phase += 2.0 * math.pi * f_cur / freq
            samples.append(0.50 * math.sin(phase) * env)
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_phase_shift():
    """Synthesize a 0.45s dramatic boss phase-shift eclipse horn & boom."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.45
        n = max(1, int(freq * dur))
        samples = []
        phase = 0.0
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.015) * math.exp(-3.4 * u)
            f0 = 130.0 - 52.0 * u
            phase += 2.0 * math.pi * f0 / freq
            horn = 0.55 * math.sin(phase) + 0.30 * math.sin(phase * 1.5) + 0.20 * math.sin(phase * 3.0)
            shimmer = 0.20 * math.sin(2.0 * math.pi * (920.0 + 380.0 * u) * t) * math.exp(-6.0 * u)
            samples.append(max(-0.95, min(0.95, (horn + shimmer) * env * 0.85)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


def _synth_barrier_shatter():
    """Synthesize a 0.34s crystalline golden barrier shatter."""
    try:
        init = pygame.mixer.get_init()
        if not init:
            return None
        freq, _size, channels = init
        dur = 0.34
        n = max(1, int(freq * dur))
        samples = []
        rng = random.Random(404)
        shards = (1567.98, 2093.0, 2637.02, 3135.96)
        for i in range(n):
            t = i / freq
            u = i / n
            env = min(1.0, t / 0.002) * math.exp(-5.8 * u)
            chime = sum(0.18 * math.sin(2.0 * math.pi * f * t) for f in shards)
            burst = rng.uniform(-1.0, 1.0) * 0.35 * math.exp(-16.0 * u)
            samples.append(max(-0.95, min(0.95, (chime + burst) * env * 0.85)))
        return _build_pcm_sound(samples, freq, channels)
    except Exception:
        return None


class AudioManager:
    def __init__(self):
        self.sounds = {}
        self.bgm_paths = {}         # name -> file path for streaming via pygame.mixer.music
        self.variants = {}          # name -> list of pitch-shifted Sound objects
        self.ch_bgm = None
        self.ch_hb = None
        self.ch_ambience = None
        self.ch_voice = None
        self.ch_ui = []
        self.master_vol = 1.0
        self.sfx_vol = 0.9
        self.bgm_vol = 0.35
        self.hb_playing = False
        self.current_bgm = None
        self.current_bgm_path = None
        self.current_ambience = None

        # Automatic BGM ducking state (-60% for ~0.4s on Deathblows & Boss Phase Shifts)
        self.duck_mult = 1.0
        self.duck_target = 1.0
        self.duck_hold_t = 0.0

    def init_channels(self):
        pygame.mixer.set_num_channels(32)
        pygame.mixer.set_reserved(6)
        self.ch_bgm = pygame.mixer.Channel(0)
        self.ch_hb = pygame.mixer.Channel(1)
        self.ch_ambience = pygame.mixer.Channel(2)
        self.ch_voice = pygame.mixer.Channel(3)
        self.ch_ui = [pygame.mixer.Channel(4), pygame.mixer.Channel(5)]

    def _find_any_ext_path(self, stem):
        """Resolve an asset audio file path across .ogg, .mp3, and .wav extensions."""
        if "." in stem:
            base, ext = os.path.splitext(stem)
            candidates = [stem]
            for alt in (".wav", ".ogg", ".mp3"):
                if alt != ext.lower():
                    candidates.append(base + alt)
        else:
            candidates = [stem + ".ogg", stem + ".mp3", stem + ".wav"]
        for fname in candidates:
            p = asset(fname)
            if os.path.exists(p):
                return p
        return None

    def _load_any_ext(self, stem):
        """Try loading short SFX stem with explicit ext first, then .wav/.ogg/.mp3 safely."""
        if "." in stem:
            base, ext = os.path.splitext(stem)
            candidates = [stem]
            for alt in (".wav", ".ogg", ".mp3"):
                if alt != ext.lower():
                    candidates.append(base + alt)
        else:
            candidates = [stem + ".wav", stem + ".ogg", stem + ".mp3"]
        for fname in candidates:
            p = asset(fname)
            if os.path.exists(p):
                try:
                    return pygame.mixer.Sound(p)
                except Exception:
                    continue
        return None

    def load_all(self):
        # Short SFX loaded into RAM for zero-latency concurrent playback
        files = [
            ("slash", "slash.wav"),
            ("dash", "dash.wav"),
            ("parry", "parry.wav"),
            ("hit", "hit.wav"),
            ("blink", "blink.wav"),
            ("door_enter", "door_enter.wav"),
            ("heartbeat", "heartbeat.wav"),
            ("levelup", "levelup.wav"),
            ("relic", "relic.wav"),
            ("telegraph", "telegraph.wav"),
            ("plunge", "plunge.wav"),
            ("purr", "purr.wav"),
            ("posture_break", "posture_break.wav"),
            ("deathblow", "deathblow.wav"),
            ("toast", "toast.wav"),
            ("reroll", "reroll.wav"),
            ("hazard", "hazard.wav"),
            ("footstep", "footstep.wav"),
            ("breakable", "breakable.wav"),
            ("vow", "vow.wav"),
            ("feat", "feat.wav"),
            ("iris", "iris.wav"),
            ("phase_shift", "phase_shift.wav"),
            ("barrier_shatter", "barrier_shatter.wav"),
        ]
        for name, filename in files:
            self.sounds[name] = self._load_any_ext(filename)

        # Full-length BGM tracks resolved as paths for instant, low-RAM mixer.music streaming
        self.bgm_paths.clear()
        for bname in ("bgm_menu", "bgm_sanctum", "bgm_explore", "bgm_boss", "bgm_vaelor", "bgm_true_boss"):
            self.bgm_paths[bname] = self._find_any_ext_path(bname)

        synths = {
            "telegraph": _synth_telegraph_shing,
            "plunge": _synth_plunge_impact,
            "purr": _synth_cat_purr_chime,
            "posture_break": _synth_posture_break,
            "deathblow": _synth_deathblow,
            "toast": _synth_toast_chime,
            "reroll": _synth_reroll_clink,
            "hazard": _synth_hazard_snap,
            "footstep": _synth_footstep,
            "breakable": _synth_breakable_shatter,
            "vow": _synth_shrine_vow,
            "feat": _synth_feat_fanfare,
            "iris": _synth_iris_whoosh,
            "phase_shift": _synth_phase_shift,
            "barrier_shatter": _synth_barrier_shatter,
        }
        for key, fn in synths.items():
            if self.sounds.get(key) is None:
                self.sounds[key] = fn()

        # Graceful SFX & BGM fallbacks so every scene always has audio
        if self.sounds.get("door_enter") is None:
            self.sounds["door_enter"] = self.sounds.get("dash")
        if self.bgm_paths.get("bgm_menu") is None:
            self.bgm_paths["bgm_menu"] = self.bgm_paths.get("bgm_explore")
        if self.bgm_paths.get("bgm_sanctum") is None:
            self.bgm_paths["bgm_sanctum"] = self.bgm_paths.get("bgm_menu") or self.bgm_paths.get("bgm_explore")
        if self.bgm_paths.get("bgm_vaelor") is None:
            self.bgm_paths["bgm_vaelor"] = self.bgm_paths.get("bgm_boss") or self.bgm_paths.get("bgm_explore")
        if self.bgm_paths.get("bgm_true_boss") is None:
            self.bgm_paths["bgm_true_boss"] = self.bgm_paths.get("bgm_boss") or self.bgm_paths.get("bgm_explore")

        # Pre-bake ±8% pitch variants for repeated combat & movement cues
        self.variants.clear()
        ratios = (0.92, 0.96, 1.0, 1.04, 1.08)
        for vname in _VARIANCE_SOUNDS:
            base = self.sounds.get(vname)
            if base is not None:
                self.variants[vname] = [_resample_pitch(base, r) for r in ratios]

    def load(self, name, path):
        try:
            self.sounds[name] = pygame.mixer.Sound(path)
        except Exception:
            self.sounds[name] = None

    def _effective_bgm_vol(self):
        return max(0.0, min(1.0, self.bgm_vol * self.master_vol * self.duck_mult))

    def _effective_sfx_vol(self):
        return max(0.0, min(1.0, self.sfx_vol * self.master_vol))

    def _apply_bgm_volume(self):
        vol = self._effective_bgm_vol()
        try:
            pygame.mixer.music.set_volume(vol)
        except Exception:
            pass
        if self.ch_bgm:
            self.ch_bgm.set_volume(vol)

    def _refresh_live_volumes(self):
        self._apply_bgm_volume()
        if self.ch_hb and self.hb_playing:
            self.ch_hb.set_volume(0.6 * self._effective_sfx_vol())
        if self.ch_ambience and self.current_ambience:
            self.ch_ambience.set_volume(0.24 * self._effective_bgm_vol())

    def duck_bgm(self, dur_frames=24.0, level=0.40):
        """Duck BGM volume (default -60% -> 0.40) for ~0.4s during Deathblows & Boss Phase Shifts."""
        self.duck_target = max(0.15, min(1.0, float(level)))
        self.duck_mult = min(self.duck_mult, self.duck_target)
        self.duck_hold_t = max(self.duck_hold_t, float(dur_frames))
        self._refresh_live_volumes()

    def update(self, dt=1.0):
        """Smoothly recover BGM volume after ducking."""
        if self.duck_hold_t > 0:
            self.duck_hold_t = max(0.0, self.duck_hold_t - dt)
            self._apply_bgm_volume()
        elif self.duck_mult < 0.999:
            self.duck_mult = min(1.0, self.duck_mult + 0.045 * dt)
            self._apply_bgm_volume()

    def _pick_channel(self, category):
        if category == "voice" and self.ch_voice:
            return self.ch_voice
        if category == "ui" and self.ch_ui:
            for ch in self.ch_ui:
                if not ch.get_busy():
                    return ch
            return self.ch_ui[0]
        return pygame.mixer.find_channel(True)

    def play(self, name, vol=0.5, category=None, pitch_var=None):
        s = self.sounds.get(name)
        if not s:
            return

        if name in _AUTO_DUCK_SOUNDS:
            dur_f, lvl = _AUTO_DUCK_SOUNDS[name]
            self.duck_bgm(dur_f, lvl)

        use_var = (name in _VARIANCE_SOUNDS) if pitch_var is None else bool(pitch_var)
        if use_var and name in self.variants:
            s = random.choice(self.variants[name])
            vol = vol * random.uniform(0.93, 1.07)

        eff = vol * self._effective_sfx_vol()
        if eff <= 0.001:
            return

        if category is None:
            if name in _VOICE_BOSS_SOUNDS:
                category = "voice"
            elif name in _UI_SOUNDS:
                category = "ui"
            else:
                category = "combat"

        s.set_volume(max(0.0, min(1.0, eff)))
        ch = self._pick_channel(category)
        if ch:
            ch.play(s)

    def stop(self, name):
        s = self.sounds.get(name)
        if s:
            s.stop()

    def bgm(self, name, vol=None, force=False, fade_ms=450):
        """Stream BGM from disk via pygame.mixer.music for instant boot and smooth fade-ins."""
        if vol is not None:
            self.bgm_vol = max(0.0, min(1.0, float(vol)))

        path = self.bgm_paths.get(name)
        if path is None and name != "bgm_explore":
            fallback = "bgm_boss" if ("boss" in name or "vaelor" in name) else "bgm_explore"
            path = self.bgm_paths.get(fallback) or self.bgm_paths.get("bgm_explore")

        if path:
            try:
                is_busy = pygame.mixer.music.get_busy()
            except Exception:
                is_busy = False
            if not force and self.current_bgm_path == path and is_busy:
                self.current_bgm = name
                self._apply_bgm_volume()
                return
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.set_volume(self._effective_bgm_vol())
                pygame.mixer.music.play(loops=-1, fade_ms=max(0, int(fade_ms)))
                self.current_bgm = name
                self.current_bgm_path = path
                return
            except Exception:
                pass

        # Fallback if someone manually loaded a Sound object into self.sounds[name]
        s = self.sounds.get(name)
        if s and self.ch_bgm:
            if not force and self.current_bgm == name and self.ch_bgm.get_busy():
                self.ch_bgm.set_volume(self._effective_bgm_vol())
                return
            self.current_bgm = name
            self.current_bgm_path = None
            self.ch_bgm.play(s, loops=-1)
            self.ch_bgm.set_volume(self._effective_bgm_vol())

    def play_ambience(self, name, vol=0.22):
        s = self.sounds.get(name)
        if s and self.ch_ambience:
            if self.current_ambience == name and self.ch_ambience.get_busy():
                return
            self.current_ambience = name
            self.ch_ambience.play(s, loops=-1)
            self.ch_ambience.set_volume(max(0.0, min(1.0, vol * self._effective_bgm_vol())))

    def stop_ambience(self):
        self.current_ambience = None
        if self.ch_ambience:
            self.ch_ambience.stop()

    def set_master_vol(self, v):
        self.master_vol = max(0.0, min(1.0, float(v)))
        self._refresh_live_volumes()

    def set_bgm_vol(self, v):
        self.bgm_vol = max(0.0, min(1.0, float(v)))
        self._refresh_live_volumes()

    def set_sfx_vol(self, v):
        self.sfx_vol = max(0.0, min(1.0, float(v)))
        self._refresh_live_volumes()

    def update_heartbeat(self, active):
        hbs = self.sounds.get("heartbeat")
        if not hbs or not self.ch_hb:
            return
        if active and not self.hb_playing:
            self.hb_playing = True
            self.ch_hb.play(hbs, loops=-1)
            self.ch_hb.set_volume(0.6 * self._effective_sfx_vol())
        elif active and self.hb_playing:
            self.ch_hb.set_volume(0.6 * self._effective_sfx_vol())
        elif not active and self.hb_playing:
            self.hb_playing = False
            self.ch_hb.stop()


audio = AudioManager()