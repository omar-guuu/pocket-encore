# Rock Band Unplugged (PSP, ULUS10418) — Custom songs: reference

Summary of everything found so far (as of 2026-11-10). The detailed research log, with evidence and dead ends, is
`docs\FINDINGS.md`, next to this file. The repository is `rbu-tools` (scripts, Pocket Encore, installer, docs and the songs'
`song.json` files; no game files, stems or build output).

**Status:** custom songs work **natively**, with no plugin and no cheats. The test song, "Push It" (Static-X,
folder `MUSIC\ZPUSHIT`), was confirmed in game. Its own chart, intro, overdrive, clean audio, correct song end and
on-time results screen all work, and the ATM hash check passes.
Tested on **PPSSPP only**. A real PSP may behave differently (see §9, "Real PSP").

> Personal use only: the generated song database (JB + TEXT) contains the official song list, and charts are built
> on top of an official DLC chart (the donor). Don't share these files or the game dumps.

---

## 1. How the game loads DLC songs

```
dlc_refresh (0x08a2e4a4)
 ├─ dlc_scan_music_dir (0x089f1b30)   scans ms0:PSP/GAME/ULUS10418/MUSIC/*
 │     - folder has a file starting "BEATMATCH.STR" -> CRC-32(UPPERCASE folder name) added to the folder list (max 300)
 │     - file "JB??????.STR.EDAT" (name > 11 chars, "JB" at 0, ".str" at 8, ends ".EDAT"), size exactly 0x1D580,
 │       and TEXT/STR_<lang>_jukebox.TXT.EDAT next to it -> database candidate; HIGHEST JB NUMBER WINS
 │     - every other file name is ignored
 ├─ jukebox_load (0x08a2db94) / jukebox_read (0x08a2b6a4)
 │     - the chosen JB file is copied byte-for-byte into the song table g_jukebox (pointer at 0x08c0b65c)
 │     - the name fields of each record (pool offsets) are turned into pointers
 └─ dlc_verify_song_files (0x089f191c), once per record with the DLC flag 0x80
       - record id must be in the folder list (id = CRC-32 of the uppercase folder name)
       - MUSIC/<name>/<name>.ATM must exist and its size must equal record +0xF8
       - MUSIC/<name>/BEATMATCH.str.EDAT must open and start with 01 00 00 00 80 48 00 00 80 00 00 00 00 00 00 00
       - all OK -> flags |= 0x40 (playable); otherwise the song is left out of the list (hidden)
At song start:
   - the BEATMATCH section for the chosen difficulty is loaded as a memory image at 0x096e9a80 (the chart root)
   - ATM hash check (0x08ab26a8 / compare at 0x08ab2aa8): CRC-32 of the first 0x400 bytes of the .ATM must equal
     chart root +0x324, otherwise "Memory Stick removed"
```

If DLC is disabled or the scan fails, the game falls back to the on-disc list `streams/jukebox.str`.

The DLC files on the memory stick are **not encrypted**, despite the `.EDAT` extension, so all of them can be
generated directly.

---

## 2. Files in a custom song folder (`MUSIC\ZPUSHIT\`)

| File | Required | What it is | Checked by the game | Made by |
|---|---|---|---|---|
| `ZPUSHIT.ATM` | yes | Audio: 5 encrypted ATRAC3 tracks (drums, bass, guitar, vocals, fill) | size == JB record +0xF8 (song list); CRC-32 of first 0x400 bytes == chart root +0x324 (song start) | prepwav → padwav → at3tool → atmtool |
| `BEATMATCH.STR.EDAT` | yes | Chart: 4 memory images (Easy/Medium/Hard/Expert) | its presence registers the folder; header bytes (song list); loaded at song start | beatmatch.js build |
| `JB<day>.STR.EDAT` (in `ZZCUSTOMDB\`) | yes (once, see below) | Song database: all 112 official songs + the customs | size 0x1D580; highest JB number wins | mkjukebox.js (via mksong) |
| `TEXT\STR_{EN,FR,GE,IT,SP}_jukebox.txt.EDAT` and `…jukebox2…` | yes (with the JB) | Song list text (title, artist, album…) | must sit next to the JB file | mkjukebox.js |
| `ZPUSHIT_PREVIEW.AT3` | no | 30 s stereo preview for the song list | none; without it there is just no preview | mkpreview.js → at3tool |

Official DLC folders also contain:
- **`2009-MM-DD-HH-MM`** (0 bytes): a packaging timestamp, the day and time the pack was built. It is the same day as
  the folder's JB number (see below). The scanner ignores it and no file-name pattern in the EBOOT can match it, so
  the game never reads it; it was probably for Harmonix's own tools or staff.
- **`JS<same number>.STR.EDAT`** (every pack from JB000465 on; always 310,560 bytes, as the JB is always 120,192):
  the **same song database in a smaller record layout**. Same header (count at +0x30 = 112), same 112 song ids in
  the same order, but 0xD8-byte records instead of 0x114, followed by ~390 name strings. A JS record is a JB record
  with some words left out: id, names, text ids, the block up to +0x54, year, vocalist and tiers are identical
  (tiers onward sit 0x0C earlier); the flags word differs, and the JB's .ATM size area is missing (JS +0xD0/+0xD4
  are per-song values not identified yet). ULUS10418 never reads it: the scanner only accepts names starting with
  "JB", and no file-name pattern in the EBOOT starts with "JS".
  (H) The database for another version or build of the game, which would look for JS files with this layout, so
  that one set of DLC folders served both. Not confirmed (needs another version's EBOOT). Customs don't need it.

### The song database (JB) is shared
- The game uses **one** database, from whichever folder has the highest JB number. The newest official one is
  JB000571; the custom one has a higher number, so it wins and supplies the **whole** song list.
- **All customs go into the same JB.** mksong regenerates it with every `songs\*\song.json` at once. A custom
  that isn't in the winning JB doesn't appear.
- It lives in its own folder, `MUSIC\ZZCUSTOMDB\` (JB + TEXT, no chart), confirmed in game 2026-11-07. On the memory
  stick, replace the whole folder each time. If it is removed, the game falls back to JB000571 and the customs
  disappear.
- The base for `mkjukebox` must be an official folder holding JB000571 (e.g. YOURENOROCKNROLLFUN).

### Different songs on different devices (PSP, emulator): one master database
(Confirmed on PPSSPP; whether a real PSP accepts these files at all is still open, see §9.)
- Build **one** `ZZCUSTOMDB` that lists your whole custom library (mksong does this: every `songs\*\song.json`).
- Copy the **same** `ZZCUSTOMDB` to every device, and copy only the song folders you want on each one.
- A song that is in the database but whose folder isn't on that device is **hidden** from the list, with no error
  (tested 2026-11-07: Push It disappeared with `MUSIC\ZPUSHIT` removed and came back with it).
- Regenerate `ZZCUSTOMDB` only when a song is added to (or removed from) the library, then copy it to all devices.
- Limit: the database holds up to 188 customs in total, whatever each device has.
- Not recommended: a cumulative database in each song folder (the official packs' way). The folder with the
  highest number wins, so on a device without your newest song an older database would win and the songs added
  after it would vanish; and two databases built on the same day get the same number, so the result would depend
  on scan order.

### How the official packs keep the list complete
Every DLC pack ships a **cumulative** database: all songs released so far, plus sometimes songs not out yet. The
scanner keeps only the highest JB number, and the newest database is a superset of the older ones, so no song is
left out. A song that is listed but whose files are missing is simply not shown (per-song check; confirmed for a
custom with its folder removed, 2026-11-07).

**The JB number is a date:** the number of days since **2008-03-07**. In every official folder it lands exactly on
the day of the folder's timestamp file:

| Pack (timestamp file) | Database | Songs listed |
|---|---|---|
| 2009-05-08 (first DLC, 10 songs) | JB000427 | 65 = 55 on-disc + 10 |
| 2009-06-15 | JB000465 | 75 |
| 2009-06-16 | JB000466 | 76 |
| 2009-07-27 | JB000507 | 88 |
| 2009-09-14 | JB000556 | 112 (already lists the 4 songs of the 2009-09-29 pack) |
| 2009-09-29 (last) | JB000571 | 112 |

So "highest number wins" means "newest database wins". The timestamp file adds nothing the number doesn't
already say, and the game doesn't read it.

**Customs use the same scheme:** mksong names the database `JB<days since 2008-03-07>`, e.g. **JB006819 on
2026-11-07**. This works because:
- the scanner takes the 6 characters after "JB" (the name must be `JB` + exactly 6 digits + `.STR.EDAT`),
  converts them to a number and keeps the highest; 6819 is far above 571, and 6 digits last until day 999999
  (about the year 4745);
- each rebuild on a later day gets a higher number, so a newer custom database always beats an older one, even if
  an old file is left behind by mistake;
- the number is only in the file name: JB006819 is byte-identical to the JB000901 tested in game.

`--jb <n>` overrides it (572..999999). Older custom builds used JB000900 (in `MUSIC\ZPUSHIT`, now removed) and
JB000901.

---

## 3. Making a new song (pipeline)

### Tools: what each one is for
No plugin (UnpluggedDeluxe), no cheats and no PSP SDK are needed: the game loads the files natively (§8).

| Tool | Where | Used for |
|---|---|---|
| Node.js | installed | runs the `.js` scripts |
| Python 3.12 + `mido`, `numpy`, `miniaudio` | `%LOCALAPPDATA%\Programs\Python\Python312` | runs the `.py` scripts and mid2rbu; numpy = stem analysis, miniaudio = MP3/FLAC/OGG decoding (installed 2026-11-10) |
| `at3tool.exe` (Sony ATRAC3 encoder, from the PSP SDK; not ours, not in the repo: the user supplies it) | path in `settings.json` (default `rbu-tools\at3tool`) | WAV → AT3 (song tracks 66 kbps, preview 352 kbps) |
| `mid2rbu` (github.com/maodus/mid2rbu, cloned, unmodified; not in the repo) | path in `settings.json` (default `rbu-tools\mid2rbu`) | Rock Band MIDI → `.rbu` (gems, overdrive, solos, bars) |
| Official DLC folders on the memory stick | `MUSIC\SHESNOTTHERE`, `MUSIC\YOURENOROCKNROLLFUN` (the MUSIC folder is `music` in `settings.json`) | donor chart (the container our chart is written into) and the official song list (base for the database) |
| 7-Zip + the game ISO | `ULUS10418.iso` | only for on-disc donors (e.g. TODAY for screen effects) and REAPER references |
| REAPER + RBN Preview | optional | seeing and editing gems by hand |
| PPSSPP | `C:\PSP\ppsspp_win` | playing and testing |

Our scripts (`rbu-tools\scripts`), in pipeline order:

| Step | Script | Does |
|---|---|---|
| all | `mksong.js` | runs everything below from one `song.json` |
| audio | `prepwav.js`, `padwav.js` (+ loudness stage in mksong) | stems → 44.1 kHz mono 16-bit, −14 LUFS mix, same length + silent tail |
| audio | `decode.py` | MP3/FLAC/OGG stems → float WAV (before prepwav) |
| audio | `atmtool.js` | 5 AT3 tracks → the game's `.ATM` |
| preview | `mkpreview.js` | loudest 30 s → `_PREVIEW.AT3` |
| chart | `midiinfo.py` | lists a MIDI's tracks; tells Rock Band-format from plain |
| chart | `align.js` | plain MIDI: finds the start offset and tempo against the drum stem |
| chart | `stemchart.py` | no MIDI: transcribes the stems (tempo, downbeat, drums kick/snare/hi-hat/crash, bass and guitar notes) into a plain MIDI for autochart |
| chart | `autochart.py` | plain MIDI → Rock Band chart (lanes, chords, sustains, overdrive, solos, intro) |
| chart | `charters\` | the **chart builders**: one module per part (drums, guitar, bass, vocals), chosen in Settings; each transcribes its stem and picks the Expert gems (below) |
| chart | `vocalchart.py` | vocal notes from the vocal stem (songs charted from stems, rap/spoken parts); the standard vocals builder's transcription (`vocalchart.js`: the classic one) |
| chart | `chartbench.py` | chart builders on the official songs' stems, scored against the official Expert charts (below, "Chart builders") |
| chart | `reduce.py` | Hard/Medium/Easy from Expert, like the official charts |
| chart | `chartimport.py` | REAPER/RB MIDI → 480 ticks per beat, PART KEYS → vocals |
| chart | `partsplice.py` | one part of a chart MIDI put into another, by time ("Rebuild one part", `mksong --part`) |
| chart | `beatmatch.js` | `.rbu` + donor → `BEATMATCH.STR.EDAT` (song end, music stop, ATM hash, solos); `verify` |
| chart | `countin.py` | optional drumstick count-in before the music (re-encodes the backing track) |
| chart | `fxchart.js` | screen effects / raw script calls at chosen times |
| chart | `band.js` | band animations from the song's own notes: guitarist/bassist hands, the singer's mic (rest/sing from the vocals) and prop (tambourine, cowbell, clapping) in solos and long instrumental parts |
| chart | `solocheck.py` | solos in the MIDI; mksong stops if any is missing from the built chart |
| database | `mkjukebox.js` | official list + all customs → `ZZCUSTOMDB\JB<day>.STR.EDAT` + TEXT |
| editing | `reaperpack.js` | chart + WAVs for REAPER (customs and official references) |
| checks | `loudness.js`, `chartmap.js`, `stresspack.js` | loudness of decoded tracks, chart memory map, 300-song stress test |
| config | `settings.js` | reads `rbu-tools\settings.json` (MUSIC folder, disc image, python, at3tool, mid2rbu) with detected defaults; `check()` = Settings and onboarding |
| packs | `mkpack.js` | built songs + a song database listing only them → `out\PACKS\<name>\MUSIC` + `pack.txt` |
| packs | `zip.js` | a pack as one `.zip` file (stored, no extra software), and unzipping a received `.zip` for Merge Songs |
| memory stick | `stickapply.js` | the Memory stick page's Apply: copies songs, writes the song database of the songs switched on, removes the ones switched off |
| config | `game.js`, `iso.js` | finds the game (PPSSPP memory stick, disc image), picks the game mode (Base Game + Complete DLC / + Incomplete DLC / Base Game only), reads disc files from the ISO/CSO |

### Pocket Encore: the all-in-one app (since 2026-11-11; named RBU Studio until 2026-11-12; new layout in 0.6.1)
Double-click `rbu-tools\pocketencore.cmd` (or `node rbu-tools\pocketencore\server.js --open`), or install it with the installer
(`installer\PocketEncore.iss`, built with Inno Setup; it installs only our files to `%LOCALAPPDATA%\PocketEncore` and makes
shortcuts). It opens in its own window (Edge or Chrome in app mode; otherwise the default browser) at
http://localhost:8642. The server only listens on this PC (127.0.0.1); close the console window or press Ctrl+C to stop it.
`song.json` stays the single source of truth: the app reads and writes it and runs `mksong.js` for builds.

The top bar has **Songs**, **Memory stick**, **Share & Packs**, **Settings** and **Help**. Every page says where things
stand in plain words, with one button for the next step. Nothing on the memory stick changes without a review first.

- **First start (onboarding)**: while `rbu-tools\settings.json` does not exist (first launch, or the file was deleted),
  Pocket Encore opens a welcome and first-time setup instead of the songs: 1. Welcome, with the requirement that you
  need Rock Band Unplugged (the game, or the game + its DLC); 2. Your game: the disc image (ISO/CSO) and the MUSIC
  folder, detected from PPSSPP (its recent games list and memory stick), with the game mode it implies; it can't go on
  without the game; 3. Tools (Node, Python + packages, mid2rbu, at3tool) with download links and **Check again**;
  4. Done, which writes `settings.json`. Nothing is saved before the last step.
- **Game mode**, checked every time Pocket Encore starts and shown in **Settings → Your game**:
  - **Base Game + Complete DLC** (every DLC song of the newest song list has its folder in MUSIC): built on SHESNOTTHERE's chart and
    YOURENOROCKNROLLFUN's song list; the game lists every disc and DLC song plus yours.
  - **Base Game + Incomplete DLC** (some DLC): with SHESNOTTHERE and YOURENOROCKNROLLFUN, built on them as above (songs you
    don't have are simply not listed); without them, built on one of your DLC charts and your newest pack's song list, so
    your DLC songs stay listed.
  - **Base Game only** (no DLC): built on a disc chart (Mr. Brightside) and the disc's song list, read straight from the disc
    image (cached in `rbu-tools\cache`); the game lists the 55 disc songs plus yours. (FINDINGS §34; not yet
    tested in game.)
  - When the mode changes (DLC added or removed), the Songs page says the song database needs rebuilding: rebuild any
    song, then apply on the Memory stick page so the new `ZZCUSTOMDB` goes there.
- **Settings** (was Setup): **Your game** (the PPSSPP memory stick's MUSIC folder and the disc image, with **Choose…**;
  a link to run the first-time setup again), **Look** (System Default, Light or Dark, and the Colors: Encore, the default, Classic, Stage, Denim or Highway), **Editing** (the Advanced Edit
  Mode switch) and **Tools** (Node, Python and its packages, mid2rbu, at3tool: found or not, with a download link or
  command for each missing piece). Paths are saved in `rbu-tools\settings.json`. The tool paths are read-only (🔒) in
  Easy Edit Mode unless one is missing. Builds are refused until everything is found. **Chart builders**: a menu per
  part (Drums, Guitar, Bass, Vocals) choosing how it is charted when a song is made from its audio tracks or a plain
  MIDI (see "Chart builders" below); saved in `settings.json` as `"charters"`. Songs a change affects show "changed
  since build" until rebuilt; edited charts and Rock Band-format MIDIs are not affected.
- **Songs** (the start page): **Make a new song**, a summary of your memory stick (**See memory stick**) and **Share &
  Packs**, then your songs (`songs\Z*\song.json`) as cards with their state: not made yet, changes not in the game yet
  (from a hash of the inputs stored in `build\inputs.json`), on the memory stick, or not added in game. Search and sort
  (title, last built, folder name).
- **Make a new song**, step by step: 1. drop the audio tracks (or **Choose…**; up to 5 files at once, each goes to the
  instrument its name mentions) and an optional MIDI; 2. about the song (title, artist, album, year, genre, singer,
  folder name (Advanced Edit Mode only; else made from the title), count-in), checked before going on; 3. review; 4. **Make the song**: creates `songs\<FOLDER>\song.json`
  and builds it, with progress, then offers **Install on memory stick**, **Listen and fix notes** (the Chart tab) or
  **Make the chart from a MIDI**.
- **Song page** (click a song): a status line above the title says where the song stands, with the next step:
  **Make the song** (not built), **Rebuild song** (changes not in the game yet: `mksong` from the first stage that
  changed, so a chart or star change reuses the audio), **Install on memory stick** / **Update on memory stick**
  (opens the Memory stick page). A facts strip shows the tracks, where the chart comes from, the effects and when it
  was built. **More**: open the song's game files (`out\MUSIC\<FOLDER>`; Advanced Edit Mode only), open the song's folder, show the last build
  log (`songs\<FOLDER>\build\build.log`). The build log of the current session is the **Build log** button at the top.
  Tabs:
  - **Song info**: about the song (title, artist, album, year, genre, singer); **Difficulty in the song list**: per part
    and for the band, the marks the game's Choose Difficulty screen shows (tier 0 Warmup = empty circles, 1–5 dots,
    6 Impossible = five red rock hands; clicking the selected mark goes one lower, arrow keys move through them);
    **Advanced settings** 🔒 (read-only in Easy Edit Mode): lead-in, stars scale with **Calibrate from a play…** (enter
    how many phrases were left when gold appeared; it computes the new scale), preview start (or no preview), guitar
    chords (%), loudness; **Scores and notes**: gem counts and star scores per difficulty from the last build.
  - **Audio**: the five tracks with **Replace…** / **Choose…** and, for each, how much of the song has sound, source
    format and size, and warnings (almost silent, too loud / clipping, DC offset, low MP3 bitrate), plus possible bleed
    between tracks (their levels rise and fall together). **Notes chart**: from your MIDI (**Replace the MIDI…**, **Make
    the notes from the audio instead**), from the audio (**Use a MIDI for the chart…**), or edited by you (**Back to the
    automatic chart**). **Count-in**. **Where the tracks came from** (type, splitter, quality, notes).
  - **Chart** and **Effects & Band Anims**: the editors, below.
  - **song.json** (Advanced Edit Mode only): the raw file; unknown effect names are refused on save.
  - Song info and Audio are one form with one **Unsaved changes** bar (Save / Discard); leaving with unsaved changes asks
    first. Every save keeps the old file as `song.json.bak`; saving without changes leaves the file (and build state) alone.
- **Chart**: the four parts' gems on a time line, over each part's own stem waveform, with playback of the
  five tracks as the game plays them (mute, solo, volume, 50/75/100% speed). The **part** selector picks the focus part:
  the **highway** on the right shows it the way the game does (gems falling to the strike line, overdrive and solo
  spans), **ticks** play a click on its gems to check sync, and keys **1–4** add a gem in that lane at the playhead,
  also while playing (**Record** / R starts playback in record mode; clicking a highway lane does the same).
  The toolbar groups Playback (play, start, loop, record, time, speed), View (part, difficulty, **All / Focus /
  Only**, zoom) and Edit (snap, Overdrive, Solo, undo/redo, Tempo & time signature…), then the rules button, the controller and Save.
  **Focus** (F, or double-click a part's name) enlarges the selected part and shrinks the others to thin strips (click
  one to switch); **Only** shows it alone.
  Edit gems: add, move, change length (hold), delete, copy/paste, overdrive phrase (**Overdrive** / O) and solo
  (**Solo** / L) on/off for the selection (while recording, O starts and ends a phrase at the playhead; a solo that
  would overlap another part's solo is not added); drag an overdrive or solo bar to move it, or its ends to resize
  it (it stops at the next phrase, and a solo at any part's next solo), undo/redo (also for tempo changes); snap to the
  beat grid. Dragging one of several selected gems moves them all; with several selected, a click on an empty spot
  unselects them (the next click adds a gem).
  - **Loop** (K or ⟲ Loop): starts at the playhead's bar, as long as the last loop (2 bars the first time); with the
    playhead inside the old loop it turns that loop on again; with gems selected it loops their bars. Drag along the
    time ruler to mark a loop, and drag its edges to change it.
  - **Bars and metronome**: every bar is drawn inside the parts (a stronger line where it starts, beat lines, every
    other bar shaded). **Metronome** (N, in the mixer, own volume) clicks every beat of the chart's tempo and time signature, higher on the
    first beat of a bar.
  - **Snap → attacks**: new and moved gems land where a note starts in that part's track (a pick, strum, hit or
    syllable) within 60 ms, else on the 1/4 grid; small marks along each part's bottom show the attacks.
    `scripts/attacks.py` finds them once per song (cached in `build/attacks.json` until a track changes).
  - **Sections** (the strip under the ruler, since 2026-12-03): the song's sections on bar lines, with a coloured
    line where each starts in the parts. Until the song has saved sections, `scripts/sections.py` suggests them from the
    audio (drawn dashed, unnamed; cached in `build/sections_auto.json` until a track or the bars change): bar-by-bar
    harmony, sound and track levels compared with each other, a section starting where they change most (sections of
    4 bars or more). Click = select and loop it; double-click = select its gems in the selected part; drag its left
    edge to move it. Names: the song structure parts (Wikipedia, "Song structure") in song order: Intro, Verse,
    Pre-chorus, Chorus, Post-chorus, Bridge, Middle eight, Solo, Ad lib, Outro, or Other… (own name); other names for a
    part are stored as that part (Refrain → Chorus, Coda/Tag/Ending → Outro, Build/Channel → Pre-chorus…). Colours by
    role: verse and chorus strong, pre-/post-chorus lighter shades of the chorus, bridge and middle eight one colour,
    intro and outro grey. A line under the tools shows the song's form with the article's letters (Verse A, Chorus B,
    Bridge or Middle eight C), e.g. "Intro · Verse · Chorus · … (ABABCB)". Guessed names (`guess: true` until
    confirmed, shown "Intro?"), from `act` = each track's level in the section against its usual level: Intro = a
    first section without vocals; Solo = a middle one with vocals < 0.1 and guitar ≥ 0.8; Outro = a last section of 8
    bars or less, or below 70% of the loudest section. Its tools: the name, Split at the playhead, Merge
    with next, Remove (its bars join the one before), **Copy to…** (the selected part's gems of this difficulty, bar
    for bar, into the ticked sections; those with the same name are ticked for you; the part's gems there are
    replaced; overdrive and solos aren't copied; one undo step). Saved with Save in `songs/<F>/sections.json`
    (`[{ at: seconds, name }]`), not song.json, so saving only sections leaves the chart automatic and the song
    "built".
  - **Chart rules**: the rules button in the toolbar (**⚠ 3 rules**, **✓ Rules OK**, or **3 dismissed**) runs the chart
    checks live (`checks.js` on the server) and flashes when an edit breaks a rule. Click it to see the list over the
    chart: first gem before 2.77 s, gems after the audio ends, 3-gem chords, held drum gems, too many chords or holds,
    density above the official 90th percentile, overdrive phrases too close, solos too short, too many or overlapping
    another part's. **go** jumps to the spot; × dismisses one warning for this song (**Dismiss all** / **Show
    dismissed**). Nothing is ever blocked.
  - **Tempo & time signature…** (Advanced Edit Mode only; 🔒 in Easy): set a constant BPM from a first beat (for songs with a steady beat whose grid is off;
    it replaces every tempo and time signature change with one tempo in 4/4) or shift every gem by some ms against the audio. Both keep every gem,
    phrase and solo at its time in seconds; only the grid moves.
  - The editor starts from the last build's chart (`reaper\<FOLDER>\<FOLDER>_auto.mid`). Saving writes
    `songs\<FOLDER>\chart.mid` (the old one becomes `chart.mid.bak`) and sets `"chart": "chart.mid"`, so the
    automatic chart is no longer made; **Save + rebuild** also rebuilds the chart. "Easy, Medium and Hard are made from
    Expert" (on by default) sets `"reduce": true`. In Easy Edit Mode the checkbox is locked and Hard, Medium and Easy
    are view-only (edits there are refused with a message); Advanced Edit Mode lets you turn it off and edit them by hand. **Back to the automatic chart** on the Audio tab removes `"chart"`
    again. The footer compares the edited chart with the automatic one (gems added/removed per part; removed ones can
    be shown as outlines).
  - **🎮 Controller**: Xbox and PlayStation controllers with the game's layout; every button can be changed, and
    **Calibrate…** measures the timing offset.
  - An edited chart is in game time. Changing the lead-in, count-in or stems afterwards moves the audio, not the gems.
  - Not editable yet: vocal pitch, cameras, time signatures other than 4/4 in the tempo tool.
- **Effects & Band Anims**: the same time line and playback (shared code: `pocketencore\public\timeline.js`) with one
  track per thing the game shows besides the gems: **Screen effects** (one track for the whole song; an effect covers the
  whole screen and only one runs at a time, so blocks can't overlap; each starts and ends exactly at its time),
  **Singer props** (automatic: solos where nobody sings and 8+ bar instrumental parts with Tambourine / Cowbell / Hand
  clapping / None; or **My own sections**, song.json `singerSections`), **Singer mic**, **Guitarist** and **Bassist**
  fret/strum clips, and the four parts' Expert notes for orientation. A preview box shows the effect at the playhead
  (an in-game screenshot from `pocketencore\public\fx\<effect>.png` when there is one, otherwise a placeholder).
  The band rows show what `band.js` makes from the last built chart. **Easy / Advanced Edit Mode**: the mic and hand
  rows are read-only (🔒) in Easy Edit Mode (the default); Advanced Edit Mode (asks first) lets you move, add or delete
  mic changes (`singerMic`) and set one guitarist/bassist clip per note (`bandClips`). **Save + rebuild** puts the
  changes in the game files.
- **Memory stick**: a tab for PPSSPP's memory stick (the MUSIC folder in Settings) and one for a PSP connected by USB
  (on the PSP: Settings → USB Connection; an unplugged PSP shows how to connect it). A summary line ("5 of 6 custom
  songs are installed in PPSSPP – 1 needs an update"), then your songs, each with its state (Installed, Update ready,
  Not installed, Not made yet) and an **Add in game** switch: the list shows what the memory stick will have.
  - Filters (All, Installed, Update ready, Not installed…) and search narrow the list; **Add these N in game** / **Remove
    these N from game** work on the songs shown; **Undo my changes**.
  - **Review and apply** lists every change by name (installs, updates, removals, the song list, what is not touched),
    then **Apply changes** runs `scripts\stickapply.js`: copies new and updated song folders (each replaced as a whole,
    through a temporary folder), writes a song database that lists exactly the songs switched on (`mkjukebox` into
    `songs\.db\stick\ZZCUSTOMDB`, then swapped in), and removes the songs switched off (only `Z` folders with a chart
    file). Its log is `songs\.db\stick.log`. **Apply changes** is off when the memory stick doesn't have enough free space.
  - A switched-off song stays in your songs and stays off on that memory stick until you switch it on again
    (`songs\.db\stick-off.json`, per memory stick). The song page and the song cards say "Not added in game".
  - **Archive** (on a song's row) moves the song to `songs\.archive\<FOLDER>`: out of your songs and the game's list, and
    off the memory stick if ticked (the default). **Archived songs** lists them; **Restore** brings one back.
  - **Other songs on the memory stick**: song folders that aren't in your songs (a friend's pack, an older library).
    **Add to my library** adds one (Merge Songs, below); **Remove from memory stick** deletes its folder there
    (**Remove all N**). A folder Pocket Encore has no copy of asks with a stronger warning.
  - **Details for experts**: the MUSIC path and free space.
  - Every build writes a small `PESONG.JSON` in each song folder (details and a build code) and a `PEDB.JSON` in
    `ZZCUSTOMDB` (which songs it lists); the game ignores them. Songs built before 0.5 are recognised by their files'
    sizes and dates. Your song database number is always raised above any other database seen on your memory sticks
    (`songs\.db\db-history.json`), so the game uses yours; if the memory stick's song list comes from someone else's
    pack, the page says so and applying puts yours back.
- **Share & Packs**: two tasks, **Share your songs in a pack** and **Merge Songs**, then **Your packs**.
  - A **pack** is a set of your songs with its own song database. The game holds 300 songs including the official ones
    (Base Game + Complete DLC: 112 official, so up to 188 custom songs per pack; Base Game only: 55, so 245).
  - **Make a pack**: name it (empty = "Pocket Encore <JB code>", the 6 digits of its song database file) and pick its
    songs; the search also matches genre ("metal", then **Pick these N**), **Pick all** / **Pick none**. **Also save it
    as one .zip file, ready to send** (on by default for a new pack). **Make the pack** builds the pack's new or changed
    songs, then writes `out\PACKS\<pack name>\MUSIC\` (its song folders + its own `ZZCUSTOMDB`) and a `pack.txt`, and
    with the option `out\PACKS\<pack name>.zip` (`scripts\zip.js`: files stored as they are, no extra software; Windows
    opens it). **Change its songs** (More) edits the pack; **Delete pack** removes the pack, its folder and its .zip
    (your songs are not touched).
  - Each pack row says **Not made yet**, **Update ready** (one of its songs changed since it was made: **Update pack**),
    **Up to date**, or **Installed on your memory stick**.
  - **Install on my memory stick**: one pack is installed at a time. It opens the Memory stick page in pack mode, with
    the pack's songs switched on and the others off, and a note saying what happens; review and apply as usual.
    Installing another pack (**Install instead**) uninstalls the installed one: its songs leave the memory stick but stay
    in your songs. **Uninstall** takes the pack off without installing another. If some of its songs changed since it
    was made, it offers to update the pack first. Scores are kept per song (same folder name = same song id).
  - **Share it**: what to send (the .zip file, or the pack's folder), **Show the zip file** in Explorer, and what your
    friend does: with Pocket Encore, Share & Packs → Merge Songs; without it, copy what's inside the pack's `MUSIC`
    folder into `PSP\GAME\ULUS10418\MUSIC` (this replaces their custom song list). Only share songs whose audio you're
    allowed to share.
  - By hand: to switch packs on the memory stick, delete the previous pack's song folders and `ZZCUSTOMDB` from
    `PSP\GAME\ULUS10418\MUSIC` (its `pack.txt` lists them), then copy the new pack's `MUSIC` contents there.
  - The pack list is `songs\packs.json` (in the repo); what was built where is `songs\.db\packs-built.json` (per machine).
- **Merge Songs** (was Import songs): drop a .zip file, or **Choose…** a .zip, a pack's folder, its `MUSIC` folder or one
  song's folder. A .zip is unpacked into `incoming\zip-<code>` first (stored and deflated zips; not ZIP64 or password
  protected). It lists the songs found as **New** or **Already in your songs** before adding anything. **Add to my
  songs** copies each new song's chart, audio and preview into `songs\<FOLDER>\import\`, with its details from its
  `PESONG.JSON` (or from the pack's song database and its TEXT), then builds them so they are ready for the game; **Go
  to Memory stick** to add them in game. Imported songs can be renamed and re-tiered; their gems and audio can't be
  edited. Never copy someone else's `ZZCUSTOMDB` over yours: it only lists their songs, so yours disappear.
- **Help**: Getting started, Memory stick, Making a song, Chart editor, Effects & Band Anims, Easy and Advanced Edit
  Mode, Share & Packs, Game modes, Troubleshooting, **Open the full guide** (this file) and **Check for updates**.
- **Accessibility**: every control works with the keyboard and shows where focus is; dialogs keep focus inside, close with
  Esc and give it back; repeated buttons name their song or pack for screen readers. Checked with axe-core (WCAG 2.1
  AA) in both themes.

### One command: `mksong.js` (since 2026-11-07)
1. Make a folder `rea-work\rbu-tools\songs\Z<NAME>\` with a `song.json` (paths are relative to it):
   ```json
   {
     "folder": "ZMYSONG", "title": "My Song", "artist": "Band", "album": "Album", "year": 2001, "genre": "ROCK",
     "tiers": { "drums": 2, "guitar": 2, "bass": 2, "vocals": 2, "band": 2 }, "vocals": 1,
     "stems": { "drums": "drums.wav", "bass": "bass.wav", "guitar": "guitar.wav", "vocals": "vocals.wav", "fill": "backing.wav" },
     "midi": "song.mid"
   }
   ```
   - Stems: any WAV (16/24/32-bit or float, any sample rate, mono or stereo). A missing part is silent;
     `fill` = everything else (backing track). Optional: `"loudness"` (default: as loud as the song goes cleanly, at least −14 LUFS), `"gain"` (manual dB, turns the loudness stage off), `"tail"` (default 6 s),
     `"preview": { "start": 60 }` or `false`, `"donor"` (default SHESNOTTHERE), `"dropSolos": true`.
   - `"starsScale": 1.2`: star cutoffs x this (the build estimates the maximum score from the notes, overdrive
     phrases and song length, fitted on the official charts; FINDINGS §33). To tune a
     song: play it cleanly and note when gold appears. Gold should come with only a few phrases left (about 10 %).
     If it came after a fraction f of the phrases, new starsScale = old x 0.9 / f (Miracle Man: gold after 19 of 36
     phrases -> about 1.6 M, i.e. starsScale 1.2 on the current model). Above 1 = harder.
   - `"countIn": true`: four drumstick clicks on the beats before the music starts, at the song's tempo, mixed into
     the backing track (never muted); the lead-in becomes at least 4.5 s so they fit (`countin.py`).
   - `"stemSource": { "type": "ai", "tool": "fadr", "quality": "medium", "notes": "..." }`: where the stems come
     from (`official`, `multitrack`, `ai`, `unknown`) and how good they are (`low`, `medium`, `high`). AI-separated
     stems can bleed between parts or sound washed out; the flag is printed by every build and is meant for the
     future editor. It doesn't change the build.
   - Genres: ALTERNATIVE, BLUES, CLASSIC ROCK, COUNTRY, EMO, FUSION, GLAM, GRUNGE, INDIE ROCK, JAZZ, METAL, NOVELTY,
     NU-METAL, POP-ROCK, PROG, PUNK, ROCK, SOUTHERN ROCK, URBAN. Tiers 0–6 = stars. `vocals`: 1 male, 2 female.
2. Run `node scripts\mksong.js songs\Z<NAME>\song.json` (in `rbu-tools`).
3. Copy `rbu-tools\out\MUSIC\Z<NAME>\` **and** `rbu-tools\out\MUSIC\ZZCUSTOMDB\` into `MUSIC\`.

What it does:
- **Audio:** prepwav (gain) → lead-in (below) → every stem padded to the longest one + tail → at3tool (66 kbps) → atmtool. It prints
  the level of the summed mix and warns if it clips (lower `gain`) or is much quieter than official songs.
- **Preview:** mkpreview (loudest 30 s unless `preview.start`) → at3tool (352 kbps).
- **Chart:**
  - **Rock Band-format MIDI** (has PART DRUMS / PART BASS / PART GUITAR / PART VOCALS / BEAT, e.g. a Rock Band,
    Clone Hero or Fortnite Festival chart): goes straight to mid2rbu (PitchedVocals on). Overdrive (note 116) and
    solos (note 103) come from the MIDI.
  - **No MIDI at all** (leave out `"midi"`): `stemchart.py` transcribes the stems into a plain MIDI, then the
    plain-MIDI path below runs on it (vocals from the vocal stem). It finds the tempo and time signature (below) and
    checks every 16th note: drums with `drumhits.py` (FINDINGS §41: onsets in the kick 40–140 Hz, snare-body
    180–1300 Hz and cymbal 5–16 kHz ranges, each judged against its own level; snare where the body leads the kick
    and isn't just a hi-hat, kick where the low end leads, crash when the highs still ring 0.25 s later; the kick's
    MIDI velocity says how sure it is), bass by YIN pitch with a new note on an attack or a pitch change (a note
    whose pitch can't be read keeps its place, and a beat without a note while the bass still sounds takes the next
    softer attack: no holes in the bass, FINDINGS §47),
    guitar by harmonic pitch with power chords when the fifth's own partials (1.5/4.5/7.5 x the root) are there;
    octave errors are folded back. (Miracle Man: guitar chords 4 % -> 18 % of Expert, in every section.)
    Onset strength ignores spectrum bins more than 60 dB under the band's loudest, so faint bleed (and the step from
    a lead-in's digital silence into it) doesn't count as an attack.
    **Tempo and time signature** come from `beats.py` (FINDINGS §40): every beat (the tempo may change along the song) and
    every bar start (bars of 2-7 beats, 4 preferred). The MIDI gets a tempo change per bar and a time signature change
    wherever the bar length changes; `autochart.py --tempo-map` keeps them. Notes are looked for on 16ths, or 32nds under
    100 BPM. **Triplet feel** (FINDINGS §42): when the drums play on the thirds of the beat far more than on its
    quarters and the snare stays on the beats, each beat is split in 3 (6 when slow) and written as a dotted quarter
    in 6/8, 9/8 or 12/8, as the official charts write The Kill (the build log says "triplet feel"; the count-in clicks
    on the dotted quarters). When the snare is on the thirds instead, the beat found was 1.5 real beats and the song is
    tracked again at 1.5x the tempo (Sin Wagon 97 -> 144, Wake Up Dead 113 -> 163 BPM).
    It prints a drum grid per bar (with its time signature and tempo) to check. `"autochart": { "bpm": 140 }`
    keeps the tempo near that value (for a song where the detection picks half or double). Needs a drums stem.
    First song: Miracle Man (Fadr stems, 140 BPM, no drift).
  - **Plain MIDI** (a transcription with one track per instrument): `midiinfo.py` lists the tracks, `align.js` finds
    where the MIDI starts in the audio and the real tempo, from the kick/snare hits and the drum stem. Among
    near-equal whole-beat shifts it keeps those that put no MIDI drum note where the drum stem is silent, then
    picks the one whose last drum note lands on the stem's last strong hit (if one matches within 0.15 s) or else
    the best score; it stops with "ambiguous" if it still can't tell (Push It: 9.183 s by the ending;
    Handlebars: 6.767 s, the 0 s shift would put 18 notes in the silent intro). `partsync.py` then checks the other
    parts against their own stems: a transcription can have its drums on time and its bass or vocals a little late
    (Push It: bass 16 ms, vocals 30 ms); a part that is steadily off moves by that much (FINDINGS §48; the build log
    says which; `"autochart": { "partSync": false }` turns it off). Then `autochart.py` writes the Rock Band-format MIDI (overdrive every 6 bars,
    intro notes from the audio, lower difficulties from Expert as below). Options under `"autochart"`: `offset`, `bpm` (skip the alignment), track
    indices `drums`, `bass`, `guitar`, `vocals` (defaults 1, 3, 2, 4; see midiinfo's track list), `odEvery`,
    `odFirst`, `odBars`, `introStart`, `intro`.
    - A part can come from several tracks: `"guitar": "0,4"` = track 0 until track 4's first note, then track 4.
    - `"vocalsFromStem": true`: vocal notes from the vocals stem instead of a MIDI track (rapped or spoken vocals).
      `vocalchart.py` finds the syllables (a level rise after a gap, or a change in the sound: the next syllable of a
      legato line; FINDINGS §49), gives each a length, and picks the lane from the syllable's pitch compared with
      the syllables around it; autochart puts each syllable where it is sung (official vocal gems are not on a grid).
      Held vocal notes follow the song's **vocal style** (`vocalstyle.py`: Rock and Punk about 14 %, Grunge 30 %).
      Breaths and background sounds are dropped (since 2026-11-10; `--keep-all` turns it off): a syllable more than
      15 dB under the lead voice around it, or one with no clear pitch that is short (< 0.15 s) or 6 dB under it
      (Miracle Man: 42 of 233 dropped).
    - Solos for plain MIDIs (top level of song.json): `"solos": [ { "part": "guitar", "start": 6.7, "end": 20.2 } ]`,
      in audio seconds, up to 4 per part. autochart writes note 103 on that part; the solo takes the notes from
      `start` up to just before `end` (end it a little before the next section's first note). A solo that
      runs past the part's last gem is ended on that gem (mid2rbu silently drops a solo with no gem at or after its end).
  - **Lanes (autochart, like the official charts, FINDINGS §29, §41, §43):** drums, in the layout most official
    songs use: hi-hat/ride on the first lane, snare on the second, kick on the third, crash on the fourth. The kick
    and the snare carry the rhythm and always get their own gem; a cymbal hit together with them is left out, except
    a crash on a beat and any cymbal on the bar's first beat (then a chord, one lane per thumb: kick + first lane,
    snare + fourth). Cymbals alone keep the time between kicks and snares (two hands, first and fourth lane in turn,
    when faster than 8ths); fast snare runs alternate the second and third lanes; at most 2 gems at once;
    tambourine/cowbell/shakers only stand in where a bar has no cymbal. Which hits become gems: snare always, kick on
    the beats always, kicks elsewhere only when strong (a weaker one keeps its time on the hi-hat lane); between the
    8ths only strong kicks and snares (more come back in styles that use them, see below), except in a snare roll (4 or more snares a 16th apart, alone in their beat)
    and in a fill: the last 2 beats of a bar when the
    drummer plays clearly more there than in the rest of the bar (short fills at the end of a bar; a steady 16th
    shaker or hi-hat stays out). **Style by genre** (FINDINGS §44, `drumstyle.py`): the drums lean toward what the
    official charts of the song's genre (song.json "genre") do at its tempo: how much detail between the 8ths and how
    often a cymbal joins a kick or snare (Classic Rock about a third of the gems are chords, Rock about an eighth;
    Nu-Metal and Metal keep more 16ths, Pop-Rock fewer). Genres with fewer than 5 official songs borrow the closest
    style (Glam/Southern Rock/Blues/Country -> Classic Rock, Indie Rock/Emo -> Alternative, Fusion/Jazz -> Prog,
    Novelty/Urban -> Pop-Rock); the build log prints the style used. Expert drum gems may be 90 ms apart (official charts go that close;
    the other parts keep 125 ms). Guitar/bass/vocals: lanes follow the melody (higher = further right, bigger
    jump = more lanes; guitar: a semitone 1 lane, up to a fourth 2, beyond 3; bass and vocals: up to a tone 1, up to a
    fifth 2), a repeated note bounces between two lanes, never more than 2-3 gems in a row on one lane.
    Thumbs: red/yellow are the left thumb, blue/green the right. A repeated note bounces to a lane on the other
    thumb, and fast alternations (gems 250 ms or less apart) never stay on one thumb for more than 2 changes: every
    other gem moves to the other thumb (red/yellow → red/green, yellow/blue…), like the official charts (FINDINGS §29).
  - **Chords and held notes (autochart, FINDINGS §30):** guitar onsets with 2+ notes in the MIDI (power chords,
    octaves) become two-gem chords on beats, long notes and chord changes; the rest play the root. How many: the
    song's **guitar style** (FINDINGS §45, `guitarstyle.py`, from song.json "genre" like the drums): the official
    guitar charts' chord share for that genre (Alternative, Pop-Rock, Classic Rock about 26 %; Metal, Rock, Nu-Metal
    11-13 %); without a genre 0.8 × the share of the source's onsets that are chords, between 25 and 45 %. To set it
    by hand:
    `"autochart": { "chords": 0.35 }` (Pocket Encore: Song info → Advanced settings → Guitar chords (%)); if too few chords were detected,
    the strongest single notes (downbeats, beat 3, held notes) become chords. Expert also gets about one 3-gem chord
    per 200 gems on the biggest accents (a downbeat chord that is held or comes after a pause): blue + green + one
    left lane, as in the official charts; Hard and lower turn them into 2-gem chords. Shapes: fifths skip a lane (1+3, 2+4), thirds/fourths are adjacent, octaves on the
    low lane 1+4; never the two left lanes. Bass gets no chords (official ~0 %). Guitar holds the longest notes of
    half a beat or more with room after them, up to its style's share (official medians: Grunge 12 %, Classic Rock
    10 %, Prog 9 %, most others 3-7 %); bass does the same with its **bass style** (FINDINGS §46, `bassstyle.py`:
    Grunge and Classic Rock about 12 %, Metal 2 %; Metal, Punk and Pop-Rock bass also jumps 2+ lanes more often);
    without a genre, bass holds a gem only when the MIDI note lasts a beat or more, at most 15 % of the gems (the
    longest). The tail ends 1/16 (Expert/Hard),
    3/16 (Medium) or 1/4 note (Easy) before the next gem (rules from the Rock Band Network guides, as summarised by
    rockbandcustomsblog.wordpress.com). Hard and Medium keep the strongest chords up to 1.16× / 0.73× Expert's chord share (at most 55 %), as the
    official charts do; Easy never has more than 4 gems
    in a row on one lane.
  - **Vocals and drums (autochart, FINDINGS §31):** vocals are thinned to at most 2 gems/s on Expert (official median
    1.75, p90 2.4; the weakest-position syllables go first), a vocal gem is held only when the note lasts an 8th or
    more (at most 30 %, longest first), and a held vocal gem ends at least 300 ms before the next gem (official, every
    difficulty). Drum gems are never held.
  - **Difficulties (reduce.py):** you chart (or autochart makes) only Expert; Hard, Medium and Easy are picked
    from Expert's notes the way the 112 official charts do it (measured, FINDINGS §28):
    - how many: depends on the part and how busy Expert is, e.g. guitar at ~4 notes/s keeps Hard ~79 %,
      Medium ~47 %, Easy ~33 % of Expert (vocals keep more: ~90 / 65 / 52 %);
    - which: downbeats, then beats, then 8ths, then 16ths (pickups just before a beat first); sustains nearly always;
      kept notes never closer than ~140 ms (Hard), ~220 ms (Medium), ~290 ms (Easy), a bit less where needed to
      reach the count; the same off-beats survive in every bar, so patterns repeat;
    - lanes: Hard = Expert's; Medium keeps chords only on beats; Easy = single notes on the **two middle lanes**
      only (outer lanes fold inward, up/down movement kept), like every official Easy chart.
    - Checked against the official charts: note counts match within 2 %; 82-85 % of our Hard notes, 65-73 % of
      Medium and 53-64 % of Easy are the very notes the official chart kept (the rest are charter's choices).
    - autochart always does this. For a chart edited in REAPER (or a Rock Band MIDI) add `"reduce": true` to
      song.json to chart only Expert and have the rest made for you (or run `python reduce.py in.mid out.mid`).
  - mid2rbu → `beatmatch.js build` (donor chart, `--audio-seconds`, `--atm`).
- **Song database:** mkjukebox over **every** `songs\*\song.json` → `ZZCUSTOMDB\JB<days since 2008-03-07>.STR.EDAT`
  + TEXT (e.g. JB006819 on 2026-11-07; see §2).
  A database folder without a chart works (confirmed in game 2026-11-07: Push It listed and played from ZZCUSTOMDB).
- Re-run from a later stage with `--from chart` or `--from db` (earlier outputs stay in `songs\Z<NAME>\build\`).
- **One part only** (`--part drums|guitar|bass|vocals`; Pocket Encore: **Rebuild one part** under "Notes chart" on
  the song's Audio tab, since 2026-12-18): that part is charted again with its chart builder and the other parts stay
  exactly as they were.
  - Automatic chart: the new part goes into the last build's chart (`build\chart\<NAME>.mid`). Which builder made each
    part is kept in `build\chart\builders.json`; when Settings has another builder for a part, Pocket Encore shows the
    song as "changed since build". When the audio tracks changed, Pocket Encore charts every part again instead (the
    kept parts would no longer fit the audio).
  - Edited chart (`"chart"`): the new part replaces that part in the edited file when the build succeeds; the chart
    before it is kept as `chart.mid.bak`. The other parts keep their edits.
  - The part is moved by time, not by tick (`partsplice.py`), since an edited chart has the built chart's tempo map
    (The Kill and Beautifully: same gems within 0.6 ms).
  - Fast: the last build's transcription is reused (`build\chart\stems.key.json`, `vocal_notes.key.json`) when it
    was made from the same audio and, for the part being rebuilt, by the same transcriber. A rebuild takes 3-4 s plus
    the chart and database steps (16 s when the stems have to be transcribed again).
  - Same notes as before (since 2026-12-22): `partsplice.py` reports whether the part's events changed. When they
    didn't, the log says "<part>: nothing changed" and why (the part was already made with that builder, another
    builder gave the same notes, or the edited chart already has them), an edited chart is left as it is (no `.bak`),
    and when the song's files also match the last build's (same build id) the log ends with "nothing new to install"
    instead of the copy hint. Pocket Encore shows the result under Rebuild one part, with the reason.
    Example: Roman Holiday's bass rebuilt with Planned, the builder that had made it on 2026-12-18.

### Chart builders (since 2026-12-16)

How each part is charted lives in one module per part in `scripts\charters\`, named `<part>_<name>.py`
(`drums_standard.py`, `guitar_standard.py`, `bass_standard.py`, `vocals_standard.py`, `vocals_classic.py`, `bass_planned.py`).
Pocket Encore's **Settings → Chart builders** picks one per part (saved in `settings.json` as
`"charters": { "vocals": "classic" }`; a part not listed uses `rules` since 0.8.0, `scripts\settings.js`
DEFAULT_CHARTER), and mksong passes the choice to `stemchart.py`, `charters\transcribe_vocals.py` and `autochart.py` as
`--charters drums=rules,...`. A song can use builders of its own, part by part: song.json `"charters": { "guitar":
"simple" }` goes over Settings' (Pocket Encore: the song's Audio tab → **Chart builders for this song**, "As in
Settings" or a builder; since 2026-12-23). Rebuild one part, `builders.json` and "changed since build" all use the
song's builders.

| Part | Module | What it does |
|---|---|---|
| Drums | Standard | `drumhits.py` hits; kick and snare always, cymbals on accents, fills and rolls, genre style (`drumstyle.py`) |
| Guitar | Standard | `stemchart.pitched_notes` (power chords); lanes follow the melody, chord and held shares by genre (`guitarstyle.py`) |
| Bass | Standard | `stemchart.pitched_notes` with the gap fill; lanes follow the melody, held and jumps by genre (`bassstyle.py`) |
| Drums | Repeats | the standard drums; bars with the same sounds in the same 16ths get the chart of their most typical pass (`charters\repeats.py`) |
| Guitar | Repeats | the standard guitar; bars with the same rhythm and the same note at each place get the chart of their most typical pass |
| Bass | Planned | the standard bass with its lanes planned over each phrase (`charters\moves.py`): a run up or down never turns back at the edge of the highway |
| Bass | Repeats | the Planned bass; a bass line that comes back gets the chart of its most typical pass, as for the guitar |
| Drums | Rules | the Repeats drums, no two gems closer than a 16th (the one on the stronger beat stays) |
| Guitar | Rules | the authoring rules (`charters\rules.py`): Repeats + lanes planned to follow the melody + a bar moved a lane where that keeps the motion + noisy bars as steady 16ths (keeping the lanes) + a note held when its tail (a 16th before the next gem) is longer than a 16th + no two gems closer than a 16th |
| Guitar | Simple | the Rules guitar made easier (`charters\guitar_simple.py`): the song's core rhythm, chords only on beats 1 and 3, lane moves of 1, fast alternations on the middle lanes |
| Bass | Rules | Repeats (on Planned) + a bar moved a lane where that keeps the motion + a note held when its tail (a 16th before the next gem) is longer than a 16th + no two gems closer than a 16th |
| Vocals | Rules | the standard vocals, a syllable held when its tail is longer than a 16th (tails still end 300 ms before the next gem) |
| Vocals | Standard | `vocalchart.py` (legato syllables), each syllable where it is sung, held share by genre (`vocalstyle.py`) |
| Vocals | Classic | `vocalchart.js` (level rises only), syllables snapped to 16ths, the usual held rule: the charts of 0.6 |

What a module provides (details in `charters\__init__.py`): `LABEL` and `ABOUT` (the Settings menu reads them),
`transcribe` (stem → notes, when charting from stems; vocals: stem → syllables JSON) and `chart` (notes → Expert gems
`[(tick, length, {lanes})]`; vocals also `chart_sung` for the syllables), and `held` (share of held gems, or None).
A function a module leaves out comes from the part's standard module, so a new idea can replace only the
transcription or only the charting. To try one: copy `<part>_standard.py` to `<part>_<name>.py`, change `LABEL`,
`ABOUT` and the logic, then pick it in Settings and rebuild a song (or run autochart with `--charters`).

**Trying a builder against the official charts** (`scripts\chartbench.py`; needs `reaper\official\<SONG>\`, made
from your own disc: the official chart `<SONG>.mid`, the five stems, and `genres.json` with each song's genre):

    python scripts\chartbench.py build OUT_STD
    python scripts\chartbench.py build OUT_NEW --charters guitar=mine
    python scripts\chartbench.py score OUT_STD OUT_NEW [--per-song]

`build` runs the official stems through stemchart, the vocal transcription and autochart as mksong does (`--half 0`
or `1` for every other song, `--songs A,B` for a few, `--scripts DIR` for another copy of the scripts); `score`
prints each part's measures, `A -> B` with two folders, and the songs that got clearly worse. Rock Band Unplugged's
charters choose each song's lanes freely (the kick is on the third lane in most songs, on the fourth or the first in
others), so the bench does not ask for the official lanes:
- **timing**: our gems at the official gem times (within 50 ms, any lane).
- **layout** (drums): lanes compared after renaming ours in the way that fits the song best, so a sound keeping a lane
  of its own counts, whichever lane it is.
- **moves** (guitar, bass, vocals): between two official gems in a row, we go the same way (up, down, same lane);
  printed with the chance level (moves picked at random in the same shares).
- **same lane**: the official lanes exactly (the old measure; for reference only).
- **style distance**: how far each chart's gems a second, chords, held gems, repeated lanes and 2+ lane jumps are from
  its own official chart.
Shared by every module, outside them: tempo and time signature (`beats.py`), lining up a MIDI (`align.js`,
`partsync.py`), the intro before a MIDI starts, thumbs for fast runs, Hard/Medium/Easy (`reduce.py`), overdrive,
solos and held-note tails (`autochart.py`). Lane helpers shared by the standard guitar, bass and vocals modules are
in `charters\melody.py`.

### By hand (what mksong runs)
Paths: `M` = `C:\PSP\ppsspp_win\memstick\PSP\GAME\ULUS10418\MUSIC`; scripts in `rea-work\rbu-tools\scripts`;
`at3tool` in `rbu-tools\at3tool`; `mid2rbu` in `rbu-tools\mid2rbu`.

1. **Stems → WAV** (44.1 kHz mono 16-bit; mksong then sets the level, see "Loudness" in §4):
   `node prepwav.js <stem.wav> <out.wav> [gain dB]` (for a missing part: `node prepwav.js --silence <like.wav> <out.wav>`)
   Names: `drums.wav bass_guitar.wav lead_guitar.wav vocals.wav fill.wav`. All five must have the same length.
2. **Silent tail** (needed, see rules): `node padwav.js <in.wav> <out.wav> 6`
3. **Encode tracks:** `at3tool -e -br 66 -wholeloop <in.wav> <out.at3>` (each of the 5)
4. **Build the ATM:** `node atmtool.js -e <dir with the 5 .at3> <NAME>.ATM` (check with `node atmtool.js -i`)
5. **Preview (optional):** `node mkpreview.js <stem_dir> preview.wav [--start s]`, then
   `at3tool -e -br 352 -wholeloop preview.wav <NAME>_PREVIEW.AT3`
6. **Chart:**
   - Plain MIDI only: `python midiinfo.py <source.mid> --onsets onsets.json`, `node align.js drums.wav onsets.json`,
     `python autochart.py <source.mid> <NAME>.mid --offset 9.180 --bpm 150.15 --od-every 6 --od-first 2 --od-bars 1 --intro-stems <wav dir> --intro-start 4.3`
   - Convert to .rbu (in the chart folder, with a `config.ini`): `python mid2rbu.py -c config.ini -np <NAME>.mid`
7. **Chart file:**
   `node beatmatch.js build $M/SHESNOTTHERE/BEATMATCH.STR.EDAT <NAME>.rbu <out>/BEATMATCH.STR.EDAT --audio-seconds <audio length> --atm <out>/<NAME>.ATM`
   It must end with "chart matches the .rbu exactly".
8. **Song database:**
   `node mkjukebox.js --base $M/YOURENOROCKNROLLFUN --out <out> --number <days since 2008-03-07> song1.json [song2.json ...]`
   (`song.json` fields as above; `atm` = path to the .ATM, for its size).
9. Copy the folders to `MUSIC\`. No cheats are needed (disable `_L 0x202B2AA8 0x00000000` if it is still on).

### Editing charts in REAPER (since 2026-11-08)
Automatic charts now follow the official charts' statistics (lanes, chords, sustains, density; FINDINGS §28–31),
but a hand edit can still make a song more fun. REAPER with the Rock Band authoring setup lets you see and edit
the gems.

**Setup (one time):** install REAPER, then the Rock Band Network tools, which add the **RBN Preview** plugin that
draws the gems while you edit (there is a 64-bit build); a C3 REAPER template is optional. The RBN preview draws
from REAPER's tempo map and ignores the BEAT track, so the two must agree (they do in our files).

**Files:**
- Every `mksong` build writes `rbu-tools\reaper\<FOLDER>\`: `<FOLDER>_auto.mid` (the chart exactly as built,
  i.e. what the game plays) and the five tracks as WAV (drums, bass_guitar, lead_guitar, vocals, fill), all
  starting at 0. `_auto.mid` is overwritten by every build: save your edits under another name.
- Official songs, as a reference: `node scripts\reaperpack.js --official CRUSHCRUSHCRUSH` writes
  `rbu-tools\reaper\official\CRUSHCRUSHCRUSH\` (chart MIDI + the five decoded tracks; personal use).

**Workflow:**
1. In REAPER: put the five WAVs at the start of the project and import the MIDI at the start, accepting its tempo
   map. Keep the track names (PART DRUMS, PART BASS, PART GUITAR, PART KEYS, BEAT).
2. Edit the notes (see the layout below). Save/export the MIDI, e.g. `reaper\ZHANDLEBARS\ZHANDLEBARS_edit.mid`.
3. In `song.json` add `"chart": "../../reaper/ZHANDLEBARS/ZHANDLEBARS_edit.mid"` and run `mksong` (`--from chart`
   is enough if the audio didn't change). The edited chart is used as it is: no automatic charting and none of
   mid2rbu's clean-up (pruning, chord splitting). Remove `"chart"` to go back to the automatic chart.

**Note layout** (Rock Band standard, 480 ticks per beat; chartimport.py rescales other resolutions):

| | Easy | Medium | Hard | Expert |
|---|---|---|---|---|
| Guitar / bass lanes 1–4 (green, red, yellow, blue frets) | 60–63 | 72–75 | 84–87 | 96–99 |
| Drums lanes 1–4 (red, yellow, blue, green pads) | 61–64 | 73–76 | 85–88 | 97–100 |
- Orange fret (64/76/88/100 on guitar/bass) and kick (60/72/84/96 on drums) are ignored.
- **Vocals are on PART KEYS** (same layout as guitar), because the RBN preview draws PART VOCALS as a singing line;
  on import PART KEYS becomes the 4-lane vocal part. (Rock Band charts with real pitched vocals in PART VOCALS and no
  PART KEYS are also accepted.)
- Overdrive: note 116 over the phrase; every note of the phrase must lie entirely inside it (sustains included).
- Solo: note 103, longer than one beat, at most 4 per part, and only one part at a time (the editor refuses an
  overlapping one; the chart checks warn about it). It must end on or before the part's last gem on every
  difficulty, or mid2rbu drops it without a message.
- A note of 160 ticks or less is a tap; longer is a sustain. Chords = notes starting on the same tick.

**Checked:** official charts exported and imported back come out the same (Crush Crush Crush: all 6313 gems
identical; Back from the Dead / Toxicity: 99.7 % identical, the rest are tap lengths above 160 ticks and 1–2
overdrive or solo-edge gems); Handlebars exported and imported back: all 3945 gems identical.

### What to rebuild after a change
| Change | Rebuild |
|---|---|
| Audio (re-encoded ATM) | ATM → BEATMATCH (`--atm`, for the hash) → JB + TEXT (for the size) |
| Chart / MIDI | BEATMATCH only |
| Title, artist, tiers, genre… | JB + TEXT |
| Add or remove a custom | JB + TEXT with all customs' .json |

---

## 4. Rules learned the hard way

| Rule | Why (symptom when broken) |
|---|---|
| Summed mix at about −14 LUFS with peaks held under full scale (official songs: −12.8..−15.3 LUFS, peaks −1.3..+0.3 dBFS) | Too loud: the sum clips → distortion. A plain −9.5 dB gain left customs 3.6–5.4 dB quieter than official songs |
| First notes no earlier than ~3 s: mksong adds a lead-in of silence when the stems sound before 3 s (`"leadIn"` overrides, 0 = off; song.json times stay in the original audio's seconds and are shifted) | Official songs: first gem never before 2.77 s (5 % before 3.1 s, median 4.85 s). Miracle Man had gems at 0.0 s that the highway could not show in time |
| Every gem must be in a bar: per part and difficulty, the last bar ends at the gem count (all 1624 official lists) | mid2rbu left the last gem of every part out of the bar lists: notes at the very end showed but the part couldn't be switched to and played; `beatmatch.js build` fixes the lists (2026-11-10) |
| Star thresholds come with the chart (root +0x304..+0x320; FINDINGS §33): `beatmatch.js build` estimates them from the notes (`"starsScale"` in song.json adjusts: > 1 harder, < 1 easier) | Kept from the donor before 2026-11-10: She's Not There's scores, so 5 and gold stars were out of reach on customs |
| Audio must run several seconds past the chart (silent tail, +6 s) | The game stops the audio and its clock ~1.3 s before the ATM ends; if that comes before the chart end → game idles forever, no results |
| Chart song end (root +0x124) = max over all gems of ms + ms duration | Donor value kept → song ends early (at the donor's length) |
| Last song event (root +0x2b0 list) = where the music stops | Donor events kept → music/clock stop early |
| Gem +0xC = note length in ticks (mid2rbu writes 0x7fff) | Each track's end = last gem tick + gem+0xC, rounded to the next bar; 0x7fff → ~20–27 s of empty lanes before results |
| Extra tempo/measure map copies must point at the new maps | Stale copies read leftover donor data |
| Overdrive: bit 25 on every gem of a phrase, bits 25+26 on its last gem | No bit 26 → no overdrive |
| Solos: records, gem bits, note counts and the per-track solo block must agree (see §6) | mid2rbu counts gems, not notes, so chords make the counts wrong |
| A solo must end on or before the part's last gem on every difficulty | mid2rbu silently drops it and verify still passes; mksong now compares the MIDI's solos with the chart and stops with an error (autochart ends such a solo on the last gem itself) |
| Gem +0xA = ms length + 94 | mid2rbu writes the tick length (a shorter window); the +94 version plays fine (Push It, 2026-11-07) |
| Plain-MIDI alignment: kick and snare only, and check the ending | Hi-hats make whole-bar shifts look equal (Push It: 2 bars off) |
| Chart root +0x324 = CRC-32 of the first 0x400 bytes of the .ATM | Wrong value → "Memory Stick removed" at song start |
| Chart root +0x29c = the part the song starts on (0 drums, 1 bass, 2 guitar, 3 vocals; same on all 4 sections): `beatmatch.js build --start-part`, from song.json `"startPart"` (chart editor: **Starts on**), automatic = the part that plays first, guitar on a tie (FINDINGS §55) | Donor's 2 kept before 2026-12-23 → every custom started on guitar |
| JB record +0xF8 = exact .ATM size | Song missing from the list (same check as a missing folder) |
| JB file exactly 0x1D580 bytes, TEXT files next to it, number above 571 | Database ignored, customs missing |
| One song database counts: the highest JB number in any MUSIC folder, with the TEXT folder next to it. Never copy someone else's ZZCUSTOMDB over yours | Their JB lists only their songs (yours are hidden), and next to your TEXT its title ids point at your songs' names: their song shows under one of your titles (FINDINGS §35) |

`beatmatch.js build` handles all the chart rules above automatically; `mkjukebox.js` handles the JB ones.

**Loudness** (mksong, since 2026-11-07): the game plays the five tracks summed, and official songs are mastered:
10 measured at −12.8..−15.3 LUFS (about −14) with peaks right at full scale (`scripts\loudness.js <dir>` measures a
folder of the five decoded tracks). mksong brings the summed stems to −14 LUFS with one gain for all of them, then a
limiter driven by the sum (5 ms lookahead, 80 ms release) applies the same gain reduction to every stem, so the
balance between parts is kept and neither the sum nor any track clips. Ceiling −1.5 dBFS, because ATRAC3 encoding
overshoots peaks by about 1 dB. A second pass makes up the loudness the limiter takes away. Result after encoding:
Push It −14.1 LUFS, peak −0.2 dBFS; Handlebars −14.1 LUFS, peak +0.1 dBFS (official: up to +0.3).
Since 2026-12-16, without `"loudness"` in song.json each song goes **as loud as it goes cleanly**: the most gain
with the limiter taking at most 1 dB (only the peaks), but never quieter than −14 LUFS (a song that needs more
limiting to get there is limited as before). Mastered stems are already near the ceiling (Roman Holiday −13.6 LUFS,
+0.4 dB); others go louder than the official songs (Beautifully −12.2, S!CK −11.6). `"loudness"` or `"gain"` set
by hand are used as they are.

---

## 5. Limits

| Limit | Value | Where |
|---|---|---|
| Songs in the database | **300 total** (55 on-disc + 57 official DLC + **188 customs**) | g_jukebox record area (+0x34..+0x143a4); mkjukebox refuses more |
| Song folders registered | 300 (57 DLC + 188 customs = 245, fine) | dlc_scan_music_dir |
| Name pool | ~19.6 KB free; a custom uses ≤ 48 bytes | JB +0x1756c, 0x6000 bytes |
| Folder name | `Z` + up to 46 A–Z/0–9 | mkjukebox (the record id is the CRC-32 of the name) |
| Chart section size | up to 0x181800 (largest official) | beatmatch.js, band.js (grow a section by 64 KB when its free space runs out) |

Removing official DLC doesn't free a slot: the database still lists all 112 official songs (missing ones are just not shown).

Checked at the full 300 songs (stress test below): save data, song list, sorting and previews all work.
Memory stick space is the practical limit (~10–12 MB per real song). Suggested stress test: 50–188 dummy copies of Push It, then
check that the list loads and scrolls and that a score saves on the last entry.

**Stress test kit (2026-11-09):** `node rbu-tools\scripts\stresspack.js` fills the database to 300 songs:
- copies `ZSTRESS001`..`ZSTRESS179` of one small base song (`rbu-tools\stress\ZSTRESS000`: 35 s of generated
  clicks/tone and a simple chart, no copyrighted content; rebuild it with
  `node mksong.js ..\stress\ZSTRESS000\song.json --out ..\stress\tmp`);
- plus every real custom.
- Titles, artists, genres, years and tiers vary.
- Output in `rbu-tools\stress\out\MUSIC` (about 1.04 GB, ~6.3 MB per copy).

The save (`PSP\SAVEDATA\ULUS10418S0000000\SETTING.SAV`, 27 KB) is encrypted, so whether scores have fixed per-song
slots can only be seen in game.
**Result (2026-11-10, PPSSPP): passed at the full 300 songs.**
- The song list loads (a couple of seconds slower than usual), scrolls, and sorts in every order; previews play.
- The score of the last entry (Stress Test 179) saves, and an official song plays and saves its score normally.
- So the database cap of 300 songs (188 customs) is usable, and save data is not a lower limit.

---

## 6. Format reference

### ATM (audio)
- Header 0x38 bytes (key words 0xDEADBEEF, track count 5, chunk 400 bytes, 5 track lengths); tracks encrypted with HC-128.
- What the tracks are: the first four belong to the playable parts. Missing notes on a part mutes its track (miss
  lead guitar notes in a solo and the lead guitar drops out). **`fill` is everything the player doesn't control**:
  rhythm guitar, keyboards, backing vocals, intro sounds. It is never muted, so the song keeps going while a part
  is muted. In Crush Crush Crush it is as loud as the other tracks and the only one playing in the first 6 s
  (listened to 2026-11-07). For customs: put any "other" or "backing" stem into `fill` (Push It with vocals and
  others split: missing vocals mutes only the voice, confirmed 2026-11-07).
- To listen to an official song's tracks: `node scripts/atmtool.js -d <MUSIC>/NAME/NAME.ATM work/dec/NAME`, then in
  that folder `at3tool -d -repeat 1 fill.at3 fill.wav` (and the same for the other four; keep the paths short).
- Track order: drums, bass_guitar, lead_guitar, vocals, fill. Each is ATRAC3 (tag 0x270), mono 44.1 kHz, 66 kbps,
  whole-loop `smpl`, all the same length.
- Packed layout: size = 0x38 + 5 × track length (the original C ATMTool pads the last chunk, so its sizes differ; atmtool.js is correct).

### Preview
ATRAC3plus stereo 44.1 kHz 352 kbps, ~30 s, 1 s fade-in / 4 s fade-out, ~−17 dBFS RMS.

### JB file (song database), 0x1D580 bytes
`header 0x30 | count @0x30 | 300 × 0x114 records @0x34 | … | name pool @0x1756c (0x6000) | tail`.
Unused space is filled with `01 00 80 7f`.

| Record off | Meaning |
|---|---|
| +0x00 | id = CRC-32(UPPERCASE folder name) |
| +0x04, +0x08 | internal (lowercase) name, as an offset into the pool |
| +0x0C | flags: 0x04, 0x08 always; 0x80 DLC; 0x40 = verified playable (set by the game) |
| +0x10 / +0x14 / +0x18 | text ids: title, artist, album |
| +0x1C | sort letter text id (0x1c2 "A" … 0x1db "Z", 0x1a7 "123") |
| +0x20 / +0x24 / +0x28 | difficulty label, genre, era text ids |
| +0xA8 | year |
| +0xAC | vocalist: 1 male, 2 female |
| +0xB8..+0xC8 | tiers: drums, guitar, bass, vocals, band (0–6) |
| +0xF4 | 32-bit value, unknown purpose (**not** the ATM hash) |
| +0xF8 | .ATM size |

Records 0–54 are on-disc songs, 55–111 official DLC.

### TEXT files
Plain UTF-8, LF. First line `<count>\t1`, then one string per line; text id n = line n+1. `jukebox2` = copy of `jukebox`.

### BEATMATCH.STR.EDAT (chart)
- Header 0x80 bytes, then a table of 288 × 0x40 entries; entries 124–127 = `{start, size, end}` of the 4 sections.
- Sections 0–3 = Easy, Medium, Hard, Expert, each a memory image loaded at **0x096e9a80** (section offset 0 = the chart
  root; pointers inside are absolute addresses). Free space is filled with 0x7f800001.

| Chart root off | Meaning |
|---|---|
| +0xD4 | pointer to the difficulty object (its first word = 0–3; the gem lists hang off it) |
| +0x114 / +0x118 / +0x11C | tempo map / measure map / beat map |
| +0x124 | song end (float ms) |
| +0x15C | current measure (runtime) |
| +0x22C / +0x230 | song clocks in ms (runtime) |
| +0x234 | current tick (runtime) |
| +0x2B0 / +0x2B4 | song events pointer / count (0x50-byte records; the last event = where the music stops) |
| +0x328 + 0x28·t | solo block per track (see below) |
| +0x324 | expected ATM hash |

Gem (0x14 bytes):

| Off | Field |
|---|---|
| +0x00 | f32 time in ms |
| +0x04 | u32 tick (480 per beat) |
| +0x08 | u16 duration in ms |
| +0x0A | u16 hit window in ms: ms duration + 94 (38 songs) or the ms up to tick + length + 60 ticks (19 songs) |
| +0x0C | u16 length in ticks (used for the track end) |
| +0x0E | u8 lane mask |
| +0x0F | u8 flags (0x08 base, \|2 ignore sustain) |
| +0x10 | u32 flags: bit 25 overdrive, bit 26 last gem of the phrase, bit 27 solo, bits 28/29 solo start/end |

Solos (root+0x58+12t vector, 20-byte records; matches all 364 official solos):

| Off | Field |
|---|---|
| +0x00 | f32 start ms |
| +0x04 | f32 length ms |
| +0x08 | u32 start tick |
| +0x0C | u32 length in ticks |
| +0x10 | u32 note count = notes in the lane masks of the solo's gems, summed (a chord counts once per note) |

- Gems of a solo: bit 27 on all; bit 28 + low 16 bits = note count on the first; bit 29 (low bits 0) on the last.
- Per-track block at root+0x328+0x28t (10 words): f32 end ms[4] (last solo gem ms + its ms duration), u32 count,
  f32 start ms[4] (first solo gem ms), u32 count. All zero without solos. At most 4 solos per track.
- In the MIDI: note 103 longer than one beat (mid2rbu).

Per-track end (FUN_08a8764c): last gem tick + gem+0xC → start of the next measure → ms. The results screen appears
when every track has passed its end (the lanes hide).

---

## 7. Useful addresses (EBOOT, retail ULUS10418; file offset = address − 0x08803000)

| Address | What |
|---|---|
| 0x08a2e4a4 | dlc_refresh (scan + load + verify) |
| 0x089f1b30 | dlc_scan_music_dir |
| 0x08a2db94 / 0x08a2b6a4 | jukebox_load / jukebox_read |
| 0x089f191c | dlc_verify_song_files |
| 0x08c0b65c | g_jukebox pointer |
| 0x08ab26a8, 0x08ab2aa8 | ATM hash check function, compare instruction (old cheat target) |
| 0x089f2648 | CRC-32 of the first 0x400 bytes of the .ATM |
| 0x08b452c0 | standard CRC-32 table |
| 0x08ad6670 | beatmatch_read (re-installs vtables in the loaded chart image) |
| 0x08a8764c | per-track end computation |
| 0x096e9a80 | chart root (loaded section) |
| *0x08b7d5a8 | game object |
| 0x08b775c8 / 0x08b775cc | folder CRC list count / array |

---

## 8. UnpluggedDeluxe (plugin) notes
- **Not needed on PPSSPP.** The game's own loader accepts customs once the files are right: the song list (JB +
  TEXT), the chart with the correct ATM hash (root +0x324), the .ATM with the size the JB records, and the song id =
  CRC-32 of the folder name. No code patches and no cheats.
- UD patched the game in memory because the formats weren't understood yet: it overwrote the song table and chart
  in RAM and disabled the two checks that rejected customs (.ATM size, ATM hash). Its source was still the map
  for this work (which memory mattered, and its workarounds pointed at what needed fixing).
- Not needed any more for single customs; its changes are kept uncommitted on branch `native-records` and were never compiled (no PSP SDK).
- Its `SongInfo` struct is shifted by 0x14 relative to the real record. Its song IDs (`0x0000ffff | i<<16`) never match
  the folder CRC list. Writing 2 text entries per custom overflows the text table's heap block once there are 2 or more customs.
- Its workarounds correspond to things now fixed in the files themselves: the hash nop (→ root +0x324), end_song_thrd
  (→ gem +0xC), and "short donor ends early" (→ song end + events).

---

## 9. Open questions / next steps

- TODO (2026-12-23, user): **undo a chart build**: a way to go back to a song's chart as it was before its last
  build (one version back), for the chart only; the audio stays as it is. Today only an edited chart keeps one step
  (`chart.mid.bak`, written by Rebuild one part), and each part rebuilt overwrites it; an automatic chart keeps no
  earlier version (`build\chart\<NAME>.mid` is replaced).
- Done (2026-12-16): **modular chart builders** (`scripts\charters\`, see "Chart builders" in §3), one module per
  instrument, chosen in Settings → Chart builders. Standard = the 0.7.0 logic (same charts, byte for byte, on the 22
  official songs); vocals also has Classic (vocalchart.js, before 0.7.0). Next: try new modules side by side.
- **Chart builders plan** (2026-12-18). Goal: charts fun to play and re-play, close to the official ones; kick and
  snare always there, the bass almost never stops. Lanes are a free choice per song in Unplugged (no plastic
  instruments, only the PSP's buttons), so a builder is judged on timing, layout, moves and style, not on copying
  the official lanes (`chartbench.py`, "Chart builders" in §3). Standard today (22 official songs, Expert): drums
  timing .903, layout .489; guitar timing .766, moves .405 (chance .361); bass .800, moves .487 (chance .346); vocals
  .596, moves .459 (chance .334).
  Each new builder: write it as `<part>_<name>.py` (Standard stays as it is) → bench it against Standard (no song
  clearly worse) → build the user's songs with it and install them → the user plays them and decides: keep as an
  option, drop, or fold into Standard (to decide when the first one wins).
  0. Done (2026-12-18): `chartbench.py` with the layout-free measures.
  1. Done for bass (2026-12-18), playtested and kept (2026-12-23, in 0.7.2): **Bass: Planned** (moves .487 -> .524,
     style the same; FINDINGS §52). Whether it replaces Standard is still open. Lanes learned from the official charts made the charts stay on one lane (dropped); guitar
     gained nothing (our guitar pitch moves agree with the official moves only .425 of the time, chance .342), so
     the guitar's lanes wait for a better guitar transcription (see "Later, maybe").
  2. Done (2026-12-23), waiting for the user's playtest: **Repeats** builders for drums, guitar and bass
     (`charters\repeats.py`; FINDINGS §53). Bars whose notes repeat get the chart of their most typical pass. Bars
     with a twin: drums .23 -> .65 (official .66), bass .06 -> .35 (.76), guitar .01 -> .13 (.66); bass moves .524 ->
     .530, timing about the same (drums .903 -> .897). Vocals left out: only 10 % of official vocal bars repeat.
     Guitar repeats stay low because its transcription is too noisy to see the same riff twice.
  Authoring rules (2026-12-23, the user's `work\Rules\General Rules.md`, from the RBN guides adapted to 4 lanes):
     **Rules** builders for guitar, bass and vocals (FINDINGS §54), waiting for the user's playtest. Motion (the chart
     follows the melody's ups and downs, before consistency; chords by their middle), sustains (held when the tail, ending the
     standard 16th before the next gem, is longer than a 16th; no overlap; unheld gems a 64th), noisy guitars
     (a cloud of sound as a stream of 16ths) and repetition (Repeats).
  3. Vocals: **more syllables** (split long syllables where the pitch moves; official density 1.75 gems/s, ours 1.44)
     and two-note gems in the genres that use them (Classic Rock, Grunge, Nu-Metal: 12-21 %).
  4. Drums: **groove** (each section's bar pattern kept steady) and **a layout per song** (which lane the kick, snare,
     hi-hat and crashes use, chosen per song as the official charters do; the standard builder uses one layout for
     every song). Kick and snare keep their own lanes within the song.
  5. Done (2026-12-23), playtested and kept as an option (in 0.8.1): **Guitar: Simple** (FINDINGS §56), on The Kill
     (auto test) and Roman Holiday through their own chart builders (song.json "charters"). Chords only on beats 1 and 3, 2+ lane moves as 1 lane, fast one-thumb alternations on the middle
     lanes, the song's core rhythm. Judged by playing, not by the bench.
  Later, maybe: another transcriber for `transcribe` (an open-source pitch model for guitar and bass; a big install)
  if 1-2 do not move the scores.
- Done (decided 2026-11-27): the Easy Edit / Advanced Edit split. Advanced only: Effects & Band Anims singer mic
  changes and guitarist/bassist clips; Song info → Advanced settings (lead-in, stars scale, preview, guitar chords,
  loudness); the song.json tab; the tool paths in Settings; on the Chart tab, editing Hard/Medium/Easy by hand (the
  "made from Expert" checkbox; in Easy they are view-only) and Tempo & time signature…; the folder name in Make a new song; More → Open
  the song's game files. Everything else is Easy, held drum gems included (the rules button warns). The full table is
  on the Help page (Easy and Advanced Edit Mode).
- Done (2026-12-03): easier guitar and bass charting: snap to attacks, bars drawn in the parts, metronome, the
  sections strip with Copy to…. Next ideas from the same plan: refill a section (the automatic chart back, or gems
  from the attacks, for a range); suggestions in empty stretches; slower playback without the pitch change; one-click
  solo of a part's track.
- Done: in-game screenshots of all 15 screen effects for the Effects & Band Anims preview box, in
  `pocketencore\public\fx\` (list in `pocketencore\public\fx\README.md`).
- Solos are supported (format matched on all official charts); first in-game test: Handlebars (guitar intro solo).
- Vocals are charted from the synth line (no real vocal part in the source MIDI); kick notes are ignored.
- Meaning of JB record +0xF4 / +0xB4, and of donor data still copied unchanged (root +0x28..+0x4c per-track one-bar
  lists, root +0x70 segment, drum 16-entry lists). None has caused problems so far.
- Which game version reads the JS files (the same song list in 0xD8-byte records; see §2), and JS +0xD0/+0xD4.
- Limits stress test: done 2026-11-10, passed at 300 songs (§5).
- Kicks: Unplugged's drums have 4 lanes and no kick, so kick notes are dropped by design.
- TODO (parked 2026-11-09): camera shots. The camera follows the instrument being played and the codes look
  random, so naming them and a song.json "cameras" option are on hold (see "Camera shots" below; ZCAMTEST).
  Next session (planned 2026-11-27, on hold): staying on one instrument is not possible (the game asks to switch
  lanes after each phrase), so play ZCAMTEST normally, twice, and press F12 about 2 s after each marker (32
  screenshots per run, in `memstick\PSP\SCREENSHOT\`; the highway shows the active instrument). Then: match the
  screenshots to the markers, fill in checklist.txt with the shot and the instrument, find what stays the same per
  code (the shot style), and propose names and a song.json "cameras" option. ZCAMTEST gets into the song list through
  Pocket Encore (Memory stick → other songs → Add to my library → Review and apply); archive it afterwards.

### Screen effects (old film on TODAY)
The engine has 22 full-screen effects (Blur, Tint, Monochrome, Sepia, FishEye, Photonegative, FilmGrain, FilmDust,
FilmScratch, NightVision, ...). An "old film" preset (FilmGrain + FilmDust + FilmScratch plus a colour tint) exists as
a script command. It is not tied to TODAY's name or database record. What triggers it is not known yet: the chart
holds the song's animation/lighting parsers and an event list, but no effect name or command id appears in any file.
**Test:** `ZTODAYFX` = TODAY's chart and audio copied unchanged (only the ATM checksum filled in). If the film effect
shows in ZTODAYFX, it comes from the chart and can be carried to customs by building them on a donor chart that has
it. Details: FINDINGS §26.
**Result:** confirmed. ZTODAYFX shows the effect, and so does `ZPUSHITFX` (Push It built on TODAY's chart as donor), so the
trigger is in the donor data the builder keeps (event lists), not in notes, tempo or audio. **To give a custom the
old-film intro:** add `"donor": "../../work/donors/TODAY/BEATMATCH.STR"` to its song.json (TODAY's chart extracted
from your own disc; personal use) and rebuild with `--from chart`.

**How it is switched (found 2026-11-08):** each chart contains small compiled scripts, and every song event runs one
of them at its time (the event id's low 18 bits are the script number). Some scripts call an effect command; a
later event runs the "end effect" command. TODAY turns its effect on at 0:00.5 and off at 0:15.0, plus four short
ones of about 2 s later in the song. The other effect songs work the same way:

| Song | Effect (command) | When |
|---|---|---|
| TODAY, Chop Suey! (intro) | blur + colour filter + flash (#50) | 0:00.5–0:15.0 / 0:00.1–0:18.0 |
| Aqualung | old film: colour filter + grain, dust, scratches (#40) | 3:24.8–3:39.7 (guitar solo) and later |
| Chop Suey!, Show Me the Way | colour filter + flash (#45) | 1:25.7, 2:15.2 / 2:13.6 |
| Show Me the Way | photonegative (#46) | 2:46.3 (guitar solo) |
| Move Along, Livin' on a Prayer | colour filter only (#47) | 2:32.2–2:48.1 (vocal solo) / 0:13.9–0:22.3 |
| The Trees | sepia (#48) | — |

The engine also has night vision (#39) and a few others. Details: FINDINGS §26.
**Test:** in `out\MUSIC\ZTODAYFX` two pairs of events were swapped so TODAY's opening effect should now run from
0:43.7 to 0:58.3 instead of at the start (the short later ones are unchanged). **Result:** confirmed (the effect
moved).

**All effects and `fxchart.js`:** the game has 16 effect presets that charts can call (plus lower-level effect
commands with parameters, #162–#175, not used by any chart and not exposed yet):

| Name in fxchart | # | What it shows |
|---|---|---|
| `end` | 37 | stops any effect (soft fade back to normal); official charts put it after every effect |
| `vortex` | 38 | vortex |
| `nightvision` | 39 | night vision + video lines |
| `oldfilm` | 40 | black and white + lines, grain, dust, scratches (Aqualung solo) |
| `colorfilm` | 41 | lines, grain, dust, scratches in colour (Aqualung intro) |
| `tintlines` | 42 | colour tint + video lines |
| `blur2`, `blur3` | 43, 44 | blur (two presets) |
| `kaleidoscope` | 52 | the picture mirrored into a kaleidoscope (seen in game 2026-11-24; called `blur` before, still accepted) |
| `bwflash` | 45 | black and white + grain + flash |
| `negative` | 46 | photonegative |
| `bw` | 47 | black and white only |
| `sepia` | 48 | sepia |
| `film` | 49 | grain, dust, scratches in colour |
| `blurbwflash` | 50 | blur + black and white + grain + flash (TODAY / Chop Suey! intro) |
| `blurtint` | 51 | blur + tint |

Names come from the code; the showcase song below is there to check what each really looks like.
- `node scripts\fxchart.js list <BEATMATCH>`: the effects a chart switches, with times.
- `node scripts\fxchart.js apply <in> <out> effects.json [--keep]`, where effects.json is
  `[{"effect": "sepia", "from": 83.0, "to": 97.5}, ...]` (seconds). Each start and end is a new song event at exactly
  the time you ask for (since 2026-11-24; before, it went to the nearest event, 1–3 s away). Without `--keep` the
  chart's own effects are removed first.
- **In a custom song (the normal way):** add to song.json
  `"effects": [{"effect": "oldfilm", "from": 45, "to": 60}, {"effect": "sepia", "from": 90, "to": 100}]`
  (seconds in the song's audio, e.g. read off REAPER; `"to"` optional) or `"effects": "myeffects.json"`, and
  rebuild with `--from chart`. Works on any donor (the donor's own effects are removed first; add
  `"keepDonorEffects": true` to keep them). Only scripts and events change, never notes, tempo or solos.
- Test song `ZFXTEST` = Push It on the default donor with sepia 0:20–0:30, old film 0:45–1:00, negative
  1:30–1:40 (She's Not There's chart had no room after its script table, so the tool moved it; this checks that). **Result:** all three effects show up in game.
- Test song `ZHANDLEBARSFX` ("Handlebars (FX test)") = Handlebars with old film over the guitar solo (0:07.1–0:20.5)
  and a vocal solo over the last vocal part (2:20.3 to the last gem at 3:28.7) with old film from 2:20.45 to the
  end (no "to"). Effects snap to existing song events, so they can start/end a few tenths of a second off.
  The first vocal solo built in a custom: checks vocal solos and an effect running to the end of the song.

**Showcase:** `ZTODAYALLFX` ("Today (all FX)") = TODAY with its own effects removed and the 15 effects one after
the other, about 9 s each (`test-songs\ZTODAYALLFX\effects.json`): vortex 0:07, night vision 0:18, old film 0:32,
colour film 0:44, tint+lines 0:55, blur2 1:08, blur3 1:20, B&W+flash 1:33, negative 1:45, B&W 1:56, sepia 2:08,
film 2:20, blur+B&W+flash 2:32, blur+tint 2:44, blur 2:56 (end 3:05). Vortex runs straight into night vision. **Result:** all 15 effects show up in game at their times.

### Camera shots (in progress)
The same chart scripts drive the cameras and the band's moves: script command #22 sends one of 32 named camera
shots/cues, which every venue file defines; #17–#20 send moves to the four band members; #28 changes the
stage/game state. The names exist only as hashes, so the showcase song `ZTODAYCAM` ("Today (camera test)")
plays each of the 32 by itself for about 6 s (TODAY's own camera messages and effects removed). The list of times
is in `rbu-tools\test-songs\ZTODAYCAM\timetable.txt` (S01–S32); note what each one shows, and they can be given names.
`fxchart.js` can already place any of them: `{"cmd": 22, "arg": "dc0222d9", "at": 12.5}` in the JSON, and
`--strip 22` removes the chart's own. Details: FINDINGS §27.
**Result so far:** ZTODAYCAM plays and its camera work is clearly different from the original TODAY, but the
timetable alone was not enough to tell which code is which shot. TODO (later): identify the shots (e.g. a slower
showcase with one shot per section and an on-screen marker), then add a song.json "cameras" option with names.
**Second showcase `ZCAMTEST` ("Camera test (shots)", 2026-11-09):** Handlebars' audio with no notes except a
marker at each shot change, on every part and difficulty: the lane (left to right) gives the group (S01–S08,
S09–S16, S17–S24, S25–S32), the number of gems in a row gives the shot in the group (1–8). One shot every ~6.2 s
from 0:07 (the camera calls sit exactly on the marker's event). Checklist with times, markers and what the official
charts suggest for each code: `rbu-tools\test-songs\ZCAMTEST\checklist.txt` (fill in "shows:"). Generator:
`test-songs\ZCAMTEST\make.py`; mksong's new `"stripCommands": [22]` removes the donor's own camera calls.
**Result so far:** the camera follows the instrument you are playing (guitar -> guitarist, vocals -> singer, ...),
so a code looks different depending on the active instrument. Next test: stay on one instrument the whole song,
play it twice, and note the kind of shot (close-up, wide, angle, pan, no change) for each marker.

### Real PSP (future TODO; current focus is PPSSPP)
Everything above was tested on PPSSPP. Open points for real hardware:
- **Encryption.** The DLC files on this memory stick are plain data despite the `.EDAT` extension, and PPSSPP reads
  them as they are. Official DLC on a real PSP normally comes as encrypted (NPDRM) EDAT files, and the game reads DLC
  in EDAT mode (jukebox_read, edat_file_helper). If the real system only accepts files that decrypt properly, plain
  custom files would be rejected, and validly encrypted ones can't be produced. A real PSP might then still need
  help, e.g. custom firmware with a plugin that lets plain files through (or UnpluggedDeluxe-style patching).
- **Test plan:**
  1. Copy the official DLC folders exactly as they are on the PPSSPP memory stick, plus `ZPUSHIT` and
     `ZZCUSTOMDB`, to the PSP's `PSP\GAME\ULUS10418\MUSIC\`.
  2. Check that the official DLC songs show up and play (this shows whether plain files are accepted at all).
  3. Check that Push It shows up and plays.
- **Information to note:** firmware (official or custom; which one), game copy (UMD or digital), and any error
  message. If the files are refused, a RAM dump or the error would show which check fails.
- If plain files work: the master-database approach for several devices applies as on PPSSPP (one `ZZCUSTOMDB`,
  different song folders per device).

---

## 10. Where things are
| Path (under the `rea-work` working folder) | Content |
|---|---|
| `rbu-tools\scripts\` | mksong (all-in-one), prepwav, padwav, atmtool, mkpreview, midiinfo, align, autochart, reduce, vocalchart, beatmatch, mkjukebox, chartmap, loudness, reaperpack, chartimport, fxchart, stresspack (see §3 "Tools") |
| `rbu-tools\customs\<SONG>\` | your source files (stems, MIDI) per song |
| `rbu-tools\songs\` | one folder per custom song (`song.json` + `build\`) |
| `rbu-tools\out\MUSIC\` | finished folders to copy to the memory stick |
| `rbu-tools\out\PACKS\` | packs: `<pack name>\MUSIC\` + `pack.txt`, and `<pack name>.zip` |
| `rbu-tools\songs\.archive\` | archived songs (Memory stick page → Archive / Restore) |
| `rbu-tools\songs\.db\` | per machine: memory sticks seen, song database history, switched-off songs, Apply's log, packs built |
| `rbu-tools\incoming\` | received songs, and `.zip` files unzipped for Merge Songs |
| `rbu-tools\reaper\` | REAPER folders: `<FOLDER>\` per custom (`_auto.mid` + WAVs), `official\<NAME>\` references |
| `rbu-tools\work\pushit\` | Push It sources and builds (`ZPUSHIT\` = finished folder, `chart\` = MIDI/.rbu/backups v1–v5) |
| `rbu-tools\stress\` | stress-test base song and output (§5) |
| `docs\FINDINGS.md` | Full research log (§1–§33) |
| `rea-work\rbu-analysis\decomp\`, `round*\` | Decompiled functions (research only; outside the repo) |
| `rea-work\rbu-analysis\scripts\` | Ghidra headless scripts (outside the repo) |
| `rbu-dumps\` | Decrypted EBOOT and RAM dumps (personal use only) |
| `rbu-tools\work\pushit\ULUS10418.ini` | Old hash cheat (no longer needed) |
