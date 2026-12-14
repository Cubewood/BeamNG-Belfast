# Free asset survey (13 Nov 2026)

First pass from web searches only (13 Nov). T-414 checked each licence on its own page on 14 Dec 2026: see [Licence register](#licence-register-t-414-14-dec-2026) below. The repo is public, so assets live in `H:\BelfastData\assets\` and git holds only `data/assets/manifest.json` (source URL, author, licence, hash, credit line) and `CREDITS.md`.

## Licence rule

Use CC0 first, then CC-BY (credit in `CREDITS.md`). Reject NC, ND, "royalty free, no redistribution" (CGTrader, Free3D, TurboSquid style) and anything that forbids repackaging, because the level zip is a repackaged work. Check every licence on the asset's own page.

## What was found

| Need | Finding | Licence | Verdict |
|---|---|---|---|
| Generic buildings, fences, trees | [Kenney City Kit Suburban](https://kenney-assets.itch.io/city-kit-suburban) (glTF) | CC0 | Usable as a base. Not UK terraces, so recolour and retexture |
| UK terraced houses | [Unity UK Terraced Houses Pack Free](https://assetstore.unity.com/packages/3d/environments/urban/uk-terraced-houses-pack-free-63481), [Free3D Regency terraces](https://free3d.com/3d-model/regency-terrace-houses-96.html), [CGTrader Huddersfield row](https://cgtrader.com/free-3d-models/exterior/house/row-of-terrace-houses-in-huddersfield) | Store EULA or royalty free, not CC0 | Probably not redistributable inside a mod. Check terms. Likely better to build our own simple terrace and semi-detached blocks and texture them with CC0 brick |
| UK road signs | [BlendSwap UK street signs](https://whatever.blendswap.com/blend/25807) | CC0 | Sign poles, frames, parts. Faces come from T-409 (DfT sign images) |
| Bollards | [SketchUp 3D Warehouse UK bollards](https://embed-3dwarehouse-classic.sketchup.com/model/9f0da5a2-774a-4624-8760-d7f6f5a4cde1/UK-Traffic-Bollards-V1) | Unchecked | Check licence, otherwise model our own (trivial shape) |
| Telephone kiosk | [Sketchfab London telephone booth](https://sketchfab.com/3d-models/london-telephone-booth-6eae0ad6204747f683cae4012dc3f8ce) (8.7k tris) | CC-BY | Usable with credit, but a K6 is rare in Belfast now. Low priority |
| Pillar and post boxes | Only CGTrader or Fab listings found | Paid or royalty free | Model our own (simple). Note that in Northern Ireland the crown cypher is absent from newer boxes, which is a real Belfast detail |
| Brick, pebbledash, render textures | OpenGameArt (some CC0), ambientCG, Poly Haven, Sharetextures | CC0 on ambientCG and Poly Haven by their site policy. OpenGameArt varies per item | Best source. Red brick for terraces, pebbledash and render for semis |
| Flags | Wikimedia Commons SVGs of the Union Flag, Ulster Banner and Irish tricolour (the Ulster Banner file is marked public domain, but mirrors disagree on the author) | Public domain, verify the current Commons page | Flags are simple geometry, so we can also draw them ourselves and avoid the question |
| Landmarks | No free Belfast City Hall, Titanic Belfast or Samson and Goliath model found. Only paid CGTrader Belfast scenes and HMS Belfast scans (not the city) | Paid or restricted | Build low-poly stand-ins ourselves. They only need to read right from a car at distance |
| Murals | No free 3D model or scan found | n/a | See below |

Sources not searched directly but known to be CC0 and worth checking in T-414: Kenney, Quaternius, KayKit, Poly Haven, ambientCG.

## Licence register (T-414, 14 Dec 2026)

Each licence was read on the source's own page on 14 December 2026 (by script; pages that refused scripted reads are marked). Only CC0 and CC-BY assets may enter `data/assets/manifest.json`; `pipeline/assets.py check` enforces that, the credit lines, the hashes and that no asset file is tracked.

| Candidate | Page read | Licence found | Verdict |
|---|---|---|---|
| Poly Haven | polyhaven.com/license | CC0 for every asset; credit not required | **Registered**: Red Bricks 04, Red Brick, Beige Wall 002, White Stucco 02, Roof Slates 03, Grey Roof 01 (1K JPG colour, OpenGL normal, roughness; MD5 matched the API) |
| ambientCG | docs.ambientcg.com/license | CC0 1.0 for every asset; suggested credit text used | **Registered**: Plaster 001 (1K-JPG zip; holds NormalDX too) |
| Kenney City Kit (Suburban), City Kit (Roads) | kenney.nl asset pages, kenney.nl/support, itch.io page | CC0 1.0 | Licence fine. Not registered: flat-colour low-poly style would look like toys beside BeamNG's PBR props in VR, and stock game content covers fences and trees |
| Quaternius | quaternius.com/faq.html | Per kit: CC0 **or** the Quaternius QAL licence (no direct reselling) | Only kits marked CC0 on their own page may be registered; QAL is neither CC0 nor CC-BY. None registered (stylised) |
| KayKit City Builder Bits | kaylousberg.itch.io/city-builder-bits | CC0 1.0 | Licence fine. Not registered (stylised low poly) |
| BlendSwap UK street signs (blend 25807, colkaih) | blendswap.com/blend/25807 | CC0 1.0 | Licence fine. Not downloaded: a `.blend` (needs Blender to export), and T-409's signs already use stock poles. The same author lists CC0 "Pedestrian Railings", "Street Lights" and "Armco barrier sections", worth a look in T-417 |
| Commons flags: Union Flag, Ulster Banner (the file now redirects to "Flag of Northern Ireland (1953–1972).svg", a rework by user Mamadou), Irish tricolour | Commons API metadata | Public domain, with an insignia notice. Not CC0 | Not registered: public domain is not one of the two allowed licences, and T-416 draws its own flags |
| Sketchfab London telephone booth (Mahdi.G) | Sketchfab API model record | CC BY 4.0 | Licence fine with a credit. Not downloaded: low priority, K6 kiosks are rare in Belfast |
| SketchUp 3D Warehouse UK bollards | Not read (the terms page needs JavaScript) | Unknown | Rejected without reading: stock bollards cover the need |
| Unity UK Terraced Houses Pack Free | assetstore.unity.com page | Standard Unity Asset Store EULA | Rejected: not CC0 or CC-BY |
| Free3D Regency terraces, CGTrader Huddersfield row | Not read (both sites refused scripted reads with a bot check) | Royalty free (13 Nov survey) | Rejected by the licence rule above |

### Stock game content first

`data/assets/stock.json` lists stock items from the game's own content zips (game build 312033) that later tasks can reference by path without copying: bollards, lamp posts, front-garden brick walls with railings, gates, pedestrian guard railing, flag poles, an animated flag mesh and pennant strings (a bunting base), bus shelters, litter bins, and stock red-brick, render, slate and tactile-paving textures. Shapes under `/art/` and `/assets/` are shared by every level. Shapes inside another level's zip (`/levels/...`) are mounted, but their materials belong to that level and probably need our own `*_cubewood` material entries; T-416 to T-418 test that in the game. The game has no UK pillar box, no pebbledash texture and no UK flag.

```text
uv run --no-project --python 3.12 --with requests python pipeline/assets.py fetch --pin   # download, verify MD5, pin SHA-256
uv run --no-project --python 3.12 python pipeline/assets.py check --stock                  # the Done-when check
```

## Murals: why not copy real ones

**Decided 14 Dec 2026 (T-415, decision 8 in `task.md` section 4): real murals, political and paramilitary ones included, on their real walls.** The points below still apply to how it is done: mural pictures are the artists' copyright, so they never go in git or in the asset manifest, they come from your own photos first (then Mapillary or Commons, never Google), and the level that carries them stays on your PC.

- UK freedom of panorama (CDPA 1988 s.62) covers buildings and 3D public art, not 2D works such as murals. A photo of a mural used as a texture is a copy of the artist's work, even if the photo itself is CC-BY-SA on Wikimedia Commons.
- Many murals are political. Putting real paramilitary or party imagery into a learner-driver tool is a judgement call for you, not a default.

Superseded by decision 8. The earlier recommendation was to make our own original murals in the Belfast style (large gable-end paintings: shipyard and Titanic, Cave Hill, Giant's Causeway, football and music themes, community scenes), placed on gable ends in the right districts. If you want specific real murals, only use ones with a clear open licence or your own photos of them.

## Flags: how it should work

**Decided 14 Dec 2026 (decision 8):** flags as they are flown in each area, with zones drawn by community rather than by compass. Paramilitary flags are still open; until you answer, none are placed.

- East Belfast and Loyalist areas (Newtownards Road, Sandy Row, Shankill, Sydenham): Union Flags and Ulster Banners on lamp posts, houses and bunting, heavy around July.
- West Belfast and Nationalist areas (Falls Road, Andersonstown, Ballymurphy, Short Strand): Irish tricolours, GAA club flags, Palestinian and other flags are also common in some streets.
- Our Hydebank first slice is in south Belfast and mixed, so expect only a few flags there. The effect shows more once City South and Full are built (T-704, T-705).
- Place them from a hand-written zone file with a density per zone and an evidence note (OSM place names, your knowledge, photos you took), not from a guess per street. Keep it sparse and tasteful. No paramilitary flags or emblems unless you decide otherwise (T-415).
