# mix_splitter

A small Python script that downloads the audio of a YouTube video (for example a DJ mix) and cuts it into separate, tagged MP3 tracks with cover art. It also works when the video has no chapters and the track times only appear in a comment.

The script's prompts and messages are in German. When it asks for confirmation, answer `j` (yes).

## Requirements

Tested on Windows with Python 3.13.

- [Python](https://www.python.org/)
- [ffmpeg](https://ffmpeg.org/) (including ffprobe)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp)

## Setup

In the project folder:

```powershell
winget install Gyan.FFmpeg
```

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install yt-dlp
```

yt-dlp also recommends [deno](https://deno.com/) as a JavaScript runtime. It worked without it in testing.

## Usage

```powershell
.venv\Scripts\python.exe mix_splitter.py "https://www.youtube.com/watch?v=VIDEO_ID"
```

Keep the URL in quotes. The script first shows the track list it found and only downloads after you confirm with `j`.

### Several videos at once

Pass several URLs, or put one URL per line into a text file (empty lines and lines starting with `#` are ignored):

```powershell
.venv\Scripts\python.exe mix_splitter.py --list links.txt --yes
```

Without `--yes`, the script asks before each video. A failed video is skipped, and the failed URLs are listed at the end. `--tracklist`, `--artist` and `--album` only work with a single URL.

| Option | Meaning |
|---|---|
| `--list FILE` | load all URLs from a text file |
| `--tracklist FILE` | use your own track list |
| `--artist NAME` | set the artist |
| `--album NAME` | set the album name |
| `--out FOLDER` | set the output folder (with several URLs: the parent folder) |
| `--yes` | start without asking |

Without `--out`, a folder named `Artist - Album` is created next to the script.

## Where the track list comes from

The script uses the first source that yields a result:

1. the file given with `--tracklist`
2. YouTube chapters
3. timestamps in the video description
4. timestamps in a comment

Times from comments are written by viewers and are only approximate. To correct them, create a text file and pass it with `--tracklist`. It replaces the found list completely and needs at least 3 lines:

```text
00:00 First track
05:15 Second track
1:02:30 Third track
```

## Limitations

- Output is MP3 at 192 kbit/s. This does not improve on the quality of YouTube's audio stream.
- Files with the same name in the output folder are overwritten without asking.

## Credits

- Inspired by [youtube-chapter-splitter](https://github.com/all3f0r1/youtube-chapter-splitter) by all3f0r1. This is an independent project and contains no code from it.
- Downloading and audio processing are done by [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [ffmpeg](https://ffmpeg.org/).
- The script and this README were created with [Claude](https://claude.com/claude-code) (Anthropic).

## Legal notice

Only use this script for content you are allowed to download, and respect copyright and YouTube's Terms of Service. Downloaded music does not belong in this repository.

## License

Released into the public domain under [The Unlicense](LICENSE). Do whatever you want with it.
