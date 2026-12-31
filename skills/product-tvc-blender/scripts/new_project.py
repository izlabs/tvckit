# SPDX-License-Identifier: GPL-3.0-or-later
"""Create an empty film project.
python new_project.py <folder> --name "Product name" [--size 1080x1920] [--fps 24] [--view neutral] [--blender path/to/blender]

--size: 1920x1080 landscape (default), 1080x1920 for phones, 1080x1350 for feeds. --view neutral keeps the colors of food and of
packaging in its original colors (Khronos PBR Neutral); the default, agx, rolls bright light off softly but turns gold and orange pinkish."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tvc_common import result  # noqa: E402

TABLE = """# Detail table: {name}

One row per real component. "Source" is measured (read off a photo), estimated, or guessed (no photo shows it).
"Finish" is gloss, satin or matte, and how we know: "matte, phone photo by the window", "satin, brand's film at 0:12". A campaign picture is retouched and proves nothing:
where only such pictures exist, ask the owner before anything is built on it (daylight.py --try shows all three).

| Name | Clearest in photo | Raised / sunk / pierced | Height, thickness (mm) | Material | Finish, and how we know | Joins or goes into what | Source |
|---|---|---|---|---|---|---|---|
"""
LOG = """# Defect log: {name}

One row per spot anyone points out. Every round, look at every row again in the same crop. Close a row only when a new image shows it is gone.

| No. | Photo and crop | Real photo | Our model | Similar spots checked | Status, proving image |
|---|---|---|---|---|---|
"""
BRAND = """# How the brand looks: {name}

Fill this in before thinking of an idea: a few minutes of looking, only looking (saving a picture needs the owner's permission). Open the maker's homepage, the page of this very
product, the page of its product group, "about us", and the newest film. One line per row: what was seen, and where. Where the pages cannot be opened, take the photos, the
packaging and the prompt. Without a brand, or with too little to fill four rows, write a line that starts with none and a colon, and why.

| What | Seen | Where, and when |
| --- | --- | --- |
| Names, exactly as the maker writes them | | |
| Words the maker uses for this product | | |
| Pictures, bright and dark: place or ground, light, what happens, how full they are | | |
| How much of the picture the product takes, in films and campaign pictures | | |
| What else is in the pictures: props, hands, people, places | | |
| Colors, the accent and how often it appears | | |
| Type and how words are set | | |
| Logo, and where a sharp file of it is | | |
| Last film: pace, camera, words, ending | | |

## Limits for this film

What follows from the table. For a quiet brand perhaps "the product alone, one light idea, one accent color, few words"; for a loud one "noise, ten colors, things flying,
something happens in every shot".

## Seen, and used in the film

| What | Seen | Where in the film |
| --- | --- | --- |
"""

p = argparse.ArgumentParser()
p.add_argument("folder")
p.add_argument("--name", required=True)
p.add_argument("--size", default="1920x1080")
p.add_argument("--fps", type=int, default=24)
p.add_argument("--view", choices=("agx", "neutral", "standard"), default="agx")
p.add_argument("--blender")
a = p.parse_args()
try:
    size = [int(x) for x in a.size.lower().split("x")]
    assert len(size) == 2 and min(size) >= 64 and not any(x % 2 for x in size)
except (ValueError, AssertionError):
    sys.exit(f"--size must be width x height in even pixels, such as 1080x1920, got {a.size}")
root = Path(a.folder).resolve()
if set(str(root)) & set("{}%"):
    sys.exit(f"{root}: Blender and ffmpeg take {{ }} and % in a path for placeholders, and pictures would land in another folder. Take a folder without them")
if (root / "project.json").exists():
    sys.exit(f"{root} is already a project, nothing overwritten.")
for d in ("photos/real", "parts", "docs", "out"):
    (root / d).mkdir(parents=True, exist_ok=True)
cfg = dict(name=a.name, fps=a.fps, size=size, scene_unit_per_mm=0.001, view=dict(agx="AgX", neutral="Khronos PBR Neutral", standard="Standard")[a.view], look="AgX - Medium High Contrast")
if a.blender:
    cfg["blender"] = a.blender
(root / "project.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
for f, text in (("detail-table.md", TABLE), ("brand-look.md", BRAND), ("defect-log.md", LOG)):
    if (root / "docs" / f).exists():
        print(f"docs/{f} is already there and stays as it is")
    else:
        (root / "docs" / f).write_text(text.format(name=a.name), encoding="utf-8")
result(f"project created in {root}; put the product photos in photos/, and photographs of real things to compare with in photos/real; docs/brand-look.md is filled in before the idea. The film is set to {size[0]}x{size[1]}, {a.fps} frames per second, {cfg['view']} colors: settle all three before building a scene, they are in project.json")
