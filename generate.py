#!/usr/bin/env python3
"""Build the event feed for the Vket 2026 Winter booth 702 event viewer.

The booth loads this file through Vket's official VketStringDownloader, which
hands the response to Udon as a single UTF-8 string, so the feed is one small
JSON document carrying only the fields the viewer draws. Short keys keep it
small; the schema is documented in README.md.

Standard library only, so the publishing workflow needs no dependencies.
"""

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

COMMUNITY_URL = "https://vrc-ta-hub.com/api/v1/community/?format=json"
EVENT_URL = "https://vrc-ta-hub.com/api/v1/event/?format=json"
JST = timezone(timedelta(hours=9))
SCHEMA_VERSION = 1

# The booth hands the feed to its viewer through a built-in UI Text, which the
# VRChat client limits to 16250 characters (UTF-16 code units). A longer feed
# reaches the viewer cut off, fails to parse, and the board shows nothing, so
# the feed is cut down to BUDGET before it is published. See README.md.
TEXT_LIMIT = 16250
BUDGET = 16000
# Descriptions share whatever room is left; below this many characters each
# they say too little to be worth showing, so none are sent.
MIN_DESCRIPTION = 40
# "Other" is the Hub's token for irregular dates; it can sit beside real days.
WEEKDAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Other")


def fetch_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "vket-702-events"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def text(value):
    """Normalise a free-text field: None becomes "", CRLF becomes LF."""
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def group_id(value):
    """The VRChat group id when it looks like one, else "" (the viewer opens it with Store.OpenGroupPage)."""
    value = text(value)
    return value if value.startswith("grp_") else ""


def next_dates(instances, today):
    """Earliest upcoming date per community id, as "YYYY-MM-DD"."""
    dates = {}
    for instance in instances:
        community_id = instance["community"]["id"]
        date = instance["date"]
        if date < today:
            continue
        if community_id not in dates or date < dates[community_id]:
            dates[community_id] = date
    return dates


def build_feed(communities, instances, now):
    today = now.strftime("%Y-%m-%d")
    upcoming = next_dates(instances, today)
    events = []
    for community in communities:
        weekdays = [day for day in (community.get("weekdays") or []) if day in WEEKDAYS]
        tags = [tag for tag in (community.get("tags") or []) if tag]
        events.append({
            "i": community["id"],
            "n": text(community.get("name")),
            "t": text(community.get("start_time"))[:5],
            "d": int(community.get("duration") or 0),
            "w": ",".join(weekdays),
            "f": text(community.get("frequency")),
            "o": text(community.get("organizers")),
            "g": text(community.get("group_url")),
            "gi": group_id(community.get("group_id")),
            "x": text(community.get("sns_url")),
            "c": text(community.get("discord")),
            "h": text(community.get("twitter_hashtag")),
            "s": text(community.get("description")),
            "p": text(community.get("platform")),
            "k": ",".join(tags),
            "nd": upcoming.get(community["id"], ""),
        })
    events.sort(key=lambda event: (event["t"], event["n"]))
    return {"v": SCHEMA_VERSION, "u": now.strftime("%Y-%m-%d %H:%M"), "e": events}


def utf16_len(value):
    """Length as the client counts it: UTF-16 code units, so an emoji is 2."""
    return len(value.encode("utf-16-le")) // 2


def serialize(feed):
    return json.dumps(feed, ensure_ascii=False, separators=(",", ":"))


def slim(event):
    """Drop what the viewer reads the same when it is missing: empty values,
    the id it never uses, and any platform other than "PC"."""
    out = {key: value for key, value in event.items() if value not in ("", 0) and key != "i"}
    if out.get("p") != "PC":
        out.pop("p", None)
    return out


def drop(*keys):
    def step(event):
        for key in keys:
            event.pop(key, None)
    return step


def group_id_only(event):
    """Replace the group URL with the bare group id. The viewer hides the group
    row, and the Open group button on it, when "g" is empty, so "g" stays."""
    if event.get("gi") and event.get("g", "").endswith(event["gi"]):
        event["g"] = event["gi"]


def sns_unless_alone(event):
    """Drop the SNS link where the group already gives visitors a way in."""
    if event.get("gi"):
        event.pop("x", None)


# What gives way, least important first, until the feed fits the budget.
# Descriptions are not listed: they get the room that is left afterwards.
SHED = (
    ("Discord links", drop("c")),
    ("SNS links of events with a group", sns_unless_alone),
    ("group URLs (ids kept)", group_id_only),
    ("SNS links", drop("x")),
    ("hashtags", drop("h")),
    ("groups", drop("g", "gi")),
    ("organizers", drop("o")),
    ("frequency", drop("f")),
)


def clip(value, limit):
    if len(value) <= limit:
        return value
    return value[:limit - 1].rstrip() + "…"


def with_descriptions(events, descriptions, limit):
    out = []
    for event, description in zip(events, descriptions):
        event = dict(event)
        if description and limit > 0:
            event["s"] = clip(description, limit)
        out.append(event)
    return out


def fit(feed, budget):
    """Cut the feed down to budget UTF-16 code units.

    Returns the feed to publish and a list of what was left out of it.
    """
    head = {key: value for key, value in feed.items() if key != "e"}
    events = [slim(event) for event in feed["e"]]
    descriptions = [event.pop("s", "") for event in events]

    def size(candidate):
        return utf16_len(serialize({**head, "e": candidate}))

    left_out = []
    for label, step in SHED:
        if size(events) <= budget:
            break
        for event in events:
            step(event)
        left_out.append(label)
    if size(events) > budget:
        sys.exit(f"the feed does not fit in {budget} characters even without its optional fields")

    # The longest description length at which every description still fits.
    low, high = 0, max((len(d) for d in descriptions), default=0)
    while low < high:
        middle = (low + high + 1) // 2
        if size(with_descriptions(events, descriptions, middle)) <= budget:
            low = middle
        else:
            high = middle - 1
    longest = max((len(d) for d in descriptions), default=0)
    if low < min(MIN_DESCRIPTION, longest):
        low = 0
        left_out.append("descriptions")
    elif low < longest:
        left_out.append(f"descriptions past {low} characters")

    return {**head, "e": with_descriptions(events, descriptions, low)}, left_out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", help="path of the JSON file to write")
    args = parser.parse_args()

    now = datetime.now(JST)
    feed = build_feed(fetch_json(COMMUNITY_URL), fetch_json(EVENT_URL), now)
    if not feed["e"]:
        sys.exit("refusing to publish an empty feed")

    full = utf16_len(serialize(feed))
    feed, left_out = fit(feed, BUDGET)
    payload = serialize(feed)
    length = utf16_len(payload)
    if length > BUDGET:
        sys.exit(f"refusing to publish {length} characters: the budget is {BUDGET}")

    with open(args.output, "w", encoding="utf-8") as out:
        out.write(payload)
    print(f"wrote {len(feed['e'])} events, {length} of {BUDGET} characters "
          f"({len(payload.encode('utf-8'))} bytes), to {args.output}")
    print(f"complete feed: {full} characters; left out: {', '.join(left_out) or 'nothing'}")


if __name__ == "__main__":
    main()
