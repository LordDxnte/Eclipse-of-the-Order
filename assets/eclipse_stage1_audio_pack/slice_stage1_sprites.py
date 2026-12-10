"""Optional 1-click helper to slice the downloaded Stage 1 sprite sheets into individual RGBA frames.

Usage (from your project root next to assets/):
  1. Save the 3 generated images from chat into assets/ as:
       - assets/champion_walk_sheet.png
       - assets/vaelor_walk_sheet.png
       - assets/door_open.png
  2. Run: python slice_stage1_sprites.py

Note: assets.py ALSO auto-slices champion_walk_sheet.png and vaelor_walk_sheet.png at runtime,
so running this script is optional — it simply bakes crisp individual champion_walk1-4.png,
vaelor_walk1-4.png, and tight-trimmed door_open.png files into assets/.
"""
import os
from PIL import Image


def _clean_alpha(img, alpha_floor=18):
    """Ensure crisp RGBA transparency with zero faint background fringe."""
    img = img.convert("RGBA")
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a < alpha_floor:
                px[x, y] = (0, 0, 0, 0)
    return img


def _find_column_segments(img, expected=4):
    """Detect horizontal sprite islands by scanning transparent vertical gaps."""
    w, h = img.size
    alpha = img.getchannel("A")
    raw = alpha.tobytes()
    col_has_px = [False] * w
    for x in range(w):
        for y in range(h):
            if raw[y * w + x] > 18:
                col_has_px[x] = True
                break

    segs = []
    in_seg = False
    start = 0
    for x, active in enumerate(col_has_px):
        if active and not in_seg:
            in_seg = True
            start = x
        elif not active and in_seg:
            in_seg = False
            if x - start >= 8:
                segs.append((start, x))
    if in_seg and w - start >= 8:
        segs.append((start, w))

    # Merge tiny detached floating embers/particles (< 45px wide) into nearest main body
    while len(segs) > expected:
        min_idx = min(range(len(segs)), key=lambda i: segs[i][1] - segs[i][0])
        if min_idx == 0:
            segs[1] = (segs[0][0], segs[1][1])
            segs.pop(0)
        elif min_idx == len(segs) - 1:
            segs[-2] = (segs[-2][0], segs[-1][1])
            segs.pop()
        else:
            d_left = segs[min_idx][0] - segs[min_idx - 1][1]
            d_right = segs[min_idx + 1][0] - segs[min_idx][1]
            if d_left <= d_right:
                segs[min_idx - 1] = (segs[min_idx - 1][0], segs[min_idx][1])
            else:
                segs[min_idx + 1] = (segs[min_idx][0], segs[min_idx + 1][1])
            segs.pop(min_idx)

    if len(segs) != expected:
        step = w / expected
        segs = [(int(round(i * step)), int(round((i + 1) * step))) for i in range(expected)]
    return segs


def slice_sheet(sheet_path, out_prefix, target_h, expected=4):
    if not os.path.exists(sheet_path):
        print(f"Skipped (not found): {sheet_path}")
        return
    im = _clean_alpha(Image.open(sheet_path))
    segs = _find_column_segments(im, expected=expected)

    cropped = []
    for x0, x1 in segs:
        cell = im.crop((x0, 0, x1, im.height))
        bbox = cell.getbbox()
        if bbox:
            cell = cell.crop(bbox)
        cropped.append(cell)

    max_h = max(c.height for c in cropped)
    scale = target_h / max(1, max_h)
    for idx, cell in enumerate(cropped, 1):
        nw = max(1, int(round(cell.width * scale)))
        nh = max(1, int(round(cell.height * scale)))
        out = cell.resize((nw, nh), Image.Resampling.NEAREST)
        out_path = f"{out_prefix}{idx}.png"
        out.save(out_path, "PNG")
        print(f"Saved {out_path} ({out.size[0]}x{out.size[1]} RGBA)")


def clean_single(path, target_h):
    if not os.path.exists(path):
        print(f"Skipped (not found): {path}")
        return
    im = _clean_alpha(Image.open(path))
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    scale = target_h / max(1, im.height)
    nw = max(1, int(round(im.width * scale)))
    out = im.resize((nw, target_h), Image.Resampling.NEAREST)
    out.save(path, "PNG")
    print(f"Cleaned & resized {path} ({out.size[0]}x{out.size[1]} RGBA)")


if __name__ == "__main__":
    assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    slice_sheet(os.path.join(assets_dir, "champion_walk_sheet.png"), os.path.join(assets_dir, "champion_walk"), target_h=280, expected=4)
    slice_sheet(os.path.join(assets_dir, "vaelor_walk_sheet.png"), os.path.join(assets_dir, "vaelor_walk"), target_h=320, expected=4)
    clean_single(os.path.join(assets_dir, "door_open.png"), target_h=308)
    print("Done!")
