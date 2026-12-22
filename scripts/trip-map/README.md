# trip-map

These scripts make 4K map animations for Hop On travel videos in a flat "war documentary" style:
- beige land, navy sea and a faint paper texture;
- the destination country with a dark outline that fills with brick-red halftone;
- IBM Plex Mono labels, with dark tags for cities.

Every frame renders on all CPU cores and streams straight into ffmpeg (h264_videotoolbox, 40 Mbps, Rec.709 `.mov`).

| Script | What it makes |
|---|---|
| `flight_map.py` | A flight from A to B (about 6 s). A dashed line and a ✈ plane follow the route while the camera zooms out mid-flight. The destination country turns red as the plane crosses its border, then the city tag pops in. |
| `road_map.py` | The road trip (about 10 s). It opens on the flight clip's last frame, eases in until every stop is in view (with the neighbouring countries still visible), then a cream line and a top-down car draw the roads. Each stop pops in with a tag, and the route can loop back to its start. |

## Data
Put these in one data folder, for example `~/Desktop/Morocco/map_anim`:
- `ne10_countries.geojson`: the Natural Earth 10m admin-0 countries (public domain), from
  `https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries.geojson`
- `fonts/IBMPlexMono-Bold.ttf` and `fonts/IBMPlexMono-Medium.ttf` (OFL licence), from `github.com/google/fonts/ofl/ibmplexmono`

The plane is the Zapf Dingbats ✈ glyph, a built-in macOS font. The car is drawn in code.

## Configs
- **`flight_*.json`:**
  - `from` and `to`: name, lat, lon and `label_side`.
  - `highlight`: the destination country's Natural Earth ADMIN name.
  - `country_labels`: big bold names. Add `"appear": "arrival"` to make one wait for the border crossing.
  - `label_skip` and `label_overrides`: per-country `[lat, lon, size]`, to move or shrink an automatic neighbour label.
  - `arc_bulge`, `seconds`, and `start_width_km`, `mid_width_km`, `end_width_km` (camera zoom).
  - `end_center`.
- **Trip config, e.g. `morocco.json`:**
  - `route`: `[lat, lon]` road waypoints and `[lat, lon, "NAME", side]` stops, where side is left, right, above or below. Repeat the first stop's coordinates at the end to close the loop.
  - `road_map.start_center` and `road_map.start_width_km`: set these to the flight's `end_center` and `end_width_km × 0.96`, so the clips join.
  - `fit_margin`, `fit_offset_km`, label skips and overrides, and `country_labels`.

## Run
```bash
cd scripts/trip-map
D=~/Desktop/Morocco/map_anim
# stills to check the framing (1080p)
python3 flight_map.py --config flight_london_marrakesh.json --data $D --out /tmp/fl --width 1920 --height 1080 --still 1,100,180
python3 road_map.py   --config morocco.json               --data $D --out /tmp/rd --width 1920 --height 1080 --still 1,150,300
# 720p preview (seconds)
python3 road_map.py --config morocco.json --data $D --out $D/Morocco_route_720p_preview.mov --width 1280 --height 720
# 4K final (about 1.5 min for the flight, 2 min for the road trip, on 10 cores)
python3 flight_map.py --config flight_london_marrakesh.json --data $D --out $D/London_Marrakesh_4K.mov
python3 road_map.py   --config morocco.json               --data $D --out $D/Morocco_route_4K.mov
```
