# hebrew-narrate

Turn a Hebrew script into a finished narrated video, with Hebrew subtitles that are synced to the speech and read correctly right to left.

```
hebrew-narrate script.txt -o out.mp4 --voice giuseppe --format reels
```

- **Narration**: free neural voices through [edge-tts](https://github.com/rany2/edge-tts). Default voice: `it-IT-GiuseppeMultilingualNeural`, which reads Hebrew naturally.
- **Subtitles**: timed from the voice's own word boundaries; short cues; right-to-left marks keep punctuation in the right place.
- **Video**: ffmpeg, vertical 9:16 (`reels`), 16:9 (`wide`) or 1:1 (`square`), on a colour, an image or a looping video.
- **Audio only**: `--format audio` writes an mp3 (or wav) plus an `.srt` file.

> Status: early (0.1.0). Bug reports and feature requests are welcome in Issues.

## Install

You need Python 3.10+ and [ffmpeg](https://ffmpeg.org/download.html) on your PATH.

```
pip install git+https://github.com/noamliv07-svg/hebrew-narrate
```

## Usage

```
hebrew-narrate script.txt -o reel.mp4                        # 9:16, black background
hebrew-narrate script.txt -o video.mp4 -f wide --bg bg.jpg   # 16:9 on an image
hebrew-narrate script.txt -o talk.mp3 -f audio               # talk.mp3 + talk.srt
hebrew-narrate script.txt --voice avri --rate +20% --pitch +6Hz
```

| Option | Meaning |
|---|---|
| `-f, --format` | `reels` (default), `wide`, `square`, `audio` |
| `-v, --voice` | `giuseppe` (default), `hyunsu`, `avri`, `hila`, or any edge-tts voice name |
| `--rate`, `--pitch` | e.g. `+20%`, `+6Hz` |
| `--bg` | colour (`black`, `#1a1a2e`) or an image / video file |
| `--font`, `--font-size` | subtitle font (must contain Hebrew letters; default Arial) |

Every video also gets a matching `.srt` file next to it.

## How the Hebrew subtitles stay correct

- Each line is wrapped in right-to-left marks (U+200F), so a final `.` or `?` stays on the left.
- Cues are built from word timings, break at sentence ends and commas, and never overlap.
- If a voice gives no word timings, the words are spread over the audio by length.

## Development

```
pip install -e ".[dev]"
pytest
```

## License

MIT

---

# hebrew-narrate בעברית

הכלי הופך תסריט בעברית לסרטון מוקרא, עם כתוביות בעברית שמסונכרנות לדיבור ונקראות נכון מימין לשמאל.

```
hebrew-narrate script.txt -o out.mp4 --voice giuseppe --format reels
```

- **קריינות:** קולות חינמיים דרך edge-tts. קול ברירת המחדל קורא עברית באופן טבעי.
- **כתוביות:** מתוזמנות לפי המילים שהקול אומר בפועל, בשורות קצרות, והפיסוק נשאר בצד הנכון.
- **וידאו:** אנכי לרילס ולטיקטוק, רחב ליוטיוב, או מרובע. הרקע יכול להיות צבע, תמונה או סרטון.
- **שמע בלבד:** קובץ קול וקובץ כתוביות.

**התקנה:** צריך פייתון 3.10 ומעלה, וגם ffmpeg. אחר כך מריצים את פקודת ההתקנה שלמעלה.

**רישיון:** MIT. מוזמנים לפתוח בקשות ולדווח על באגים.
