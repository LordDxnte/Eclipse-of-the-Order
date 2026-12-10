ECLIPSE OF THE ORDER — v1.1 (Modular & Optimized Edition)
=========================================================

HOW TO RUN:
1. Extract this folder and copy your existing `assets/` folder (and optionally `eclipse_save.json`)
   into the `eclipse_of_the_order/` directory right next to `main.py`.
2. (Optional) Drop any gothic or pixel font as `assets/font.ttf` and the game will automatically
   use it for all menus, HUD, and boss bars!
3. Run:
       python main.py

FOLDER STRUCTURE:
- main.py           : Entry point & main game loop
- config.py         : Constants, palette, dialogue, curses, relics, talismans, shops
- state.py          : Centralized GameState container & save/load system
- audio.py          : AudioManager for BGM, SFX, and heartbeat
- assets.py         : AssetBank, font loader, cached platform surfaces, radial glow, white hit-flash
- vfx.py            : Particles (circles + streaks), parry rings, void/abyssal tears, mist, FG parallax
- projectiles.py    : Projectiles, HolyPillar, parry resolution, poison ticks
- interactables.py  : Chests, Torches, Shrines, Blood Altar, Merchant, Doors, Pickups
- enemies.py        : TrainingDummy, Grunt, Bulwark, Wraith, Seraph, Sovereign Aetheria (Boss)
- player.py         : Player (Reaper/Executioner, coyote time, jump buffer, squash/stretch) & CatCompanion
- world.py          : Level generation, parallax backgrounds, lighting pass, room builders
- input_handler.py  : Keyboard & Gamepad input + resolution-safe menu navigation
- menus.py          : Main menu, pause, settings, keybinds, codex, inventory, talismans, shops
