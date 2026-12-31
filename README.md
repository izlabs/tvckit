# TVCKit: 3D product commercials in Blender

**English** · [Tiếng Việt](README.vi.md)

[![License: GPL v3](https://img.shields.io/badge/license-GPL_v3-a8230f)](LICENSE) [![Version](https://img.shields.io/github/v/release/izlabs/tvckit?label=version&color=a8230f)](https://github.com/izlabs/tvckit/releases) [![Blender 5](https://img.shields.io/badge/Blender-5.x-a8230f)](https://www.blender.org/download/)

TVCKit is an open source agent skill that turns product photos into a finished 3D product commercial (TVC) in Blender. It is made for Claude Code, Codex and other coding agents that can run commands on your computer.

Your agent builds the product as a real 3D model, lights it, animates it and renders a Full HD product video with music and text. You do not need to know Blender. **No image or video generation models.**

[Showcase](#showcase) · [Install](#install) · [How it works](#how-it-works) · [What you need](#what-you-need) · [Questions](#questions)

## Showcase

<p align="center">
<a href="https://tvckit.pages.dev/#films"><img src="media/shoe-commercial.webp" width="48%" alt="3D commercial for a running shoe: its layers hang in the air, close up, and the finished shoe lands on a table"></a>
<a href="https://tvckit.pages.dev/#films"><img src="media/jewelry-commercial.webp" width="48%" alt="3D jewelry commercial: close-ups of a silver-colored swan pendant set with clear stones, then the whole pendant on black"></a>
<a href="https://tvckit.pages.dev/#films"><img src="media/food-commercial.webp" width="23.5%" alt="3D food commercial: a loudspeaker throws a carton of popcorn chicken into the air and the pieces fly out"></a>
<a href="https://tvckit.pages.dev/#films"><img src="media/drink-commercial.webp" width="23.5%" alt="3D drink commercial: a red and gold can pops open, the drink shoots up and lightning lights the firecrackers"></a>
<a href="https://tvckit.pages.dev/#films"><img src="media/coffee-commercial.webp" width="23.5%" alt="3D coffee commercial: milk is poured into a latte and draws a leaf"></a>
<a href="https://tvckit.pages.dev/#films"><img src="media/tech-product-commercial.webp" width="23.5%" alt="3D tech product commercial: two memory cards slide into a gray metal card reader in the sun"></a>
</p>

**[Watch all six with sound](https://tvckit.pages.dev/#films)**, 15 seconds each, in Full HD.

<sub>These are our own tests, not official advertising. TVCKit is not affiliated with the brands you see. Their names and logos belong to them.</sub>

We made the shoe and the necklace first and wrote the skill from what we learned. The other four were made with earlier versions of the skill. The advanced effects you see here, such as liquids, steam, powder, crusts and sparkling gems, are not in this version yet. They will be released later. When your spot calls for one of them, the skill tells you before you approve the idea.

## Install

First install your coding agent and [Git](https://git-scm.com/downloads). Your agent helps you install the rest of [what you need](#what-you-need). Then run the two lines for your agent in a terminal.

**Claude Code**

```
claude plugin marketplace add izlabs/tvckit
claude plugin install tvckit@tvckit
```

**Codex**

```
codex plugin marketplace add izlabs/tvckit
codex plugin add tvckit@tvckit
```

For another agent, or for the Codex extension in your editor, run `npx skills add izlabs/tvckit -g`. It needs [Node.js](https://nodejs.org) and puts the skill in the right place. You can also [install it by hand](#install-by-hand).

Then open a new session and ask:

> Set up the product-tvc-blender skill: install the Python packages it needs, check that Blender and ffmpeg are there and help me install what is missing, then run its self-test.

The self-test takes about 10 minutes and tells you what is missing on your computer.

In Codex, the setup needs network access and permission to write outside the folder you opened. Allow both when Codex asks.

## Make a commercial

Make a new folder, put your photos in it, start your agent there and ask:

> Make a 15-second vertical commercial for this product. It is 12 cm tall.

## How it works

You look at pictures and decide. The agent does the work in Blender.

| | You see | You decide |
| --- | --- | --- |
| 1 | Your photo beside the gray model | Is the shape right? |
| 2 | Close-ups beside your photos | Are the materials and the printing right? |
| 3 | One finished still per shot | Is this the look? |
| 4 | The whole spot as small pictures on one page, four for each second | Ready to render? |

Between 2 and 3 you also choose the idea, usually from two directions, each shown as two or three finished stills. The full render starts only after your clear yes.

![A walnut radio in a photo studio built in Blender: first finished, then as a gray 3D model, then taken apart and put back together](media/blender-radio-breakdown.webp)

<sub>This radio is not a real product. We coded it, its studio and the camera moves by hand in Python for Blender, without this skill's scripts, to show how such a scene is built.</sub>

What you get is a real 3D scene, not only a clip. If you change one part, the agent rebuilds only that part and what is attached to it. It keeps the shots that still look the same and renders the others again.

## What is inside

- **The whole process**, from the first photo to a Full HD spot with sound, written for the agent step by step.
- **Cameras worked out from your photos**, so the model can be laid over each photo and compared edge by edge.
- **A one-page guide to the craft**: idea, materials, light, camera, motion, color, editing, sound, and what makes a picture look real.
- **Checks before the full render**: parts that cut into each other, things that float, jump or vanish, a product that sits too small in the frame or is cut off, text that is hard to read.
- **Renders that pick up where they stopped**, and that after a change redo only the shots that look different or moved to another time.
- **Music, sound effects and titles made by code**, so there is no stock music to license.

## What you need

- A coding agent that can run commands on your computer: [Claude Code](https://code.claude.com/docs/en/setup), [Codex](https://developers.openai.com/codex) from ChatGPT, or another one that reads skills.
- [Blender](https://www.blender.org/download/) 5.x (tested on 5.3.1), [Python](https://www.python.org/downloads/) 3.10 or newer, [Git](https://git-scm.com/downloads), and [ffmpeg](https://ffmpeg.org/download.html) 5.1 or newer, which puts pictures and sound together into a video file. All four are free.
- Sharp photos of the product from every side the spot will show, and close-ups of the details. With a phone, step back and zoom in instead of going close.
- One real measurement of the product, such as its height.

A graphics card is not required, because Blender also renders on the processor. A card makes it much faster.

## Questions

**Is this an AI video generator?**
No. This is CGI: an agent writes and runs Blender code, and you keep that code. Every shot uses the same 3D model, so the shape, the label and the logo stay the same from shot to shot. You can also ask for a shot as a `.blend` file, then change it and render it in Blender yourself. Titles, glow and sound are added after the render.

**Do I need to know Blender?**
No. Blender has to be installed, but your agent writes the code and runs it. You look at the pictures and say what is right and what is not.

**Can I use the commercials I make for clients?**
Yes. The commercials you render are yours. You need the rights to the product, the logo, the photos and the fonts you use.

**Which agents does it work with?**
It is made for any agent that can read files and run commands: the skill is plain Markdown and Python. We built TVCKit, and made our spots, with Claude Code. If your agent gets stuck, [tell us](https://github.com/izlabs/tvckit/issues/new/choose).

**Does it work on a Mac or on Linux?**
It is meant to. Our spots were made on Windows, and the self-test has also passed on Linux. On a Mac or on Linux, run the self-test before you start a project.

**How do I get a newer version?**
Press Watch at the top of this page to hear about new versions. In Claude Code, run `claude plugin marketplace update tvckit` in a terminal, then `claude plugin update tvckit@tvckit`. In Codex, run `codex plugin marketplace upgrade tvckit`. If you installed it with `npx skills`, run `npx skills update product-tvc-blender -g`. If you installed it by hand, pull this repository, delete the old folder `product-tvc-blender` in your agent's `skills` folder, and copy the new one there. Do not update in the middle of a project.

## Contact

Questions and news: [TVCKit on Facebook](https://www.facebook.com/TVCKit/). If something breaks, or if your product needs something the skill cannot do, please [open an issue](https://github.com/izlabs/tvckit/issues/new/choose). That is how we learn where the skill falls short.

## License

Copyright (C) 2026 izlabs. The code and the texts are under the [GPL, version 3 or later](LICENSE), without any warranty. The commercials and images you make with the skill are yours.

The pictures in `media/` are not under the GPL, see [their note](media/README.md). "TVCKit" is the name of this project, and the license does not cover the name. TVCKit is independent and not affiliated with the Blender Foundation, Anthropic or OpenAI.

## Install by hand

Every agent looks for skills in a folder of its own. Claude Code reads `~/.claude/skills`, Codex reads `~/.agents/skills`. The lines below are for Claude Code. For Codex write `.agents` wherever they say `.claude`.

<details>
<summary>Mac and Linux</summary>

```
git clone https://github.com/izlabs/tvckit
mkdir -p ~/.claude/skills
cp -r tvckit/skills/product-tvc-blender ~/.claude/skills/
python3 -m pip install numpy scipy opencv-python pillow shapely
python3 ~/.claude/skills/product-tvc-blender/scripts/self_test.py
```

If `pip` answers "externally managed environment", use a virtual environment instead of the last two lines. The skill looks for it in this place:

```
python3 -m venv ~/.tvckit-venv
~/.tvckit-venv/bin/python -m pip install numpy scipy opencv-python pillow shapely
~/.tvckit-venv/bin/python ~/.claude/skills/product-tvc-blender/scripts/self_test.py
```

</details>

<details>
<summary>Windows, in PowerShell</summary>

```
git clone https://github.com/izlabs/tvckit
New-Item -ItemType Directory -Force "$HOME\.claude\skills"
Copy-Item -Recurse -Force "tvckit\skills\product-tvc-blender" "$HOME\.claude\skills\"
python -m pip install numpy scipy opencv-python pillow shapely
python "$HOME\.claude\skills\product-tvc-blender\scripts\self_test.py"
```

</details>

## Star history

<a href="https://www.star-history.com/?type=date&repos=izlabs%2Ftvckit">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=izlabs/tvckit&type=date&theme=dark&legend=top-left">
<img src="https://api.star-history.com/chart?repos=izlabs/tvckit&type=date&legend=top-left" width="640" alt="Chart: GitHub stars of TVCKit over time">
</picture>
</a>
