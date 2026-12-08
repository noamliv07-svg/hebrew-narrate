# hebrew-narrate

Turn a Hebrew script into a finished narrated video, with Hebrew subtitles that are synced to the speech and read correctly right to left.

<p align="center">
  <img src="docs/demo.gif" width="270" alt="A vertical reel with Hebrew subtitles appearing in time with the narration">
  &nbsp;
  <img src="docs/demo-frames.png" width="480" alt="Three subtitle frames from the same reel: the Hebrew reads right to left, the English word Python and the number 4 stay in place, and the final period and question mark sit on the left">
</p>

<p align="center"><em>A 13-second reel made by hebrew-narrate from the three-line script below: the subtitles read right to left, "Python" and "4" stay in place, and the final "." and "?" sit on the left. <a href="docs/demo.mp4">Download the video with sound</a>.</em></p>

```
hebrew-narrate script.txt -o out.mp4 --voice giuseppe --format reels
```

- **Narration**: free neural voices through [edge-tts](https://github.com/rany2/edge-tts). Default voice: `it-IT-GiuseppeMultilingualNeural`, which reads Hebrew naturally.
- **Subtitles**: timed from the voice's own word boundaries; short cues; right-to-left marks keep punctuation in the right place.
- **Video**: ffmpeg, vertical 9:16 (`reels`), 16:9 (`wide`) or 1:1 (`square`), on a colour, an image or a looping video.
- **Audio only**: `--format audio` writes an mp3 (or wav) plus an `.srt` file.

> Status: early (0.1.0). Bug reports and feature requests are welcome in Issues.

## Example

The script ([docs/demo-script.txt](docs/demo-script.txt)):

```
שלום! הסרטון הזה נוצר מקובץ טקסט אחד.
הכלי כתוב בשפת Python ותומך ב־4 פורמטים.
הפיסוק נשאר בצד הנכון? כן.
```

The command:

```
hebrew-narrate demo-script.txt -o demo.mp4 -f reels -v hila --bg "#1a1a2e"
```

It writes `demo.mp4` and this `demo.srt` next to it (each line carries invisible right-to-left marks; the timings come from the voice and can differ slightly between runs):

```
1
00:00:00,100 --> 00:00:00,888
‏שלום!‏

2
00:00:01,725 --> 00:00:04,262
‏הסרטון הזה נוצר מקובץ טקסט אחד.‏

3
00:00:05,112 --> 00:00:07,888
‏הכלי כתוב בשפת Python ותומך ב־4 פורמטים.‏

4
00:00:08,725 --> 00:00:10,588
‏הפיסוק נשאר בצד הנכון?‏

5
00:00:11,425 --> 00:00:12,062
‏כן.‏
```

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
| `--subtitle-niqqud` | `keep` (default) or `strip` |
| `--from-topic` | ask Grok for a first-draft script instead of reading a file (see below) |

Every video also gets a matching `.srt` file next to it.

Use `--subtitle-niqqud strip` to remove Hebrew vowel points and cantillation marks in U+0591–U+05C7 from both the `.srt` file and the subtitles burned into the video. Maqaf (U+05BE), paseq (U+05C0), and sof pasuq (U+05C3) are preserved. The voice still receives the original pointed text, and subtitle timings are the same in both modes.

### Optional: draft the script with Grok

```
export XAI_API_KEY=...        # PowerShell: $env:XAI_API_KEY = "..."
hebrew-narrate --from-topic "why coffee tastes better in the morning" --tone funny --seconds 30 -o coffee.mp4
```

Grok writes a Hebrew script about the topic, the draft is saved as `coffee.script.txt` next to the video (or `coffee.script-2.txt` and so on, so an edited draft is never overwritten), and the video is made from it in the same run. Read and edit the draft, then render it again with `hebrew-narrate coffee.script.txt -o coffee.mp4`.

| Option | Meaning |
|---|---|
| `--from-topic` | the topic, in Hebrew or English. Use it instead of a script file |
| `--tone` | e.g. `friendly` (default), `formal`, `funny` |
| `--seconds` | target length, 1 to 180 (default 30) |
| `--grok-model` | xAI model id (default `grok-4.7`) |

This is the only part of the tool that uses a paid service. It calls the xAI Responses API with your key from `XAI_API_KEY` (create one at https://console.x.ai), and nothing is sent unless `--from-topic` is given. Each answer is capped at 8,000 output tokens and the topic at 500 characters, so at the December 2026 price of `grok-4.7` ($2 per million input tokens, $6 per million output tokens) one draft costs at most about 5 cents. ffmpeg, the output path and the background are checked before the request. The voice is only reached after the draft, so if the voice service fails the draft is still saved and can be rendered later from its file.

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

<p align="center"><img src="docs/demo-frames.png" width="480" alt="שלוש כתוביות מתוך סרטון הדוגמה"></p>

<p align="center"><em>סרטון לדוגמה באורך 13 שניות שהכלי יצר מתסריט של שלוש שורות: הכתוביות נקראות מימין לשמאל, והמילה באנגלית, המספר והפיסוק נשארים במקומם.</em></p>

```
hebrew-narrate script.txt -o out.mp4 --voice giuseppe --format reels
```

- **קריינות:** קולות חינמיים דרך edge-tts. קול ברירת המחדל קורא עברית באופן טבעי.
- **כתוביות:** מתוזמנות לפי המילים שהקול אומר בפועל, בשורות קצרות, והפיסוק נשאר בצד הנכון.
- **וידאו:** אנכי לרילס ולטיקטוק, רחב ליוטיוב, או מרובע. הרקע יכול להיות צבע, תמונה או סרטון.
- **שמע בלבד:** קובץ קול וקובץ כתוביות.

האפשרות `--subtitle-niqqud` מקבלת את הערכים `keep` (ברירת המחדל, ששומרת את הניקוד והטעמים) ו-`strip`. הרצה עם `--subtitle-niqqud strip` מסירה ניקוד וטעמי מקרא בטווח U+0591–U+05C7 מקובץ הכתוביות `.srt` ומהכתוביות הצרובות בסרטון. המקף העברי (U+05BE), הפסק (U+05C0) וסוף הפסוק (U+05C3) נשמרים. מנוע הקריינות מקבל את הטקסט המנוקד המקורי, ותזמון הכתוביות זהה בשני המצבים.

**טיוטה מגרוק (רשות):** במקום קובץ תסריט אפשר לתת נושא:

```
hebrew-narrate --from-topic "למה קפה טעים יותר בבוקר" --tone funny --seconds 30 -o coffee.mp4
```

גרוק כותב תסריט בעברית, הטיוטה נשמרת בקובץ `coffee.script.txt` ליד הסרטון (טיוטה קיימת לא נדרסת: הבאה תישמר בשם `coffee.script-2.txt`), והסרטון נוצר ממנה באותה הרצה. אפשר לערוך את הטיוטה ולהריץ שוב מהקובץ. זה החלק היחיד בכלי שמשתמש בשירות בתשלום: צריך מפתח של xAI במשתנה `XAI_API_KEY`, ושום דבר לא נשלח בלי `--from-topic`. התשובה מוגבלת ל־8,000 אסימונים והנושא ל־500 תווים, כלומר לכל היותר כחמישה סנט לטיוטה לפי המחיר בדצמבר 2026.

**התקנה:** צריך פייתון 3.10 ומעלה, וגם ffmpeg. אחר כך מריצים את פקודת ההתקנה שלמעלה.

**רישיון:** MIT. מוזמנים לפתוח בקשות ולדווח על באגים.
