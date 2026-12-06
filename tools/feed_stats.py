#!/usr/bin/env python3
"""Report how large a feed is, as the VRChat client counts it, and where the size goes.

The booth passes the feed through a built-in UI Text, which the client limits
to 16250 UTF-16 code units; this shows how close a feed is and which keys cost
the most. Reads a file, or the published feed with --live.

    python3 -I tools/feed_stats.py public/events.json
    python3 -I tools/feed_stats.py --live
"""

import argparse
import collections
import json
import unicodedata
import urllib.request

LIVE_URL = "https://a1678991.github.io/vket-702-events/events.json"
TEXT_LIMIT = 16250


def utf16_len(value):
    return len(value.encode("utf-16-le")) // 2


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", nargs="?", help="feed file to read")
    parser.add_argument("--live", action="store_true", help=f"read {LIVE_URL} instead")
    args = parser.parse_args()
    if args.live == bool(args.path):
        parser.error("give a path or --live")

    if args.live:
        request = urllib.request.Request(LIVE_URL, headers={"User-Agent": "vket-702-events"})
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
    else:
        with open(args.path, encoding="utf-8") as source:
            raw = source.read()

    feed = json.loads(raw)
    length = utf16_len(raw)
    verdict = "fits" if length <= TEXT_LIMIT else "TOO LONG: the client cuts it off and the viewer cannot parse it"
    print(f"{len(feed['e'])} events, updated {feed.get('u', '?')}")
    print(f"{length} UTF-16 code units of {TEXT_LIMIT} ({len(raw.encode('utf-8'))} bytes): {verdict}")

    cost = collections.Counter()
    used = collections.Counter()
    for event in feed["e"]:
        for key, value in event.items():
            # "key":value, as serialized: the quotes, the colon and one comma.
            cost[key] += utf16_len(json.dumps(value, ensure_ascii=False, separators=(",", ":"))) + len(key) + 4
            used[key] += 1
    print("\nkey   units  events")
    for key, units in cost.most_common():
        print(f"{key:4} {units:6}  {used[key]:6}")

    # Characters worth knowing about when a client parses the feed differently.
    odd = collections.Counter()
    for char in raw:
        category = unicodedata.category(char)
        if ord(char) > 0xFFFF or category in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"):
            odd[(f"U+{ord(char):04X}", category, unicodedata.name(char, "?"))] += 1
    print("\nnon-BMP and control characters:", "none" if not odd else "")
    for (code, category, name), count in odd.most_common():
        print(f"  {count} x {code} {category} {name}")


if __name__ == "__main__":
    main()
