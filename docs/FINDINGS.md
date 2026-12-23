# Rock Band Unplugged (ULUS10418) — DLC loading findings

Source: decrypted EBOOT `rbu-dumps\ULUS10418_EBOOT.BIN` (sha256 f79c3dd1…394b), Ghidra 12.1.4 + ghidra-allegrex v21.4,
project `rbu-analysis\ghidra-project\RBU`. Decompiled code in `decomp\` and `decomp\round2\`.
Status: static analysis + two vanilla RAM dumps (UD not loaded) in `rbu-dumps\dumpRAM_*.bin` (base 0x08800000).
Items marked (H) are still hypotheses; (C) = confirmed from RAM.

## Call flow

```
dlc_refresh_a 0x08a2e4a4   (also dlc_refresh_b 0x08a2d3bc, FUN_08a2e434)
 ├─ dlc_scan_music_dir 0x089f1b30      -> picks song-database file + builds folder CRC list
 ├─ jukebox_load      0x08a2db94       -> loads song database into g_jukebox (DAT_08c0b65c)
 └─ for each song entry: dlc_verify_song_files 0x089f191c   (UD hooks this call at 0x08a2e7c4)
```
If DLC is disabled (`DAT_08b83281 == 0`) or the scan fails, the game falls back to `streams/jukebox.str` (on-disc list).

## 1. Folder scan — `dlc_scan_music_dir` (0x089f1b30)
- Opens `ms0:PSP/GAME/<id>/MUSIC`, walks every sub-folder (skips `.`/`..`).
- In each folder:
  - A file starting with `BEATMATCH.STR` → stores **CRC-32 of the upper-cased folder name** in `DAT_08b775cc[]`,
    count `DAT_08b775c8`. **Max 300 folders.** List is sorted afterwards (qsort, comparator 0x08895774).
  - A file named `JB<6 digits>.STR.EDAT` of size **0x1d580**, with `TEXT/STR_<lang>_jukebox.TXT.EDAT` next to it →
    candidate song database. **The folder with the highest JB number wins.**
- (C) Your setup: highest JB is **JB000571**, shared by CALIFORNIAUBERALLES, EXCUSEMEMR, IMSHIPPINGUP, YOURENOROCKNROLLFUN.
  The scanner keeps the first folder with a strictly higher number, so any of the four supplies the same 112-song table.
- (H) UD needs YOURENOROCKNROLLFUN because it is **record #111, the last one in the JB000571 table**: UD hard-codes that
  record (0x08EDA30C = record−0x14) as the template it copies for every custom.
- `FUN_08b2b020` = toupper (ctype flag 2 = lowercase → −0x20). The CRC really is over the **upper-cased** name.

## 2. Song table — `g_jukebox` (DAT_08c0b65c), built by 0x08a2db94
- Song count at `+0x30`. Entries are **0x114 bytes, starting at `+0x34`**, inline in the object.
- Space between `+0x34` and the next field `+0x143a4` = 0x14370 = **exactly 300 entries** (matches the 300-folder cap).
- UD's addresses fit: base 0x08ed2b40 (UD "SONG_COUNT2"), count 0x08ed2b70 (UD "SONG_COUNT1"),
  UD's "last SongInfo" 0x08EDA30C = entry #111 (minus 0x14) → **112 songs used, 188 free slots**.
  UD's appended entries therefore stay inside the table (no overrun) up to 188 customs.
- **UD's `SongInfo` struct is shifted by 0x14:** the real record starts at UD's `id` field. UD's `field0_0x0[20]`
  is the tail of the *previous* record. Real layout (offsets from record start):
  `+0x00 id (CRC-32 of folder name)`, `+0x04/+0x08 internal names`, `+0x0C flags`, `+0xF8 expected .ATM size`.
- UD also writes the count to base+0 (its "SONG_COUNT2"); nothing seen so far reads that as a count — (H) may clobber a header field.
- A second 0x114-stride array is allocated at `+0x143a8` (count `DAT_08c0b64c`, entries seeded with 0x64d48f7f) — purpose unknown.

### Confirmed in PPSSPP (2026-11-06)
- Breakpoint 0x089f191c (hit on entering Quick Play): `a0 = 0x08ED2B74` = base 0x08ed2b40 + 0x34 → records start at +0x34. **Confirms the 0x14 shift.**
- Write breakpoint on the count (0x08ed2b70) stopped on `sw t4,0x0(a2)`. Only 5 such instructions exist; the matching one is
  0x08a2b970 inside `jukebox_read` (below). PC not yet confirmed by the user.

## 2b. Database reader — `jukebox_read` (0x08a2b6a4), called first by 0x08a2db94
- Queues an async read of the chosen `JBxxxxxx.STR.EDAT` (EDAT mode for DLC) into a static buffer at **0x08bede40, size 0x1d580**, waits for it.
- Copies the buffer **byte-for-byte** into `g_jukebox` (16-byte loop up to 0x08c0b3c0 = 0x08bede40 + 0x1d580).
  The count at +0x30 is the first word of a 16-byte block → the `sw t4,0x0(a2)` store.
- **So the in-memory song table is the decrypted JB file itself.**
- Fix-up pass: for each record, the two name fields (record +0x04, +0x08) are file-relative offsets, turned into pointers
  into a **string pool at g_jukebox+0x1756c (0x6000 bytes**, matches +0x17564 = 0x6000, +0x17568 = pool pointer). 0 stays NULL.
- JB file layout (H): header 0x30 | count @0x30 | 300 × 0x114 records @0x34..0x143a4 | other fields | string pool @0x1756c..0x1d56c | tail to 0x1d580.
- Plugin implication: one hook right after this copy can append records (and names into the pool's free space) once,
  instead of re-copying on every `dlc_verify_song_files` call. Or a tool could build a whole custom JB image.

## 2c. Record fields (C, from RAM; offsets from record start, UD offset = +0x14)
| Off | Meaning | Evidence |
|---|---|---|
| +0x00 | id = CRC-32(upper folder name) | all 57 DLC match their folder |
| +0x04, +0x08 | internal name ptrs (lowercase) | e.g. "constantmotion" |
| +0x0C | flags: 0x04,0x08 all; 0x80 DLC; 0x40 set by verify; 0x100 on the four JB571 songs; 0x20 on ALLIWANT only | 0x8c→0xcc between dumps |
| +0x10/+0x14/+0x18 | text ids (title, artist, 3rd = album?) consecutive | 0xa6,a7,a8… |
| +0x1C | text id 0x1a7–0x1da (pack/source?) | |
| +0x20 | difficulty text id (UD offset 0x167) | |
| +0x24 | genre text id (UD 0x173) | |
| +0x28 | era text id (UD 0x16e) | |
| +0x2C..+0x6C | -1 except on-disc #0 (0xa6..0xa9) | unknown |
| +0xA8 | year (2007, 1997, 2000…) | |
| +0xAC | 1 or 2 (vocal gender?) | (H) |
| +0xB4 | unknown per-song value | |
| +0xB8..+0xC8 | drum/guitar/bass/vocal/band tiers 0–6 | UD diff fields |
| +0xF4 | 32-bit hash, 0 on on-disc songs | (H) .ATM hash for HASH_CHECK |
| +0xF8 | .ATM size | matches every file |
- Records 0–54 are on-disc (flags 0x0c), 55–111 DLC. g_jukebox +0x0 and +0x30 both = count; +0x10 = selected record ptr.
- String pool: names end at +0x135c; the rest is **free**, filled with 0x7f800001 (see §4).

## 3. Per-song check — `dlc_verify_song_files` (0x089f191c), arg = record pointer
- Not DLC (`flags & 0x80 == 0`) or `flags & 0x400` → OK, untouched (on-disc songs).
- `bsearch(record.id, folder CRC list)`; if found:
  - `MUSIC/<name>/<name>.ATM` must exist and its size must equal `record+0xF8` (UD patches this check at 0x089f1a18).
  - `MUSIC/<name>/BEATMATCH.str.EDAT` must open; if `DAT_08b4e430` is set, its first 16 bytes must be
    `01 00 00 00 | 80 48 00 00 | 80 00 00 00 | 00 00 00 00`.
  - All good → `flags |= 0x40`; otherwise `flags &= ~0x40`.
- (C) `0x40` gets set on all 57 DLC between entering Quick Play and the list showing.
- **Song ID solved (C):** `id = CRC-32(uppercase folder name)` (standard table at 0x08b452c0, `~crc`).
  UD's guessed `0x0000ffff | i<<16` (main.c:215) never matches the CRC list, so its entries always fail the lookup.
  Using the real CRC of `ZSONGNAME` should let the game accept customs natively.

## Next experiments
1. Custom with id = CRC-32("ZSONGNAME") and +0xF8 = real .ATM size, **without** the size-check patch → does the game set 0x40 itself?
2. Same with +0xF4 = 0 and **without** the hash-check patch → is the hash skipped for 0?
3. Remove YOURENOROCKNROLLFUN but keep another JB000571 folder → does the table still load with 112 records?
4. Find who reads +0xF4 and +0xB4 (read breakpoints) to name them.

## 4. JB file contents (C, from RAM)
- The read buffer at 0x08bede40 still holds the **raw decrypted JB000571** after loading (record names are pool offsets,
  e.g. 0x9ae, not pointers). Saved as `rbu-tools\work\jb\JB000571_from_ram.bin` (0x1d580 bytes). Personal use only — it is
  derived from purchased DLC.
- Name fix-up: `ptr = g_jukebox + 0x1756c + offset`.
- **Unused space is filled with 0x7f800001** (bytes 01 00 80 7f), not zero: record slots 112–299 and pool +0x135c..+0x6000
  (19,620 bytes) are free. (Earlier note saying the pool was full was wrong.)
- **(C) The DLC files are not encrypted on this memory stick**: JB000571.STR.EDAT is byte-identical to the RAM copy,
  BEATMATCH.STR.EDAT starts with the plain 16-byte header the verify step checks, TEXT files are plain UTF-8.
  So a JB file can be generated directly: `rbu-tools\scripts\mkjukebox.js` (verified offline against the game's checks).
- Text files `TEXT/STR_<EN|FR|GE|IT|SP>_jukebox[2].txt.EDAT`: first line `<count>\t1`, then one string per line (LF, UTF-8);
  text id n = line n+1. `jukebox2` files are identical to `jukebox`. Ids: +0x18 = album, +0x1C = sort letter
  (0x1c2 "A"..0x1db "Z", 0x1a7 "123"). 14 official songs have difficulty label −1 (none); the rest use label = band tier.
- Text table in RAM: char* array at *0x08b5d010, count 0x08b5d0a4, heap block with room for only 1 extra entry;
  the original UD writes 2 per custom → overwrites the next heap block header with ≥2 customs.

## 5. ATM audio (C)
- Official tracks: ATRAC3 (tag 0x270), mono, 44.1 kHz, 66 kbps (192-byte frames), whole-song loop `smpl` chunk,
  all five tracks the same length. `at3tool -e -br 66 -wholeloop` on a 44.1 kHz mono WAV produces an identical fmt header.
- Real .ATM files use the **packed** final-chunk layout (size = 0x38 + 5 × track length). The C ATMTool encoder pads the
  last chunk instead; `rbu-tools\scripts\atmtool.js` writes the packed layout (round-trip verified).

## 6. First in-game custom (C, 2026-11-06) — ZPUSHIT, no plugin
- Generated JB000900 + TEXT in MUSIC/ZPUSHIT, real .ATM, donor BEATMATCH (CONSTANTMOTION), no preview file.
- Listed under "P" with DLC icon, correct details; 2 stars displayed for tier 2 (tier n = n stars, 0..6).
- Starting it failed with "Memory Stick removed" → the .ATM check at 0x08ab2aa8: `CRC-32(first 0x400 bytes of
  MUSIC/<n>/<n>.atm)` (0x089f2648) vs gameplay+0x324. Source of +0x324 unknown: not record +0xF4 directly, not a plain
  CRC of the official files (tested 57 songs / several variants). +0xF4 also appears in JS000571 for all 57 songs.
- With the hash patch applied as a CWCheat (`_L 0x202B2AA8 0x00000000`) the song **plays** (donor notes).
- Missing preview: no problem in the list.

## 7. Preview (C)
- Official `<NAME>_PREVIEW.AT3`: ATRAC3plus (tag 0xFFFE, GUID e923aabf-cb58-4471-a119-fffa01e4ce62), stereo 44.1 kHz,
  352 kbps (2048-byte frames), ~30 s, whole-loop smpl, ~1 s fade-in / ~4 s fade-out, ~-17 dBFS RMS.
- `rbu-tools\scripts\mkpreview.js` + `at3tool -e -br 352 -wholeloop` → header identical to the official files.
- A missing preview does not break the song list (test 2026-11-06).

## 8. BEATMATCH.STR.EDAT (chart) — first survey (plain data)
- Header: `01 00 00 00 | 80 48 00 00 | 80 00 00 00 | 00 ..` → header 0x80 bytes, then a table of 288 × 0x40-byte entries
  (0x80..0x4880). Only entries 124..127 are meaningful: `{start, size, end}` of **4 equal-sized sections**
  (CRUSHCRUSHCRUSH 0xc4800 each, CONSTANTMOTION 0x181800), filling the file. (H) one section per difficulty.
- Each section is a **memory image loaded at a fixed address: 0x096e9a80** (= *0x08b7d5a4, UD's "gameplay root").
  Section offset 0 = the chart root object; absolute pointers inside point to 0x096e9a80 + offset.
  Checked on CRUSHCRUSHCRUSH, CONSTANTMOTION, ALLIWANT.
- So UD's chart addresses are fields of this image: tempo map ptr root+0x114 (0x096e9b94), measure map +0x118,
  beat map +0x11c, difficulty ptr +0xd4 (0x096e9b54), track watchers root+0x268 (*0x08b7cf14).
- `beatmatch_read` (0x08ad6670) is not a parser: it re-installs vtables/static pointers into the loaded image.
- Free space inside a section is filled with 0x7f800001 (~100 KB in CRUSHCRUSHCRUSH section 0).
- Some pointers fall at 0x08c5xxxx/0x08c6xxxx (outside the image, differs per song) — unknown yet.
- Section word 0: 0x7d, 0x7e, … (125, 126…) — matches table entry index + 1.

## 9. Chart image confirmed at runtime (C, gameplay dumps of CRUSHCRUSHCRUSH Easy/Expert)
- Image at 0x096e9a80 = section 0 on Easy (99.86 % identical words), section 3 on Expert (99.82 %). Difficulty value
  (**0x096e9b54) = 0 / 3. → sections 0..3 = Easy, Medium, Hard, Expert.
- Words changed after load (287 on Easy): 58 vtable pointers rewritten from dev-build 0x08c5xxxx/0x08c6xxxx to retail
  0x08b3xxxx (beatmatch_read), rest runtime state / small allocations near +0x99c00. Other 0x08c5-6 words stay as-is.
- Arrays (all inside the image, file values == RAM values), `rbu-tools\scripts\chartmap.js`:
  | array | holder (img+) | data (Easy / Expert) | elem | Easy / Expert count |
  |---|---|---|---|---|
  | tempo (ms,tick,tempo) | a7110 (+4 data,+8 cap,+c size) | 78f30 | 12 | 1 |
  | beats (tick,level) | 747a0 (+0,+4,+8) | 75200 | 8 | 432 |
  | measures | a7130 (+0,+4,+8) | 78f50 | 16 | 1 |
  | gems[track] (GameGem) | per difficulty | 80020… / 79540… | 0x14 | drums 386 / 702 … |
  | bars[track] | 99d50/9a020/9a2a0/9a520 (+c,+10,+14) | 9a660… | 16 | 107 |
  | solos[track] | root+0x58+12t (+0,+4,+8) | null | 20 | 0 |
- gem_info chain (UD replace_gem_infos) did not resolve with my reading — to redo.
- Free space per section (0x7f800001): two big runs, +0x7498 (~51 KB) and +0x6cfd8 (~22 KB), untouched at runtime.

## 10. Native chart pipeline (built 2026-11-06, confirmed in game 2026-11-07)
- Per-note info byte array (UD "gem infos"): holder = *( *( *(*(*(root+0x104)+4d))) ) + 4t ... resolved (chartmap.js);
  1 byte per gem, count == gem count. Rule `((-floor(tick/240))*16) & 0xff` matches 33,891/54,799 official bytes
  (exact on the 8th-note grid; off-grid vocal notes differ). UD writes `(0xF - i%16) << 4` and works → likely cosmetic.
- `rbu-tools\scripts\beatmatch.js`: extract (official → .rbu), build (.rbu → donor BEATMATCH: in place if it fits,
  else best-fit into 0x7f800001 free space incl. the donor's vacated arrays when nothing else points into them,
  else grows the section — max 0x181800 = CONSTANTMOTION's size), verify. Self-tests: CRUSHCRUSHCRUSH round trip
  differs only in info bytes; CRUSH→CM and CM→CRUSH (sections grown to 0xe4800) verify exactly.
  Tempo and measure arrays are referenced by the word before them (+0x...24 → +0x...30): their old space is kept.
- Push It chart: source MIDI is a GM transcription (6 tracks, 150 BPM, 384 tpb). align.js: MIDI tick 0 = 9.180 s,
  real tempo 150.15 BPM (drift <4 ms per quarter of the song). autochart.py → RB-format PUSHIT.mid (480 tpb,
  23-beat lead-in 5×4/4+3/4 at 150.327 BPM) → mid2rbu (PitchedVocals=False) → ZPUSHIT.rbu → donor SHESNOTTHERE.

## 11. First chart test (2026-11-07) - song end, overdrive, audio level

- **Song end = root+0x124 (float ms)**: gameplay stops there. Official value = max over all 4 difficulties and tracks of
  `gem.ms + gem.ms_duration (u16 at gem+8)`, all 56 charts within 1 ms; same value in every section. Confirmed in
  dumpRAM_playing_pushit_medium: 142863.3 = SHESNOTTHERE's end, copied from the donor, so Push It stopped at 2:22.9.
  beatmatch.js build now writes it (and verify checks it).
- Gem layout (0x14): f32 ms, u32 tick, u16 ms_dur, u16 tick_dur, u16 (official: ~tick length, mid2rbu 0x7fff),
  u8 lane mask, u8 flags (0x08 base, |2 ignore sustain), u32 flags: bit25 overdrive, bit26 last gem of phrase,
  bit27 solo, 28-29 solo start/end. Official pattern: every gem in a phrase has bit25, the last one bit25+26
  (411990 none, 42673 inside, 12791 end). mid2rbu never sets bit26 (end event only matches zero-length notes) ->
  build marks the last gem of each bit25 run. Official phrases: about every 10-15 s, ~1 bar, same spots on all tracks.
- Audio level: official tracks about -21..-23 dB RMS each; the 5-track sum peaks about 0 dBFS (CRUSH: -15.4 RMS, +0.3 peak).
  Push It at -1 dB per stem summed to +7.7 dBFS peak (84k clipped samples) = the distortion. Re-made at -9.5 dB:
  sum -0.9 peak, -17.5 RMS, decoded from the real ATM.
- Push It MIDI starts at the band entry (9.18 s); the audio intro (kicks from 4.39 s, bass/guitar from 4.79 s) was missing.
  autochart --intro-stems now fills it from audio onsets; the lead-in puts the short bar first so bars line up.

## 12. Music stop = last song event (2026-11-07, dumpRAM_playing_pushit_medium_v2)

- Symptom: music and gems stopped at ~2:10, results only at the gameplay end (158 s).
- Song clock is frozen in the dump: root+0x22c == root+0x230 == 130300.4 ms, root+0x234 = tick 156530 (playing Crush
  dump: the two clocks differ by one frame). root+0x15c = current measure (81).
- root+0x28c is an inline object; root+0x2b0/+0x2b4 = pointer/count of 0x50-byte song events
  `{1, id 0x09f8xxxx, 0, -1, f32 tick, f32 tick, 0, 5, 0, 0, fill, fill, 0, 0, 0, 1.0f, -1, fill...}`
  (unused slots filled; SHESNOTTHERE 264 used of 1060, ids 0x00-0x5f). The **last event tick is where the music stops**:
  donor 156480 = 130.3 s on Push It's tempo map = the frozen clock. Official charts: last event = last beat + 480 in
  most songs, always 1-5 s after root+0x124; audio files run ~30 s longer.
  This is UnpluggedDeluxe's "a donor shorter than the custom ends abruptly" (it measures in ticks, not seconds).
- beatmatch.js build scales all event ticks so the last one = max(last beat + 480, last gem end + 240), capped at
  audio end - 0.3 s with --audio-seconds. Crush round trip unchanged.
- Other donor-only data still copied unchanged (meaning unknown, not shown to cause problems yet): root+0x28..0x4c
  per-track one-bar lists (5-7 entries, same in every difficulty), root+0x70 one 15.9 s segment, per-difficulty gem
  copies of the other difficulties, drum 16-entry one-bar lists (fills?), five extra tempo-map copies.

## 13. Audio must outlast the chart (2026-11-07, dumpRAM_playing_pushit_medium_v3_idlepart)

- With the music stop at 158.74 s and audio 159.04 s, the game went idle: clock frozen at 157714.5 ms (tick 189459),
  before root+0x124 (158.02 s) and the last event, so neither end condition was ever reached and no results appeared.
- The game stops the audio and its clock about 1.3 s before the end of the .ATM tracks. Official audio runs ~30 s
  past the chart. Customs need a silent tail: rbu-tools/scripts/padwav.js (Push It: +6 s, ATM 6825416 bytes, JB
  +0xF8 regenerated). Rule: last event and root+0x124 must both be at least a few seconds before the audio end.

## 14. Per-track copies of the tempo/measure maps (2026-11-07)

- Test v4 (6 s audio tail): results screen appears, but ~10 s of silence after the last notes (official DLC: 2-3 s).
  Official Crush: music fades at ~187 s, file is silent to 219 s, results 2-3 s after the last note, so the results
  timing doesn't depend on the audio file end.
- The donor image has more vectors {ptr, cap, size} with the same content as the main maps: 5 more tempo maps
  (+824c4, +83574, +83be4, +85034, +85cc4, vtable 0x08c56788 just before each) and 6 measure maps, all embedded in
  larger (per-track?) objects. One more vector (+86954) aliases the main tempo data: after an in-place write it still
  said 69 entries while our map has 2, so it read our 2 entries plus 67 leftover donor entries.
- beatmatch.js build now points all of them at the new maps (ptr, cap = size = n). Whether this fixes the 10 s delay
  is not confirmed yet. If not: dump during the silence and note the on-screen times.

## 15. Results wait for each track's end = last gem tick + gem+0xC (2026-11-07, v4 silent/results dumps)

- Both dumps: song clock stopped at 159874 ms (tick 192053, just after the last event 192000, so the music stop works).
  game obj +0x658 kept counting (202532 -> 232734); results appeared when the 4 lanes hid, ~20 s later.
- FUN_08a8764c (song start, called from song_play_state) per track t: last gem of the gem list
  (root+0xd4/+0xec) -> end tick = gem.tick + u16 gem+0xC -> measure lookup (FUN_088b0c64 on root+0x118) -> start of the
  next measure -> ms through the tempo map (root+0x114 vtable +8) -> game obj +0x164 (tick) / +0x168 (ms),
  stride 0x130; also copied to 0x08b7d6f0.. (stride 0x60). Crush: 187445.2 = its last bar end.
- gem+0xC: official = gem length in ticks (492341 of 492364 gems, within 2). mid2rbu writes 0x7fff -> +32767 ticks ->
  Push It track ends 186.6 / 183.4 s (reproduced exactly) = ~27 s of idle lanes. build now writes the tick length
  (mid2rbu's +0xA). New: 159.43 s, before the music stop (159.83 s).
- gem+0xA: official = ms_dur + 94 in 66 % of gems (meaning of the rest unknown); mid2rbu writes the tick length. Kept.
- UnpluggedDeluxe's end_song_thrd (force 0x08b7d58c = 1 when the tick stops) works around this same problem.

## 16. ATM hash source found (2026-11-07)

- `g_gameplay_root` in the hash check is the BEATMATCH root (0x096e9a80), so gameplay+0x324 = **chart root+0x324**.
- FUN_089f2648: standard CRC-32 (table at 0x08b452c0 = the standard 0xEDB88320 table, init ~0, final ~) of the first
  0x400 bytes of MUSIC/<name>/<name>.atm (raw file bytes, read through edat_file_helper).
- All 57 official songs: root+0x324 == that CRC in all 4 sections. The custom failed because the donor's value was copied.
- beatmatch.js build --atm <song.ATM> writes it -> the CWCheat `_L 0x202B2AA8 0x00000000` is no longer needed.
  (JB record +0xF4 is a different value; not used by this check.)

Confirmed in game (2026-11-07): Push It, rebuilt with `--atm`, loads and plays with the `_L 0x202B2AA8` cheat disabled.

## 17. Solos (2026-11-07, all official charts)

- Solo record (root+0x58+12t vector, 20 bytes, per difficulty): f32 start ms, f32 length ms, u32 start tick,
  u32 length ticks, u32 note count. Note count = sum of popcount(lane mask) over the solo's gems (364/364; the gem
  count matches only 223/364 because chords count once per note). mid2rbu writes the gem count.
- Gem flags: bit 27 on every gem of the solo, bit 28 on the first with low 16 bits = note count (364/364), bit 29 on
  the last with low bits 0. No other gem in 498369 has low bits set.
- Per-track block root+0x328+0x28t (10 words): end ms[4], count, start ms[4], count. Start = first solo gem ms,
  end = last solo gem ms + its u16 ms duration (364/364). Zero on 672/676 tracks without solos. Max 4 per track
  (UD writes start+duration, which is off by up to a bar).
- beatmatch.js build now keeps solos (recomputes counts, bits, block); BACKFROMTHEDEAD, BOYSAREBACKINTOWN round trips:
  solo records, gem flags and solo blocks identical to the originals. Not yet tested in game.

## 18. Gem +0xA = hit window in ms (2026-11-07)

- Per song, one of two rules: ms_dur + 94 (38 songs) or ms from the gem to tick + tick length + 60 ticks (19 songs);
  98.6 % of all gems; most of the rest are 0-length notes. mid2rbu writes the tick length; build now writes
  ms_dur + 94 where +0xA == +0xC (mid2rbu output), official charts untouched. musicEndTick now uses +0xC.

## 19. Plain-MIDI alignment pitfall (2026-11-07)

- align.js on all drum notes of the Push It GM MIDI gave 5.99 s (2 bars early); kick/snare only gives 9.18 s, but even
  then +-1 beat scores 99 % (repetitive riff). The ending resolves it: the MIDI's last hits land on the stem's last
  strong onset only at 9.18 s (157.43/157.63/157.83 s). align.js now picks among near-equal beat shifts by the end
  match and reports "ambiguous" otherwise.

Confirmed in game (2026-11-07): ZZCUSTOMDB (JB000901 + TEXT, no chart) supplies the song list; Push It rebuilt by
mksong.js (+0xA = ms_dur + 94, auto-aligned 9.183 s) is listed and plays normally, with JB000900/TEXT removed from ZPUSHIT.

## 20. JB number = days since 2008-03-07 (2026-11-07)

- Every official folder: JB number = days from 2008-03-07 to the day of its timestamp file (427 = 2009-05-08 ...
  571 = 2009-09-29). Packs ship cumulative databases (65, 75, 76, 88 ... 112 records; JB000556 already lists the
  four songs of the 2009-09-29 pack). The scanner reads the 6 digits after "JB" (atoi) and keeps the highest.
- mksong now names the custom database JB<day number> (JB006819 on 2026-11-07); content identical to JB000901.

## 20. JB number = days since 2008-03-07 (2026-11-07)

- Every official folder: JB number = days from 2008-03-07 to the day of its timestamp file (427 = 2009-05-08 ...
  571 = 2009-09-29). Packs ship cumulative databases (65, 75, 76, 88 ... 112 records; JB000556 already lists the
  four songs of the 2009-09-29 pack). The scanner reads the 6 digits after "JB" (atoi) and keeps the highest.
- mksong now names the custom database JB<day number> (JB006819 on 2026-11-07); content identical to JB000901.

Confirmed in game (2026-11-07): a custom listed in ZZCUSTOMDB but with its MUSIC folder removed is hidden from the
song list (no error). So one master database can serve several devices with different song folders.

## 21. JS files = the song database in a smaller layout (2026-11-07)

- JS<n>.STR.EDAT (every pack from 465; always 310560 bytes) has the JB header (count +0x30 = 112) and the same 112
  ids in the same order, in 0xD8-byte records (JB: 0x114), then ~390 name strings. Field map over all 112 records:
  JS 0x00..0x54 = JB 0x00..0x54 (flags +0x0C differ), JS 0x70..0xC0 = JB 0x7C..0xCC (year, vocalist, tiers);
  JS +0xD0/+0xD4 per-song, unmatched. ULUS10418 never opens JS files. (H) another game version/build.

Confirmed in game (2026-11-07): Push It rebuilt with separate vocals and "others" stems (others -> fill): missing
vocal notes mutes only the voice; fill keeps playing. JB006819 (day-number name) works.

## 22. Handlebars: solo, vocals from the stem, alignment by silence (2026-11-07)

- Plain GM MIDI, 71 BPM. align.js raw best 6.76 s; the 0 s shift (-8 beats) scored 98 % and the "last strong onset"
  (168.6 s, threshold too high for this mix) matched nothing. New rule: drop shifts that put MIDI drum notes where
  the drum stem is silent (> 45 dB below its loud level): 0 s puts 18 notes in the silent intro -> 6.767 s.
  Push It unchanged (9.183 s by the ending).
- autochart: parts from several tracks ("0,4"), --solo PART:START:END (note 103, end just before END),
  --vocal-events from vocalchart.js (642 syllables, 16th grid). Built chart: guitar solo 6.70 s + 13.50 s on all
  difficulties (8/16/32/32 notes), next guitar gem 20.29 s; solo block start 6767 ms. Not yet tested in game.

## 23. Loudness (2026-11-07)

- Confirmed in game: Handlebars guitar solo shows and works (start/end correct); both customs listed; vocals from
  the stem OK on the tested difficulty.
- Customs sounded quieter. loudness.js (BS.1770 LUFS of the 5 decoded tracks summed): 10 official songs -12.8..-15.3
  LUFS, peaks -1.3..+0.3 dBFS; Push It -17.7, Handlebars -19.5. mksong now: gain to -14 LUFS + sum-linked
  lookahead limiter (ceiling -1.5 dBFS; at -0.5 the decoded ATRAC sums hit +0.7 dBFS with 19-36 overs) + make-up
  pass. Decoded result: -14.1 / -14.1 LUFS, peaks -0.2 / +0.1 dBFS, 0 / 2 overs. Not yet tested in game.

## 24. "R stops responding" = R reported as held (2026-11-08, rbu-dumps/BUG)

- Input: FUN_088e35c4 calls sceCtrlReadLatch (stub 0x08b335a0) every frame; buttons = press & (~(break|release) |
  release & make) -> 0x08c28bf0; per-button words at *(0x08c28bf8)+0x400.. (0x20000001 = down; R = +0x41c), analog
  word +0x430. sceCtrl imports: ReadLatch 08b335a0, SetSamplingMode 08b335a8, ReadBufferPositive 08b335b0 (used by
  FUN_088facc8, startup/main loop), PeekBufferPositive 08b335b8, SetSamplingCycle 08b335c0.
- All 3 bug dumps (with and without customs): buttons = 0x200 (R held), R word set; both working dumps: 0. The game
  only acts on new presses, so a stuck "held" R blocks it. Source = emulator input (R mapped to keyboard W and pad R1
  in controls.ini), not the game or the custom files.

## 25. REAPER export/import (2026-11-08)

- Official vs ours (Medium-Expert): repeated gem 11-40% vs 46-95%, lanes ~25% each vs up to 90% in one, guitar
  chords 25-30% vs 0%, Easy official = only the 2 middle lanes, Hard/Expert distinct (ours identical for Push It).
- reaperpack.js: chart -> RB MIDI (480 tpb; guitar/bass base+0..3, drums base+1..4, vocals on PART KEYS; OD 116
  merged over difficulties and extended to the longest note, since mid2rbu marks a note only if it lies wholly
  inside; solo 103; taps <= 160 ticks). chartimport.py: tpb -> 480, PART KEYS -> PART VOCALS, checks.
- Round trips through mid2rbu (no post-processing) + beatmatch: Crush 6313/6313 gems identical; Back from the Dead
  and Toxicity 99.7% (taps > 160 ticks, 1-2 OD/solo edge gems); Handlebars 3945/3945.
- mksong: "chart" = edited MIDI used literally; every build writes rbu-tools/reaper/<FOLDER>/<FOLDER>_auto.mid + WAVs.

## 26. Screen effects ("old film" on TODAY) — 2026-11-08
- The engine has 22 full-screen effects, numbered in the dispatcher FUN_0892e814 (switch on the effect number). Names
  as debug strings at 0x08b37c2c.. (never loaded individually): Blur=0, ReallyBlur, Soften, Flash, Tint, Monochrome,
  Sepia, SpinColor, Eggcrate, Ripple, FishEye, BlurAndTint, BlurBulge, Vortex, Tunnel, Photonegative, Posterize,
  FilmGrain=0x11, FilmDust=0x12 (renderer FUN_0892c16c, built-in 32x32 dust texture), FilmScratch=0x13, FilmJitter,
  NightVision=0x15; 0x16 = VideoLines (probably).
- Effect manager: 64 slots x 0xE0 at 0x08c23c90 (+0xC4 effect number, +0xD0 state), drawn by FUN_08918db4 (called
  from the two scene renderers 0x08a74980 / 0x08a72f78). Free list head 0x08c27490.
- Presets are script commands registered by FUN_088bb664 via FUN_088b70e4(hash, signature, handler) into a table at
  0x08b89d04 (12-byte entries). FUN_089cdfc8 (hash 0xfa9de5b3) = OLD FILM: clears active effects, sets colour/tint
  parameters (FUN_089126ec, FUN_08913774), starts FilmGrain + FilmDust + FilmScratch. FUN_089cde50 (0xb983be23)
  starts effect 0x15. Other effect commands: 0x089ce330, 0x089ce650, 0x089ce7a4, 0x089ce8f8, 0x08913850,
  0x08911b60, 0x089119f4, 0x08913604, 0x0891339c, ...
- The hash column is read only at init (FUN_089d9414); commands are called by table index from the interpreter
  FUN_088b40f8. No command hash or name is stored in any disc file (all alignments, both byte orders), so scripts are
  compiled to indices (and/or compressed: the EBOOT contains zlib inflate).
- Not tied to the song: TODAY's id 0x44806475 is not in the EBOOT; its database record has nothing unusual.
- The chart (memory image) contains the song's Harmonix object directory: MidiParser objects (vtable 0x08c60710,
  directory "main") named events_parser, guitarist_fret/strum/pos, bassist_fret/strum/pos, guitarist_parser,
  bassist_parser, drummer_parser, drummer_kick_drum, lighting_parser, joypad_vibrate; each points to two DataArrays
  (+0x58/+0x5C). Strings songs/today, songs/today.mid, today_final3.
- Root lists: +0x2B0 = song events (0x50-byte records, id 0x0A0000xx interned per song, f32 tick x2, type word +0x1C:
  5 normal, 0x15 in 1-3 events of ABC/AQUALUNG/CHOPSUEY/LIVINONAPRAYER/MOVEALONG/SHOWMETHEWAY, 0 = unused slot);
  +0x2C0 = 45 events identical in every song. TODAY has no special event type.
- Test built: test-songs/ZTODAYFX = TODAY's chart + ATM copied unchanged (only root+0x324 ATM CRC filled, 16 bytes), to
  check whether the effect travels with the chart.
- RESULT 2026-11-08: ZTODAYFX shows the old-film effect exactly like TODAY -> the trigger travels with the chart file
  (or the ATM; both were copied). Parser objects/scripts are identical in TODAY and WOULD (same addresses, same
  fields), so the per-song part is in the chart's data lists. Next test: ZPUSHITFX = Push It (own audio, own gems,
  tempo, beats) built by beatmatch on TODAY's chart as donor (work/donors/TODAY/BEATMATCH.STR; donor events scaled
  to the new length). mksong "donor" now also accepts a file path.
- RESULT 2026-11-08: ZPUSHITFX (Push It on TODAY's chart as donor) shows the old-film effect at the start -> the
  trigger is in donor data that beatmatch build keeps (event lists / parser data), not in gems, tempo, beats or audio.
  Customs get the effect by using TODAY's chart as donor. Exact event not yet identified.
- FOUND 2026-11-08: effects are switched by the chart's SCRIPTS. root+4 -> {u32 count, ptr} table of script pointers
  (TODAY: 129). Script = bytecode run by the VM FUN_08945548: word = opcode (low byte) | length in words (byte 1) |
  operand (bits 16-27). Header opcode 1 (operand = length<<4 | 1), 0x16 = call command #operand (index into the
  0x08b89d04 table = registration order in FUN_088bb664, starting at 0) with (length-1) argument words, 0xff = end.
  Song event (root+0x2b0 record) +4 id = (0x200 + difficulty section id root+0) << 18 | script number: the event runs
  that script at its tick. Many events share a script. Most scripts post hashed messages: #28 FUN_089d9dc0 (game
  state/camera), #22 FUN_088bf940 (msg 0x66c5d9bd), #17-#21 (band members).
- Effect commands (index: handler, what it starts): #37 089cdc74 = END (clears effects 0/1/2, starts effect 2; every
  effect is followed by it); #38 089123dc = effect 0xd; #39 089cde50 = NightVision; #40 089cdfc8 = OLD FILM (colour
  matrix 089126ec + 08913774 + Grain/Dust/Scratch); #41 089ce330 = Grain/Dust/Scratch + 08913774 (no colour matrix);
  #42 08913850 = 08912c7c + 08913774; #45 08913604 = colour matrix + Flash; #46 089ce650 = effect 0xf
  (Photonegative); #47 0891282c = colour matrix only (black and white); #48 089ce7a4 = Sepia; #50 0891339c = Blur +
  colour matrix + Flash.
- Per song (Expert section, times = event times): TODAY #50 0:00.5 -> #37 0:15.0 (+ short ones 1:07.6-1:10.0,
  1:19.4-1:21.3, 2:43.5-2:45.5, 2:55.1-2:57.3); AQUALUNG #41/#50 intro, #40 3:24.8 (solo 3:28.8) -> #37 3:39.7, more
  later; CHOPSUEY #50 0:00.1 -> 0:18.0, #45 1:25.7 and 2:15.2; SHOWMETHEWAY #45 2:13.6, #46 2:46.3 (solo 2:48.0);
  MOVEALONG #47 2:32.2 (vocal solo 2:32.7) -> 2:48.1; LIVINONAPRAYER #47 0:13.9 -> 0:22.3. Matches the in-game
  observations. Event type 0x15 is unrelated.
- Test: out/MUSIC/ZTODAYFX patched (ids of events 1<->22 and 7<->28 swapped in all 4 sections, 16 bytes; original
  kept in the session scratchpad): effect should now run 0:43.7 -> 0:58.3 instead of 0:00.5 -> 0:15.0.
- RESULT 2026-11-08: patched ZTODAYFX shows the effect later, not at the start -> event id = script number confirmed.
- Effect commands, complete: presets #37-#52 (no arguments; all clear active effects first). Effect numbers from
  the helpers: 089126ec = Monochrome (5), 08912c7c = Tint (4), 089132b8 = FilmGrain (0x11) with 4 params,
  08913774 = effect 0x16 (lines/jitter). So #38 Vortex(0xd); #39 NightVision + 0x16; #40 Monochrome + 0x16 +
  Grain/Dust/Scratch; #41 0x16 + Grain/Dust/Scratch; #42 Tint + 0x16; #43/#44/#52 Blur presets; #45 Monochrome +
  Grain + Flash; #46 Photonegative; #47 Monochrome; #48 Sepia; #49 Grain/Dust/Scratch; #50 Blur + Monochrome + Grain
  + Flash; #51 Blur + Tint; #37 = clear + Soften (2). Parameterised low-level commands #162-#175 (08912518 stop by
  number, 089126ec .. 08913774; FUN_0891... range) are not used by any chart.
- scripts/fxchart.js (list/apply): adds effect calls to copies of the nearest events' scripts (new scripts in the
  largest free run, table grown in place after root+4's array; room for ~330 more), all 4 sections. Showcase song
  ZTODAYALLFX (15 effects, TODAY's own removed); DB rebuilt (117 songs).
- RESULT 2026-11-08: ZTODAYALLFX tested in game: all 15 effects show up at their times.
- mksong "effects" (inline list or JSON path) + "keepDonorEffects": runs fxchart apply after beatmatch build. If the
  script table can't grow in place (SHESNOTTHERE), fxchart moves the pointer array into free space and updates the
  holder (checked on 117 charts / 468 sections: only root+4's holder points at the array). Built-chart arrays
  identical with/without effects (2718 bytes differ, scripts/events only). Test song ZFXTEST (Push It, default
  donor: sepia 20-30 s, oldfilm 45-60, negative 90-100); DB 118 songs. CONFIRMED in game 2026-11-09 (relocated table works).

## 27. Cameras / choreography (2026-11-08, in progress)
- Script message commands (one hash argument): #22 FUN_088bf940 posts msg 0x66c5d9bd(hash) to the director at
  DAT_08bedc58: 32 distinct hashes over all disc charts. Each venue STREAMS file (and COMMON/EMPTY) has a table of
  {hash, ptr to 0x20-byte object, 0x0003ffff} with exactly these hashes (EMPTY.STR @0x160a54..) -> #22 = camera shot
  / venue cue by name. Events often send 2-3 #22 at once (shot + other cue?). #28 FUN_089d9dc0 (22 hashes; 2 of them
  in a 21-entry table at 0x08b4fd90.., 0x95e886e7 handled in code) = game/stage state; #17/#18/#19/#20 = messages to
  the four band members (12-14 hashes each, mostly shared: c8745357, f1f96f92, 3b6d4987 ...); #21 6 hashes.
- Hash names not recoverable: CRC-32 of 1M strings from EBOOT + all STREAMS/PRESET (lower/upper/raw) match none.
- fxchart.js now also places raw calls ({cmd, arg, at}) and strips commands (--strip 22,28); "calls" lists uses.
- Showcase ZTODAYCAM: TODAY with all #22 removed and the 32 hashes one at a time, ~6 s each
  (test-songs/ZTODAYCAM/timetable.txt); effects removed. DB 119 songs.
- 2026-11-09: ZTODAYCAM plays, cameras visibly differ from original TODAY (so #22 drives the camera); per-hash
  mapping not yet identified from the timetable -> TODO.
- 2026-11-09 usage stats over all official charts (Expert, scratchpad ac/cam1.js):
  - dc0222d9: 9197 uses in 94 songs, mostly alone, about every bar, and 1040 of them inside guitar solos. Likely a
    generic "cut to next shot".
  - c9b343db: 77 of 294 uses before the first note (song start).
  - 26109a24 and 22d2bb0f: 33 and 19 uses after the last note (ending).
  - db1c6c86, 8e3ffdbf, a52def2c and 0f3de073 co-occur (~70 % pairwise), often before the intro. Perhaps a
    non-camera cue (lights or crowd?).
  - 7350f761 (6 of 238 alone) and 068fbb83 (never alone) always come with another #22; 7350f761 fires while
    vocals are active 96 % of the time.
  - Rare: 57c9a404 (3 songs, at the end) and 094ec705 (once).
- Showcase ZCAMTEST: marker gems (lane = group, count = shot in group) at each shot change. See
  RBU_CUSTOM_SONGS.md §9 and test-songs/ZCAMTEST/checklist.txt.
- ZCAMTEST in game (2026-11-09): at each marker the camera focuses on the band member of the instrument the player
  is currently on (guitar -> guitarist, vocals -> singer, ...), so the same code looked different between runs.
  Hypothesis: the director picks the subject from the active track and #22 picks the shot style (or a random shot
  from a pool). Next: a run staying on one instrument, played twice, to see which codes are stable.

## 28. Lower difficulties from Expert (2026-11-09)
Measured on 112 official charts (55 disc + 57 DLC; tracks 0-3 = drums, bass, guitar, vocals; sections 0-3 = easy..expert):
- 95-99 % of Easy/Medium/Hard gems sit on an Expert gem tick (vocals 88-93 %) -> lower difficulties = Expert thinned.
- Kept share of Expert (all songs): drums 0.80/0.50/0.39, bass 0.81/0.49/0.37, guitar 0.76/0.46/0.36, vocals
  0.90/0.65/0.53 (hard/medium/easy); falls with density (quartile tables in reduce.py DENSITY).
- Gap p5 between gems: expert ~100-130 ms, hard ~140-155, medium ~230-280, easy ~300.
- Keep rate by position (drums/bass/guitar): beats 97/87/~70 %, 8ths 80/27/17 %, 16ths 45/~10/~10 %; triplets
  ~60/15/8 %; sustains >= 1 beat ~95 %. Off-beats: and-of-2 kept most; the 16th before a beat ~2x the one after.
- Lanes: Easy uses only mask bits 1 and 2 (outer bits fold inward: 0001->0010, 1000->0100); chords 0-5 %.
  Medium/Hard keep Expert lanes mostly (bass Medium 68 %, Hard 89 % same mask). Bass never has chords.
- reduce.py: priority = 10 x beat strength (downbeat 5, mid-bar 4, beat 3, 8th 2, pickup 16th 1.5, 16th/triplet 1)
  + sustain bonus (30 for >= 1 beat, 10 for >= half); greedy with min gap widened until <= target count, then
  topped up to the target with a smaller gap (hard 95 / medium 150 / easy 200 ms); ties in official off-beat order
  then golden-ratio spread. Weights tuned on half of the songs, checked on the other half (F1 0.715 held out; a gap
  bonus made it worse). Result vs official: counts 1.00-1.02x; same notes hard 82-85 %, medium 65-73 %, easy 53-64 %;
  Easy lanes same 63-78 % (old grid method: 21-38 %, Easy counts 0.55x, vocals almost nothing below Expert).
- autochart.py uses it (and thins Expert to >= 125 ms by priority, before mid2rbu's blind 120 ms pruner).
  mksong "reduce": true runs it on "chart"/Rock Band MIDIs. ZPUSHIT and ZHANDLEBARS rebuilt (old builds in scratchpad).

## 29. How official charts arrange gems (lanes) — 2026-11-09
Expert gems of the 112 official charts (mask bit 0-3 = lanes left to right; Easy only uses bits 1-2):
- Drums: bit 3 = kick (beats 1/3 32 % of its gems vs 2/4 11 %), bit 1 mostly snare (2/4: 41 %, beat 1 only 3 %),
  bits 0 and 2 = cymbal/hi-hat layer (bit 0 alone: 55 % on off-beat 8ths). Roles are a charter's choice per song: in
  some songs the snare backbeat sits on bit 2 ("K a b a K a b a"). Common chords: kick+cymbal on 1 (1001), kick+snare
  on 2/4 (1010), snare+cymbal on 2/4 (0110); 3-gem chords ~0.5 %; chords 21 % of gems.
  Busy cymbals: consecutive cymbal-only gems <= an 8th apart alternate bit 0 <-> bit 2 (two hands) 72 % of the time
  (11631 vs 4618 same). Kick share per song 7-58 %, cymbals from almost none to most gems (charter's liberty).
  Most common bars: "K a b a K a b a", "K S Kb S K S Kb S", "Ka . ab . Ka . ab .", "K a K a K a K a".
- Bass/guitar/vocals: consecutive gems on the same lane only 25/16/22 %; same-lane runs median 1, p90 2; steps
  +-1 ~17-19 %, +-2 ~15-18 %, +-3 ~4-5 % each way; lanes used evenly (~21-36 % each).
- Old autochart vs this: Push It drums 97 % on one lane (927 tambourine hits charted as hi-hat; kick note 96 is
  ignored by mid2rbu, so no kick gems at all); guitar 90 % on lane 0 with a 224-gem same-lane run (pitch-rank lanes).
- autochart now (FINDINGS-based): kick -> bit 3, snare -> bit 1, hi-hat/ride alternate bits 0/2 within runs, crash
  bit 0, toms bit 2 (high) / bit 0 (low); max 2 per tick, kick and snare first; hi-hat with snare dropped, with kick
  kept on beats 1/3; tambourine/cowbell/shakers ignored except in bars without any cymbal, where their 8th-grid hits
  become the cymbal layer. Pitched parts: lanes follow the melody (up = right; 1 lane up to a tone, 2 up to a fifth,
  3 beyond), each phrase (gap > 2 beats) starts from its first note's place in the phrase's range, repeated notes stay
  once then bounce. Vocals from the stem: runs longer than 2 bounce. Intro gems alternate two lanes.
  Result (expert): Push It drums kick 35 / snare 24 / cymbals 49 %, guitar longest same-lane run 3 (was 224);
  Handlebars cymbal runs alternate 132/134, steps of bass/guitar/vocals close to the official spread.

**§29 addendum: thumbs (2026-11-12).** Lanes 0-1 (red, yellow) are the left thumb, 2-3 (blue, green) the right.
User feedback on ZBEAUTIFULLY: bass phrases alternated red/yellow for ~10 fast gems, all on one thumb. Official Expert
charts, consecutive single gems close together:

| gap | part | same lane | one-thumb change | other thumb | longest run of one-thumb changes per song (p50/p90/max) |
|---|---|---|---|---|---|
| <= 150 ms | bass / guitar | 7 / 4 % | 5 / 5 % | 88 / 90 % | 0/1/2, 1/2/2 |
| <= 200 ms | bass / guitar | 13 / 8 % | 11 / 10 % | 77 / 82 % | 1/2/4, 2/3/5 |
| <= 250 ms | bass / guitar | 18 / 10 % | 12 / 13 % | 70 / 77 % | 1/3/4, 2/4/6 |

Cause: repeated notes bounced to the neighbouring lane (0<->1, 3<->2: same thumb). Fix in autochart: repeated notes
bounce to the other thumb (0/1 -> 2, 2/3 -> 1), and `spread_hands` moves every other gem of a run of more than 2
one-thumb changes between single gems <= 250 ms apart to the other thumb (0<->2, 1<->3). ZBEAUTIFULLY Expert bass
(<= 200 ms): one-thumb changes 43 -> 20 %, longest run 6 -> 2; guitar 22 -> 13 %, 3 -> 2; every difficulty <= 2
up to 300 ms.

## 30. Chords and held notes on bass/guitar (official stats vs autochart, 2026-11-09)

User feedback on autocharted ZHANDLEBARS: bass/guitar had too many held notes crowding the next gem, and guitar had no chords.
Measured over the 112 official charts (gem flag byte 0x8 = held, 0xa/0xb = short; mid2rbu holds a note longer than
64/192 beat = 160 ticks):

| | held % (p10/50/90) | chords % (p10/50/90) | max same-gem run (p50/p90) |
|---|---|---|---|
| guitar expert / hard / medium / easy | 1/6/17, 2/7/20, 1/6/21, 0/5/22 | 4/19/47, 4/26/54, 0/15/49, 0/0/28 | 6/15 |
| bass expert / hard / medium / easy | 0/5/25, 0/4/25, 0/2/21, 0/2/16 | ~0 at every difficulty | 6/16, Easy 8/64 |

- Held tails: median 240 ticks (an 8th); the gap after a held note p5 is ~120 ticks, median 240.
- Expert guitar chord masks: 10 (lanes 1+3) 5002, 6 (1+2) 4457, 5 (0+2) 4249, 9 (0+3) 1758, 12 (2+3) 1624; 3-gem chords ~2 %, and
  3 (0+1) almost never.
- Old autochart: every source note longer than 160 ticks was held up to 10 ticks before the next gem (Handlebars 88-90 %,
  Push It 98 %), and chords were dropped (Push It's MIDI has power chords on 410 of 559 guitar onsets; Handlebars'
  octaves on 212 of 218).
- New autochart:
  - Chords: 2+-pitch onsets keep their chord on beats, long notes and chord changes, at most 25 %.
  - Holds: only notes of a beat or more, at most 15 % per difficulty (longest kept). The gap after a held note follows
    the RBN rules (1/16 Expert/Hard, 3/16 Medium, 1/4 Easy).
  - Medium chords: only on downbeats and long notes.
  - Easy: runs longer than 4 bounce.
- Result:
  - Handlebars guitar: held 14 %, chords 26 % (shapes 5/9/10).
  - Push It guitar: held 15 %, chords 26 %, mostly shape 5 (a low-E chug riff).
  - Bass: held 7-15 %.
  - Max runs: 4 or less.

**§30 addendum: chords follow the music; 3-gem chords (2026-11-12).** User feedback: custom guitar charts lack
chords. Our Expert charts had 18-26 % chords (official median 19 %), but three of four were at autochart's 25 % cap,
so chord-heavy songs lost most of their chords, and there were no 3-gem chords at all. Official Expert guitar:
2-gem chords 19.6 % of all gems, 3-gem 0.42 %, 4-gem 0.002 % (practically never); Hard has no 3-gem chords.
3-gem chords: 342 in 40 of 112 songs (p50 4 per song with any, max 40), spread over the song (position p10/50/90
0.12/0.46/0.91), 49 % held, shapes lanes 1+2+3 (216) and 0+2+3 (121): always both right lanes. Chord share per song,
Hard / Medium / Easy relative to Expert (p50): 1.16 / 0.73 / 0. Chords are spread out: 8-second windows with a chord
p50 77 %, longest chord-free stretch p50 30 s. Chord gem bytes (flag byte, +0x10 word) of our charts match the
official ones, so the game shows them.
Changes: chord cap = 0.8 x the source's polyphonic share, 25-45 % (Push It 26 -> 47 %, Handlebars 26 -> 35 %);
song.json `autochart.chords` sets the share and promotes strong single notes when too few chords were detected
(stem songs); Expert 3-gem chords, one per 200 gems, on held/after-pause downbeat chords (3+ pitches first);
Hard/Medium keep the strongest chords up to 1.16x/0.73x Expert's share, at most 55 %, 3-gem chords become 2.

## 31. Vocals and drums: spacing and held notes (official stats vs autochart, 2026-11-09)

User feedback: the vocals still had held notes and gems too close together, unlike any official chart.
Official (112 charts, ms):

| | gems/s p10/50/90 | gap ms p5/25/50/75 | held % p10/50/90 | after a held gem, ms p5/50 |
|---|---|---|---|---|
| vocals expert | 1.26/1.75/2.39 | 134/209/294/446 | 12/23/42 | 298/380 |
| vocals hard | 1.11/1.60/2.25 | 155/236/331/501 | 13/27/47 | 306/384 |
| vocals medium | 0.80/1.12/1.58 | 234/358/499/750 | 18/34/49 | 319/468 |
| vocals easy | 0.43/0.84/1.33 | 310/472/671/1022 | 16/41/100 | 323/621 |
| drums expert / hard / medium / easy | 4.62 / 3.70 / 2.31 / 1.65 (median) | expert 96/148/186/246 | 0 | - |

Held vocal tails: median 322 ticks.

**Before:**
- Handlebars vocals (from the stem): 2.86 gems/s on a constant 16th grid (211 ms).
- Push It vocals: 2.43 gems/s, 88 % held.
- Both left about 100-110 ms after a held gem.
- Drums already matched density and spacing (4.2-4.3 gems/s on Expert), but Push It had a few held drum gems.

**Now:**
- reduce.py thins Expert vocals with a widening gap until at most 2.0 gems/s (EXPERT_MAX_NPS); score-based, so the weakest positions go first.
- autochart track_from applies the sustain profiles (SUS):
  - vocals: hold when the source is 240+ ticks, tail at least 200 ticks, at most 30 % held, at least 300 ms before the next gem;
  - drums: never held.

**Result:**

| | gems/s | held % | after a held gem |
|---|---|---|---|
| Handlebars vocals (rap: short syllables) | 1.54 | 5-10 | 394 ms+ |
| Push It vocals | 1.39 | 15-23 | 394 ms+ |

## 32. Bar lists must cover every gem (2026-11-10)

User report: at the end of songs some notes are visible but can't be played (switching to that lane fails).

Per part and difficulty, the chart has a bar list (bars{t}). Each record is 16 bytes:
- u32 first gem id;
- u32 end gem id (exclusive);
- f32 start ms and f32 end ms.

A gem exactly on a bar line belongs to the earlier bar.

**Official charts:** in all 1624 official lists, the last bar(s) end at the gem count, so every gem is in a bar.

**mid2rbu bug:** its BarBuilder leaves its index on the last gem when it runs out of gems. The bar holding the last
gem ends at n-1, and the following bars read n-1..n-1. In every custom (16 of 16 lists per song), the last gem of
each part was in no bar. The game uses these lists for each part, so a part counted as finished one gem early.

**Fix:** `beatmatch.js build` runs fixBarEnds, which moves those n-1 indices to n (by ms against the last gem). It
then checks that the bars cover all gems. ZMIRACLEMAN, ZPUSHIT, ZHANDLEBARS and ZHANDLEBARSFX were rebuilt and now
match the official rule.

Also added that day:
- song lead-in (first notes no earlier than about 3 s; official minimum 2.77 s);
- optional drumstick count-in, `"countIn": true` (countin.py).

## 33. Star thresholds live in the chart (2026-11-10)

User report: Miracle Man can't reach 5 stars (100/100/100 + 85 % drums = 4 stars), and gold looks impossible.

**The star meter.** FUN_088d3df0 walks six ints in the chart root: +0x30c, +0x310, +0x314, +0x318, +0x31c and
+0x320. These are the scores for 1, 2, 3, 4 and 5 stars and gold. Stars = i + the fraction of the way to the next
threshold; past gold the meter runs on to 2 x gold.
- +0x308 = the chart's maximum score.
- +0x304 = the 3-star value again.

**No in-game computation.** Every write to these offsets in the EBOOT (0x0891b590, 0x08a3033c, 0x08a30900 ...)
belongs to other objects (UI state, +0x30c = 3). The thresholds come with the chart. So every custom kept its
donor's (She's Not There: Expert gold 2,061,364; Miracle Man is far smaller).

**Official charts (448 song/difficulty pairs):**
- 2 and 3 stars are exactly 2 and 3 x the 1-star value.
- As a share of +0x308:
  - 1 star: 0.052 (p1-p99 0.028-0.067);
  - 4 stars: 0.473 (0.43-0.50);
  - 5 stars: 0.789 (0.77-0.80);
  - gold: 0.874 (0.863-0.880).
- The maximum isn't a simple function of the chart. Ace of Spades Easy and Medium have identical gems except lanes,
  yet differ by 7 %. Linear fits on notes, held notes, length and the root +0x2c..+0x54 values miss by about 6.6 %
  (p50) and 20 % (p90).
- Max / (Rock Band-style score: 25 per note, streak multiplier 1-4 every 10 notes, 25 per held beat), Medium-Expert:
  p5 7.5, p25 8.2, p50 8.7, p95 10.5.

**Now.** `beatmatch.js build` (writeStars) sets max = 8.25 x the model score x `"starsScale"` (song.json, default 1),
and the thresholds from the official shares.

Miracle Man Expert: max 996,806, gold 871,208 (donor 2,061,364). The user's old run (>= 4 stars under the donor's
thresholds) means their score was >= 1,117,517 on Expert (or >= 919,233 on Hard). That is above this estimate, so
this song likely needs starsScale > 1. Calibrate with real scores.
- 2026-11-11 user data (Expert, official DLC), phrase stats from the results screen:
  - Wonderwall 5 stars: bass 9/10, drums 10/12, vocals 7/8, guitar 11/11 = 37/41 phrases (90 %).
  - Crush Crush Crush gold: 11/11, 13/13, 13/14, 12/13 = 49/51 (96 %).
  - Thresholds: Wonderwall max 3,158,664 / 5 stars 2,494,028 / gold 2,759,882; CCC max 2,186,401 / 5 stars
    1,711,918 / gold 1,901,711.
  - Final scores asked for, to calibrate max vs real play.
- Per-part lists at root +0x28/+0x34/+0x40/+0x4c ({ptr, count, cap}), still copied from the donor in customs
  (Miracle Man = She's Not There's 7/7/5/7):
  - 20-byte records: f32 start ms, f32 length ms, u32 start tick, u32 length ticks, u32 flag 0/1 (1 on ~37 %).
  - Windows of about 1 bar, at the same starts on all parts, ending at that part's last gem in the bar, every 20-30 s.
  - 4080 of 4116 contain gems of the part; only 15 % contain a bit-25 (overdrive) run.
  - Counts 5-10 per part (CCC 10/10/10/6, Wonderwall 7/7/9/5); the user's "phrases attempted" are 8-14, so they
    are not simply the phrase list.
  - Meaning still open (Unplugged phrase / bonus sections?). Needs an in-game check; then generate them for customs.
- Scoring rules seen in game (user, 2026-11-11):
  - a completed phrase = 1000 points x multiplier;
  - the multiplier rises with consecutive completed phrases up to 5x, and a failed phrase resets it to 1x;
  - with overdrive the multiplier reaches 11x on any instrument;
  - gold usually arrives with about 5 phrases left in a clean, multiplied run.
- What is not a phrase:
  - Bit-25 runs per part: CCC 12/12/11/9 = 44 and Wonderwall 8/8/10/7 = 33, but the user attempted 51 and 41
    (CCC vocals 14 > 9 runs).
  - The info byte per gem: high nibble = -(16th position in the bar), timing only.
  - The root +0x28 lists: 10/10/10/6 for CCC.
- About one phrase every 3.6 s (CCC), i.e. about 2 bars, with parts taking turns. Phrases are probably cut by the
  game from the notes; the code is not found yet.
- Phrases are built by the game at run time, not stored in the chart.
  - EBOOT sources: ../src/rock/beatmatch/PhraseFinder.cpp, BarPhraseCapturer.cpp, PhraseCapturer.cpp, PhraseDB.cpp.
  - Config symbols: capturer, phrase_slot, autoplay_accuracy, PhraseFinderType, PhraseCapturerType.
  - Debug lines: "phraseMeasure: %d", "leadMeasure: %d", "capture queue: %c %d %c %d ...".
  - Result strings: <Inst>Captured, <Inst>PhrasesPercent, phraseScore.
  - Each BEATMATCH image also holds the game's symbol table (min/max_bar_spacing, min/max_length, max_gap ...),
    but not the values next to the names.
- In game (user): the active phrase has 2 grey lines on both sides of the lane. Completed without a miss -> the
  next phrase goes to another instrument. Failed -> it stays on that instrument until completed. An instrument
  left with an unfinished phrase goes silent in the mix.
- Root +0x28 lists are not overdrive lists either: 48 % of entries overlap a bit-25 run, and 38 % of runs overlap
  an entry. Purpose still open.
- Consequence: customs get phrases from their own bars and notes automatically (the BarBuilder fix of §32 matters).
  Only the star thresholds (§33) need chart data; calibrate them with real final scores.
- Calibration from play (2026-11-11). Miracle Man, Expert, with the estimated thresholds (scale 1):
  - Result: gold, with bass 3/3, drums 5/6, vocals 13/13, guitar 14/14 (35 of 36 phrases).
  - Gold came with about 17 phrases left (after about 53 % of them), which felt too easy. On official songs gold
    comes with about 5 left.
  - So a clean run ends near gold / 0.53 x 0.9, i.e. scale about 1.65-1.7. The earlier donor-threshold run (4 stars,
    so 1.12-1.86 M) agrees.
  - Max / model for Miracle Man is about 13.6 (official 7.5-10.5): an outlier.
  - Bar counts (per part, or the song's) don't improve the official fit (held-out p50 7.3-8.0 %).
- Rule of thumb (RBU_CUSTOM_SONGS.md): if gold arrives after a fraction f of the phrases,
  new starsScale = old x 0.9 / f.
  Miracle Man: starsScale 1.65 -> Expert max 1,644,730, 5 stars 1,297,692, gold 1,437,494.
- Wonderwall Expert (user, 2026-11-11):
  - Score 2,928,956 = 92.7 % of its max 3,158,664, with 40/42 phrases (bass 9/9, drums 9/10, vocals 10/10, guitar
    12/13).
  - Gold (2,759,882 = 0.874 x max) came with 2-3 phrases left. That is the target behaviour.
  - User's point rule: 50 per note at 1x, 100 for a 2-note chord.
- New max model in beatmatch build (chartMaxScore):
  - max = a x notes (all parts) + b x overdrive phrases (bit-25 runs, all parts) + c x song length (s), per
    difficulty, fitted on the official charts (tutorials T01-T15 left out as Easy outliers);
  - Easy [600.1, 2428.6, 1588.8], Medium [594.8, 2142.7, 2200.8], Hard [462.2, 5519.9, 4548.8],
    Expert [598.5, 3840.0, 4303.7];
  - held-out error p50 6-7 %, p90 11-14 % (the note-only model: p90 17.8 %).
- The time term matters for sparse songs (phrase bonuses come with time). Miracle Man: the note-only model gave
  1.07 M, the new model 1.36 M; play showed about 1.6 M, so starsScale 1.2 keeps the user-tuned gold (1,428,280).
- Push It and Handlebars got higher (harder) thresholds than with the old model (Expert gold 1.89 M and 1.78 M).


**§33 addendum, Handlebars play test (Expert, starsScale 1.0):** 1,681,341 = 5★, not gold (gold 1,781,695, max 2,038,553), with 25/26
phrases and every part at 100% except guitar at 85%. That is only 82.5% of the predicted max, so the model overestimates this song. Handlebars
is slow (71 BPM, 62 bars in 209 s), so it has few phrases for its length, and the length term over-counts phrase bonuses. Bar count
(user phrase counts ≈ bars / 2.1–2.4: Crush 107/51, Wonderwall 96/42, Miracle Man 75/36, Handlebars 62/26) does not beat length on
the official stored maxima (held-out p90 16–17% versus 11–14%), so the model is unchanged. Slow songs get a manual starsScale: Handlebars
and the FX copy use 0.89 (Expert max 1,814,312, 5★ 1,431,492, gold 1,585,709).


## 34. Building without DLC: the disc's song list and charts (2026-11-13)
Question: can customs be built without the official DLC folders SHESNOTTHERE (chart container) and
YOURENOROCKNROLLFUN (song-list base)? The PSP store no longer sells the DLC, so many owners have only the disc.
- **Disc song list** = `PSP_GAME/USRDIR/STREAMS/JUKEBOX.STR` (§1: the game falls back to it when DLC is off or the
  scan fails). Same format and size as a DLC JB (0x1d580 bytes, 300 x 0x114 records): count 55 (the disc songs,
  flags 0x0c, +0xF4 hash 0). The newest DLC JB (JB000571, 112 songs) = these 55 + 57 DLC; its disc records differ from
  the disc file only in name-pool offsets (+0x04/+0x08) and text ids (+0x1C..+0x28), plus +0xB4 on 10 records.
- **Disc song-list text** = `PSP_GAME/USRDIR/TEXT/STR_<LANG>_JUKEBOX.TXT` (EN FR GE IT SP; plain UTF-8, same layout as
  the DLC `STR_<LANG>_jukebox(2).txt.EDAT`, which are two identical copies): 362 entries = language + 55 songs x 3 +
  196 labels. The DLC text (533) = the same first 166 entries + 57 DLC songs x 3 + the same 196 labels. So every
  label id (difficulty, era, genre, sort letter) is lower by 3 per missing song: id = DLC id + (entries - 533).
  This also matters for older DLC packs (fewer songs in their list); mkjukebox assumed the 112-song layout before.
- **Disc charts** = `PSP_GAME/USRDIR/MUSIC/<SONG>/BEATMATCH.STR`: same header as DLC charts (01 00 00 00 80 48 ...).
  Chart container chosen for disc-only builds: MRBRIGHTSIDE (no screen effects; 122 scripts / 255 events, closest to
  SHESNOTTHERE's 119 / 264). Disc charts with no effects: ABC, ALIVE, COMEOUTANDPLAY, IWASWRONG, KILLINGJAR, KRYPTONITE,
  MESSAGEINABOTTLE, MRBRIGHTSIDE, PINBALLWIZARD, ROCKYOURSOCKS (+ the tutorials T01-T15). Painkiller is on the disc.
- **Record template without DLC:** the disc list has no DLC record to copy, so mkjukebox copies the last disc record
  whose +0xB4 is not the 9999999 sentinel (record 40), sets flags 0x8c and +0xF4 = 0. +0xB4 and +0xCC stay unknown.
- Every DLC pack folder carries a chart and a JB; an older pack's JB lists only the DLC released up to then. The game
  shows only the newest JB, so with partial DLC the base is the user's newest JB (game.js "partial" mode).
- Tools: `scripts/iso.js` (ISO 9660 + CSO reader, no extraction), `scripts/game.js` (detection, modes, disc cache in
  rbu-tools/cache). Built and verified in all three modes on a copy of Miracle Man (labels resolve to the right text
  in every language). Mode labels: Base Game only / Base Game + Incomplete DLC / Base Game + Complete DLC (complete = every
  DLC record of the newest song list has its folder). Onboarding detection of both other modes confirmed by the user
  (2026-11-13); in-game play of disc-only builds still to test.

**§34 addendum: song packs (2026-11-13).** Only the newest song database is shown, so one custom database is active at
a time: a pack = song folders + a ZZCUSTOMDB listing only them (scripts/mkpack.js, Pocket Encore → Packs). Switching
copies whole packs (the user's choice: delete the old pack's folders and ZZCUSTOMDB, copy the new one); keeping all song
folders on the stick and swapping only the database was not chosen (untested: folders not in the active list).
Capacity per pack = 300 - official songs in the base list (188 with complete DLC, 245 base game only).

## 35. Someone else's song database over yours (2026-11-18)

User report: with another user's song ZPEAKCINEMA (Oliver Tree "lowkey evil", built with Pocket Encore on 2026-11-15)
copied into MUSIC, only that custom song showed, titled "Beautifully Unconventional" (the user's first custom) and
sorted under L; every other custom song was gone. RAM dump `dumpRAM_songsNotLoadingCorrectly.bin`: song table
(0x08ed2b40) count 113, record 112 = id 0xEA05752D (CRC-32 of ZPEAKCINEMA), text ids 533..535, sort id 0x1CD (L).
- Cause: the shared archive held ZPEAKCINEMA **and** its own `ZZCUSTOMDB` (JB006827 = official 112 + zpeakcinema,
  TEXT with 536 entries). Copied into the user's MUSIC, the folders merged: JB006827 sat next to the user's JB006825,
  but the user's TEXT (566 entries) was kept. The scanner takes the highest JB number and the TEXT of its folder, so
  the game listed only ZPEAKCINEMA, with title id 533 = the user's first custom title. The sort letter is a field of
  the record (correct for "lowkey"), not derived from the shown title.
- Day-number databases from two people collide by design: both builds on the same day get the same number, and
  whichever is copied last wins. A JB is only consistent with the TEXT it was built with: entries = 1 + 3 x records + 196.
- Fixes (Pocket Encore, 2026-11-18): import shared songs into the library (details from PESONG.JSON, or from the
  pack's JB + TEXT when the TEXT count matches); the database number is raised above every JB on the memory sticks
  that this library didn't build (songs/.db/db-history.json keeps the sha1 of each JB it built); the Memory stick page
  reads what the game will use (active JB, TEXT consistency, listed / hidden songs). Extra files (PESONG.JSON in song
  folders, PEDB.JSON in ZZCUSTOMDB) are ignored by the scanner (§1: only "BEATMATCH.STR*" and "JB??????.STR.EDAT"
  names count) - to confirm in game.

## 36. What the rest of a chart section is (2026-11-24)

Census of every byte of a section, all 57 official DLC charts (Easy and Expert sections, 58 MB each); tools in
rbu-analysis/scripts: chartcensus.js (one section, optional RAM dump), crosscharts.js (all charts, writes
rbu-analysis/cross0.json / cross3.json), chartdta.js (prints a DataArray tree). Expert, share of all bytes:

| Content | % | Notes |
|---|---|---|
| DTA config trees (Harmonix DataArrays) | 25.8 | root+0x2f0 = the game's whole system config (system, prototype track layouts, songs list of the dev build, beatmatcher, audio submixes, game scoring/health/capture, track speeds, joypad, ui ...), plus the parsers' trees. Snapshot of the dev config at export: charts differ only by build date (song ranks, is_strider_dlc flags). |
| free space (0x7f800001) | 12.0 | |
| gem lists of the other difficulties | 10.6 | 20-byte gem records with the same ms + tick as another section's gems but other lanes/flags (Hysteria Expert holds a bass gem at +0x8d150 with lane 0x04 and no solo bit). Customs keep the donor's. |
| band animation events | 8.6 | 24-byte records {f32 beat, f32 beat, DataNode symbol, DataNode int} made by the MIDI parsers (root+0x290/0x294 MidiParser objects): kBassPluck, finger_hold_index/middle(_hi), strum_pick_01/02, strum_short_*, finger_powerchord_*. kBassPluck count = Expert bass gem count in 57/57 charts. Customs keep the donor's (all four: 485 = She's Not There), so the bassist's animation follows the donor's bass line. |
| events + scripts | 8.6 | §12, §26 |
| notes, tempo, beats, measures, bars, solos | 8.0 | |
| symbol table | 4.6 | root+0x2ec -> {char** entries, size-1, ...}, root+0x2e8 -> string pool. beatmatch_read stores them in DAT_08c2ed98/9c, which the Symbol constructor FUN_08ac44f0 uses (CRC-32 KeylessHash, table 0x08b452c0): the chart's table becomes the game's symbol table. 1924 of 2343 symbols are in every chart. |
| strings | 2.8 | incl. dev paths of 91 other songs |
| copies of tempo/measures/beats | 1.0 | §14 |
| phrase windows | 0.1 | §33, meaning still open |
| unknown, zero words | 11.4 | |
| unknown, non-zero, reachable from the root | 2.9 | about 22 % gem-like words (root+0xec/0xd4 track and difficulty lists), the rest object headers |
| unknown, non-zero, nothing points at it | 3.6 | the game only knows the root address, so these bytes can't be used |

- The game reads the config tree (DAT_08b7c2f8 = root+0x2f0, set by beatmatch_read) only for "objects" /
  "types" / "superclasses" lookups (FUN_08ac4fb0, 08ac59ac, 08ae5960, 08ae6170). Whether gameplay values (scoring,
  track speed) are read from it after load is unknown; its scoring block (gem_value 25, bar_base 25, star
  multipliers 3/6) does not match Unplugged's 50 points per note, so it is probably not used for scoring.
- RAM dump (Crush Expert): 59 words change at load, all dev-build vtables (0x08c5xxxx-0x08c6xxxx) rewritten to
  retail ones (0x08b35xxx) by beatmatch_read's helpers (round12 decompiles). Objects whose vtable stays a dev
  address are never used as objects.
- Root fields that differ between songs and are still unexplained: +0x14 = +0x18 (66335 Crush ... 221078
  Constant Motion, grows with the song: MIDI file size?), +0x29c (0/1/2), +0x300 (0/1). +0x10 = 12 + section.
- So about 82 % of a section is identified (70 % content + 12 % free space); 6.5 % is non-zero data of unknown
  purpose, 11.4 % zero words.

## 37. Band animation event lists (2026-11-24)

User report: in customs the band moves slowly, out of time, and looks odd next to official songs.
Tools: rbu-analysis/scripts/animmap.js, animlists.js.

**Where they are.** root+0x290 -> object (vtable installed by FUN_08983140) with a list of 13 MIDI parser objects
(+0x14 pointer, +0x1c count), 0xd0 bytes each, vtables installed by FUN_08ad6204: events_parser, guitarist_fret,
bassist_fret, guitarist_strum, bassist_strum, guitarist_pos, bassist_pos, guitarist_parser, bassist_parser,
drummer_parser, drummer_kick_drum, lighting_parser, joypad_vibrate.
- Parser +0xc0 = {pointer, capacity, count} of its event list; +0xcc = playback cursor (0 in the file).
- In all 57 official charts only **guitarist_fret, bassist_fret, guitarist_strum and bassist_strum** have events;
  the other nine lists are empty. The drummer has no event list here.
- The holder is the only reference to a list (checked on all 57; a few chance matches inside other data aside).
- Same lists, same offsets, in all four sections; fret lists are byte-identical, strum lists differ only in
  which variant was picked (strum_pick_01/02, strum_short_01..04).

**Record (24 bytes).** f32 start, f32 end, DataNode symbol {char*, 5} = animation clip, DataNode int {value, 0}.
- First record = sentinel {-1e30, -1e30, symbol, 0}.
- Times are **positions on the chart's beat grid** (beats array index + fraction), not quarter notes: in 6/8
  (The Kill) one unit is 720 ticks. In 52/57 charts every event ends (or starts) on a note of its part; the other 5
  differ by 1-17 events (notes edited after export).
- Count = Expert notes of the part + idle events (finger_open / strum_open / bass_pluck_open in long rests) + 1
  sentinel, in 57/57. Generated from the Expert chart and used for every difficulty.
- kBassPluck: start about 0.24-0.4 beat before the note, end on the note, value = lane mask of the note.
- Clips seen: guitarist_fret finger_hold_index(_hi), finger_hold_middle(_hi), finger_powerchord_1,
  finger_vibrato_index/middle, finger_open; guitarist_strum strum_pick_01/02, strum_short_01..04, strum_long_01..04,
  strum_open; bassist_fret as the guitar's fret clips; bassist_strum kBassPluck, bass_pluck_open.
- Generation parameters are in the config tree (§36, beatmatcher midi_parsers): type gem, track_name, idle_event,
  idle_length 0.52, idle_start_gap 0.24, idle_end_gap 0.24, min_gap 0.12, max_gap 0.24, mappings.

**At run time** (Crush Expert dump, song at 50.5 s = beat 115.37): the cursors (+0xcc) point at the next events
(starting at beat 119.6-119.8; the previous ones ended at 115.0-115.4). The lists are read-only: no list word
differs between file and RAM.

**Customs.** beatmatch build keeps the donor's lists: all four customs carry She's Not There's (guitar 519, bass
487 events) and play them on their own beat grid, so the band follows the donor's rhythm. Fix: rebuild the four
lists from the custom's Expert notes and write them into free space, updating each parser's +0xc0 holder in all
four sections.

## 38. How the band animation lists are made (2026-11-24)

Rules measured on all 57 official charts (about 54,000 guitar and 49,500 bass events per list type); generator
rbu-analysis/scripts/animgen.js, checked by animeval.js (data: animdata.js -> rbu-analysis/anim.json). Times in
beat-grid units (§37); p / pe = position of a note's start / end (tick + gem +0xC). Built from the Expert notes of
PART GUITAR (guitarist_*) and PART BASS (bassist_*).

**Fret hand (guitarist_fret, bassist_fret).** One clip per note, ending on the note, value = lane mask.
- Clip: chord -> finger_powerchord_2 for Blue+Green (mask 12), finger_powerchord_1 otherwise; held single ->
  finger_vibrato_index (Red, Blue) / finger_vibrato_middle (Yellow, Green); other singles -> finger_hold_index (Red),
  finger_hold_middle (Yellow), finger_hold_index_hi (Blue), finger_hold_middle_hi (Green).
- "Held" for the clip choice = sustain, or tick length >= 140 (the export tool used the MIDI note length).
- Start = note - clamp(note - previous note's end, 0.12, 0.24); first note 0.24. (Config: min_gap 0.12, max_gap 0.24.)
- Idle: finger_open from the previous note's end, 0.24 long, value 0, when the rest to the next note is >= 1 beat
  (0.24 + 0.52 + 0.24 = idle_start_gap + idle_length + idle_end_gap), and after the last note.

**Strumming hand.** One clip per note, ending on the note, value = lane mask.
- Guitar: single -> strum_pick_01/02 (random, 50/50); held single or chord -> strum_short_01..04; held chord ->
  strum_long_01..04 (random, uniform). The four sections each got their own random picks; fret lists are identical.
- Bass: kBassPluck for every note.
- Start = note - min(0.24, note - end of the previous clip); for a bass pluck after bass_pluck_open, or the first
  one, 0.4 instead of 0.24.
- Idle: guitar strum_open from note + 1.26 to + 1.5 when the next note is >= 5.5 beats later (and after the last);
  bass bass_pluck_open from note + 0.16 to + 0.4 when the next note is >= 4.33 beats later (and after the last).

**Generated vs official:** start times 100 % of matched events, values 100 %, clips 99.4-100 % (random variants
counted as one), 99.8-99.96 % of events in both lists; the rest are charts whose notes were edited after export.
All 22 clip names are in the symbol table of every official chart (records point at those strings, and the chart's
symbol table becomes the game's at load, §36), so a custom can use its donor's strings.

## 39. Singer props: the tambourine in solos (2026-11-24)

User report: in Hysteria the singer picks up a tambourine for the whole guitar solo. Tool:
rbu-analysis/scripts/singer.js (-> rbu-analysis/singer.json).
- Script command **#20 = the singer** (#17-#19 and #21 = the other band members, §27). Its argument is a hashed
  animation/state name. During Hysteria's solo (2:29.7-3:08.4): #20 ee71e39b at 2:27.1, 82b94e25 at 2:29.7, then
  152 hits ed74731c (on the beat) / 7be36136 (off-beats, 16ths), then 55b55ee7 at 3:08.4 and fde5a7b9 at 3:09.7.
- 26 of 57 official charts have such percussion sections (57 sections), always while the singer has no notes
  (except Number of the Beast, where the hits fall between sung notes), mostly guitar solos, also intros/outros.
  Three opening/closing pairs:
  - ee71e39b ... 55b55ee7, hits ed74731c + 7be36136: 10 charts (Hysteria, Boys Are Back in Town, Casey Jones,
    Heartbreaker, Kool Thing, Lucid Dreams, My Curse, Toxicity, Wonderwall, You're No Rock n' Roll Fun) = tambourine
    (seen in game in Hysteria).
  - 593661d2 ... 84fa43f9, hits ed74731c (mostly on the beat): 9 charts (Afterlife, Black Sunshine, Constant
    Motion, Dr. Feelgood, Gimme Three Steps, Inside the Fire, My Old School, Red Barchetta, The Trooper); prop unseen.
  - 037973b7 ... 9621fc9d: Flathead, Sin Wagon; prop unseen.
  - 82b94e25 just before a section and 0014258a / baecac3e after it are common neutral singer states.
- Hit rhythm (tambourine sections): ed74731c on beats (538) and 8th off-beats; 7be36136 on 8th off-beats (269),
  16ths (219), beats (106), triplets (105). Intervals mostly 480 (ed->ed), 120-240 (alternating). The hits follow
  the music, so they were placed by hand.
- Song events (root+0x2b0 {ptr}, +0x2b4 slot count): used records first and sorted by tick in every chart, then
  spare slots {0x7f800001, 0x3ffff, ...} (She's Not There 264 used of 1060). Only root+0x2b0 points into the
  array (56/57; one chance match). Record: {1, id, 0, -1, f32 tick, f32 tick, 0, 5, 0, 0, fill, fill, 0, 0, 0,
  1.0f, -1, fill x3}. So events can be added by rewriting the sorted used prefix into the spare slots.
- Customs: the donor's #20 events (She's Not There: no percussion sections) are scaled to the song length.
- Official timing (10 tambourine charts, 17 sections): pick up (ee71e39b) 0.1-0.5 s after the last sung note (later
  in long rests); 82b94e25 about 0.17 s before the first hit; first hit 0.5-3 s after the pick up; put down
  (55b55ee7) 0.05-1.1 s (mostly 0.15-0.2 s) after the last hit, >= 1.4 s before the next sung note.
- Generator for customs (user's choice 2026-11-24: solos where the singer is silent + vocal rests of 8 bars or more
  with music): rbu-analysis/scripts/singerpatch.js. Section = vocal rest (from 0.25 s after the last sung note, or
  1 s before the band's first note, to 1.5 s before the next sung note or the band's last note); pick up at its
  start, hits from the first beat >= 1 s later (ed74731c on beats, 7be36136 on off-beat 8ths), put down 0.17 s
  after the last hit; donor singer calls inside a section removed (per-event script copies).
- Test song ZHANDLEBARSANIM (2026-11-24): Handlebars with its own guitar/bass lists (§38) and the tambourine in the
  guitar intro solo (5.8-19.2 s, 30 hits) and the instrumental break (114.0-140.5 s, 59 hits); events 264 -> 359,
  scripts 119 -> 126; everything else verified unchanged. DB JB006836 (14 customs). Awaiting in-game check.
- ZHANDLEBARSANIM in game (user, 2026-11-24): the tambourine shows; but the singer then sang with the mic down in
  the lap until a later donor call raised it. Cause: the singer's mic is a state set by other #20 calls, and customs
  keep the donor's calls at the donor's times.
- Singer state calls (57 official charts): 0014258a = rest (mic down; 245 calls, 55 charts; median 0.4 s after a
  phrase ends), 82b94e25 = perform (mic to the mouth, or play the prop held; 289 calls, 54 charts; median 0.45 s
  before the next phrase), baecac3e = end pose (once per chart, at the song end). Alternates used in the same songs:
  46a17057 (rest), fde5a7b9 and e07f71d9 (perform). Vocal gaps of >= 4 s get rest + perform in 89 %, 3-4 s about
  half, < 3 s rarely. Order around a prop: rest, pick up (0-0.1 s later), perform (about 2 s later; plays the prop),
  hits, put down, rest (same time), perform before the vocals.
- Props (user, in game 2026-11-24): 593661d2 / 84fa43f9 = cowbell (13 charts, 25 sections: Funk #49, Gimme Three
  Steps, My Old School, Wake Up Dead...; hits ed74731c on beats, few 7be36136); 037973b7 / 9621fc9d = hand clapping
  (Flathead, Pride and Joy, Sin Wagon; claps on beats or every 2 beats). All props use the same two hit calls;
  official hits follow the real percussion (tambourine in 8ths or 16ths).
- Build step scripts/band.js (2026-11-24, user-approved; replaces rbu-analysis animpatch.js + singerpatch.js): every
  build (mksong, after effects) rebuilds the guitarist/bassist lists (§38), removes every donor #20 call and places
  rest/perform from the Expert vocals (phrases = gems closer than 4 s; rest at the start, perform 0.45 s before each
  phrase, rest 0.4 s after a phrase followed by >= 4 s), the song.json "singerProp" (tambourine default: hit on beats +
  shake on off-beats; cowbell / clap: hit on beats; none) in the sections above, and the end pose before the music
  stop. Too few event slots: tambourine shakes dropped, then the prop. song.json "bandAnimations": false keeps the
  donor's. Pocket Encore: Details -> Singer prop.
- Effects at exact times (2026-11-24): fxchart.js apply no longer adds an effect call to the nearest existing event's
  script (could be seconds off); every effect start/end (and raw call) is a new event at its exact tick via
  insertEvents() (same spare-slot insertion as the singer calls), effect starts at or after the music stop are
  skipped. Verified on a Handlebars copy: chart arrays, root values and music stop unchanged, events sorted.
  band.js uses insertEvents too (output byte-identical to the earlier version). Not yet confirmed in game.
- Pocket Encore Effects & Band Anims tab (2026-11-24): song.json singerSections / singerMic / bandClips (band.js
  --spec, written by mksong to build/band.json with the lead-in added); /api/band runs band.analyze() on the last
  built chart.
- Effect #52 is a kaleidoscope (mirrored picture), not a blur: seen in game by the user 2026-11-24 (screenshot
  pocketencore/public/fx/300_kaleidoscope.jpg). fxchart.js name `kaleidoscope`; the old name `blur` is still accepted.
  Screenshots of all 15 preset effects are in pocketencore/public/fx (user, from the showcase song).

## 40. Tempo and time signature from the stems (2026-12-07)

User goal: automatic charts that need as little editing as possible, starting with the beat grid. Official charts
(57 DLC, MIDI exports): a typical song has 71 tempo changes (only 5 of 57 keep one tempo; live bands drift), and 18
of 57 have bars that are not 4/4 (2/4, 3/4, 5/4, 6/4, 7/8...). Their tempo runs from 67 to 210 BPM and they count
the beat the snare backbeat alternates with (kick on 1 and 3, snare on 2 and 4): Hysteria 93, Toxicity 79,
Wonderwall 87, Flathead 210.

Old stemchart: one fixed tempo for the whole song, doubled when under 100 BPM ("rock charts count the faster
pulse"), and every bar 4/4. On the stems of 22 official songs (decoded with reaperpack.js) against their BEAT track:
beats F1 0.61, right tempo on 7/22.

New `scripts/beats.py`, used by stemchart.py:
- Onset strength: drums (kick 30-120 Hz, snare body 150 Hz-1 kHz minus the kick's share, hi-hats), bass, guitar and
  the backing track (fill: carries intros without drums, e.g. Bring Me to Life's piano). The kick leads (snare 0.5x):
  in ska and country two-beat songs the off-beat snare and guitar chops otherwise pull the beats onto the "and".
  The summed curve is capped at 6x its 95th percentile: AI-separated stems are gated to near silence between hits,
  so every hit is a huge jump (Miracle Man peaks 79 vs official 4-10) and the beats followed syncopated accents
  (a beat lost every two bars, covered by false 3/4 bars).
- Snare: the 1.5-5 kHz "crack" is useless (hi-hats and cymbals fill it on every beat); the body band minus the kick
  tells beats 2/4 from 1/3 in 19 of 22 songs (not Monkey Wrench, Sin Wagon, Funk #49).
- Beat level: the strongest autocorrelation peaks and their halves and doubles (3/2 and 2/3 candidates did more harm
  than good) are each tracked; the choice = backbeat alternation (lag-1 anti-correlation of snare - kick per beat)
  + 0.25 nearness to 120 BPM + fit (mean onset strength on the beats, relative to the best candidate: its scale
  depends on the stems). A candidate's tempo is where its tracking ends up (Miracle Man's 112 start ended at 140).
- Beats: dynamic programming (Ellis 2007) with the beat length following a local tempo path (8 s windows,
  Viterbi, +-25 %), always linked so quiet stretches keep the beat. Then "on the kick": when the kick is > 2x
  stronger halfway between the beats than on them, every beat moves by half (Just a Girl 3.4x, Sin Wagon 5.8x;
  correct songs <= 1.4x).
- Bars: dynamic programming over bar lengths 2-7 (4 free; 3 costs 1.5, 6 costs 2, 2 and 5 cost 2.5, 7 costs 3; a
  change 1.5); a bar start scores kick, crash, bass attack and the harmony change over 2 beats; a 4-beat bar also
  scores its backbeat. Remaining errors are mostly bars starting on beat 3 (kick heavier on 3 in half-time feels),
  which matters little in game (beats 1 and 3 have nearly the same weight for the lower difficulties).
Result on the 22 songs: beats F1 0.88, right tempo 17/22, downbeats F1 0.60 (Crushcrushcrush 1.00, Hysteria 0.93,
Still Alive 0.99, Bring Me to Life 0.99). Wrong: Just a Girl (x2), Sin Wagon and Wake Up Dead (2/3), Afterlife and
Love Spreads (partly half a beat off): ska, country, funk and shuffle feels whose kick/snare pattern reads two ways.
User songs (AI stems) all at their chart's tempo: Push It 150, Handlebars 70.6, S!CK 146, Beautifully 105,
Miracle Man 140.

stemchart.py writes it into the MIDI: beat times smoothed (line through 5 beats), one tempo for as many whole bars as
fit it within 15 ms (Miracle Man: 13 tempo changes, steady 140 for its first 104 beats), a time signature change
where the bar length changes; tick 0 = the first bar start after 0.5 s. Notes are looked for on 16ths, or 32nds under
100 BPM (official Toxicity at 79 BPM has bass notes 95 ms apart), and their pitch is read 45 ms after the grid point
(the grid sits ~6 ms before the official notes; reading at 30 ms caught the pick attack and lost notes: Hysteria bass
F1 0.80 -> 0.90). autochart.py --tempo-map keeps the source's tempo and time signature changes after the lead-in (BEAT
track and overdrive bars follow the time signatures; vocals on 32nds when a 16th is over 150 ms). mid2rbu and
beatmatch.js keep them: the built Miracle Man chart read back has the same 69 tempo events and 9 time signatures.
Whole chain vs official Expert (onset F1, drums / bass / guitar / vocals), old -> new: Wonderwall .89/.67/.84/.48 ->
.93/.81/.86/.50; Hysteria .90/.88/.82/.28 -> .90/.90/.84/.25; Toxicity .61/.43/.64/.59 -> .65/.43/.67/.56;
Crushcrushcrush unchanged (steady 137). Just a Girl got worse (now x2: bass .74 -> .53).

## 41. Drums from the stems: which hits, which lanes (2026-12-08)

Goal (user): the drums keep the rhythm with the bass, mostly kick and snare; complex phrases are fun when short and
in specific places. Measured against the 22 official songs' stems and their Expert charts (scratchpad test bench:
detection + autochart + reduce, scored per gem within 60 ms), plus 57 official Expert charts for style.

How the official Expert drum charts look (per-song medians): 2.1 gems/beat; a kick on 31 % of the gems, the snare lane
27 %, the cymbal lanes 0/2 on 28/40 %; chords 25 %; 79 % of the gems on 8ths; 57 % of the snare-lane gems on beats,
30 % of the kick gems on beats 1/3. Lanes follow the thumbs: a cymbal with a kick is on lane 0 (75-82 %), with a snare
on lane 2 (93-100 %); a cymbal alone on a beat is lane 2 (~50 %) or both cymbal lanes (31-36 %, a crash accent);
inside fast runs consecutive gems change lane 91 % of the time (1<->2, 0<->2). Fills (5+ gems a 16th apart): ~1.2 per
8 bars, median 6 gems, the longest ~3.5 beats, half of them end at the end of a bar. 15 % of the gaps are under
120 ms (89 % of the songs have some), 1 % under 80 ms.

What the charters keep, by what the stem plays there (detected hits -> official gems): a kick on beats 1/3 -> mostly
a cymbal (40 %) or kick+cymbal (26 %); a weak kick on an off-beat 8th -> cymbal 41 %, nothing 31 %, kick 18 %; a kick
between the 8ths -> nothing 81-91 %; snare + hi-hat on a beat -> snare alone 46 %, kick+snare 24 %. The drummer plays
the kick far more often than the chart shows it (spectra under official hi-hat-only gems have kick energy): the
charters keep the time layer (hi-hat/cymbal), the backbeat snare and only the kicks that matter.

Old autochart: 73 % of the gems had a kick (official 28 %), lane 2 6 % (official 38 %); the snare's own low end set
off the kick detector and then suppressed the snare (official snares charted as snares: 35 %). Low-band flux
flickered between hits (bins 60 dB under the band's top counted), so 16th/32nd kicks appeared everywhere.

New (scripts/drumhits.py + autochart.onsets_from_drums, FINDINGS-tuned):
- Detection: flux peaks (20 ms rise of the log spectrum, floor 30 dB under the band's 99th percentile) in kick
  40-140 Hz, snare body 180-1300 Hz and cymbals 5-16 kHz, each scaled by the 90th percentile of its own peaks; snapped
  to the grid within 45 ms. Snare = body >= kick and >= 0.7 x cymbals (1.0 lost real snares under the loud hi-hats of
  Fadr stems); kick = low end leads; strong kick >= 1.0; maybe-kick = low end >= 0.7 x body (a kick under a crash).
  Snare vs kick on official single-role gems: 77 % right with one fixed rule; a per-song learned mix of 9 cues gave
  80 %, not worth it. Tom pitch (centroid below the snare's) is real but too weak to place fills on tom lanes.
- Policy (onsets_from_drums): the rules in the paragraphs above, plus fills: between the 8ths only strong kicks and
  snares (>= 1.0 / 0.8), except in a fill = the last 2 beats of a bar with >= 1.5x the rest of the bar's hits between
  the 8ths, per beat (without that test a steady 16th shaker made every bar half "fill": Losing My Religion 0.97 ->
  0.74; with it 0.95); fast snare runs alternate lanes 1/2. Expert drums may be 90 ms apart (reduce.py EXPERT_GAP;
  mid2rbu's 120 ms pruner is now off for autochart's charts, which space every part).
- Result, 22 official songs, whole chain (stemchart -> autochart -> compare, Expert drums), old -> new: onset F1
  0.862 -> 0.879; per lane role F1 snare 0.43 -> 0.64, cymbals 0.32 -> 0.58, kick 0.37 -> 0.33 (the old charts put a
  kick on 73 % of the gems and caught kicks by volume); lanes 0/1/2/3 30/36/25/36 % (official 29/28/38/28), chords
  26 % (22); fills 1.4 per 8 bars (1.2), 49 % ending a bar (52 %), longest median 2 beats (3.5). Biggest gains: The
  Kill .57 -> .73, Toxicity .65 -> .81. Bass/guitar/vocals unchanged. Worst left: Wake Up Dead .69, The Kill .73
  (tempo detection, §40).
- AI stems (Fadr; no ground truth except the user's edited charts, which started from the old automatic drums):
  Beautifully, S!CK, Miracle Man, Roman Holiday: kicks on beats 1/3 19-38 % -> 42-73 %, snares on beats 69-89 %
  (official median 57 %), kick share 64-80 % -> 19-29 %. Push It (GM MIDI): same gems, cymbal lane 0 8 -> 32 % and
  chords 8 -> 31 % (kick+cymbal), as the official charts.

## 42. Triplet feel and the 2/3 tempo error (2026-12-08)

User report: The Kill is in 6/8; Wake Up Dead is 4/4 with a section that alternates with 2/4. Both were the worst
automatic drum charts left after §41.
- Official charts, Expert gems of the 22 songs on a beat split in 6: The Kill and Toxicity have 55-65 % of their
  drum/bass/guitar gems on the thirds of the beat (not on its 16ths); Casey Jones, Still Alive and Flathead 8-11 %
  (triplet fills); the other 17 about none. The Kill is written 6/8 at 91.5 BPM (quarter notes): a beat every dotted
  quarter (720 ticks), and the game's beat map has a beat every 720 ticks with a downbeat every 4 (12/8 as heard).
  Toxicity is written 4/4 at 79 with sextuplets. Wake Up Dead: 4/4 at ~164 (137 tempo changes) with
  3/4 3/4 3/4 3/4 2/4 runs.
- stemchart only split a beat in 4 (8 when slow): triplets landed up to ~40 ms off on the nearest 32nd.
- Drum hits (kick + snare + hi-hat onsets) on the beat's thirds over those on its quarters (beats.py feel()): 0.1-1.7
  on the official songs with a straight feel (Flathead 1.74 the highest) and every AI song (0.12-0.63); The Kill 10,
  Toxicity 8.2; and also Sin Wagon 20 and Wake Up Dead 2.8, whose beat was found 1.5x too long (97 vs 144 and 113
  vs 164 BPM): the real 8ths fall on the thirds of such a beat. Telling them apart: the snare on the beat over the
  snare on its thirds is 3.2-3.7 when the beat really splits in 3, 1.1-1.8 when the beat is 1.5 real beats (the
  backbeat test of §40 does not: Sin Wagon scores +0.87 at the wrong level, -0.16 at the right one).
- beats.py: thirds >= 2.3 and snare on the beat >= 2.5 -> split 3; thirds >= 2.3 otherwise -> tracked again with
  the beat length x 2/3 (unless the user gave a --bpm). stemchart writes a split-3 song with a dotted-quarter beat
  (720 ticks; tempo = quarter notes, 1.5x the beats), bars of 3 x beats / 8 (12/8 for 4 beats), and looks for notes
  on 6 per beat (3 when a beat is under 0.45 s). reduce.Timing: in 6/8, 9/8, 12/8... the beat is 720 ticks, its
  8ths (240) count as 8ths (strength 2), the 120-tick steps as 16ths. autochart's fills and BEAT track count those
  beats; countin.py clicks on them; mksong passes the MIDI's quarter-note tempo for such songs.
- Whole chain vs official Expert (onset F1, drums / bass / guitar), without -> with: The Kill .73/.33/.52 ->
  .85/.59/.87, Toxicity .81/.43/.67 -> .87/.47/.73, Sin Wagon .80/.82/.66 -> .92/.80/.64, Wake Up Dead
  .69/.58/.68 -> .84/.76/.68; vocals unchanged. Beats F1: Sin Wagon .39 -> .94, Wake Up Dead .54 -> .83 (bar starts
  .02 -> .82), The Kill .99 -> .98. The other 18 songs and the AI songs: the same grid and the same chart. Mean over
  the 22 songs, Expert drums: 0.879 -> 0.899.
- Built through mksong/mid2rbu/beatmatch (scratch, The Kill's stems): 12/8 kept, beat map a beat every 720 ticks
  with a downbeat every 4 like the official chart, verify OK, count-in at the dotted-quarter tempo.
- Left: The Kill's bars start 2 beats late (half a bar; §40's beat-3 ambiguity). The snare lane matches less in the
  two triplet songs (The Kill .62 -> .51, Toxicity .85 -> .75): the lane rules (§41) were tuned on straight songs.
  Triplets inside a straight song (fills) still land on the nearest 16th/32nd.

## 43. Drums: kick and snare first, and the official lane layout (2026-12-09)

User, after playing the official The Kill against the automatic one: the official chart never skips a kick or a
snare (that is what makes the player feel the rhythm); cymbals are used but often skipped, so the lanes don't fill
with gems at the same moment. The automatic chart felt like every cymbal had a gem: busy and tiring. Each song's
drum chart is laid out differently, but kick and snare always stay present.
- Measured on the 22 official songs (hits found in the drum stem by drumhits.py, an official Expert gem within
  50 ms, any lane): strong snares 99 %, strong kicks 99 %, crashes alone 94 %, hi-hat/ride alone 69 %, weaker
  kicks/snares 56-68 % (partly detector noise). With the §42 grids the automatic charts were already at 98-99 % for
  strong kicks and snares; the busy feel was the chords and the lanes.
- Chords: a strong kick + hi-hat on an 8th or a beat was a 2-gem chord in 100 % of our charts; officially 27-44 %.
  Two styles: lean songs (chord share < 20 %: The Kill 5 %, Feed the Tree, Wonderwall, Funk #49, Just a Girl, Love
  Spreads, Monkey Wrench) chord a kick + hi-hat 5-15 % (30 % on the bar's first beat) and a kick + crash on beat 1
  61 %; busy songs (Still Alive, Casey Jones, You're No Rock n' Roll Fun...) 40-70 % on beats.
- Lanes: §41 read lane 3 as the kick. It is not: per hit, the official charts put a strong kick on lane 2 in 15 of
  22 songs (The Kill 96 %), the snare on lane 1, a hi-hat alone on lane 0 (lane 3 in Toxicity, Wonderwall, Casey
  Jones, You're No Rock n' Roll Fun), crashes on 3. Exceptions: kick on 3 (Feed the Tree, Funk #49, Afterlife), on 0
  (Under the Bridge). Chords take one lane per thumb (lanes 0-1 left, 2-3 right): snare + cymbal 1+3 (1176), kick +
  cymbal 0+3 / 0+2 (748 / 708), never 0+1, 2+3 rare (146). Medium/Easy keep the two middle lanes (reduce.py), so
  Easy now plays kick and snare.
- autochart.onsets_from_drums: hi-hat/ride 0, snare 1, kick 2, crash 3; kick and snare always their own gem; a
  cymbal joins them only for a crash on a beat (snare) or on the bar's first/middle beat (kick), or any cymbal on
  the bar's first beat (chord: kick + 0, snare + 3); cymbals alone on 0 (0 and 3 in turn when faster than 8ths); a
  weak kick off the beat keeps its time on the hi-hat lane (charting it as a kick raised the kick share of S!CK to
  52 % with fewer kicks on beats 1/3: AI-separated kicks there are often snare spill).
- Bench (22 songs, Expert drums vs official, per-lane F1 = a gem with that lane within 50 ms): onset F1 0.896
  either way; per-lane F1 lanes 0/1/2/3 .36/.63/.16/.33 -> .37/.63/.55/.11 (mean .369 -> .414); chords 26 % -> 13 %
  (official mean 22 %, lean songs 4-10 %); lane shares 31/35/26/35 % -> 32/35/39/7 % (official 29/28/38/28: lane 3
  is the hi-hat lane in a third of the songs). Strong kicks/snares with a gem: 99 / 98 % (official 99 / 99). Chords
  also on the bar's middle beat: mean lane F1 .434 but 19 % chords; left out (the user asked for fewer).
- AI songs: kick share 20-34 % (before 19-29 %), chords 10-16 % (20-26 %), snares unchanged.
- Snare rolls: The Kill's triplet snare run (every third of a beat, at 38.5 s in the test song; the user added it
  back by hand) was cut to every other note: between the 8ths only fills keep weak hits, and fills must end a bar,
  while The Kill's bars are found half a bar late (§40). Letting either half of a 4-beat bar be a fill brought
  Losing My Religion's shaker back (.95 -> .91). Instead a roll = 4 or more snares a 16th (120 ticks) apart with no
  snare between the 8ths in the beat before and after: kept whole, alternating lanes 1/2 (official consecutive
  single gems next to a snare-lane gem repeat the lane only 0-4 % of the time at any gap under 250 ms; The Kill's
  one-lane run is the exception). Bench: onset F1 0.896 -> 0.897, no song worse.

## 44. Drum style by genre (2026-12-16)

User: the automatic drums are coherent and fun, but generic; the official charts were made by hand by different
people, and that variety is part of the fun. Build each song's drums from what the official charts of its genre do.
- The official setlist, from the game's own song list (newest DLC JB: 112 records = 41 disc songs + 57 DLC + 14
  tutorial lessons; the fandom wiki page answered HTTP 402). Genres as the game labels them (Expert drums, medians;
  "16ths" = gems between the 8ths, "fast" = gaps under 130 ms):

  | genre | songs (disc/DLC) | gems/s | chords | 16ths | fast | BPM |
  |---|---|---|---|---|---|---|
  | Alternative | 24 (8/16) | 4.5 | 21 % | 19 % | 4 % | 124 |
  | Metal | 13 (5/8) | 5.3 | 21 % | 21 % | 11 % | 138 |
  | Rock | 12 (7/5) | 4.7 | 12 % | 20 % | 14 % | 129 |
  | Pop-Rock | 10 (5/5) | 4.5 | 19 % | 12 % | 6 % | 126 |
  | Classic Rock | 9 (2/7) | 4.4 | 33 % | 17 % | 20 % | 118 |
  | Punk | 8 (4/4) | 5.2 | 20 % | 7 % | 10 % | 164 |
  | Prog | 6 (3/3) | 4.3 | 24 % | 17 % | 25 % | 130 |
  | Grunge | 5 (4/1) | 4.3 | 22 % | 41 % | 4 % | 103 |
  | Nu-Metal | 5 (1/4) | 5.0 | 17 % | 45 % | 10 % | 94 |
  | Emo | 2 (1/1) | 4.9 | 6 % | 43 % | 5 % | 101 |
  | Blues, Country, Indie Rock, Southern Rock | 1 each | | | | | |
  | Fusion, Glam, Jazz, Novelty, Urban | 0 | | | | | |

- Tempo explains much of it: per beat (the time signature's beat), the gems per beat and the share between the 8ths
  fall with log2 BPM (R^2 0.57 and 0.30 over the 98 songs; slow songs chart 16ths), chords don't (R^2 0.00). Genre
  shifts that line (median residual of its songs): Nu-Metal +0.39 gems/beat and +9 points between the 8ths, Metal
  +0.25 / +6, Punk +0.16 / +3, Pop-Rock -0.22 / -9, Prog -0.14, Alternative -0.12, Classic Rock -0.11 gems/beat;
  chords Classic Rock +12 points, Rock -9. Within a genre songs still spread widely (median distance to the line:
  0.33 gems/beat, 8 points between the 8ths, 11 points of chords): that is the charter, and what the drummer plays.
- scripts/drumstyle.py: target(genre, bpm) = the tempo line + the genre's offset (genres with 5+ songs); the
  others borrow: Glam, Southern Rock, Blues, Country -> Classic Rock; Indie Rock, Emo -> Alternative; Fusion, Jazz
  -> Prog; Novelty, Urban -> Pop-Rock (approved by the user; Emo, 2 songs, added the same way).
- autochart.onsets_from_drums(genre, bpm) (mksong passes song.json "genre"; the build log prints the style):
  the core chart as in §43 (kick and snare always), then styled(): hits left out between the 8ths come back up to
  the target share (snares, then kicks, then hi-hats; the 16th before a beat first) unless they are a steady layer
  (the same spot in >= 30 % of the beats: a shaker or 16th hi-hat; without that test Losing My Religion's shaker came
  back, .95 -> .84); cymbals join kicks and snares up to the target chord share (strongest beats first) or leave them
  (weakest first; a crash on beat 1 or 3 stays). Gems per beat is not steered: thinning hi-hats to the line cost
  The Kill .85 -> .78 and Toxicity .86 -> .82 (their official charts are much denser than their tempo suggests).
- Bench (22 official songs, stems -> Expert drums vs official): onset F1 .897 -> .903, per-lane F1 .414 -> .437;
  distance of each chart's style to its own official chart: chords .135 -> .114, between the 8ths .095 -> .087,
  gems per beat .39 -> .34, fast .154 -> .128; no song worse by more than .015, 5 better (Afterlife .87 -> .93,
  Flathead .80 -> .86). The same song charted under each style: chords 12-13 % (Rock) to 33-36 % (Classic Rock);
  between the 8ths and density move little, because only hits the drums really play are added.
- Genre explains a modest part of how official charts differ; most of it is each charter's habits (lane layout:
  hi-hat on lane 0 or 3, kick on 2 or 3; chord placement; fills), which the genre alone cannot predict.

## 45. Guitar style by genre (2026-12-16)

User, after the drum styles (§44): "definitely better ... let's do the same with the guitar".
- The 98 official Expert guitar charts by genre (medians; gems per beat, chords, between the 8ths, held, lane
  changes of 2+ lanes between single gems): Alternative 1.80 / 26 % / 17 % / 5 % / 44 %; Metal 1.91 / 12 % / 34 % /
  3 % / 55 %; Rock 1.89 / 11 % / 19 % / 6 % / 42 %; Pop-Rock 1.65 / 26 % / 15 % / 7 % / 50 %; Classic Rock 1.84 / 27 %
  / 23 % / 10 % / 42 %; Punk 1.65 / 18 % / 4 % / 4 % / 46 %; Prog 1.62 / 17 % / 13 % / 9 % / 41 %; Grunge 1.78 / 19 % /
  35 % / 12 % / 46 %; Nu-Metal 2.53 / 13 % / 50 % / 3 % / 53 %; all 1.84 / 19 % / 24 % / 5 % / 47 %. Tempo again sets
  the density (gems per beat R^2 0.37, between the 8ths 0.34 with log2 BPM); chords, held notes and lane jumps don't
  depend on it.
- scripts/guitarstyle.py: target(genre, bpm) as drumstyle (tempo line + genre offset, same fallbacks): gems per beat,
  between the 8ths, chords, held.
- Tried on the 22-song bench (stems -> autochart guitar -> Expert vs official; onset F1 / per-lane F1 / mean distance
  of each chart's style to its own official chart):
  before .766 / .259 / chords .216, held .061, 2+ lane jumps .174, same lane .157.
  Chord share = the style's target (filled with the strongest single notes when the stem shows too few power chords):
  chords .216 -> .189, per-lane .263; as a cap only: .183 / .258.
  Thinning to the style's gems per beat (singles between the 8ths first): onset F1 .766 -> .720, worse on every
  measure (as for drums, §44: a song's own density matters more than its genre's line) - left out.
  Held share = the style's (notes of half a beat or more with room after them, longest first; the old rule needed a
  beat, so stem transcriptions held almost nothing): held .061 -> .041.
  Lane steps (guitar only): a melody step of a semitone 1 lane, up to a fourth 2, beyond 3 (was: a tone / a fifth):
  2+ lane jumps 35 % -> 41 % (official 46 %), error .173 -> .140, same lane .146 -> .138; per-lane F1 .263 -> .262.
  Final: onset F1 .766 (the style chooses lanes, chords and lengths, not which notes), per-lane .259 -> .262, chords
  .216 -> .189, held .061 -> .041, jumps .174 -> .140, same lane .157 -> .138. Bass and drums unchanged.
- mksong passes "genre" (as for drums); the build log prints "guitar style: ...". song.json "autochart.chords" still
  sets the chord share by hand.

## 46. Bass style by genre (2026-12-16)

User, after the guitar styles (§45; all songs feel right except The Kill test, whose guitar feels more complicated
than it sounds, left as it is): the same for the bass.
- The 98 official Expert bass charts by genre (medians; gems per beat, between the 8ths, held, repeated lanes, 2+ lane
  changes): Alternative 1.69 / 11 % / 4 % / 29 % / 35 %; Metal 1.96 / 31 % / 2 % / 14 % / 51 %; Rock 1.75 / 2 % / 7 % /
  34 % / 31 %; Pop-Rock 1.74 / 8 % / 3 % / 31 % / 40 %; Classic Rock 1.40 / 8 % / 12 % / 28 % / 25 %; Punk 1.53 / 0 % /
  6 % / 16 % / 45 %; Prog 1.51 / 6 % / 9 % / 16 % / 31 %; Grunge 1.97 / 31 % / 13 % / 31 % / 32 %; Nu-Metal 2.02 /
  45 % / 5 % / 25 % / 35 %. No chords in any genre. Held, repeats and jumps don't depend on tempo (R^2 <= 0.03).
- Bench (22 songs, bass): before onset F1 .738, per-lane .225; style distance held .092, repeats .137, jumps .115.
  How autochart's knobs move the bass: a repeated note keeping its lane once / twice / three times before bouncing ->
  19 / 29 / 36 % repeats; steps of a tone / a fifth -> 30 % jumps of 2+ lanes, a semitone / a fourth -> 40 %.
  Repeats by genre (Rock 3x, Alternative/Pop/Classic/Grunge/Nu-Metal 2x, Metal/Punk/Prog 1x): repeats distance .137
  -> .125 but per-lane .225 -> .219 (Monkey Wrench .34 -> .28, Losing My Religion, Bring Me to Life, Toxicity worse;
  their official bass bounces whatever the genre) - left out. Lane steps by genre (a semitone / a fourth for Metal,
  Punk, Pop-Rock) and the held share as for guitar (§45): per-lane .225 -> .228, held .092 -> .088, jumps .115 ->
  .120, repeats .137 -> .138; onset F1 unchanged. Kept: scripts/bassstyle.py.
- The genre explains little of how official bass charts differ (held notes run from 0 to 60 % within Alternative
  alone); most of it is per song.

## 47. Bass without holes (2026-12-16)

User, after playing the bass styles (§46): parts of the charts have no bass notes while the bass still plays (The
Kill test many, Roman Holiday and Miracle Man some); bass almost never stops, it is a fundamental piece of the
rhythm: fill those gaps, even if the bass looks like a wall of notes.
- The Kill on the bench: 28 stretches of >= 1 s without an automatic bass gem hold 23 % of the official bass gems,
  with the bass stem sounding 92 % of that time. The holes were in the transcription: stemchart.pitched_notes dropped
  every grid point whose pitch YIN could not read, and The Kill's low, distorted bass (around B1) often has none
  (33-35 s: attacks 13-24 against a threshold of 8, pitch found at 4 of 14 points).
- stemchart.pitched_notes(fill=True), bass only: a point without a YIN pitch takes the harmonic estimate (f0_of, as
  for guitar), else the nearest pitch read in the same stretch of sound; and once a beat passes without a note while
  the bass sounds, attacks down to FILL_REL x the threshold count.
- Bench (the 22 songs' bass stems transcribed again on the same grids, then autochart's bass; onset F1 / per-lane F1
  / official gems inside our >= 1 s gaps): before .754 / .230 / 3.7 %; pitch fallback only .819 / .238 / 0 %; plus
  softer attacks at 0.7 x .815 / .236 / 0 %; at 0.5 x .813 / .236 / 0 %. The Kill .59 -> .93, Toxicity .51 -> .81,
  You're No Rock n' Roll Fun .56 -> .79, Constant Motion .72 -> .87; denser than official where the bass sustains:
  Crushcrushcrush .95 -> .87, Losing My Religion .73 -> .65, Wonderwall .82 -> .77.
- The user's songs (bass stem sounding, >= 1 s without a transcribed note): with the pitch fallback Roman Holiday and
  The Kill test have none; Miracle Man keeps 3 (34.1, 41.2, 88.9 s, 1.2-1.5 s) that only the softer attacks fill
  (0.7 fills them all). Kept: fallback + 0.7.

## 48. Each MIDI part in sync with its own stem (2026-12-16)

User: Push It (charted from a MIDI) is the most solid song, but its notes seem a little behind the music.
- align.js places the whole MIDI by its drums (Push It: 10.583 s, 150.15 BPM; the four quarters of the song agree
  within 2 ms, end error 4 ms). Measured on the built chart against each stem's attacks (attacks.py, the editor's
  snap-to-attacks): median distance to the nearest attack drums -1 ms, bass -11 ms, guitar -10 ms, vocals -20 ms
  (negative: the gem comes after the attack). The transcription's drums are on time; its other parts are late.
- scripts/partsync.py, run by mksong for plain MIDIs after the alignment: per part (bass, guitar, vocals), the MIDI's
  note starts against the stem's attacks; the shift within +-45 ms that puts the most notes within 25 ms of an
  attack (refined to their median distance), kept when it is >= 5 ms and matches >= 3 points more notes than no
  shift; else, when the median distance points the same way in each quarter of the song (within 15 ms), that median;
  else nothing. autochart.py --shift PART:SECONDS moves that part's source notes. song.json "autochart.partSync":
  false turns it off.
- Push It: bass -16 ms (notes on an attack 51 -> 62 %), vocals -30 ms (41 -> 58 %; quarters -28 / -18 / -33 / -26),
  guitar not moved (best -13 ms gains 2 points and the quarters disagree: +1 / +1 / -15 / -2 ms). Built chart
  against the stems afterwards: bass -11 -> -3 ms, vocals -20 -> -1 ms, drums -1, guitar -10 ms.

## 49. Vocals: more syllables, where they are sung, held by genre (2026-12-16)

User, after the bass fix (§47, "great, no gaps anymore"): continue with the vocals.
- The 98 official Expert vocal charts by genre (medians; gems/s, held, chords): Alternative 1.69 / 24 % / 4 %; Metal
  1.50 / 24 % / 2 %; Rock 1.92 / 14 % / 0 %; Pop-Rock 2.10 / 19 % / 2 %; Classic Rock 1.68 / 19 % / 16 %; Punk 2.37 /
  15 % / 9 %; Prog 1.42 / 24 % / 2 %; Grunge 1.40 / 30 % / 12 %; Nu-Metal 1.90 / 27 % / 21 %; all 1.75 / 22 % / 5 %.
  Official vocal gems sit on the sung syllable, not on a grid: 79 % on no regular subdivision (3 % on 16ths; median
  19 ticks from the nearest 16th).
- Bench (vocalchart.js on the 22 official vocal stems -> autochart's vocal path -> Expert vs official): onset F1
  .498, per-lane .185, 1.07 gems/s (official 1.75); every song's held share at the 30 % cap. Syllables found vs the
  official gems (50 ms): precision .61, recall .46; 75-99 % of the missed gems lie inside sung stretches: legato
  syllables whose level never dips, so the 6 dB level-rise test never fires.
- Syllable detection, prototyped on the bench (precision / recall / F1): level rise >= 6 dB (as before) .61 / .46 /
  .523; >= 4 dB .51 / .59 / .544; spectral change 150 Hz-8 kHz (log-spectrum rise, peak >= 1.5 x its 90th
  percentile) .59 / .52 / .551; pitch change >= 1 semitone .47 / .53 / .501. Our onsets come 8-13 ms before the
  official gem (median; it sits on the vowel): +20 ms .63 / .48 / .548 and, with spectral change, .62 / .54 / .581.
  Level rise or spectral change >= 1.25 x, frames within 18 dB of the loud level, +20 ms: .62 / .63 / .623.
- scripts/vocalchart.py (replaces vocalchart.js, same output and the same breath/background filters and pitch-ranked
  lanes; YIN pitch per frame): that detector. autochart places each syllable on its own tick (snapping to 16ths cost
  .596 -> .550). Full vocal path: onset F1 .498 -> .596, per-lane .185 -> .229, gems/s 1.07 -> 1.44.
- scripts/vocalstyle.py: the held share of the song's genre (Rock .14, Punk .15, Pop-Rock and Classic Rock .19,
  Alternative/Metal/Prog .24, Nu-Metal .27, Grunge .30; all .22) through autochart's held_notes (as guitar/bass):
  held distance to each song's official .092 -> .063 (the all-songs median would give .065).
- Not steered: gems per second (ours still lower than official), lane moves (distance .088 / .097), vocal chords
  (official 0-21 % by genre; the transcription gives one note per syllable).

## 50. Chart builders, and an octave bug in the bass and guitar pitches (2026-12-16)

The charting is split into one module per part (`scripts/charters/`, RBU_CUSTOM_SONGS §3 "Chart builders"). The
standard modules are the 0.7.0 code moved as it was: on the 22 official songs' stems, stemchart's MIDI, the vocal
syllables and autochart's chart are byte for byte the same before and after the split. Vocals also get Classic
(vocalchart.js, syllables on 16ths, the usual held rule): The Kill 215 Expert vocal gems, all on the 16th grid;
Standard 284, 4 on it.

Bug found on the way: `stemchart.fold` (octave errors) moves each note by octaves toward the median of the last 8
notes it already moved, so a run of too-low readings dragged the median, and every note after it, further down: on
Hysteria's fuzz bass below MIDI note 0, and stemchart crashed (mido: data byte must be in range 0..127). Most songs
had a shorter slide: Afterlife's bass sat at MIDI 22 (29 Hz), below the 35 Hz the bass is looked for in, where it
should be 34. Fix: a fold never takes a note out of the part's own pitch range (bass 35-300 Hz, guitar 70-700 Hz).
Note times don't change; pitches (so lanes) do. On the 15 songs both runs finished, Expert bass lane F1 vs the
official charts .222 -> .230 (8 songs up, Bring Me to Life .210 -> .200); guitar unchanged (.261).

## 51. Judging lanes without the official layout (2026-12-18)

User: in Rock Band Unplugged a lane is not tied to an instrument piece (as in the plastic-instrument games); the
charters take creative freedom per song, e.g. a steady stream of one lane for the kick in one song and another lane
in the next. So "the same lane as the official gem" (the per-lane F1 used since §41) is the wrong yardstick: a good
chart with another layout scores near zero on those gems (§43 already found the kick on lane 2 in 15 of 22 songs, on
3 or 0 in the rest).
- scripts/chartbench.py (build + score, RBU_CUSTOM_SONGS §3 "Chart builders"). Drums **layout**: per song, the lane F1
  after the renaming of our 4 lanes (of 24) that fits the official chart best. Guitar, bass, vocals **moves**: for
  two official gems in a row that both have one of ours within 50 ms, the direction (up / down / same lane, chords
  by their middle lane) agrees; **chance** = the agreement if the directions were picked at random in our and the
  official shares.
- Standard builders on the 22 official songs (the 0.7.0 charts with the §50 fix; same numbers as the old bench for
  timing and same lane): drums timing .903, layout .489 (same lane .437; 11 songs keep our order, Feed the Tree and
  Under the Bridge .17/.20 -> .56/.46 renamed); guitar timing .766, moves .405 vs chance .361 (same lane .262); bass
  .800, moves .487 vs .346 (.236); vocals .596, moves .459 vs .334 (.229).
- So guitar lane moves are barely better than random against the official charts, bass and vocals clearly better. The
  guitar's lanes are the first thing to work on (plan in RBU_CUSTOM_SONGS §9).
- chartbench build reproduces the earlier charts byte for byte (The Kill, Just a Girl); Classic vocals on those two:
  timing .538 -> .519, moves .424 -> .398.

## 52. Bass lanes planned over each phrase; why guitar lanes don't follow (2026-12-18)

Step 1 of the chart builders plan (RBU_CUSTOM_SONGS §9). Measured with chartbench (§51) on the 22 official songs.
- Do the official moves follow our transcribed pitch? For two official gems in a row that both have a transcribed
  note within 50 ms (up / down / same, official lanes vs our pitch): bass .585 (chance .328), guitar .425 (chance
  .342). So the official bass charts follow the melody and our bass pitch reads it; the guitar transcription (lowest
  pitch of a distorted, chordy part) says little about where the official guitar goes. Our standard lanes then lose
  part of it: bass .474, guitar .406 against the official charts.
- Where the bass loses it: when our pitch moves, our lanes go the other way 13 % of the time (guitar 11 %) and stay
  6 % (11 %). The standard rule picks each lane from the last one; at the highway's edge a step up from the right
  lane has no room and turns back. (autochart.spread_hands, shared by every builder, also turns some fast one-thumb
  trills, e.g. 1-0-1-0 -> 1-2-1-2.)
- Tried: lanes learned from the official charts (counts of the official lane move after each pitch step, by lane and
  gems already on it; the most likely path, Viterbi; learned on one half of the songs, scored on the other). The most
  likely path stays: guitar repeats .13 official -> .61-.99, bass .28 -> .38-.48, and moves got worse (guitar .405 ->
  .297-.345) or only better by staying (bass .487 -> .516 without the run memory) - dropped: flatter charts.
- Kept: charters/moves.py plans the standard rules over the whole song (cheapest path: the other way 10, no move 4,
  each lane off the step's size 1; the first repeat stays, later ones change thumb; a phrase starts near the
  standard's start; 0.01 for any lane not the standard's). No numbers learned from the official charts.
  Bass: moves .487 -> .524 (20 songs up; Still Alive .73 -> .71 and Toxicity .35 -> .33 down), same lane
  .236 -> .265, style distance the same (repeats .157 -> .153, jumps .130 -> .133), timing unchanged. Guitar: .405 ->
  .406, The Kill .47 -> .42 and Monkey Wrench .46 -> .40 - not kept. Builder: charters/bass_planned.py ("Planned").

## 53. Repeated sections charted the same (2026-12-23)

Official charts give a part that comes back the same gems every time. Measured on the 22 official songs, cutting both
charts into the official bars (by time) and calling a bar's pattern its gems' places (1/48 of the bar) and lanes
(`work/step2/repeat.py`, not in the repo): bars with >= 3 gems that have a twin elsewhere in the song are drums .66,
guitar .66, bass .76, vocals .10 of the official bars; ours (0.7.2, Planned bass) .23, .01, .06, .01. Where the
official chart repeats a bar, ours repeated it .08 (drums), .00 (guitar), .02 (bass) of the time. On our own bars the
rhythm alone repeats often (drums .71, guitar .57, bass .57): the lanes are what differ, since each pass is charted on
its own (the melody-following lanes depend on what came before).

`charters/repeats.py` groups bars of the same length whose heard notes nearly match, and gives each bar of a group the
gems of the pass closest to the others. What counts as the same, tried on the bench (repeats, then score):
- Notes as (16th, pitch class) sets, shared/all >= .75: drums .48, guitar .04, bass .19 twins - guitar and bass
  transcription is too noisy for exact sets. At .6 drums reach .65 (official .66) with .081 of the official
  *different* pairs made the same; at .45, .74 but .187 made the same. Drums: .6 kept.
- Rhythm (>= .6) + pitch-class mix (cosine >= .9): guitar .36, bass .50 twins, but bass moves .524 -> .513 (8 songs
  clearly worse; looser .5/.85: 14). The mix ignores order: a line going up and the same notes going down matched.
- Rhythm (>= .6) + the lowest note's pitch class matching in >= .8 of the shared 16ths: guitar .13, bass .35 twins,
  official-different pairs made the same .001/.009. Kept. Bench vs 0.7.2: drums timing .903 -> .897, layout .489 ->
  .487 (Under the Bridge .46 -> .41); guitar unchanged (.405 moves); bass moves .524 -> .530, timing .800 -> .799
  (Crush Crush Crush .44 -> .39). Looser .5/.7 gave more twins but 6 bass songs clearly worse.
Builders: drums_repeats.py, guitar_repeats.py, bass_repeats.py ("Repeats"; the bass one on Planned).

## 54. The authoring rules: motion, sustains, noisy guitars (2026-12-23)

The user's rules (`work/Rules/General Rules.md`, from the RBN authoring guides of rockbandcustomsblog.wordpress.com,
adapted from Rock Band 3's 5 lanes to Unplugged's 4) as the "Rules" builders (guitar, bass, vocals; drums stays on
Repeats). Bench on the 22 official songs (Rules vs Repeats, transcription reused; `work/step2/motion.py`,
`streamcheck.py`, not in the repo):
- Sustains (autochart.py, held(ctx) = "rules"): a gem is held when its tail, ending the standard 16th before the next
  gem, is longer than a 16th; no share cap; no overlaps; unheld gems a 64th. A plain 8th stays a tap, a dotted 8th or
  longer is held. Held Expert gems: guitar .029 -> .058, bass .023 -> .051 (official Unplugged .052, .057), vocals
  .217 -> .351 (official .211; vocals keep 300 ms before the next gem, as every official vocal chart does). First
  tried with the rules' smallest gap (a 32nd) wherever a 16th left no tail: guitar .247, bass .364, and on parts from
  a MIDI nearly every note held (Push It guitar 530/530, bass 566/568; Handlebars 294/326, 200/220), because a MIDI
  writes an 8th a full 8th long. With the 16th gap: Push It 140/530, 181/568; Handlebars 45/326, 71/220 (the user's
  November chart 29, 33; Repeats 21, 7).
- Motion: where the heard pitch (octave jumps folded) moves, our guitar went the other way .363 of the time, bass
  .223 (about a sixth of these at a bar start, where Repeats copies). Guitar lanes now planned as the Planned bass's
  (charters/moves.py) and each bar may move -2..+2 lanes where that makes the moves into and out of it follow the
  pitch: guitar .334, bass .220. Moves vs the official guitar .405 -> .402; clearly worse: Monkey Wrench .49 -> .42,
  Still Alive .50 -> .42, The Kill .47 -> .42, Wake Up Dead .41 -> .38 (the planner's own cost, §52).
- Noisy guitars: a bar where >= 3/4 of the 16ths have a heard note and the pitch zigzags (>= 5 pitch classes, the
  direction turns on >= 60 % of the steps, median step >= 3 semitones) becomes a steady 16th stream. 0-108 bars per
  song (Roman Holiday's intro: 7-12 pitches a bar, nearly every 16th). Where we made streams the official guitar has
  a median .75 gems per 16th (9 % of the bars under half), so the official charts are dense there too. Streams on two
  fixed lanes (one per thumb) cost moves .405 -> .376 (strummed songs such as Wonderwall were caught too); streams that
  keep the planned lanes (each 16th takes the lanes of the gem at or before it) cost nothing.
  But the Expert pruning (gems >= 125 ms apart; a 16th is 125 ms at 120 BPM) thins a stream back to 8ths at 120+ BPM,
  so Roman Holiday's intro (119-121 BPM) kept its 8ths. The official guitar and bass do go closer (15 % / 8 % of gaps
  under 125 ms, the closest 1 % 83 ms). A 90 ms limit for the whole part put far too many gems in (guitar gems/s
  distance .873 -> 1.397, timing worse on 6 songs). Keeping only the stream gems (reduce_part keep=, ctx["keep"]):
  611 stream bars on the 22 songs, guitar timing .768 -> .756 (Constant Motion .85 -> .74, Flathead, Heartbreaker,
  Just a Girl, Still Alive, You're No Rock 'n' Roll Fun); where we streamed the official guitar has a median .56 gems
  per 16th, under half of the 16ths in 24 % of those bars (Heartbreaker .25, Just a Girl .31, Flathead .38): the test
  also catches real riffs. Not kept: the Rules guitar evens out the rhythm, and full streams wait for a better test
  of what is noise (The Kill, Toxicity, Love Spreads, Wonderwall are dense in the official charts there).
- Spacing (2026-12-23, the user's choice after playing them): no two Expert gems closer than a 16th, on every part
  ("Rules" builders, MIN_SPACING; autochart.sixteenth_spacing: of two gems too close, the one on the stronger beat
  stays, then a chord, then the earlier one), and the tail of a held note always ends a 16th before the next gem (it
  already did, except in charts spliced into an edited chart with another tempo map: Beautifully's edited chart kept
  its old 2-change map while the automatic chart has 9, so its spliced parts landed off the 16ths, 9-10 gems per part
  closer than a 16th and 8 short gaps; it went back to its automatic chart). Left out on the user's songs: vocals
  2-190 gems (Push It 126, Handlebars 190), Handlebars drums' 32nd fills (698 -> 645 Expert gems). Official Expert
  drums do have faster fills (15 % of gaps under 120 ms, §41): this follows the user's rule.

## 55. The part a song starts on: chart root +0x29c (2026-12-23)

The user noticed every custom started on guitar, while official songs start on the part that leads (Livin' on a Prayer
bass, Painkiller drums, Bring Me to Life vocals). Nothing in the JB record matches (+0xCC is 0 on both Painkiller and
Bring Me to Life). In the charts, root +0x29c is the same on all 4 sections of all 57 official charts and holds 0-3 in
the gem lists' track order: 0 drums (7 songs), 1 bass (4), 2 guitar (41), 3 vocals (5). Every custom chart had the
donor's 2. Against the 22 official MIDIs: 13 start on the part whose first Expert gem comes first (Bring Me to Life 3,
vocals at 15.8 s, the rest at 36.0; Hysteria 1, bass at 5.2 s; Afterlife 0, drums at 12.9 s; Still Alive 3), 7 on
guitar where guitar comes in together with another part (The Kill, Monkey Wrench, Losing My Religion, Feed the Tree,
Flathead, Sin Wagon, You're No Rock 'n' Roll Fun), and 2 are the charter's choice (Casey Jones guitar, vocals 0.7 s
earlier; Love Spreads guitar, drums 0.4 s earlier). beatmatch.js build writes it (--start-part, default auto = the
earliest first Expert gem, guitar when within 50 ms of it: 20 of 22); mksong passes song.json "startPart"; the chart
editor's **Starts on** sets it (saved in song.json only, so an automatic chart stays automatic). Not yet confirmed in
game: Roman Holiday (drums), Push It (drums) and Miracle Man (vocals) are the first customs built with it.

## 56. A simpler guitar ("Simple", chart builders plan step 5; 2026-12-23)

The Rules guitar made easier to read, for busy songs such as The Kill (charters/guitar_simple.py). Bench on the 22
official songs (vs the Rules guitar; judged by playing, not by these numbers): timing .768 -> .768, moves .402 -> .380
(chance .356 -> .342; 8 songs clearly worse, as expected of a simpler chart), style: fewer chords (191 chords made
single gems on The Kill, 461 on Constant Motion), fewer jumps (394 / 1456 moves of 2+ lanes made 1 lane).
- Core rhythm (each bar keeps the 16ths that have a gem in >= CORE of the bars with gems 4 bars either side, plus beats
  and held notes): CORE .35 left out 7-30 gems a song, .5 13-88, .65 76-203; density barely moves (The Kill 5.13 ->
  5.08 gems/s at .5, 4.82 at .65; official 4.23), since most of our guitar gems are on beats. Kept at .5.
- The shared thumb spreading (autochart.spread_hands: a fast one-thumb alternation x y x y moves every y to the other
  thumb, 0<->2 / 1<->3) put 3-lane jumps back (0 3 0 3): with SMALL_JUMPS the run goes to the middle lanes instead
  (1 2 1 2). Jumps of 2+ lanes between single gems: The Kill 12 % -> 2 %, Roman Holiday 10 % -> 8 % (the rest where the
  spacing step leaves out a gem in between).
- On the user's songs: The Kill (auto test) 1513 -> 1332 Expert guitar gems, chords 10 %; Roman Holiday 1319 -> 1106,
  4.0 gems/s, chords 8 %.
