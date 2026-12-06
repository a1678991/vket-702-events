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

# One event's fields, most important first. REQUIRED is what the list, the
# filters and the head of the detail panel are drawn from. It is always sent,
# and so is the event's group (the id plus something to show beside the Open
# group button: the id again, unless the URL is shorter), as long as the feed
# has room for every event's group.
# OPTIONAL is then added in this order while the event stays inside its bound,
# and a field that does not fit is left out. The description ("s") is the
# exception: it is cut short to fill the room that is left, so what follows
# it is sent only where the description is short enough to be sent whole.
# "group-url" puts the URL beside the button if the event still has room.
REQUIRED = ("n", "t", "d", "w", "f", "o", "p", "k", "nd")
OPTIONAL = ("h", "s", "x", "c", "group-url")
# A description cut to fewer characters than this says nothing; leave it out.
MIN_DESCRIPTION = 16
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


def event_len(event):
    return utf16_len(serialize(event))


def clip(value, limit):
    if len(value) <= limit:
        return value
    return value[:limit - 1].rstrip() + "…"


def group_fields(event):
    """The least that sends an event's group. The viewer hides the group row,
    and the Open group button on it, when "g" is empty, so "g" always goes
    with "gi": as the id again, or as the URL where that is the shorter."""
    url, group = event.get("g", ""), event.get("gi", "")
    if not group:
        return {"g": url} if url else {}
    return {"gi": group, "g": min((value for value in (url, group) if value), key=utf16_len)}


def kept(event, with_group):
    """What is sent of an event whatever its bound."""
    out = {key: event[key] for key in REQUIRED if key in event}
    if with_group:
        out.update(group_fields(event))
    return out


def bounded(event, bound, with_group):
    """The event cut down to at most bound characters.

    Only the optional fields are cut: an event whose kept fields alone are
    longer than the bound is sent with just those.
    """
    out = kept(event, with_group)

    def add(fields):
        if fields and event_len({**out, **fields}) <= bound:
            out.update(fields)

    if not with_group:
        add(group_fields(event))
    for name in OPTIONAL:
        if name == "group-url":
            if "g" in out:
                add({"g": event["g"]})
        elif name == "s":
            text = event.get("s", "")
            # The longest cut of the description that still fits.
            low, high = 0, len(text)
            while low < high:
                middle = (low + high + 1) // 2
                if event_len({**out, "s": clip(text, middle)}) <= bound:
                    low = middle
                else:
                    high = middle - 1
            if low > 0 and low >= min(MIN_DESCRIPTION, len(text)):
                out["s"] = clip(text, low)
        elif name in event:
            add({name: event[name]})
    return out


def fit(feed, budget):
    """Cut the feed down to budget UTF-16 code units.

    Every event gets the same upper bound on its length, the largest one at
    which the whole feed fits. Events shorter than the bound are sent whole,
    and the room they leave goes to the longer ones through a higher bound.

    Returns the feed to publish and the bound that was used.
    """
    head = {key: value for key, value in feed.items() if key != "e"}
    events = [slim(event) for event in feed["e"]]

    # Groups are kept for every event if that fits at all; if not, a group is
    # the first thing an event may add inside its bound.
    for with_group in (True, False):
        def cut(bound):
            return {**head, "e": [bounded(event, bound, with_group) for event in events]}

        def fits(bound):
            return utf16_len(serialize(cut(bound))) <= budget

        if fits(0):
            break
    else:
        sys.exit(f"the feed does not fit in {budget} characters even with only its required fields")

    low, high = 0, max(event_len(event) for event in events)
    while low < high:
        middle = (low + high + 1) // 2
        if fits(middle):
            low = middle
        else:
            high = middle - 1
    # Leaving a field out can make an event shorter at a higher bound, so the
    # search can land on a bound that does not fit; step down until one does.
    while not fits(low):
        low -= 1
    return cut(low), low


def describe(feed, published):
    """One line per optional field: how many events were sent with it, of those that have it."""
    complete = [slim(event) for event in feed["e"]]
    sent = published["e"]

    def count(events, key):
        return sum(key in event for event in events)

    urls = sum("gi" in event and event["g"] != event["gi"] for event in sent)
    whole = sum("s" in event and event["s"] == full["s"] for event, full in zip(sent, complete))
    lengths = sorted(len(event["s"]) for event in sent if "s" in event)
    median = lengths[len(lengths) // 2] if lengths else 0
    return [
        f"  group: {count(sent, 'gi')} of {count(complete, 'gi')} ({urls} with the URL, the rest with the id in its place)",
        f"  hashtag: {count(sent, 'h')} of {count(complete, 'h')}",
        f"  description: {count(sent, 's')} of {count(complete, 's')} ({whole} whole, median {median} characters)",
        f"  SNS link: {count(sent, 'x')} of {count(complete, 'x')}",
        f"  Discord link: {count(sent, 'c')} of {count(complete, 'c')}",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", help="path of the JSON file to write")
    args = parser.parse_args()

    now = datetime.now(JST)
    feed = build_feed(fetch_json(COMMUNITY_URL), fetch_json(EVENT_URL), now)
    if not feed["e"]:
        sys.exit("refusing to publish an empty feed")

    full = utf16_len(serialize(feed))
    published, bound = fit(feed, BUDGET)
    payload = serialize(published)
    length = utf16_len(payload)
    if length > BUDGET:
        sys.exit(f"refusing to publish {length} characters: the budget is {BUDGET}")

    with open(args.output, "w", encoding="utf-8") as out:
        out.write(payload)
    print(f"wrote {len(published['e'])} events, {length} of {BUDGET} characters "
          f"({len(payload.encode('utf-8'))} bytes), to {args.output}")
    print(f"complete feed: {full} characters; each event cut to at most {bound}")
    print("\n".join(describe(feed, published)))

if __name__ == "__main__":
    main()
