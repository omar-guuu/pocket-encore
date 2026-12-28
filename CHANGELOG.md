# Changelog

What changed in each version of Pocket Encore. The newest version is first.

## 0.8.2 Beta (2026-12-28)

The beta for testers: better accessibility in every page and the chart editor, and forms to report problems.

### Beta testing
- **Report a problem** or **send a test report** from the repository's New issue page: two forms ask for the version,
  what happened and your setup, and have an optional field for the name you want in the credits. Questions and ideas go
  to Discussions.

### Accessibility
- Chart editor: **Space** presses a button you reached with Tab (for example **Save**) instead of playing. After a
  click, Space still plays and pauses.
- Chart editor: **←** / **→** with no gems selected move the playhead one beat back or forward; the view follows it.
- The mixer's **M** and **S** buttons say what they mute or solo ("Mute Drums", "Solo Guitar") and whether they are on,
  for screen readers.
- Messages (the notes at the top right) are read by screen readers too: confirmations politely, errors right away.
- The file picker works with the keyboard: every folder and file is a button (Tab, Enter), and it starts on the
  folder's first entry.
- The top bar wraps onto a second line in narrow windows or at 200% zoom, instead of running off the right edge.
- Chart editor and Effects: the part names (drums, bass, guitar, vocals) and the "solo" labels use darker colors in the
  light theme and slightly lighter ones for drums and bass in the dark theme, so they keep 4.5:1 contrast. The gem and
  lane colors don't change.
- New song: missing fields are marked for screen readers too (required, invalid), and "Still needed: …" is read out.
- Every page has a main heading for screen readers, including New song, Help, the first-time setup, sharing a pack and
  the song's Chart and Effects tabs.
- Chart editor: **Loop** and **Record** say whether they are on. The explanations of **Ticks**, **Metronome** and
  **Starts on**, and of the chart badges, are read by screen readers, not only shown on hover.
- The song's tabs (Song info, Audio, Chart, Effects) are read as links, with the open one marked as the current page.
- Settings and a pack's song list fit a 320-pixel-wide window (400% zoom): long paths and commands wrap.

## 0.8.1 Beta (2026-12-23)

Color themes with a new look, the Pocket Encore icon, a simpler guitar for busy songs, and chart builders per song.

### Color themes
- **Settings → Look → Colors**: five color themes, each in light and dark: **Encore** (the new default, navy and blue
  with a red brand band), **Classic** (the colors until now), **Stage**, **Denim** and **Highway**. The choice is
  remembered and applied before the first paint.
- Primary buttons stand out more in every theme except Classic, and their text keeps 4.5:1 contrast.
- The chart editor, the highway and the lane colors keep their colors in every theme.

### New icon
- Pocket Encore has its own icon: the note highway seen head-on, with a red, a yellow and a green gem in their lanes.
  It shows next to the name in the top bar, on the first-time setup, in the window, the installer and the shortcuts
  (`pocketencore.ico` and `pocketencore.svg` replace `rbu.ico`).

### Chart builders
- **Simple guitar**: the Rules guitar made easier for busy songs: the song's core rhythm, chords only on the strong
  beats, lane moves of one lane, fast alternations shared on the two middle lanes.
- **Chart builders for this song**: on a song's **Audio** tab, pick another builder for any part of that song only (for
  example the Simple guitar on one busy song); "As in Settings" follows Settings → Chart builders.

## 0.8.0 Beta (2026-12-23)

Charts made by the authoring rules of the Rock Band Network guides, songs that start on the part that plays first,
rebuilding one part of a song in seconds, and louder songs.

### Chart builders
- **Settings → Chart builders**: pick how each part (drums, guitar, bass, vocals) is charted when a song is made from
  its audio tracks or a plain MIDI. **Rules** (below) is the default; **Standard** makes the same charts as 0.7.0.
  Songs whose builder changed show "changed since build", so songs made with 0.7 can be rebuilt with Rules.
- **Classic vocals**: the 0.6 vocal charts (syllables on a 16th-note grid).
- **Planned bass**: the Standard bass, with each phrase planned ahead so a run up or down never has to turn back at
  the edge of the highway. Closer to the official bass charts on 20 of 22 songs.
- **Repeats** (drums, guitar, bass): a groove, riff or bass line that comes back gets the same gems every time, as the
  official charts do.
- **Rules** (all parts): the authoring rules of the Rock Band Network guides, adapted to Unplugged: lanes follow the
  melody's ups and downs, a note is held when it rings longer than a 16th past its gap, held notes end a 16th before
  the next gem, and no two gems are closer than a 16th.

### Rebuild one part
- On a song's **Audio** tab, under **Notes chart**: new notes for one part (Drums, Guitar, Bass or Vocals) from its
  chart builder, in a few seconds. The other three parts stay exactly as they were.
- Works on charts you edited too: it asks first, puts the new part into your chart, keeps your other parts' edits,
  and saves the chart as it was as `chart.mid.bak`.
- Says when nothing changed, and why (for example, the part was already made with that builder), so you know there
  is nothing to install.

### Loudness
- Songs that don't set their own loudness are made as loud as they can go without distorting, never quieter than
  -14 LUFS (the official songs' level).

### Starting part
- Songs start on the part that plays first, as the official songs do (drums for a drum intro, vocals for a sung one),
  instead of always on guitar. The chart editor's **Starts on** picks another part.

### Pages
- Every page fills the window: no more empty space on the right of a maximized window. Song cards stretch to fill
  their row; Help text keeps a readable line length.

### Fixed
- Bass and guitar notes could land outside the part's range (and some songs failed to build).
- A second Pocket Encore started on another port no longer takes over the note the installer uses to close the
  running app, so an update can always close it.

## 0.7.0 Beta (2026-12-16)

Better automatic charts: songs made from the stems follow the song's tempo and time signature, and each part is
charted more like the official charts of the song's genre.

### Tempo and time signature
- A chart made from the stems follows the song's **tempo** as the band speeds up or slows down, and its **time
  signature** (4/4, with a 2/4 or 3/4 bar here and there), so the bars and beats stay on the music from start to end.
- **Triplet feel**: songs that swing in threes (The Kill) are written in 6/8, 9/8 or 12/8 like the official charts, and
  the count-in clicks on their beat. Songs whose tempo was found at 2/3 of the real one are tracked again.
- The chart editor's **Tempo…** button is now **Tempo & time signature…**, and says how many changes the chart has.

### Drums
- Kick and snare always get their gem: they carry the rhythm. A cymbal hit together with them is left out, except a
  crash on a beat and any cymbal on the bar's first beat, so there are fewer gems at once.
- Lanes in the layout most official songs use: hi-hat/ride on the first lane, snare on the second, kick on the third,
  crash on the fourth. Snare rolls and short fills at the end of a bar are kept.
- **Style by genre**: the drums follow what the official charts of the song's genre do at its tempo (how much detail
  between the 8ths, how often a cymbal joins a kick or snare). Set the song's genre in Song info; genres with few
  official songs borrow the closest style. The build log says which style was used.

### Guitar, bass and vocals
- **Guitar style by genre**: how many chords and held notes, from the official charts of the song's genre.
- **Bass style by genre**: held notes and how far the bass jumps between lanes. **No more holes in the bass**: where
  the bass still sounds but no note was found, the softer attacks are charted too.
- **Vocals**: a new vocal transcription (`vocalchart.py`) finds more of the syllables (the next syllable of a legato
  line, not only a new word after a gap) and puts each one where it is sung instead of on a 16th grid, like the
  official charts. Held vocal notes follow the genre (Rock and Punk about 14 %, Grunge 30 %).
- **Each part in sync with its own stem**: for songs with a MIDI, a part that sits steadily early or late against its
  stem (Push It: bass 16 ms, vocals 30 ms) is moved into place. The build log says which parts moved;
  `"autochart": { "partSync": false }` turns it off.

### Fixed
- Busy songs with many guitar and bass notes failed to build their band animations ("no free space"): the chart
  section now grows, as it does for the gems.

## 0.6.3 Beta (2026-12-03)

Easier guitar and bass charting in the chart editor, and Easy / Advanced Edit Mode.

### Chart editor
- **Sections**: a strip under the time ruler shows the song's sections on bar lines, with a coloured line where each one
  starts in the parts. The first time you open a chart, sections are suggested from the audio (dashed), with a few
  names guessed from which tracks play: **Intro?**, **Solo?**, **Outro?** (✓ Keep confirms one).
  - Click a section to loop it; double-click to select its gems in the selected part; drag its left edge to move it.
  - Name sections with the song structure parts, in the order they usually come: Intro, Verse, Pre-chorus, Chorus,
    Post-chorus, Bridge, Middle eight, Solo, Ad lib, Outro, or your own name. Other names count as the same part
    (Refrain is a Chorus, Coda an Outro). Repeated names are numbered (Chorus 1, Chorus 2), and each part has its colour.
  - **Split at the playhead**, **Merge with next**, **Remove**, **＋ Section at the playhead** and **Remove all**.
  - **Copy to…**: chart a section once and copy its gems, bar for bar, into the sections that repeat it (the ones with
    the same name are ticked for you). Undo brings back what was there.
  - A **Form** line shows the song's structure, e.g. Intro · Verse · Chorus · Verse · Chorus · Bridge · Chorus · Outro
    (ABABCB).
  - Sections are saved with Save in the song's `sections.json`: saving only sections keeps the chart automatic and the
    song up to date in the game.
- **Snap → attacks**: new and moved gems land where a note starts in that part's track (a pick, strum, hit or
  syllable), so guitar and bass gems are easy to place even when the waveform doesn't show it.
- **Bars** are drawn inside the parts: a line where each bar starts, fainter beat lines, every other bar shaded.
- **Metronome** (N, in the mixer, with its own volume): a click on every beat, higher on the first beat of a bar.
- The editor always opens with all four parts shown.
- Fixed: the chart was about 70 px narrower than its frame until the window was resized.

### Easy and Advanced Edit Mode
- In Easy Edit Mode, Hard, Medium and Easy are view-only in the chart editor (the build makes them from Expert), and
  Tempo… is locked. Held drum gems stay available in Easy (the rules button warns).
- Advanced Edit Mode only: the folder name in Make a new song, and More → Open the song's game files. The Help page lists
  what each mode shows.

## 0.6.2 Beta (2026-11-27)

- The full guide (`docs/RBU_CUSTOM_SONGS.md`) now describes the new pages: Settings, Songs, Make a new song, the song
  page and its tabs, the chart editor, Memory stick, Share & Packs, Merge Songs, Help and accessibility.

## 0.6.1 Beta (2026-11-27)

A new look: Pocket Encore is reorganised around what you do (make a song, put songs in your game, share them), with
plain words and one clear next step on every page.

### Pages
- The top bar has **Songs**, **Memory stick**, **Share & Packs**, **Settings** and **Help**. **Settings** replaces Setup:
  your game, the look (System Default, Light or Dark), Advanced Edit Mode and the tools.
- **Songs**: start a new song, see your memory stick at a glance, or go to Share & Packs; your songs below, with search
  and sorting.
- **Make a new song** is now step by step: drop the audio tracks (and a MIDI if you have one), fill in the song's
  details, review, then **Make the song**, with progress shown until it's ready.
- **Song page**: a status line says where the song stands ("Not made yet", "Your changes are saved but not in the game
  yet", "In the game · up to date"…) with the one button for the next step: **Make the song**, **Rebuild song** (it
  redoes only what changed) or **Install on memory stick**. Tabs: **Song info**, **Audio**, **Chart** and **Effects &
  Band Anims**. The difficulty is set with the same marks the game shows, from Warmup to Impossible.

### Memory stick
- Every song has an **Add in game** switch: the list shows what the memory stick will have. **Review and apply** lists
  every change by name before anything happens, then copies new and updated songs, writes a song list with exactly the
  songs switched on, and removes the ones switched off. Switched-off songs stay in your songs, and stay off until you
  switch them on again.
- Filters (Installed, Update ready, Not installed) and search, with add or remove buttons for the songs shown.
- **Archive** puts a song away (out of your songs and the game, kept on your computer); **Restore** brings it back.
- Song folders on the memory stick that aren't in your songs are listed separately: add them to your songs or remove them.

### Share & Packs
- **Make a pack**: pick songs (the search also finds genres), and optionally **save it as one .zip file, ready to send**.
  A pack says when one of its songs changed (**Update pack**).
- **Install on my memory stick**: one pack is installed at a time. Installing another uninstalls the first (its songs stay
  in your songs); **Uninstall** takes it off. It goes through the Memory stick page, so you see every change first.
- **Share it** shows what to send and what your friend does, with or without Pocket Encore.
- **Merge Songs** replaces Import songs: drop a pack's .zip, or choose a .zip or a folder. It shows which songs are new and
  which you already have, then adds the new ones and makes them ready for the game. `pack.txt` in a pack now points
  Pocket Encore users there.

### Chart editor
- The rule warnings are a button in the toolstrip (**⚠ 3 rules** / **✓ Rules OK**) that opens the list over the chart,
  so they no longer push the chart down. It flashes when an edit breaks a rule.
- **Loop** (K) now starts at the playhead's bar, as long as the last loop, so you don't have to drag the old loop across
  the song. With the playhead inside the old loop, you get that loop back.
- With several gems selected, a click on an empty spot unselects them (the next click adds a gem). Dragging selected gems
  still moves them all.

### Accessibility
- Dialogs are announced as dialogs, keep the keyboard inside, close with Esc and return focus to where you were.
  Delete and Discard dialogs start on the safe button, so Enter can't delete by accident.
- Buttons repeated on every row name their song or pack for screen readers ("Install on my memory stick: Metal night").
- Arrow keys move through the difficulty marks and the theme choices.

### Help
- Help is rewritten for the new pages (Getting started, Memory stick, Making a song, Share & Packs, Troubleshooting).

## 0.5.1 Beta (2026-11-24)

### Effects & Band Anims tab
- New **Effects & Band Anims** tab next to **Chart**: screen effects and the band's animations on the song's time line,
  with playback. **Screen effects** have one track for the whole song (an effect covers the whole screen, one at a
  time); double-click to add one, drag to move it or change its length. A preview box shows the effect at the
  playhead (in-game screenshots to come).
- **Singer props**: Automatic (the default) puts the prop in solos where nobody sings and in instrumental parts of 8
  bars or more; choose Tambourine, Cowbell, Hand clapping or None. **My own sections** lets you move, resize, add and
  delete them, each with its own prop. This replaces the Singer prop setting on Details.
- The singer's mic and the guitarist's and bassist's hands are shown too. They follow the song's notes, so they are
  read-only (🔒) in **Easy Edit Mode**, the default. **Enable Advanced Edit Mode** (it asks first) unlocks them: move,
  add or delete mic changes, or pick another clip for one note. Help → Easy and Advanced Edit Mode.
- Screen effects now start and end exactly at their times in game. Before, each one moved to the nearest chart event,
  which could be seconds away. Rebuild the chart of songs with effects to get this.
- The Chart tab (was "Chart & effects") keeps the gems, overdrive and solos; its effects lane moved to the new tab.

### Band animations
- The guitarist's and bassist's hands now follow each song's own notes, the way they do in official songs. Before, a
  custom song kept the hand movements of the song its chart was built on, so the band moved slowly and out of time.
- The singer now raises the microphone before each vocal part and lowers it in long breaks, following the song's own
  vocals. Before, the singer could sing with the microphone in their lap.
- In guitar solos where nobody sings, and in instrumental parts of 8 bars or more, the singer picks up a prop and
  plays it on the beat (choose the prop on the Effects & Band Anims tab). Rebuild the chart of existing songs to get all of this.

### Memory stick
- New **Memory stick** page (top right): what is on PPSSPP's memory stick and on a PSP connected by USB, song by song:
  installed, older build, not copied, and whether the game lists it or hides it. It also says which song database the
  game uses, and warns when that is another build's (someone else's pack), an older one of yours, or when its names
  come from the wrong TEXT files. An unplugged PSP shows its last check. The song list shows a one-line summary per
  memory stick and a badge on each song.
- **Install…** copies the ticked songs and your song database to a memory stick, after showing what will change
  (songs that would end up hidden, older databases that go). Each song folder and `ZZCUSTOMDB` is replaced as a whole;
  nothing else is touched. Packs have their own **Install…** button. Copying by hand still works.
- Every build writes a small `PESONG.JSON` in each song folder (details and a build code) and a `PEDB.JSON` in
  `ZZCUSTOMDB` (which songs it lists). The game ignores them. Songs built before this version are still recognised
  by their files' sizes and dates.

### Songs from other people
- **Import songs** (Memory stick page): adds songs from someone else's pack to your library, with their chart and audio
  as shipped. Details come from the song's `PESONG.JSON`, or from the pack's song database and its TEXT. A song that
  someone else's database put on your memory stick can be imported straight from there. Imported songs can be renamed
  and re-tiered; their gems and audio can't be edited. Building one only puts it in your output and your song database.
- Your song database number is now raised above any other build's database seen on your memory sticks, so the game
  always uses yours. Before, two Pocket Encore users building on the same day made databases with the same number, and
  copying someone's pack over your `ZZCUSTOMDB` hid all your songs and gave theirs your songs' names.
- Packs: `pack.txt` tells Pocket Encore users to import a pack instead of copying its `ZZCUSTOMDB`, and every song in a
  pack carries its `PESONG.JSON`, so it can be imported with all its details.

## 0.4.3 Beta (2026-11-15)

### Chart editor
- The toolbar is grouped (**Playback**, **View**, **Edit**, and the controller with Save) and fits on one line in the
  app's window; a narrower window wraps whole groups. Undo and redo are ↶ ↷, the controller button shows 🎮 and the
  connected controller, and the **Ticks** checkbox moved to the mixer, next to the Ticks volume.
- **All / Focus / Only** (or **F**, or double-click a part's name): Focus enlarges the selected part (bigger lanes and
  gems) and shrinks the others to thin strips with their gems as small marks (click a strip to switch); Only shows the
  selected part alone at full height. The choice is remembered.
- Overdrive and solo bars can be dragged: an end makes the phrase or solo longer or shorter, the middle moves it,
  snapped to the grid. A phrase stops at the next phrase; a solo stops at the next solo of any part. One undo step.
  The overdrive bar is thicker, and both show handles at their ends on hover.
- The chart-rules banner starts with a warning triangle (red when one of them is a problem). It keeps the same height
  whatever it shows, so the chart below no longer moves when a rule appears or goes; **Show all** opens the full list
  over the chart. When every rule is dismissed it says how many are dismissed, with the triangle in yellow, instead of
  "✓ Within the official charts' ranges".

### Controller
- New default layout for two gem buttons: **Y / △ is blue** and **B / ○ is green** (red and yellow stay on D-pad ← and
  ↑). If you changed the blue or green button in the Controller dialog, your choice stays; **Reset to the default
  layout** gives the new one.
- **Overdrive** and **Solo** buttons in the toolbar: they turn an overdrive phrase or a solo on or off over the
  selected gems, like the O and L keys.
- While recording, **O** (or the **Overdrive** button) starts an overdrive phrase at the playhead and a second press
  ends it, like the controller's Overdrive button. The button stays lit while a phrase is open.
- Only one part can have a solo at a time: a solo that would overlap another part's solo isn't added, and the editor
  says which part already has one. The chart checks also warn about overlapping solos that come from a MIDI.

## 0.4.2 Beta (2026-11-15)

### Accessibility
- Every form field has a name for screen readers: the labels are linked to their fields on every page and dialog, and
  fields without a visible label (filters, sort, volume sliders, the editor's difficulty menu and ticks volume, the
  pack's song checkboxes, song.json) have one.
- Song cards open with Tab + Enter as well as a click, with a visible focus outline.
- Links inside text are underlined, so they don't rely on color alone; navigation stays plain.
- Field and button borders and placeholder text have stronger contrast (3:1 for borders) in both themes.
- Chart editor: in the light theme, gems have a thin outline so the pale lane colors (yellow) stay readable; the
  dimmer texts in the dark chart and the highway are lighter.

### Fixes
- The Help page didn't open ("Couldn't load this page: Cannot set properties of null") since 0.4: its Check for
  updates button expected the daily-check setting, which is only on the Setup page.

## 0.4.1 Beta (2026-11-15)

### Uninstall
- Uninstalling (Windows Settings → Apps → Pocket Encore) closes a running Pocket Encore and its window first, so its
  files and the window's saved preferences are removed completely.
- It asks whether to delete your songs, settings and built output too (`songs`, `out`, `settings.json` and Pocket
  Encore's caches). The default is **No**: they stay in the install folder, and a new install there finds them. Files
  you put there yourself (for example at3tool or mid2rbu) are never deleted.
- The last message says where anything that was kept is, and reminds you that custom songs copied to the memory stick
  stay there (delete their folders and `ZZCUSTOMDB` by hand).
- Help → Troubleshooting and the README explain how to uninstall.
- The installer's version check now counts the third number (0.4.1 is newer than 0.4).

## 0.4 Beta (2026-11-15)

### Updates
- Pocket Encore checks GitHub for a newer release once a day (only a request for the latest release; nothing about
  you is sent). When there is one, **Update available** appears next to the version, with the release notes and
  **Download and install** / **Remind me later** / **Skip this version**.
- **Download and install** is one click: Pocket Encore downloads the installer into Downloads, checks it against the
  release's SHA-256, installs it without the wizard, starts again on the same port, and the open window reloads by
  itself as the new version. A download that doesn't match the checksum is deleted and nothing is installed.
- Setup → **Updates**: turn the daily check on or off, and **Check for updates** (also on the Help page). A copy run
  from its git folder is told to `git pull` instead.
- When Pocket Encore stops (closed, or restarting for an update), the window says so and reloads by itself when it is
  back, unless that would lose unsaved changes.

### Installer
- Upgrading: a running Pocket Encore is asked to quit first (it closes cleanly); the program folders are emptied
  before the new files are copied, so files a newer version dropped don't linger; songs, settings, output and the
  window's saved preferences stay. Installing an older version over a newer one asks first.
- `node scripts\mkinstaller.js` builds the installer with the version from `pocketencore\version.json` (the only place
  it is set) and refuses when this changelog has no section for that version; `--publish` also creates the GitHub
  release with the installer and the changelog section as notes.

## 0.3 Beta (2026-11-15)

### Themes
- Dark and light themes. The theme menu at the top right offers **Auto** (follows the Windows light/dark setting, also
  when it changes), **Light** and **Dark**. The choice is remembered and applied before the page draws, with no flash.
- Everything follows the theme: pages, forms, dialogs, messages, badges, help and the chart editor. The lane colours
  stay the game's, and the highway preview stays dark in both themes, like the game's screen.
- Text colours meet the WCAG AA contrast ratio (4.5:1) in both themes; the dark theme's red was brightened to meet it.

### Controller (chart editor)
- Xbox and PlayStation controllers work in the editor. Other controllers show "Not supported" and are ignored.
- The game's layout:

  | Action | PlayStation | Xbox |
  |---|---|---|
  | Red gem | D-pad ← | D-pad ← |
  | Yellow gem | D-pad ↑ | D-pad ↑ |
  | Blue gem | ○ | B |
  | Green gem | △ | Y |
  | Part to the left / right | L1 / R1 | LB / RB |
  | Overdrive | ✕ | A |
  | Play / pause | Options | Menu |
  | Record on/off | Share | View |
  | Loop on/off | □ | X |
  | Undo / redo | L2 / R2 | LT / RT |
  | Delete the selected gems | D-pad ↓ | D-pad ↓ |
  | Back to the start | L3 | LS |

  Sticks: left ←/→ moves the playhead by the snap, right ↑/↓ changes the difficulty, right ←/→ zooms.
- Gem buttons pressed together make a chord (one undo step). Held while playing, a gem button makes a held note as
  long as the press. While recording, Overdrive starts a phrase and a second press ends it; otherwise it marks a
  phrase over the selected gems.
- The **🎮** button in the editor shows the connected controller and opens the Controller dialog: the layout for both
  controllers, **Change** to remap an action (a button already in use swaps), **Reset to the default layout**, and a
  timing offset with **Calibrate…** (8 clicks to press along to).

### Chart editor
- Keys 1–4 held while playing make held notes too, and keys pressed together make a chord.
- Pressing a lane where a gem already is selects that gem.

## 0.2 Beta (2026-11-14)

### Confirmations and messages
- Confirmations use the app's own dialog with buttons named after what they do (for example **Delete pack** /
  **Keep pack**) instead of OK/Cancel.
- Error messages say what failed first ("Couldn't save the pack: …"); rule messages are written out in full.
- The song list shows "No songs yet" with a **+ New song** button, and "No songs match …" when the filter finds nothing.
- Shorter placeholders on the New song form, with help lines under Folder, Title and Year (and Year on Details).

### Unsaved changes
- Every page with a form (chart editor, Details, song.json, New song, pack editor, Setup) asks before its changes are
  lost: **Save and leave** / **Discard changes** / **Keep editing** (New song: **Discard new song**). This covers the
  Songs link, the logo, the song tabs, the Back button and closing the window. A failed save keeps you on the page.
- **Build** / **Rebuild chart** with unsaved changes asks **Save and build** / **Build without changes** / **Cancel**.
- A finished build no longer reloads the page over unsaved changes; **Back to automatic chart** offers to save them first.

### Packs
- A built pack that is renamed shows **renamed since build**; saving the new name offers to rebuild it, which renames
  its folder in `out\PACKS` and removes the old one. Unnamed packs keep the name they were built with.

### Chart editor
- Mute (**M**) is purple and solo (**S**) is red.
- **Loop**: drag along the time ruler to mark a section, or select gems and press **K** (whole bars around them). It
  repeats without a gap, with ticks and record mode; its edges can be dragged on the ruler.
- **Gem shapes** above the chart, taken from the official charts: guitar and drums 2-gem chords and, on Expert only,
  3-gem chords; bass two gems in a row (bass has no chords); none for vocals. Drag one onto its part, click it and then
  click the part, or press **Shift+1–7** at the playhead. A shape replaces the gems already at that time.
- Chords are marked with a thin orange line between their gems, in the chart and in the highway.

## 0.1 Beta (2026-11-13)

First public version.

- **Pocket Encore**, an all-in-one local app: song library, song details, stems and their quality, builds with a live
  log, and the song.json editor.
- **New song** form with drag and drop of up to 5 stems (assigned by file name) and an optional MIDI; without one the
  chart is made from the stems.
- **Chart editor**: the four parts over each stem's waveform with playback, highway preview, record mode (keys 1–4),
  overdrive and solo phrases, a Tempo tool, undo, a comparison with the automatic chart, screen effects, and live
  chart-rule warnings that can be dismissed.
- **Automatic charts**: chords follow the music (3-gem chords on Expert), fast alternations are shared between both
  thumbs, and a "Guitar chords (%)" setting.
- **Game modes**, checked at every start: Base Game only (from the disc image), Base Game + Incomplete DLC, and Base
  Game + Complete DLC.
- **First-time setup** that finds the game and the tools, and a **Setup** page listing what is missing and where to
  get it.
- **Song packs**: sets of songs with their own song database, to switch what the game lists without rebuilding songs.
- In-app **Help** pages, the full guide (`docs\RBU_CUSTOM_SONGS.md`), the installer script, and the MIT License.
