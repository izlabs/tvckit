# Licences and credits

Not legal advice. Check the originals before you publish or deliver anything.

## This package

All scripts and texts were written for this skill, many of them from code of our own films. No code was copied from the projects below; where one gave a formula or starting values, it is named in the table. The skill's folder contains no product photos, logos, brand names on models, music, fonts or 3D models; keep it that way, and keep client material in the project folder. The pictures in the folder `media/` of the public repository are not part of the skill and not under its licence.

**Scripts that use Blender's Python API (`bpy`).** Blender's [licence page](https://www.blender.org/about/license/) says that published scripts using this API must be shared under a GPL-compatible licence. The scripts of this package are under the GPL anyway. The code of your own project (`shots.py`, `materials.py`, `parts/*.py`, `motion.py`, `music.py`, `finish.py`) uses that API or this skill's modules, so when you pass that code on, to a client too, pass it on under the GPL as well. Private use needs nothing. Films and images rendered with Blender belong to their maker.

Copyright (C) 2026 izlabs, https://github.com/izlabs/tvckit. You can pass this package on and change it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License or, at your option, any later version. It comes WITHOUT ANY WARRANTY, not even the implied warranty of merchantability or fitness for a particular purpose. Every script names `GPL-3.0-or-later` in its first line; the full text is in [LICENSE](../LICENSE).

## Learned from

Ideas from these projects were put in our own words and code. If code is ever copied, take it only from the first group, keep its licence file and credit it.

| Group | Project | What was learned |
| --- | --- | --- |
| MIT | [blender-photo-replica](https://github.com/zhanxin-xu/blender-photo-replica) | Solving cameras, splitting by real component, fit checks, an empty result is not a pass |
| | [replica-garage](https://github.com/millZach/replica-garage) | Highlight sweep, shared edge lines, defect log by crop |
| | [product-photo-to-3d-film](https://github.com/xiabanxueai/product-photo-to-3d-film) | Story by product, half-written files, grain against banding, color tags |
| | [product-3d-ar](https://github.com/alaahamza465-eng/product-3d-ar) (its sample names and logos excluded) | Collisions between frames, -14 LUFS |
| | [product-ad-in-blender](https://github.com/sanchez-kim/product-ad-in-blender) | Lighting in grey, measuring regions |
| | [cinematic-city-blender](https://github.com/Prithvi-Web/cinematic-city-blender) | Interlaced rendering, checks before a long run |
| | [image-to-sculpt](https://github.com/gokayfem/image-to-sculpt), [dream-loop](https://github.com/achimala/dream-loop), [cc-blender-skill](https://github.com/RobLe3/cc-blender-skill), [blender-anything](https://github.com/TiElixir/blender-anything) | Holding back a photo, naming three faults per round, color measurement, marking measured or guessed |
| | [unrender](https://github.com/chingswy/unrender) | Lamps as separate pictures, scans across inner edges, views no photo shows, approved stills compared with new renders |
| | [blender-procedural-animation-skill](https://github.com/remi-kailli/blender-procedural-animation-skill) (code and texts; its characters, brands and media are all rights reserved) | A shot is outdated when any file it used changed, intent sentences, parts that follow late, contact on the frame of the impact |
| | [motion-pack](https://github.com/ANVEAI/motion-pack) | Grain in clumps, sizes and reading times of text, jobs of sounds, safe areas |
| | [agent-video-toolkit](https://github.com/digitalsamba/agent-video-toolkit) | Blind retelling, viewer and fault finder apart, what to do about flicker |
| | [blender-skills by arjun988](https://github.com/arjun988/blender-skills), [blender-skills by EL4CTEO](https://github.com/EL4CTEO/blender-skills) | Fitting the camera to an object, renamed Blender 5 calls, sky and sun, cloth presets, scene faults |
| Ideas only, do not copy | [hummingbird](https://github.com/ZakKrevitt/hummingbird) (no licence file found) | Brightness steps, three versions differing in one thing, four ways to view a still |
| | [blender-commercial-director](https://github.com/Dalizi2026/blender-commercial-director) (repackaging forbidden) | Independent reviewer |

## In every film

- Photographs and films of real things from the web (`photos/real/`, references) are for looking and measuring. They never appear in the film, not as a texture, a background or a traced picture, and they are not passed on.
- Rights to the product, logo and characters come from the client. A character owned by someone else needs that owner's permission.
- Fonts, textures, scans, environment images and music need a licence that allows commercial use; note source and licence in `docs/journal.md`. The sounds of `music_kit.py` are computed, without recordings or samples, so they carry no third-party rights. The tune must be your own, or so old that nobody holds rights in it any more; any other known melody needs its owner's permission, however it is played.
- The film must not show the product doing or being more than it is.
