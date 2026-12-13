"""Decide which dispatches belong to a particular Louisville edition."""
from datetime import datetime
import os
from zoneinfo import ZoneInfo


LOUISVILLE = ZoneInfo("America/Kentucky/Louisville")


def edition_time():
    stamp = os.environ.get("EDITION_TIME")
    if stamp:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(LOUISVILLE)
    return datetime.now(LOUISVILLE)


def published_news(rows, now):
    visible = []
    for row in rows:
        stamp = row.get("published_at")
        if stamp:
            published = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if published.tzinfo is None:
                published = published.replace(tzinfo=LOUISVILLE)
            if published > now:
                continue
        visible.append(row)
    return visible
