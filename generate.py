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


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", help="path of the JSON file to write")
    args = parser.parse_args()

    now = datetime.now(JST)
    feed = build_feed(fetch_json(COMMUNITY_URL), fetch_json(EVENT_URL), now)
    if not feed["e"]:
        sys.exit("refusing to publish an empty feed")

    payload = json.dumps(feed, ensure_ascii=False, separators=(",", ":"))
    with open(args.output, "w", encoding="utf-8") as out:
        out.write(payload)
    print(f"wrote {len(feed['e'])} events, {len(payload.encode('utf-8'))} bytes, to {args.output}")


if __name__ == "__main__":
    main()
