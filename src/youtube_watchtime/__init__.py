import json
import os
import sqlite3
import time
from collections import Counter

from googleapiclient.discovery import build

api_key = os.environ["YT_API_KEY"]

# seconds
default_duration = 400
max_duration = 14400

# api limits
videos_per_request = 50
requests_per_minute = 600


def import_json(cur):
    print("importing json...")

    with open("./watch-history.json") as file:
        raw = json.load(file)

    videos = [
        {
            "id": v["titleUrl"][-11:],
            "title": v["title"][8:],
            "channel": v["subtitles"][0]["name"] if "subtitles" in v else "",
            "channel_id": v["subtitles"][0]["url"][-24:] if "subtitles" in v else "",
            "available": "subtitles" in v,
        }
        for v in raw
        if v["title"].startswith("Watched")
        and "details" not in v  # filter out non-videos and ads
    ]

    counter = Counter(v["id"] for v in videos)

    data = list({
        (
            v["id"],
            v["title"],
            v["channel"],
            v["channel_id"],
            counter[v["id"]],
            v["available"],
        )
        for v in videos
    })

    cur.execute(
        "CREATE TABLE IF NOT EXISTS videos (id TEXT PRIMARY KEY, title TEXT, channel TEXT, channel_id TEXT, times_watched INTEGER, duration INTEGER, available BOOLEAN)"
    )
    cur.executemany(
        "INSERT INTO videos (id, title, channel, channel_id, times_watched, available) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET times_watched = excluded.times_watched",
        data,
    )


def fetch_stats(cur):
    print("fetching video stats...")

    youtube = build("youtube", "v3", developerKey=api_key)

    cur.execute("SELECT id FROM videos WHERE duration IS NULL")
    ids = cur.fetchall()
    requests = [
        ",".join(id[0] for id in ids[i : i + videos_per_request])
        for i in range(0, len(ids), videos_per_request)
    ]
    batches = [
        requests[i : i + requests_per_minute]
        for i in range(0, len(requests), requests_per_minute)
    ]

    stats = []
    batch_start = time.time()
    rqs = 0
    request_times = []

    for i, batch in enumerate(batches):
        elapsed = time.time() - batch_start
        if i > 0 and elapsed < 60:
            to_sleep = 60 - elapsed
            print(f"sleeping {to_sleep:.0f} seconds")
            time.sleep(to_sleep)
        batch_start = time.time()
        for request_ids in batch:
            start = time.time()
            request = youtube.videos().batchGetStats(
                id=request_ids, part="contentDetails,id"
            )
            response = request.execute()
            stats += [
                (
                    min(int(item["contentDetails"]["duration"][:-1]), max_duration),
                    item["id"],
                )
                for item in response["items"]
            ]
            request_times.append(time.time() - start)
            rqs += 1
            if rqs != 1:
                print("\x1b[1A\x1b[2K\x1b[1A")
            print(
                f"{rqs}/{len(requests)} requests, ~{(sum(request_times) / rqs) * (len(requests) - rqs):.0f} seconds remaining"
            )

    print("updating database...")
    cur.executemany("UPDATE videos SET duration = ? WHERE id = ?", stats)


def calculate_hours(cur):
    cur.execute("SELECT duration, times_watched FROM videos")
    data = cur.fetchall()
    total = sum([(d[0] if d[0] != None else default_duration) * d[1] for d in data])
    print(f"total hours: {(total / 60) / 60:.2f}")


def top_videos(cur):
    cur.execute("SELECT title, times_watched FROM videos")
    data = cur.fetchall()
    videos = sorted(data, key=lambda item: item[1], reverse=True)
    print("top 10 videos:")
    for i in range(10):
        print(f"  {videos[i][0]}: {videos[i][1]} views")


def top_channels(cur):
    cur.execute("SELECT channel_id, channel, times_watched FROM videos")
    data = cur.fetchall()
    channels = {}
    for d in data:
        if d[0] == "":
            continue
        if d[0] not in channels:
            channels.update({d[0]: [d[1], d[2]]})
        else:
            channels[d[0]][1] += d[2]
    channels = sorted(channels.items(), key=lambda item: item[1][1], reverse=True)
    print("top 10 channels:")
    for i in range(10):
        print(f"  {channels[i][1][0]}: {channels[i][1][1]} views")


def main() -> None:
    con = sqlite3.connect("videos.db")
    mem = sqlite3.connect(":memory:")
    con.backup(mem)
    cur = mem.cursor()

    import_json(cur)
    mem.commit()
    mem.backup(con)

    fetch_stats(cur)
    mem.commit()
    mem.backup(con)

    calculate_hours(cur)
    print()
    top_videos(cur)
    print()
    top_channels(cur)

    con.close()
    mem.close()
