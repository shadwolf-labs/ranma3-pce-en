# Ranma ½: Datou, Ganso Musabetsu Kakutou-ryuu! (PC Engine Super CD-ROM², NCS 1992) - English translation

English fan translation of *Ranma ½: Datou, Ganso Musabetsu Kakutou-ryuu!* (らんま½ 打倒、元祖無差別格闘流!, NCS / Masaya, NSCD 2009) by shadwolf-labs. Version 1.1.
The other two Ranma ½ PC Engine games have their own repositories: [ranma1-pce-en](https://github.com/shadwolf-labs/ranma1-pce-en) (Ranma ½) and [ranma2-pce-en](https://github.com/shadwolf-labs/ranma2-pce-en) (Toraware no Hanayome).

**Also known as:** Ranma 1/2: Datou, Ganso Musabetsu Kakutou-ryuu!. **Platform:** PC Engine CD (TurboGrafx-CD / TurboGrafx-16 CD).

![](screenshots/01_title.png)

| | | |
|---|---|---|
| ![](screenshots/02_opening.png) | ![](screenshots/03_dojo.png) | ![](screenshots/04_hida.png) |
| ![](screenshots/05_king.png) | ![](screenshots/06_floorplan.png) | ![](screenshots/07_opening.png) |
| ![](screenshots/08_password.png) | ![](screenshots/09_oldmaid.png) | ![](screenshots/10_happosai.png) |
| ![](screenshots/11_chapter.png) |  |  |

## What is translated
- The spoken lines in the voiced cutscenes, as English subtitles (the songs are not subtitled).
- The title screen: the Ranma logo redrawn in English, the subtitle under it and the menu; "Translation by shadwolf-labs" on the title.
- The eight PART title cards.
- The opening: the red card, the captions of Happosai's return and the cast pictures' name labels.
- Signs and title cards in the cutscenes, as subtitles (the dojo board, the Hida caption, the "Truly a tragedy..." sign at every Game Over, the Gambling King's cards and papers).
- The Gambling King's Old Maid game: the Tendo house floor plan, its room names and the King's reward message.
- The small Ranma ½ logo on the chapter cards, and the PAUSE caption in fights.
- The ending credits (both endings), the hidden "cursed software" screen and the password screens.
- Names follow the official English (Viz) versions (Cologne is "Granny").

## Needs the Super System Card 3.0
The translation requires the Super System Card 3.0 (a Super CD-ROM², a Duo, or a System Card 3.0 / TurboGrafx
Super System Card 3.0; the Japanese and US cards both work). This is a change from the original game, made
necessary by the translation: the English subtitles, text and the code that shows them live in the extra memory
(Super RAM) that only the 3.0 card has. On an older card the game shows a message saying so and goes no further.

## Patching
Download the patches from the [v1.1 release](https://github.com/shadwolf-labs/ranma3-pce-en/releases/tag/v1.1) and apply
them with an xdelta patcher (Delta Patcher, xdelta3, xdeltaUI or Rom Patcher JS):

- **Redump set** "Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan)" ([redump 33546](http://redump.org/disc/33546/), 72 tracks): apply the Track 02 patch to
  the Track 02 .bin. Original Track 02 CRC32 `b274d78f`. Only the data track changes; the audio tracks and the .cue stay as they are.
- **Single .bin** of all 72 tracks (636,912,192 bytes, CRC32 `cb99b956`, e.g. from `chdman extractcd`): apply the single-bin patch.

Full instructions and all checksums (original and patched) are in `README.txt` in the release; the zip has
every file with its full name.

## This repository
The tools used to make the translations of all three games (Python): subtitle engines for the voiced scenes
(`tools/r1_engine.py`, `tools/r2_engine.py`, `tools/r2_subs.py`, `tools/r3_engine.py`), the memory surveys that
decide where each subtitle can go (`tools/vsurvey.py`, `tools/r1_params.py`), picture and text patches, disc
builders (`tools/r1_build.py`, `tools/r2_build.py`, `tools/r3_build.py`), emulator test automation
(`tools/gg.py`, Geargrafx) and the release patch maker (`tools/make_release.py`). Technical notes in `NOTES.md`,
translation and engineering decisions in `docs/DECISIONS.md`, names in `docs/GLOSSARY.md`. No game data or game
script is included.
