"""Auto-remove outer white background (safe for white armor!) & slice horizontal sprite sheets into assets/."""
from collections import deque
import os
import pygame

os.makedirs("assets", exist_ok=True)
pygame.init()
pygame.display.set_mode((1, 1), pygame.HIDDEN)


def _to_rgba_bytes(surf):
    fn = getattr(pygame.image, "tobytes", pygame.image.tostring)
    return bytearray(fn(surf.convert_alpha(), "RGBA"))


def _from_rgba_bytes(buf, size):
    fn = getattr(pygame.image, "frombytes", pygame.image.fromstring)
    return fn(bytes(buf), size, "RGBA").convert_alpha()


def remove_outer_bg(surf, white_thr=236):
    """Flood-fill remove only exterior white/near-white pixels so interior white armor stays intact."""
    w, h = surf.get_size()
    buf = _to_rgba_bytes(surf)
    visited = bytearray(w * h)
    q = deque()

    def is_bg(idx):
        p = idx * 4
        return buf[p + 3] < 20 or (buf[p] >= white_thr and buf[p + 1] >= white_thr and buf[p + 2] >= white_thr)

    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not visited[idx] and is_bg(idx):
                visited[idx] = 1
                q.append(idx)
    for y in range(h):
        for x in (0, w - 1):
            idx = y * w + x
            if not visited[idx] and is_bg(idx):
                visited[idx] = 1
                q.append(idx)

    while q:
        idx = q.popleft()
        buf[idx * 4 + 3] = 0
        x = idx % w
        y = idx // w
        if x > 0:
            n = idx - 1
            if not visited[n] and is_bg(n):
                visited[n] = 1
                q.append(n)
        if x + 1 < w:
            n = idx + 1
            if not visited[n] and is_bg(n):
                visited[n] = 1
                q.append(n)
        if y > 0:
            n = idx - w
            if not visited[n] and is_bg(n):
                visited[n] = 1
                q.append(n)
        if y + 1 < h:
            n = idx + w
            if not visited[n] and is_bg(n):
                visited[n] = 1
                q.append(n)

    return _from_rgba_bytes(buf, (w, h))


def trim_alpha(surf):
    rect = surf.get_bounding_rect(min_alpha=15)
    if rect.w <= 0 or rect.h <= 0:
        return surf
    return surf.subsurface(rect).copy()


def slice_horizontal_sheet(src_path, out_prefix, expected_frames=5):
    if not os.path.exists(src_path):
        print(f"Skipped (not found): {src_path}")
        return
    clean = remove_outer_bg(pygame.image.load(src_path))
    w, h = clean.get_size()
    buf = _to_rgba_bytes(clean)

    # Detect non-empty columns and merge tiny gaps (<14px) so blood drops stay with their frame
    col_active = [False] * w
    for x in range(w):
        for y in range(h):
            if buf[(y * w + x) * 4 + 3] > 20:
                col_active[x] = True
                break

    spans = []
    in_span = False
    start = 0
    for x, active in enumerate(col_active):
        if active and not in_span:
            start = x
            in_span = True
        elif not active and in_span:
            spans.append([start, x - 1])
            in_span = False
    if in_span:
        spans.append([start, w - 1])

    merged = []
    for s, e in spans:
        if merged and s - merged[-1][1] <= 18:
            merged[-1][1] = e
        else:
            merged.append([s, e])

    # Keep the expected_frames widest islands (sorted left-to-right), fallback to equal slice
    if len(merged) >= expected_frames:
        merged = sorted(sorted(merged, key=lambda r: r[1] - r[0], reverse=True)[:expected_frames], key=lambda r: r[0])
    else:
        step = w // expected_frames
        merged = [[i * step, (i + 1) * step - 1] for i in range(expected_frames)]

    frames = [trim_alpha(clean.subsurface((s, 0, max(1, e - s + 1), h))) for s, e in merged]
    max_w = max(f.get_width() for f in frames)
    max_h = max(f.get_height() for f in frames)

    # Bottom-align all frames on an identical canvas so feet stay locked to GROUND_Y
    for i, fr in enumerate(frames, start=1):
        canvas = pygame.Surface((max_w, max_h), pygame.SRCALPHA)
        canvas.blit(fr, ((max_w - fr.get_width()) // 2, max_h - fr.get_height()))
        out_path = os.path.join("assets", f"{out_prefix}{i}.png")
        pygame.image.save(canvas, out_path)
        print(f"Saved {out_path} ({max_w}x{max_h})")


def clean_single(src_path, out_name):
    if not os.path.exists(src_path):
        print(f"Skipped (not found): {src_path}")
        return
    clean = trim_alpha(remove_outer_bg(pygame.image.load(src_path)))
    out_path = os.path.join("assets", out_name)
    pygame.image.save(clean, out_path)
    print(f"Saved {out_path} ({clean.get_width()}x{clean.get_height()})")


if __name__ == "__main__":
    # Drop the downloaded raw PNGs in your project folder with these names and run:
    slice_horizontal_sheet("raw_player_run.png", "run", 5)
    slice_horizontal_sheet("raw_boss_walk.png", "boss_p1_walk", 5)
    slice_horizontal_sheet("raw_thug_walk.png", "thug", 5)
    clean_single("raw_vaelor.png", "vaelor.png")
    clean_single("raw_wraith.png", "wraith.png")
    clean_single("raw_champion.png", "champion.png")
    clean_single("raw_stalker.png", "stalker.png")
    clean_single("raw_champa.png", "cat_champa.png")
    clean_single("raw_pepper.png", "cat_pepper.png")