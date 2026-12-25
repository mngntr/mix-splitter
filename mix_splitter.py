"""Lädt den Ton eines YouTube-Videos und schneidet ihn in einzelne MP3-Titel.

Aufruf:  .venv\\Scripts\\python.exe mix_splitter.py "URL" [weitere URLs] [Optionen]
         .venv\\Scripts\\python.exe mix_splitter.py --list links.txt

Die Titelliste kommt aus (in dieser Reihenfolge): --tracklist, YouTube-Kapiteln,
Zeitstempeln in der Beschreibung, Zeitstempeln in einem Kommentar.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENV_PYTHON = HERE / ".venv" / "Scripts" / "python.exe"
PYTHON = str(VENV_PYTHON) if VENV_PYTHON.exists() else sys.executable
TIMESTAMP = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?![\d:])")


def ytdlp(*args, capture=True, attempts=5):
    """Startet yt-dlp und wiederholt bei Fehlern (YouTube liefert manchmal 403)."""
    for attempt in range(1, attempts + 1):
        result = subprocess.run(
            [PYTHON, "-m", "yt_dlp", "--no-playlist", *args],
            capture_output=capture, text=True, encoding="utf-8", errors="replace",
        )
        if result.returncode == 0:
            return result.stdout
        print(f"yt-dlp ist fehlgeschlagen (Versuch {attempt}/{attempts})")
    sys.exit((result.stderr or "Download fehlgeschlagen.").strip())


def clean_title(title):
    title = re.sub(r"\[unreleased\]", "", title, flags=re.I)
    title = title.strip(" \t-–—|:")
    return re.sub(r"^\d{1,3}\s*[.)]\s*", "", title).strip()


def strip_numbering(tracks):
    """Entfernt eine Nummerierung ohne Punkt ('01 Titel'), wenn fast alle sie haben."""
    patterns = [re.compile(rf"^0*{n}(?!\d)[\s.):_-]*") for n in range(1, len(tracks) + 1)]
    hits = sum(bool(p.match(title)) for p, (_, title) in zip(patterns, tracks))
    if hits < 0.8 * len(tracks):
        return tracks
    return [(start, p.sub("", title) or f"Track {n}")
            for n, (p, (start, title)) in enumerate(zip(patterns, tracks), 1)]


def parse_timestamps(text, duration):
    """Liest Zeilen wie '00:05:15 Titel' oder '05:15 - Titel'."""
    tracks = []
    for line in text.splitlines():
        match = TIMESTAMP.search(line)
        if not match:
            continue
        hours, minutes, seconds = (int(x or 0) for x in match.groups())
        start = hours * 3600 + minutes * 60 + seconds
        rest = line[: match.start()] + " " + line[match.end():]
        title = clean_title(re.sub(r"\(\s*\)|\[\s*\]", "", rest))
        if title:
            tracks.append((start, title))
    starts = [start for start, _ in tracks]
    ascending = all(a < b for a, b in zip(starts, starts[1:]))
    if len(tracks) >= 3 and ascending and starts[-1] < duration:
        return strip_numbering(tracks)
    return []


def numbered_titles(description):
    """Titelliste ohne Zeiten: '01. Titel', '02. Titel', ..."""
    found = re.findall(r"^\s*(\d{1,3})\s*[.)]\s+(.+)$", description, flags=re.M)
    if [int(n) for n, _ in found] != list(range(1, len(found) + 1)):
        return []
    return [clean_title(title) for _, title in found]


def strip_artist(tracks, artist):
    """Entfernt ein vorangestelltes 'Artist - ' aus den Titeln."""
    prefix = re.compile(rf"^{re.escape(artist)}[^-–—]{{0,40}}[-–—]\s+", re.I)
    return [(start, prefix.sub("", title)) for start, title in tracks]


def find_tracks(info, url, tracklist):
    duration = info["duration"]
    if tracklist:
        text = Path(tracklist).read_text(encoding="utf-8-sig")
        tracks = parse_timestamps(text, duration)
        if not tracks:
            sys.exit("In der Datei brauche ich mindestens 3 Zeilen wie '05:15 Titel', "
                     "mit aufsteigenden Zeiten innerhalb der Videolänge.")
        return tracks, "Datei"

    if len(info.get("chapters") or []) >= 3:
        return [(int(c["start_time"]), clean_title(c["title"]))
                for c in info["chapters"]], "YouTube-Kapitel"

    description = info.get("description") or ""
    tracks = parse_timestamps(description, duration)
    if tracks:
        return tracks, "Beschreibung"

    print("Keine Zeiten in Kapiteln oder Beschreibung, lese Kommentare ...")
    with_comments = json.loads(ytdlp(
        "-J", "--write-comments", "--extractor-args",
        "youtube:comment_sort=top;max_comments=300,150,100,10", url))
    comments = sorted(with_comments.get("comments") or [],
                      key=lambda c: c.get("like_count") or 0, reverse=True)
    candidates = [parse_timestamps(c["text"], duration) for c in comments]
    tracks = max(candidates, key=len, default=[])
    if not tracks:
        sys.exit("Keine Titelliste mit Zeiten gefunden. Schreib eine Textdatei mit "
                 "Zeilen wie '05:15 Titel' und gib sie mit --tracklist an.")

    official = numbered_titles(description)
    if len(official) == len(tracks):
        tracks = [(start, title) for (start, _), title in zip(tracks, official)]
    return tracks, "Kommentar (Zeiten sind nur ungefähr)"


def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name)
    return name[:120].strip(" .") or "Unbenannt"


def clock(seconds):
    seconds = int(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}"


def split(source, cover, tracks, duration, out, artist, album):
    out.mkdir(parents=True, exist_ok=True)
    if cover:
        shutil.copy(cover, out / "cover.jpg")
    for number, (start, title) in enumerate(tracks, 1):
        end = tracks[number][0] if number < len(tracks) else None
        target = out / f"{number:02d}. {safe_name(title)}.mp3"
        command = ["ffmpeg", "-v", "error", "-y", "-ss", str(start)]
        if end is not None:
            command += ["-t", str(end - start)]
        command += ["-i", str(source)]
        if cover:
            command += ["-i", str(cover), "-map", "0:a", "-map", "1:v",
                        "-c:v", "copy", "-disposition:v", "attached_pic"]
        command += ["-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3"]
        for key, value in [("title", title), ("artist", artist),
                           ("album_artist", artist), ("album", album),
                           ("track", f"{number}/{len(tracks)}")]:
            command += ["-metadata", f"{key}={value}"]
        subprocess.run([*command, str(target)], check=True)
        print(f"  {target.name}  ({clock((end or duration) - start)})")


def read_links(path):
    """Eine URL pro Zeile. Leere Zeilen und Zeilen mit '#' werden übersprungen."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    return [line.strip() for line in lines
            if line.strip() and not line.strip().startswith("#")]


def process(url, args, batch):
    info = json.loads(ytdlp("-J", url))

    head, separator, tail = info["title"].partition(" - ")
    artist = args.artist or (head if separator else info.get("channel") or "Unbekannt")
    album = args.album or (tail if separator else info["title"])
    folder = safe_name(f"{artist} - {album}")
    if not args.out:
        out = HERE / folder
    else:
        out = Path(args.out) / folder if batch else Path(args.out)

    tracks, origin = find_tracks(info, url, args.tracklist)
    tracks = strip_artist(tracks, artist)

    print(f"\n{artist} - {album}  ({clock(info['duration'])})")
    print(f"Titelliste aus: {origin}")
    for number, (start, title) in enumerate(tracks, 1):
        print(f"  {number:02d}  {clock(start)}  {title}")
    print(f"Ziel: {out}\n")
    if not args.yes and input("Herunterladen und schneiden? [j/N] ").lower() != "j":
        sys.exit("Abgebrochen.")

    with tempfile.TemporaryDirectory() as temp:
        ytdlp("-f", "bestaudio", "--write-thumbnail", "--convert-thumbnails", "jpg",
              "-o", str(Path(temp) / "mix.%(ext)s"), url, capture=False)
        source = next(p for p in Path(temp).glob("mix.*") if p.suffix != ".jpg")
        cover = next(Path(temp).glob("mix.jpg"), None)
        print("Schneide ...")
        split(source, cover, tracks, info["duration"], out, artist, album)
    print(f"\nFertig: {out}")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="YouTube-Mix in MP3-Titel schneiden")
    parser.add_argument("urls", nargs="*", metavar="url",
                        help="eine oder mehrere Video-URLs (in Anführungszeichen)")
    parser.add_argument("--list", help="Textdatei mit einer URL pro Zeile")
    parser.add_argument("--tracklist", help="Textdatei mit Zeilen wie '05:15 Titel'")
    parser.add_argument("--artist", help="Interpret (sonst aus Titel oder Kanal)")
    parser.add_argument("--album", help="Albumname (sonst aus dem Videotitel)")
    parser.add_argument("--out", help="Zielordner, bei mehreren URLs der Oberordner")
    parser.add_argument("--yes", action="store_true", help="ohne Rückfrage starten")
    args = parser.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"{tool} fehlt. Installieren mit: winget install Gyan.FFmpeg")

    urls = list(args.urls)
    if args.list:
        urls += read_links(args.list)
    elif not urls:
        urls = [input("YouTube-URL: ").strip()]
    if not urls:
        sys.exit("Die Liste enthält keine URLs.")

    if len(urls) == 1:
        process(urls[0], args, batch=False)
        return
    if args.tracklist or args.artist or args.album:
        parser.error("--tracklist, --artist und --album gehen nur mit einer einzelnen URL")

    failed = []
    for number, url in enumerate(urls, 1):
        print(f"\n=== {number}/{len(urls)}: {url}")
        try:
            process(url, args, batch=True)
        except (Exception, SystemExit) as error:
            print(f"Übersprungen: {error}")
            failed.append(url)
    print(f"\n{len(urls) - len(failed)} von {len(urls)} fertig.")
    if failed:
        sys.exit("Nicht geladen:\n" + "\n".join(failed))


if __name__ == "__main__":
    main()
