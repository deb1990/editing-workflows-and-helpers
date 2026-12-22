---
name: trip-map
description: Make 4K map animations for a Hop On travel video, in the user's approved flat war-documentary style. One is a flight from home to the destination; the other is the road-trip route through every location, ending where it started. Use when the user asks for a map animation, a route map, a flight animation, a "how we got there" map, or a map of the trip's locations.
---

# Trip map animations

The scripts are in `scripts/trip-map/` in the editing-workflows-and-helpers monorepo. The README covers configs, data and commands.

## The approved look (Morocco, Dec 2026)
- **Map:** flat, not 3D and not satellite. Beige land, navy sea, a faint fixed paper texture on land only, and no film grain. The user rejected 3D Blender terrain and a satellite or Johnny Harris collage look.
- **Countries:** every country has a dark border, and nearby countries carry muted monospace names. The destination country has a dark outline from the start and fills **brick red with halftone dots**. Bright red was rejected.
- **Text:** country names in big bold IBM Plex Mono. City names go in **dark tags with light text**, so they read on land, sea or red.
- **Flight:** a dashed cream line with the Zapf Dingbats ✈ glyph, rotated along the path. The country turns red **when the plane crosses its border**.
- **Road trip:** the camera starts zoomed out, on the same frame the flight ends on, then zooms in until every stop is in view with the neighbouring countries still visible. It never zooms into single stops, because "people need to see the full thing". A cream line with a dark edge draws the route and the route **ends back at the start city**.
- **Car:** a **small** top-down car, cream with a dark outline, rotated along the road (`car_icon()`, 120 px at 4K). The user rejected emoji and side-view cars, and a hand-drawn polygon plane.
- **Labels:** a label must sit on its country's land, made smaller if needed (`label_overrides` takes `[lat, lon, size]`). Labels in the sea and vertical labels were both rejected.
- **Format:** 4K at 30p, H.264 at 40 Mbps, `.mov`. About 6 s for the flight and about 10 s for the route.

## How to work
1. **Agree the content before rendering anything:** what's shown, the stops, the timing and the text. Ask before every download: state the file, the source and the size.
2. Write the config: copy `morocco.json` or `flight_london_marrakesh.json` and use real road waypoints. Set the road map's `start_center` and `start_width_km` from the flight's `end_center` and `end_width_km × 0.96`.
3. Render 2–4 stills at 1080p and look at them before showing them. Check that labels are on land, nothing is clipped and the icons are clean.
4. Render the 720p preview, which takes seconds. Render 4K only after the user approves it.
5. Rendering is already parallel. Give time estimates from a measured run, never a guess.

Outputs and data live in `~/Desktop/<Trip>/map_anim/`. Never put them in the repo.
