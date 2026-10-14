# vket-702-events

Event feed for the Vket 2026 Winter booth 702 (VRC技術学術イベントHub) event viewer.

`generate.py` reads the [VRC Tech Academy Event Hub](https://vrc-ta-hub.com) API and
writes `events.json`. The workflow regenerates it every three hours and publishes it
to GitHub Pages, which VRChat trusts for string loading, so visitors do not need
"Allow Untrusted URLs".

The booth loads the feed through Vket's official `VketStringDownloader` prefab, once
per visit, on first entry to the booth.

## Schema (v1)

```json
{"v": 1, "u": "2026-10-14 20:58", "e": [ ...events ]}
```

`u` is the generation time in JST. `e` is sorted by start time, then name.

| Key | Meaning | Example |
|---|---|---|
| `i` | community id | `15` |
| `n` | name | `"ML集会"` |
| `t` | start time, JST | `"21:30"` |
| `d` | duration, minutes | `60` |
| `w` | weekdays, comma-joined; `Other` (or `""`) = irregular dates | `"Sat,Other"` |
| `f` | frequency | `"毎週"` |
| `o` | organizers | |
| `g` | VRChat group URL | |
| `gi` | VRChat group id; `""` = none | `"grp_05574648-…"` |
| `x` | SNS URL | |
| `c` | Discord invite | |
| `h` | hashtag | `"#VRC_LT"` |
| `s` | description, LF line breaks | |
| `p` | platform | `"All"` / `"PC"` |
| `k` | tags, comma-joined | `"tech,academic"` |
| `nd` | next date, JST; `""` = none scheduled | `"2026-10-25"` |

Changing the schema breaks booths already placed in the Vket world, which cannot be
updated after submission. Add keys rather than renaming or removing them.

## Local run

```sh
python3 -I generate.py public/events.json
```
