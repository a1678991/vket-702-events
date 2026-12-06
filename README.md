# vket-702-events

Event feed for the Vket 2026 Winter booth 702 (VRC技術学術イベントHub) event viewer.

`generate.py` reads the [VRC Tech Academy Event Hub](https://vrc-ta-hub.com) API and
writes `events.json`. The workflow regenerates it every three hours and publishes it
to GitHub Pages, which VRChat trusts for string loading, so visitors do not need
"Allow Untrusted URLs".

The booth loads the feed through Vket's official `VketStringDownloader` prefab, once
per visit, on first entry to the booth.

## Size limit

The booth's `VketStringDownloader` writes the feed into a built-in UI `Text`, and the
viewer reads it back from there. The VRChat client limits a built-in `Text` to
[16250 characters](https://creators.vrchat.com/worlds/components/textmeshpro/) (UTF-16
code units). A longer feed reaches the viewer cut off, fails to parse, and the board
shows "Could not read the event data". The Unity editor has no such limit, so this
only shows in the client.

The booth cannot be changed after submission, so `generate.py` cuts the feed down to
`BUDGET` (16000) and refuses to publish anything longer. Every event is kept, and
each is cut to the same upper bound on its length: the largest bound at which the
whole feed fits (about 220 characters at 74 events). Events shorter than the bound
are sent whole, which leaves more room for the others.

Within an event the fields are sent by importance:

1. The fields in `REQUIRED`, and the group (`gi` and `g`), are always sent, even
   where they alone are longer than the bound.
2. The fields in `OPTIONAL` are added in order while the event stays inside the
   bound. One that does not fit is left out.
3. The description is cut short, ending in `…`, to fill the room that is left. A
   field listed after it is sent only where the description fits whole.

To change what visitors see, reorder `OPTIONAL`. The workflow log gives the bound and
how many events were sent with each field.

`tools/feed_stats.py` reports a feed's length against the limit and what each key costs:

```sh
python3 -I tools/feed_stats.py --live
```

## Schema (v1)

```json
{"v": 1, "u": "2026-10-14 20:58", "e": [ ...events ]}
```

`u` is the generation time in JST. `e` is sorted by start time, then name.

A key is omitted when its value is empty (`""` or `0`) or was left out to fit the
size limit; the viewer reads a missing key as empty.

| Key | Meaning | Example |
|---|---|---|
| `n` | name | `"ML集会"` |
| `t` | start time, JST | `"21:30"` |
| `d` | duration, minutes | `60` |
| `w` | weekdays, comma-joined; `Other` (or `""`) = irregular dates | `"Sat,Other"` |
| `f` | frequency | `"毎週"` |
| `o` | organizers | |
| `g` | VRChat group URL, or the bare group id where the URL does not fit; the viewer hides the group row and its Open group button when this is missing | |
| `gi` | VRChat group id; `""` = none | `"grp_05574648-…"` |
| `x` | SNS URL | |
| `c` | Discord invite | |
| `s` | description, LF line breaks; ends in `…` when cut short | |
| `p` | platform; sent only when it is `"PC"` | `"PC"` |
| `k` | tags, comma-joined | `"tech,academic"` |

The viewer also reads two keys that the feed no longer sends, to leave room for
descriptions:

| Key | Meaning | Without it |
|---|---|---|
| `h` | hashtag, e.g. `"#VRC_LT"` | the Tag row is hidden |
| `nd` | next date, JST, e.g. `"2026-10-25"` | the Next row reads "TBA" |

Changing the schema breaks booths already placed in the Vket world, which cannot be
updated after submission. Add keys rather than renaming or removing them.

## Local run

```sh
python3 -I generate.py public/events.json
```
