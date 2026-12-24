# Decisions (with how to reverse)
- 2026-12-17 (user): game 1 first; original System Card requirement kept unless impossible (then 3.0).
- 2026-12-17: names follow the official English Viz anime dub (Ranma Saotome, Akane Tendo, Genma, Soun, Nabiki,
  Kasumi, Ryoga Hibiki, Tatewaki Kuno, Shampoo, Cologne, Dr. Tofu, Jusenkyo...) - change in docs/GLOSSARY.md.
- 2026-12-17: the Guide and Shampoo speak broken Japanese -> broken English (as in the anime dub).
- 2026-12-17: subtitles for a scene are drawn into video memory that scene never uses (measured per scene),
  never during a black; a line crossing a cut is split at a natural break or moved to one side of it.
- 2026-12-17: subtitle font = Verdana Bold 11 px, proportional, white with a 1-px black outline, up to 2 lines
  at the bottom of the picture (fixed-width 8-px fonts crowd the 256-px screen). Easy to swap (tools/propfont.py).
- 2026-12-18: hook lives inside a rewritten copy of the game's CD loader (all 32 copies on disc); the game's
  unused second loader entry ($263A, never called) was dropped to make room. Reverse: restore those sectors.
- 2026-12-18: subtitle sprites use per-card SAT slots chosen where the scene shows no sprites at that time;
  where a scene uses every slot (end of scene 1, speed lines) a card borrows 14 slots, hiding a few lines.
- 2026-12-18: opening captions are pre-rendered (Arial Bold 12; Calibri Bold 13 where 2 names must share 9 cells)
  in 16x16 chunks; a hook replaces the BIOS kanji-font call. Chunk table + hook live in work RAM $3080-$3FFF
  (never used by the opening), read by a new entry in the rewritten loader that program 4994 calls at start.
- 2026-12-18: subtitle placement per card from the survey: own VRAM cells (unused and dead in that window),
  inside the shot's display window, avoiding the 16-sprites-per-line limit.
- 2026-12-18: cut-list alignment: CD_PLAY time from the recording + local audio match (seek time varies 0-0.8 s).
- Scene 5410 (Jusenkyo guide): "千五百年前…悲劇的伝説の泉" now 3 short cards "1500 years ago, / young girl drown here. /
  Very tragic legend." - the one-line version needed 7 sprites but only 6 free VRAM pairs exist at that moment;
  also restores the "1500 years" the old line had dropped. Guide's broken English kept (as in the official English).
- Scenes with no free CD RAM bank (so far only 5410) use ADPCM mode: the blob goes into ADPCM RAM the scene never
  uses (5410: $E800-$FFFF), each card is fetched into work RAM $3080-$34AF when it becomes the next card.
  The engine moved to $3680-$3FFF (2 sectors, read as bytes), scratch to $34B0-$35FF, variables to $3600.
- CHECK lines re-heard with large-v3 (beam 10, tools/asr_clips.py): T17 "バカとはこう書く" (Ranma corrects Kuno's
  "you wrote it wrong") -> "And THIS is how you write 'idiot'."; T21 "出前道奥義、岡持ち返し" -> "Secret delivery art:
  Carrier-Box Flip!"; T25 "道場破りだわ" -> "It's a dojo challenger!"; T7/T40/T42 confirmed as written.
  Left: T4 9.3 s "あーあ" (both models hear only "アッパー") - kept "Oh, great...".
- Fade loops (vsync waits followed by a palette upload) now call FADEV: the normal vsync wait, then if a card is
  visible it is taken down. Seen in 5410: "Cursed spring..." ended 0.2 s before the black but the fade-out had
  already begun; FRAME never runs inside fade loops, so the card rode through the fade into the next shot.
- Timing vs blacks (r1_timing.fit): a line touching black screens is now cut into the clear stretches between them
  (>= 0.45 s each, 0.12 s margin), words shared by time, preferring '|' then sentence ends then commas; a line
  with only one clear stretch moves into it. Before, only the first black was handled and ~12 lines were dropped.
- Free-VRAM shortage for a card: the cue is re-split into cards with fewer sprites (dry run before compiling).
- Subtitle data > 8 KB (5570) or no free bank: ADPCM mode, area from tools/adsurvey.py (largest never-written run).
- Scenes using all 16 sprite palettes (9378): subtitles borrow the least-used one if the game shows it in < 5% of
  the scene (9378: palette 13, 24 of 953 samples); its colours 1/3 become black/white then.
- VRAM transfers logged by adsurvey (AD_READ/CD_READ to VRAM) count as rewrites: a re-send of identical graphics
  would overwrite subtitle sprites (was not caught) and frees tiles the change survey thought still needed.
- WALL on the original System Card: some scenes have no CD RAM bank and no ADPCM RAM free for subtitle data
  (6754 e.g. reloads banks $81-$84 and fills all 64 KB of ADPCM). Hybrid chosen (keeps original-card play):
  those scenes keep their subtitles in System Card 3.0 Super RAM bank $68; the engine checks the RAM answers,
  and on an original card those scenes simply play without subtitles. Everything else works on the original card.
- Super RAM scenes may now use two banks ($68+$69, 16 KB): the engine maps BANK at $C000 and BANK+1 at $E000
  while it reads subtitle data (interrupts off, no BIOS call while mapped). This fits 10178/10530/11074 (9 KB).
  In Super RAM mode the VRAM borrow buffers sit at the top of the second bank ($FF00 down), up to 15 per card;
  this recovered the 5 cards 10338 was dropping. CD RAM bank mode is unchanged (buffers below $E000, <= 7).
- 4 single cards stay dropped (8802 "Wh-what? How is this my fault?!", 10082 "Explain yourself, Ranma!",
  10530 "I'll go look after Ryoga!", 11074 "Ranma, prepare yourself!"): each falls where the game loads new
  graphics into all free video memory at a cut; no free or borrowable space at all. Accepted for now.
- SPRITE JUNK FIX (seen in 9122/9250): in many close-ups the game shows no sprites and keeps BG graphics where its
  sprite table (VRAM $0800) normally is. Writing our entries there and starting the SAT DMA turned that graphics
  data into ~40 junk sprites. Cards in such shots now get a PRIVATE sprite table (256 VRAM words): our 14
  entries + empty ones; the engine points VDC reg 19 at it for one DMA (show) and again (hide, all empty).
  Its VRAM is free, or zero all scene, or (bank modes) saved before and put back one frame later.
- ENGINE RELOCATION (found testing 6754): 8 cutscene programs (6754, 10050, 10082, 10178, 10338, 10530, 10754,
  10914) copy their own code library to work RAM $2F00-$3EFF at start, destroying the engine -> hang.
  New layout: a 256-byte STUB at $3F00-$3FFF (never written by any cutscene) holds the hooks + variables;
  the engine body runs from work RAM ("resident") or, for those 8 scenes, from System Card 3.0 Super RAM bank
  $6A, mapped by the stub per call with interrupts off ("banked"). Those 8 scenes therefore need the 3.0 card
  (most already did for their subtitle data); on the original card they play unsubtitled, unchanged.
  BOOT now lives in the card window area and only runs once per program load.
- Gameplay/stage programs (sector < $1400) never load the engine (loader rule), so stage memory is untouched.

## VRAM read-back (found in scene 10338, all 45 programs do it)
The cutscene programs park packed graphics in VRAM (loaded there by CD_READ/AD_READ) and later copy them back to
RAM with `TAI $0002,dst,len` before unpacking. That VRAM is never on screen, so the free-VRAM chooser thought it was
free and put subtitle glyphs there: scene 10338's mountain/rock shot unpacked from damaged data (broken background).
Proven step by step in the emulator: RAM, ZP, VDC registers, ADPCM and VRAM equal to the original at the load; the
packed data in VRAM $5D60-$7A7B differed only where card glyphs had been written; the unpacked tiles then differed.
Fix: tools/vrrsurvey.py records every read-back (frame, MARR, length) on the original disc; r1_params treats each
read as a use of that VRAM (like being shown), so glyphs avoid it until it has been read, or the engine saves and
restores it around the card. 1-word reads (status polls of the SAT area) are ignored.
Also: a scene with game sprites visible always uses the game's own SAT (private SAT only when no game sprites are
shown) - 10338's Shampoo-on-the-rock shot was wrongly given a private SAT, which hid her sprites.
Survey result (work/vrrsurvey.json): only 5 scenes read real graphics back (9890, 10178, 10338, 10754, 10914);
9378, 10082, 10914 run to the 18000-frame limit (they wait for input or loop) - their reads up to then are kept.

## Sprite table inside the BG map (scenes 5410, 10338, 11074)
In these scenes the game's sprite table copy (VRAM $0800) lies INSIDE its 64x64 background map: the BG uses
columns 0-31 (on screen) and the game puts its own sprites only in slots whose table words fall in columns 32-63
(off screen: slots 8-15, 24-31, 40-47, 56-63). Our 14 entries at slot 18 were drawn as a line of garbage tiles
under the top subtitle in 10338 (visible already in t14). Fix, in order of preference:
1. The engine now writes only the card's own entries (not always 14) into the game's table, and the builder picks
   a run of slots in the hidden columns that no game sprite uses ("in the hidden BAT columns" in the report).
2. If no such run fits: a COPIED private table - the engine copies the game's 256-word table to free VRAM, puts
   our 14 entries in it and points the SAT DMA there (also each time the game itself calls its SAT DMA while the
   card is up; the game's call is then skipped). Needs 256 free (or saved+restored) VRAM words.
3. Neither possible: the card is dropped. 10338 "I kill you too!" (track 11) is dropped this way: the shot fills
   all video memory and the game uses every hidden slot. Before this fix it was shown but corrupted the screen.
10338 "Sir, you just received Kiss of Death." (dropped since the read-back fix: it overlaps the time the game keeps
packed graphics in VRAM, needs 8 sprites, 5+1 free) shortened to "Sir, you got Kiss of Death." (6 sprites, same
pidgin voice; お客さん、あなた今、死の接吻受けてしまった). It fits and shows (build t17).

## The VDC's sprites vs. the game's VRAM sprite table (found in 10338: mountains vanished)
The VDC shows sprites from its internal table, which only a SAT DMA from VRAM fills. In 10338's rock shot the game
DMAs its mountain sprites once, then reuses that VRAM ($0800, inside its BG map) for BG. Every DMA we started to add
a subtitle (direct or copied table) reloaded the BG words instead: the mountains vanished (in every build so far).
tools/satsurvey.py records, on the original disc every 10 frames, the internal table and the VRAM table at SATB
(work/satsurvey/s<sec>.npz). The builder now gives a card a PRIVATE table whenever the VRAM table does not match
what the VDC shows, or the game keeps BG there, or (table inside the BG map) no hidden slot run fits. The private
table = zeros + a SNAPSHOT of the game's on-screen sprites as the VDC has them at the card start (stored after the
card in the blob) + our 14 entries in free slots. If the game itself calls its SAT DMA while the card is up (its
table is valid then), the engine copies the game's table into the private one, adds our entries and DMAs from it
(the game's call is skipped). Hide clears only our entries in the private table (it keeps the game's sprites as
last set). Engine: bank-mode-only routines moved to $3390-$34AF (free after BOOT, except in ADPCM mode, where they
are never called) to make room. Snapshots need a bank mode (not ADPCM): cards that would need one in an ADPCM-mode
scene are dropped for now (see progress).
10338 timing: "Amazons have very much pride." now starts at 7.70 s (was 7.16) - no VRAM free earlier in that shot.
Follow-ups (build t18): snapshots also work in ADPCM (original card) mode: the card window is always read whole
(1072 bytes) and a card with a snapshot keeps 8 + 76*n + 1 + 9*k <= 1072. In a private table our 14 entries now take
slots 0-13 and the game's sprites move down 14 slots in the same order (drawn under our text, as they should be; the
copy-on-game-DMA does the same); game sprites in slots 50-63 are left out while the card is up (3 cards, noted in
the report). Proof: docs/proof/scene5570_all_cards_t18.png, scene10338_all_cards_t18.png.

### Snapshot compaction (t19)
- Full sprite-table survey done (45 scenes; 9378 and 10082 ran to the 5-minute limit, 10914 still running at build time).
- When a snapshot has game sprites in slots 50-63, the snapshot is closed up (same order, gaps removed) instead of
  dropping them. Only scene 8514 "Akane!" (0.7 s, 56 sprites on screen) still loses 6 lowest-priority sprites.

### System Card 3.0 for the whole game (user decision, 2026-12-18)
- The translated game requires the Super System Card 3.0 throughout (not only the ~9 Super RAM scenes).
- On an older card the game shows an English message at boot instead of starting.
- The release readme states this is a change from the original game, needed for the translation.

### Sprite line limit (t22)
- The PC Engine shows at most 16 sprite cells per scanline; past that, the lowest-priority sprites vanish.
- When our card sits in the game's own sprite table after the game's sprites (slot > 0), our text is what vanishes
  (6018: the whole picture is sprites; 5282, 8514, 10754 lost parts of lines). Cards in our own table (slot 0)
  come first, so their text stays whole.
- For those game-table cards only, the build now tries narrower layouts (2-4 lines, then Arial Bold, which is
  narrower than the usual Verdana Bold) at any height in the display window, and picks the one with the least
  overflow. 9 cards were moved; only 8514 "Wait!" (56 game sprites on screen) is still 2 cells short.
- The line check now covers only the time the card is shown (it included the 1 s drawing lead before).
- Considered and rejected: drawing text into the BG layer (6018's BG holds 247 drawn tiles; would need runtime
  merging and BAT save/restore); putting our sprites first there (would cut bands out of the game's picture).
- The white dashes next to cards in 8258/8386 are the game's own speed lines (present without our card).

### Card end restore timing (t21)
- Borrowed VRAM is put back one frame after the card is hidden (after the vblank SAT DMA); before, the VDC still
  showed our sprites for the rest of that frame, now holding game graphics (a black bar in 10338).
- Engine restore flags (PEND, RPH) are cleared at every program load.

### Sprite priority, not only the line limit (t23) - supersedes parts of "Sprite line limit (t22)"
- Among sprites, a LOWER table slot is drawn on top, even if that sprite is set behind the BG. 6018's picture is
  18 big sprites in slots 0-19; our card in slots 20+ only showed through their few transparent pixels (white
  specks). Same cause for 5282 (slot 17), 8514 (slot 18/44), 10754 (slot 35). Confirmed in the emulator: the
  card's sprite table entries and graphics were correct.
- Fix: the build checks (sprite-table survey) whether game sprites in lower slots overlap the card while it shows;
  if so the card gets its own table with our entries first (slot 0) and a snapshot of the game's sprites after
  them. 44 cards now use that (13 were visibly broken before).
- Line limit: real hardware draws 16 sprite cells per scanline (a 32-wide sprite = 2), in table order. The build
  now simulates that per line and survey sample, with our slot, and counts the VISIBLE cells that would vanish
  (ours, or the game's inside the display window). Placement: bottom, then top, else narrower layouts (2-4 lines,
  Arial Bold) at any height, least loss first. About 20 cards end up higher on screen or in 3-4 lines.
- The emulator here does NOT enforce the line limit (the user's Geargrafx config has SpriteLimit = false, and a
  private portable copy with it on still showed 20 sprites on one line in MCP mode; removed again). So line-limit
  effects can't be checked on screen here; the simulation follows the hardware rule.
- Possible later improvement: 16-wide last sprite on a line when its right half is empty (saves a cell).

### Junk sprite entries, layout cap, credits (t24)
- Some of the game's tables hold leftover junk entries (e.g. 00FF 00FF 00FF 00F7; 8514, 10530). They set attribute
  bits the VDC ignores (4-6, 9-10, 14); real entries never do. They no longer count as on-screen sprites: copied
  into our table they drew our own table bytes as a light-blue block (8514 "Akane!").
- Line-limit placement never wraps a card past 2 lines (3-4 line stacks were hard to read); it may move the card
  up or use Arial Bold. Small remaining losses of the game's sprite cells (real hardware only) are accepted.
- Credits rolls (10050, 10754): no moving - the credit names scroll through every line, so moving only put the
  subtitle over them.

### The emulator DOES show the sprite line limit (t25) - corrects the t22/t23 notes
- 8514 "Akane!" moved to y 111 (t24) showed a light-blue gap right of Ranma: exactly the game's last 4 sprite cells on
  those lines (slots 36-37, x 191-255) dropped by the 16-cell limit, uncovering plain BG. So test screenshots DO show
  line-limit loss here (my earlier 20-sprite test was flawed). Proof: docs/proof/scene8514_akane_line_limit_gap_t24_before.png.
- Rules now: a card is moved/re-wrapped only if that loses strictly fewer cells than its usual place. The count can't
  tell see-through cells from drawn ones (no pattern data in the surveys), so cards checked on screen can be pinned to
  their usual place (r1_build.py y_for keep): 8514 "Wait!" (top: lost cells are sky).
- Wording: 8514 "Stay out of this! It's none of your business!" -> "Stay out of this! Not your business!"
  (手出しすんな！おめえには関係ねえ！ - same meaning; fits the line budget at the usual place, no art lost).
- Re-wrap prefers breaks after a sentence end when the sprite count is the same.
Proof: docs/proof/scene8514_cards_clean_t25.png (all 8514 cards whole, no gaps).

### Option 2 chosen by the user (2026-12-18): subtitles stay at their usual place (t26)
- Comparison (docs/proof/line_limit_usual_vs_moved.png): at the usual place the simulated "lost" cells were
  see-through, so no art visibly dropped; a moved card could cut real art (10178 "Amazons? What's that?").
- All 21 cards flagged over the line limit were checked on screen at their usual place (t26,
  docs/proof/usual_place_all_checked_t26.png). One visibly lost art: 8514 "I'll be the one to save Akane!" in one
  line cut a light-blue gap into Ranma's shirt. That card alone (r1_build.py RELAYOUT_ONLY) is wrapped into 2 lines
  at the bottom: nothing lost (docs/proof/scene8514_cards_clean_t26.png).
- The moving code stays for test builds only (env RANMA_RELAYOUT=1).

### Guard's rolling screen (10082/10914) is the game's own gag (t27)
- User saw "the guard fried, scrolling upwards" in my test window. The original disc does the same: the picture rolls
  upward with a junk band ("This CD-ROM² is very delicate machine!"). Run through the same test path, the original
  disc shows the identical coloured band (docs/proof/scene10914_guard_roll_original_vs_build.png: top original, bottom
  build). The band's colours depend on leftover palettes, so they differ from the older recording (made in one long
  session), not because of the translation.
- Extra safety anyway (t27): while it rolls, every tile the background map refers to counts as shown, so subtitle
  graphics never land in tiles the band can display (r1_params ROLL_END_S, work/allbat).

### Title fade-in showed the Japanese menu (t28)
- Found in a power-on play test (my earlier title test only looked after the fade): the title's graphics are still
  being unpacked during its fade-in, so the Japanese menu showed for ~12 frames before TITLEVS rewrote ours.
- Fix: TITLEFIX writes our tiles + map at once, and the palette fade's frame wait ($5F2F, in $5F17) also calls
  TITLEVS (it rewrites only in the 60 frames after TITLEFIX; TFRM starts at 60, so every other fade just waits for
  the frame as before). Proof: docs/proof/title_fadein_japanese_menu_t27_before.png -> title_fadein_english_t28.png;
  whole power-on run (opening, title, PART.1, gameplay) unchanged otherwise: docs/proof/power_on_playthrough_t28.png.

### PART title cards translated (t29, tools/r1_parts.py)
- 8 red "PART.n" cards open some cutscene programs. Their graphics are read raw from the disc into VRAM, and their
  layout comes from a small map in the program (run-length format [hi][count]+bytes, or plain words for 7298;
  base = the program's tile base, $5F3 for 10530). The build re-lays each map: the English is centred (Arial Black,
  as big as the card's own text tiles allow: 17-22 px) and drawn into the card's former text tiles; leftover marks
  that shared tiles with the "PART.n" label are gone. Identical map/tile copies elsewhere on the disc are changed
  the same way (PART.1 at 223/319, PART.3 map at 6146).
- Titles (Viz names; Japanese in brackets):
  1 Ranma's Secret (らんまの秘密) / 2 Class 2-E: Tatewaki Kuno (二年E組 九能帯刀) / 3 The Man Who Followed Ranma
  (乱馬を追って来た男) / 4 The Law of the Amazons (女傑族の掟) / 5 The Martial Arts Takeout Race (格闘出前レース) /
  6 Terror! The Sign Snatcher (恐怖、看板男 - literally "Terror, the signboard man": the dojo challenger who comes
  to take the Tendo dojo's sign) / 7 Breaking Point Showdown (爆砕勝負) / 8 Invitation to the Cat Café (猫飯店への招待).
- Proof: docs/proof/part_cards_japanese_original.png -> part_cards_english_t29.png. The 8 scenes play as before.

### Battle-mode, password and Game Over screens (t30, tools/r1_menus.py)
- Battle mode ("熱闘MODE" on the title): banner 熱闘モード -> "BATTLE MODE" (white, over the dragon; the dragon art
  under the old text is filled in from its surroundings). Fighter name plates (32 x 16 px sprite cells) -> RANMA,
  RANMA (girl), GENMA, KUNO, RYOGA, SHAMPOO in a small hand-made pixel font (Arial would not fit "SHAMPOO").
- Password ("KAO PASS") screen: banner 乱馬的畫面 -> "Ranma's Picture" (re-laid through the screen's map);
  Genma-panda's sign ちがうョーン -> "NOPE!" (his silly "No-o!").
- Game Over (cutscene program 9378) shows the same screen with the password: same banner, sign パスワードだョーン
  -> "PASS / WORD!". It has its own map and tile block; first try changed shared tiles and scrambled it
  (docs/proof/gameover_scrambled_before_fix_t30a.png) - fixed by handling it as its own screen.
- A copy of the password map at sector 10018 is never loaded by anything (only the title program loads the
  password screen, from 9954); it is changed too, harmlessly.
- Proof: docs/proof/menus_japanese_original.png -> menus_battle_password_english_t30.png, gameover_password_english_t30.png.
- t30 is the current release candidate for game 1 (full regression passed; patches in work/release_t30).

## Signs, logos, copyright (2026-12-19, t31-t35)
- User: "any sign in the game should be translated or subtitled"; title logo redrawn in English; copyright translated.
- Sign subtitles (engine cards, note 'SIGN' in tools/r1_script.py SIGNS): START banner, Daikanki, Cat Café/Daikanki (6754);
  Ono clinic, "Dojo-busting!!" (7298); chalkboard "No graffiti!" (8514); Tendo Dojo board (9122, 9250);
  "Special training!" (10530); "Oops! Pandas can't talk." (10082/10914).
- Not subtitled (shot too short or fully covered by speech): 5154 dojo board (speech over the whole shot),
  6754 race map "Here" (1 s gap), 8674 Cat Café sign (fade-in only).
- Opening dojo board (program 4994): new caption via the game's own caption routine (r1_captions NEWCAPS), 3 lines.
- Opening extra data (caption chunk table, title logo) now lives in Super RAM banks $70-$71, read by XLOAD at
  program start from sectors 11356+ (needs the 3.0 card, which the game already requires).
- Title: "Ranma" logo (tools/r1_logo.py) + copyright "© Rumiko Takahashi / Shogakukan", "Kitty Film / Fuji TV".
- Bonus picture screens: small logo -> "Ranma½" (tools/r1_eyelogo.py), 16 copies on disc.
- Still Japanese: ending staff/cast credits (10754, 10914), the letter's "早乙女だよ～ん" scribble.

## Missed animation frames in the VRAM survey (2026-12-19, t37)
- 9122 (and t30): black blocks over Ranma's mouth during "I came to rescue you!". The VRAM survey samples every
  15 frames; mouth flaps last ~8, so the open-mouth tiles looked free and "Thanks to you..." overwrote them.
- tools/vsurvey_dense.py reads the BAT/SAT every 4 frames (every frame for 9122) and ORs the tiles into the survey
  rows (work/survey/s<sec>_dense.npy); r1_params.vram_chooser uses them. Verified clean in t37 (docs/proof).
- Scenes whose bank-mode blob drops cards for lack of VRAM save buffers now go to Super RAM when that drops fewer
  (9122/9250 after the dojo sign card: 3 dropped lines each -> 0).

## t38 regression (2026-12-19)
- Build t38 = signs + title/bonus logos + dense VRAM survey + Super RAM fallbacks (bank or ADPCM scenes that would
  drop cards). All 46 scenes run to the end, every planned card shows (374; t30 388: fewer splits, not fewer lines).
- Lines still not shown (no free VRAM even per the stricter survey): 8802 "Wh-what? How is this my fault?!",
  10338 "Amazons have" + "I kill you too!" + "Don't start trouble in other people's houses!",
  10530 "I'll go look after Ryoga!", 11074 "Ranma, prepare yourself!" (t30: 4 of these; the 2 new are 10338's).
- New check work/cmp_orig.py: test video vs the original-disc recording, aligned on PLAY, ignoring our text.
  t38: no damage found except a KNOWN OLD issue (also in t30): 8258 Cologne/Ranma shot, cards with a private sprite
  table frozen from the game's sprites ("snapshot ... game sprites change during the card"): a patch of Ranma's
  trousers flickers stale for a few frames. Candidate fix later: refresh the snapshot each frame.
- Other flagged differences are intended (English PART titles / password screen) or timing (10082 noise band,
  10754 credits scroll, 9378 post-scene junk).

## Opening: letter note broke Dr. Tofu's shot (found in the t40 full-opening run, fixed in t40 rebuild)
- The opening keeps packed artwork in "unused" video memory $42E0-$789F and copies it back out at frame ~3317
  for the later character shots. The letter-note text was placed at $6000, inside that range, so the Guide /
  Dr. Tofu shot came up with black blocks. Neither the screen survey nor the free-memory check saw this,
  because the memory looks unused on screen.
- Fix: letter note text moved to $3F00-$42BF (free until frame 3311); dojo sign stays at $7A00 (free until 1191).
- Checked: full opening to frame 7000 on the rebuilt t40 - every shot clean; video memory at the Tofu shot
  matches the original except the English name cards themselves ($7A00+).
- Tools: work/op_vrr.py (logs read-backs), work/op_vram_life.py -> work/op_life.npz.

## Ending credits in English (t41)
- Staff (program 10754) and cast/songs (10914) are drawn by the game one 16x16 character at a time with the System
  Card font. Each English line is now drawn in Arial Bold 13 across the row and cut into 16-px pieces. The pieces
  (577, 18 KB) go in Super RAM banks $72-$74, read at boot with the other opening data (XDATA grew from 12 to 22
  sectors, still before the card check). A small hook in unused bytes of each program copies a piece in place
  of a font character. Rows keep their original places, so the scroll stays in time with the song.
- Characters are drawn in pairs (32x16 sprites), from a ring of 64 glyph cells. Lessons from testing:
  - every line needs an even number of pieces (otherwise the next row shifts by half a sprite);
  - wholly blank pairs are skipped instead of drawn, so English rows use far fewer cells than the Japanese ones;
  - the rows on screen together must need no more than 62 cells. To fit, the opening song's singer row
    is just "Etsuko Nishio", the song titles have no quote marks, and the ending song's composer line is
    "Music & Arr.: Kenji Kawai".
- Lines are nudged up to 16 px off centre where that saves a pair (not noticeable on screen).
- Two subtitle cards play during the staff scroll ("The Blue Thunder of Furinkan High.", "Explain yourself,
  Ranma!"). They used to share sprite entries with the scroll, which jumbled the credit rows for a few seconds
  (also in t30/t38). The scroll now uses entries 14-63 and the cards always use 0-13 (r1_params.CREDIT_RING).
- Proof: docs/proof/credits_t41.png (original vs t41, same moments).

## Credits wording (from the approved docs/credits_draft.md)
- "(Serialized in Shogakukan's / Weekly Shonen Sunday)" uses two rows (the second was blank in the original).
- Cast is in two columns (role, actor) as in the original; "Shampoo's Dad" / "Banjo Ginga" keep their two rows.

## Borrowed-VRAM save buffers mixed up (found in 8258, fixed in t42)
- Symptom (old, also t30/t38): in 8258, after the first subtitle card, a 64x8 band on Ranma's trousers showed
  wrong graphics in one pose of his run, for the rest of the shot.
- Cause: a card that borrows game VRAM saves it into one of two buffer halves (card count k: half k%2) and puts it
  back when hidden. In the card builder another loop reused the name k, so the count jumped (1, 59, 34, 28) and two
  cards in a row could get the same half: the second card's saves overwrote the first card's, and the first card
  "put back" the wrong graphics. Fixed (tools/r1_blob.py). Traced live with work/trace_sv.py; 8258's borrowed
  VRAM now matches the original after every card (work/vcmp3.py).
- Affects every scene where a card has a sprite snapshot; all scenes rebuilt (t42).
- Two safety changes made while chasing it, kept: the engine draws nothing in a frame where a put-back is
  still pending; a card also avoids the pairs of a card that ended when it starts preparing.
- The every-frame survey of 8258 (STEP 1) replaces the 4-frame one (Ranma's run alternates every 4 frames).

# Game 2: Ranma 1/2 Toraware no Hanayome (started 2026-12-19)
## How the game shows text
- A command adventure with a 4-line text window (12x12 System Card font, 16 cells a line), voiced lines.
- Script: per scene a block (bytecode + messages "#ggg_nn" + data); a message is found by name (scan for '#').
  Encoding: tools/r2_text.py (1-byte hiragana/katakana, SJIS kanji, control codes 01-0F).
- The list window (Talk/Look targets etc.) uses the same window routine; its strings are SJIS in each block's
  command section (tools/r2_names.py: 143 strings); 6 cells wide.
## English approach
- English mode code 08 (unused by the game); two ASCII letters share one 12-px cell (hand-made 5x9 font,
  tools/r2_font.py), so 32 letters a line. Patches in tools/r2_engine.py (main program, free space $995F-$9FFF).
- Many scene blocks are nearly full (English is ~2x the bytes), so all English messages live in Super RAM:
  the boot check (tools/r2_cardcheck.py, sectors 39032-33 of the empty end of the data track) loads the store
  (sectors 39040.., font + index + bodies, 65 KB) into banks $68.. and ENLOOK copies the wanted message into a
  buffer. => System Card 3.0 required, as for game 1 (same readme note). The original needs only CD-ROM2.
- Messages keyed by name; 301 names exist in more than one copy, 43 with different wording (mostly orthography
  or leftover data); one English text per name.
- Layout (tools/r2_en.py): speaker tag "Name:" in the name colour of the Japanese; Japanese brackets and
  mid-text waits (03) dropped; voice waits (0B) and window clears (05) kept; lines wrapped to 31 letters and a
  blank half-cell left at the end of each page for the button icon (it covers the last letter otherwise).
- Names (Viz where they exist): Ranma, Akane, Genma (speaker "おやじ"), Soun, Kasumi, Nabiki, Kuno, Kodachi,
  Principal, Shampoo, Cologne, Mousse, Ryoga, P-chan, Happosai, Tsubasa (Kurenai), Cat Cafe, Furinkan High,
  Joketsuzoku. Game-only names: Sanpakutei (三白帝), Charsiu (チャーシュー), Aho Palace (アホウ宮), Baishon tribe
  (バイション族), Ice Blossom of Love (愛氷花), Brainboost Pill (健脳胆), Dragon Whisker (竜のヒゲ),
  street advertiser / "Chindon Man" (チンドン屋), Gatekeeper (門番), Masked Man (仮面の男).
- Puns: 才色兼備 misread -> "Ac... com... plish"; 中国 (China) vs 中国地方 -> "Chugoku... the Chugoku region".
- List window (Look/Talk targets etc.): 143 names in text/r2_names_en.txt (max 12 letters = the 6-cell box);
  topics "Xの事" written "X?". LCOPY (hooked at $56A2) looks each up in a table in Super RAM bank $69.
- Save/load texts: the game copies them with TII from RAM it reads off the disc; we point those 18 copies (and
  the battle "can't save" message) at English in the main program. "Save "/"Load " are 6-byte chunks because
  the game overwrites a text's first 6 bytes with the Load chunk when loading. Files named "Ranma 1-4".
- Title screen (boot program): English logo "Ranma" (same style as game 1), copyright in English,
  NEW GAME / CONTINUE, "Translation by shadwolf-labs". Done as a VRAM patch after the picture is unpacked
  (hook $5170 -> stub in the boot program's padding at $5F9B), data in Super RAM (tools/r2_title.py).
- Game subtitle とらわれの花嫁 -> "The Captive Bride". PART 1 card: title + chapter "I'm gonna get / 100 points!"
  (sprites); VRAM patch at $91CF (tools/r2_part.py). The card's animation rewrites map rows 8-9, so tiles shown
  only once are rewritten in place instead of remapped. Only one PART card exists in this game.
- Opening panda signs ("アドベンチャーゲーム らんま½が / はじまるよ～ん!!") -> subtitle "The adventure game Ranma ½ /
  is about to begiiin!!" while the last pose is held (256 frames, hook $8F67), drawn into the plain bottom rows
  of both map pages (the animation flips pages) with saved/restored map words (tools/r2_panda.py). Sprites were
  tried first: the game's vsync handler rebuilds the sprite table from its own object list, so they get wiped.
- Command icons -> LOOK, TALK, TOUCH, THINK, FIGHT, MOVE, SAVE/LOAD (game font capitals, gold on the panel);
  frame logo らんま -> "Ranma" (½ kept). One sprite file, patched in every exact copy on the disc
  (25 cells, 137 copies; tools/r2_icons.py). Icon = 32x32 block + 16x32 strip (right for Look..Think, left for
  Fight/Move/Save).
- 2026-12-20: FOUND that the English engine was only in the chapter 1 program; chapters 2 and 3 (programs at
  sectors 16399 / 30343, loaded by the chapter loader $4D71 from the table at $4D65) have their own copy of the
  text code at other addresses. r2_engine now builds the engine per program; addresses are mapped from chapter 1
  by r2_progmap (matching surrounding code, program-address operands ignored; every site must match cleanly).
  Free space: ch2 $9498 (2920 bytes), ch3 $94BE (2882). Verified in t20: ch2 "The coastline of the Tottori Sand
  Dunes.", ch3 "Akane: Ugh, I hate skiing!" (forced chapter load: $2C20 = 2/3, PC = $4D71).
- Voiced scenes (no text): subtitles as sprites (tools/r2_subs.py, text/r2_subs_en.txt), rendered at runtime from
  the game font, timed by the game's own track clock, hooked into each program's vsync SAT copy. VRAM writes only
  when the game allows them ($63 != 0, $2272 != 1) or when the main code is idling in the BIOS vsync wait.
- 2026-12-20: Voiced-scene subtitles borrowed a fixed VRAM area ($1D4-$1FB). The scenes use it (t04: subtitle
  over scraps of Ranma's mouth). A survey of whole scenes (work/r2_ssurvey.py) found no area free in every
  scene, and "free" areas like $190 hold the command icons, which are loaded once and must survive. Decision:
  save and restore. Each card picks 32 cells that the original scene leaves idle while that card is up
  (time-resolved survey work/r2_tsurvey.py -> tools/r2_cells.py; margins 0.5 s before, 1.5 s after). The
  engine saves those cells before drawing and writes them back when the card goes. The BG map is 64x64 in these
  scenes (MWR $50, cells $00-$3F) and the bottom half is shown (BYR 256), so the map area is never used.
- Super RAM: subtitles now 2 banks per chapter at $8000-$BFFF (ch1 $77-$78, ch2 $79-$7A, ch3 $7B-$7C) plus a
  shared scratch bank $7D at $C000 (line buffer + 4 KB saved VRAM). The vsync handler restores MPR4-6 itself.
  $7E-$7F stay free for the PART 2 / PART 3 cards.
- t04: the banner 中国四千年の歴史 gets "(Sign) China: 4,000 Years of History" around the spoken line.
- 2026-12-20: The game's track routine has a "wait for the track to end" ($5228 ch1 / $5112 ch2 / $4F69 ch3) that
  clears $2E39 (stopping the game's clock) while the audio plays on. The subtitle engine keeps its own clock
  from the game's last time while $2E20 still holds that track, and stops it once the track's last card is past
  (so it never counts on in gameplay). Without this, track 4's last line and all of track 8 never showed. The
  build checks that no card ends after its track's audio (work/r2_tracklen.json).
- Cards must end before a scene's picture load (the whole VRAM changes): r2_cells reports the latest safe end.
  t04 "And our destination is..." now ends at 16.9 s (load at 17.4 s).
- Verified (t23): track 4 scene clean with all 9 cards (docs/proof/r2_t04_subtitles_t23.png); VRAM after the
  scene equals the original except for the English icons/text that already differed before (work/r2_vcmp.py).
- 2026-12-20: PART 2 card (ch2 $906D) translated (tools/r2_part2.py): BG title "The Captive Bride" (the card's
  map is shown 64 px right, so only map x 0-180 is visible; the original title is cut too), chapter sprites
  "Deadly Bride Training!!" (死闘！花嫁修行!!). Hook at $90F1 (JSR $4E5E, before track 13). No VRAM stays free
  while this card shows (the game loads the next scene's graphics meanwhile), so English pieces that land on the
  shared blank tile reuse title tiles that become blank (their own map cells point at the blank tile $100).
  Patch: 7.8 KB in bank $7E (+$7F). Proof: docs/proof/r2_part2_card_t26.png.
- Tooling: debug_run_to_cursor returns at once (the emulator keeps running), so "stops" taken with it were random
  moments. tools/ggbreak.py stop_at() uses a real execute breakpoint + debug_get_status; all hook probing uses it.
- t14 sign "鳥取砂丘" -> "(Sign) Tottori Sand Dunes" (0.5-11.0 s). Quiz question cards extended while the
  question text stays up (t06 17.6, t07 17.6, t09 17.2 s).
- t15 10.8-12.6 (Ranma's dream shout) re-transcribed from a clip: てめえのような跳ねっ返り、俺だって! -> "As if I'd want a tomboy / like you either!"
- t31 12.8-14.4 re-transcribed: ウォーアイニー、ランマ (Shampoo, Chinese) -> "Wo ai ni, Ranma! / (I love you!)". t16 あっ / t22 あの (gasp, line tail) left unsubtitled.
- Panda sign scenes inside the chapters (all play CD track 3):
  * ch3 start ($8222 -> panda copy $9116, then PART 3 card): "気を失っている場合か、乱馬!? / その頃 あかねちゃんは…"
    -> "(Sign) Is this any time to be / passed out, Ranma!?", "(Sign) Meanwhile, Akane..." (cards on track 3, ch3 only).
  * ch2 has one panda routine ($8DEF) with sign sets 0/1 (scenes $8513 and $87B5 of the scene table $6C62), both on
    track 3, so a stub after the play call sets $2E20 = 61 + set (virtual tracks; only the play routine reads
    $2E20). Set 0: "嗚呼!らんまの運命如何に!? / 主人公がいなくなった?こりゃ困った…! / あかねになって乱馬をさがそう!!"
    -> three (Sign) cards on t61. Set 1 (t62) could not be shown by forcing (the scene crashes outside real play),
    so it has no cards yet: it shows no subtitle rather than a wrong one.
  * The ch1 opening panda (ch1 $8EF7, set 0 only) keeps its map-text subtitle (r2_panda.py).
- 2026-12-20 (user play-test): the morning scene's panda signs (track 27, たるんどる!! and お…寒…) are held WHILE the
  others talk, so a sign card after the dialogue came too late. The subtitle engine now takes '^' before a card's
  first line: that line is drawn at the top of the screen (sprite y 6) while the second line stays at the bottom,
  so a sign and a spoken line show together. Sign cards end before the panda's pose changes (the pose load
  overwrote the card's cells for a frame at 10.2 s otherwise). Build t29. Proof: docs/proof/r2_t27_panda_signs_top_t29.png.

### Morning panda signs re-timed from a real New Game (t30)
- 2026-12-20 (user play-test of t29): the sign cards came too early and the second sign had none. Cause: my test jumped
  straight into the chapter-1 program ($913C), which skips a picture load, so its pictures ran ~2.5 s EARLIER than real
  play. Real New Game times (captures/r2_nd): sign 1 up 5.7-12.4 s, pose change 12.45-13.4, sign 2 up 13.5, black 17.95.
- t27 cards re-timed to those; new survey work/r2_tsurvey/part1n.npz (a real New Game from work/r2_orig_title.state)
  added to the cell picker. Verified with a real New Game on t30. Proof: docs/proof/r2_t27_panda_signs_realplay_t30.png.
- Lesson: check scene timing by real play where it can be reached; a jump into a program can skip loads.

### Panda scenes checked by the game's own chapter hand-offs; card-end junk frame fixed (t31)
- User can't play to chapters 2/3, so: real New Game -> chapter 1 idle (work/r2_t31_play.state) -> chapter 1's own
  hand-off code ($422D: LDA #$82, STA $2C20, JMP $4D71) -> chapter 2 loads as in play (PART 2 card, dunes) ->
  idle (work/r2_t31_ch2idle.state). Chapter 2 panda via the game's scene dispatcher ($2CA7 = 0, PC $6CB0);
  chapter 3 start via chapter 2's hand-off ($4205: LDA #$83). Scripts: work/r2_chain.sh, work/r2_natural.py.
  Result: t61 and t03 cards match the signs (the scene-routine jumps used before were accurate for these).
- Found: when a card ended, the borrowed sprite cells were written back in the same vblank the VDC had already
  copied the sprite table, so for ONE frame the card's sprites showed the old cell contents (junk strip at the
  bottom). Every card end in game 2 had it. Fix (tools/r2_subs.py): hide first, restore the cells next frame (PEND);
  a new card needing other cells also hides first. Verified frame by frame: the junk frame is gone.
  Proof: docs/proof/r2_t27_morning_signs_t31.png, r2_t61_ch2_panda_handoff_t31.png, r2_t03_ch3_panda_handoff_t31.png.

### Load-screen line is the original game's (2026-12-20)
- User saw a thin line across the Continue/load screen that changes with the background. The untouched Japanese disc
  shows the same line at the same place (the point where the game splits the screen between picture and text box).
  Not caused by the translation; left as is. Proof: docs/proof/r2_load_screen_line_orig_vs_t31.png.
  User checked the original in their emulator too and agreed it is an emulator fault, not ours (blue one-line band).

### Game 2 subtitles were stuck on the US System Card: fixed (t32)
- 2026-12-20 user play-test (US TurboGrafx Super System Card 3.0): "What the hell, Pop!" stayed up, no sign cards.
  Cause: the engine only touches VRAM when the game idles in the BIOS vsync wait; I had hard-coded that loop's
  address from the JAPANESE card ($E3C1-$E3C5). On the US card the same loop is at $E3DA-$E3DE, so the engine almost
  never ran: cards froze on every voiced scene. All my earlier checks used the Japanese card, so they missed it.
- Fix (tools/r2_subs.py S_X): pick the range by the card (CMP opcode $CD at $E3C1 = Japanese, at $E3DA = US).
  Verified with the US card on a real New Game: docs/proof/r2_t27_signs_US_card_t32.png. Game 1 has no such check.
- From now on test game 2 with BOTH cards (work/r2_uschain.sh = US card).
- 2026-12-20: t32 re-checked with the Japanese card too (morning signs, ch2 panda, ch3 panda, no junk frame at card end): all pass.

- 2026-12-20 (game 2, t34): user saw a one-frame flash at each subtitle change in the morning scene. Frame-by-frame
  (US card) showed two faults: (1) new glyphs drawn into the cells while the old card's sprite table was still
  latched -> one frame of mixed text ("Fool!  ll, Pop!"); (2) on long two-line cards the render ran so long in
  the vsync interrupt that the game's own vsync work ran late -> one torn/shifted picture frame (also in t32;
  not in the original). Fix: a card change is spread over frames - compose line 0, compose line 1 (old card
  still shown), hide, then upload cells + show. Result on t27: no mixed frames, no tears; one blank frame per
  change. Proof: docs/proof/r2_t27_card_changes_clean_t34.png. (The original itself has one torn frame at the
  panda's pose change - not ours.)

### Chapter 2 panda sign set 1 (t35)
- 2026-12-20: Scenes in ch2 are started by the game's script (command $6CAA -> JSR $6CB0 with the scene in $2CA7),
  so jumping PC to $6CB0 leaves no return address: scene 2 (panda set 1) crashed. A 18-byte stub in free RAM
  ($3F80: LDA #1/STA $2CA7/JSR $6CB0/LDA #2/STA $2CA7/JSR $6CB0/BRA *) plays the mountain scene (t29) then the
  panda exactly as in play. Set 1 is one sign pair "さて、その頃 / 乱馬は？" (up 3.3 s, the scene returns at 7.4 s;
  no button wait) -> "(Sign) Now then, meanwhile... / What about Ranma?" on virtual track 62, 3.4-7.1 s.
  Survey work/r2_tsurvey/panda1.npz (original disc, same stub). Check script: work/r2_p1chain.sh <build>.
  Proof: docs/proof/r2_t62_ch2_panda_set1_t35.png.
- Incident: a Python edit without encoding='utf-8' wiped text/r2_subs_en.txt; restored from the Edit-tool file
  history and proven by a byte-identical rebuild of t34 before any change.

### PART 3 card in English (t37)
- 2026-12-20: PART 3 card (ch3 $93D0, track 18) translated by tools/r2_part3.py: game title "The Captive Bride"
  (Georgia bold, as PART 2) and chapter "An Ice Blossom / of Love for You" (Impact, two lines: it must stay left
  of Ranma's picture, sprites from x 128). All the Japanese here is BG; the "PART 3" band is already English.
  The card's VRAM does not change from the fade-in to the fade-out, so the patch is written once by a hook at
  $9408 (LDA #1 / CLX before LDY #$0C / JSR $4C31). First try hooked the JSR $4C31 itself: the stub clobbered
  the fade's A/X/Y and only 3 of Ranma's 12 sprites showed (t36) - fixed by hooking before the set-up.
  No spare VRAM used: cells that become plain background point at the plain tile, freeing lettering tiles for
  the English (149 tiles rewritten, 140 map cells repointed). Proof: docs/proof/r2_part3_card_t37.png.

### Every voiced scene checked on the US TurboGrafx card (t37)
- 2026-12-20: work/r2_states_us.sh makes US-card states for a build (title, t26, t27, ch1/ch2/ch3 idle);
  work/r2_usscenes.sh runs every voiced scene (New Game for t26/t27, hand-offs for t14/t03, the stub for t62,
  forced routines for the rest) and work/r2_cardsheet.py crops the subtitle strip at each card's middle.
  All cards of tracks 26 27 4 5 6 7 8 9 11 14 29 15 16 17 61 62 3 19 20 21 22 31 show the right text on the US
  card (cards past the game's frozen clock checked by eye). Proof: docs/proof/r2_all_scenes_US_card_t37.png.

# Game 3: Ranma 1/2 Datou, Ganso Musabetsu Kakutou-ryuu! (started 2026-12-20)
- Same kit as game 1 (same CD loader, scene-program structure, BIOS-font captions, PART cards): the game-1 subtitle
  engine is reused unchanged (tools/r3_engine.py loads r1_engine.py as a second module with game-3 constants).
  Survey/parameter tools take RGAME=3 (tools/rgame.py); game-1 defaults are unchanged.
- Like games 1 and 2, the translation needs the System Card 3.0. Game 3 itself uses Super RAM banks $68-$77 on a 3.0
  card; $78-$7F were never touched in a title -> stage-1 run, so: blobs in $78/$79, engine body in $7A, extra data
  from $7B. Every scene runs in banked mode (only the stub page $3F00-$3FFF is resident). To re-check on later stages.
- Game 3 reaches many routines through jump tables, so the call-site planner also takes vsync/SAT-DMA calls that
  start a routine or follow a JMP/branch/INC/STA/CLI (tools/r3_patch.py); every such case was checked by disassembly.
- Cut lists: the track's first 10 s matched against the recording from the CD_PLAY estimate on (0.99+ correlation);
  game 1's 40-s window gave weak matches here (tools/r3_cuts.py).
- Scene 3202 (mosaic copy of the bathhouse scene, loads only itself, loops) is not part of play: not subtitled.
- Script: tools/r3_script.py from Whisper large-v3 (whole-track + per-speech-region passes, unsure lines re-heard).
  Names: Kodachi's "Ranma-sama" -> "Ranma darling"; Ukyo "Ucchan"/"Ran-chan"; 飛竜昇天破 -> Hiryu Shoten Ha;
  博打王キング -> the Gambling King; 格闘新体操 -> Martial Arts Rhythmic Gymnastics; the Guide keeps broken English.
- First test build t01 (scenes 4770, 4802): subtitles show (captures/r3_t01_4802_sheet.png).
- Loader fix (before any user test): game 3's own loader copies differ (the opening's copy has SEI/CLI around the
  CD read, the stage copies don't), which put REST 4 bytes apart, and the engine calls REST at one fixed address.
  A cutscene loaded from a stage would have jumped into the middle of the code. Now every copy has the same layout
  (NOP where the original has no SEI/CLI), so the game's behaviour is unchanged.
- PART cards: the game-3 card field is a patterned 2 x 2-cell tile set, so the English is drawn over the pattern
  (black text with a yellow edge, as in the originals), and the card's map is re-encoded whole (tools/r3_parts.py).
  Titles: 1 Battle at the Bathhouse (バトル・ザ・銭湯) / 2 Kodachi, the Black Rose (黒バラの小太刀) /
  3 Okonomiyaki Ukyo (お好み焼きの右京) / 7 The Love Pills (恋の丸薬); the rest come after all scenes are recorded.
- Title screen: its picture is compressed, so a hook (run from the title script, after the picture is drawn and
  before the fade-in) will read an English BAT + tiles from the free sectors into VRAM. Work RAM $3000-$3FFF is
  untouched by program 3330 (opening part 2 + title), so the hook code can live there.
- Character labels drawn in the game's own pictures: "OBABA" over Cologne -> "GRANNY" (user's decision,
  2026-12-20: it's what the label means, rather than her name).
- Title screen done (t07, docs/proof/r3_title_english_t07.png). How it works: the loader sends program 3330 down the
  engine path; the engine image's PRE reads the T3 image (code + English BAT) to $3600 and T3INIT patches, in RAM
  only and only if the bytes match: the title script's picture entry -> TFIX (draws the picture, reads the English
  tiles into VRAM, restarts the title music which the read stopped - otherwise the menu leaves for the demo), and
  the script player's fade-in jump -> TPOST (right after the title picture only: English BAT over the game's,
  which the game writes at the script's end). Fades in from white with no trace of the old logo.
  Menu: KAO PASS -> PASSWORD, 熱闘MODE -> BATTLE MODE (game-1 precedent). Subtitle: "Down with the Founder of
  Anything-Goes Martial Arts!". Credit "Translation by shadwolf-labs" under the logo.

### Game 3, 2026-12-20/21 night
- PART cards 4/5/6/8 titles: "Ryoga, the Wanderer" (さすらいの良牙), "The Principal Returns" (帰ってきた校長),
  "Mousse Attacks!" (ムース襲来), "Hiryu Shoten Ha" (飛竜昇天破, the Viz romanization of the technique). Cards 4 and 8
  sit in a 64-wide BAT (r3_parts.BATW).
- Scenes 9378 (game over/password: voice clips start mid-track and cross a track change) and 4994 (the opening,
  started by the boot program before the engine exists) are left out of the scene engine; both need their own
  hooks (logged in progress.md).
- Two lines find no free VRAM at their time (5410 "When the match is over...", 7298 "My name is Mousse!"); the only
  room is 1.75-4 s earlier, too far from the voice. Left for now (no shift file).
- Card check: game 1's r1_cardcheck reused, parameterized (sector, load). Game 3 boot record loads 17 sectors from
  4994; the check goes at sector 10951 (after the title tiles). Game 1 output verified byte-identical.
- Test runs: at most ONE emulator of mine at a time (user asked why ~8 were spawning, 2026-12-20 late).
- Game 2 t38 (2026-12-21, user play-test): the kick after the panda signs (t27 19.3-20.9 s) is Ranma's battle cry
  とりゃーっ! (Whisper, twice; voiced 19.3-20.7). Subtitled "Hyaaah!" on the kick screen. Shown in a real New Game
  (docs/proof/r2_kick_sheet_t38.png); the scene's end frames are identical to t37.
- Game 2 t39 (2026-12-21, user play-test: "small spoken word balloons ... in the intro"): the attract chase's
  hand-drawn shouts are part of compressed sprite art. User chose captions over an in-place redraw.
  tools/r2_intro.py: hook $5D14 in the boot program (the sprite list $2620 is built, TIA to the SAT follows) ->
  stub after the title stub -> Super RAM bank $7F +$14F0 (the free tail of the last bank: Super RAM is otherwise
  full). Each frame: find on-screen entries (SAT y $20-$FF) by cell + size; captions in sprite slots 56-63, cells
  $1E0-$1ED (VRAM $7800; the intro only uses $1D0/$1D1/$1DF up there).
  Kuno やーっ "Yaaah!" / とうっ "Hyah!" above the top bar (pose cell $100/$110 + partner $108/$10C; both poses at
  once = the opening portraits, ignored); Ryoga あかねさーん "Akaneee!" and the island balloon グ〜 (Akane's stomach)
  "*growl*" below the bottom bar. Verified: frames 0-599 of the intro compared with t38: captions only in 496-588,
  every frame outside the caption strips identical; the island caption shows with its balloon (frame 639) (one scene-change edge frame at 173 differs by a frame of timing, no caption). New Game through the t27 kick
  identical to t38. Proof: docs/proof/r2_intro_captions_t39.png, r2_intro_growl_t39.png.
- make_release.py takes the game number (1/2/3); game 2 dry run on t39 OK (Redump check, round trip).
- Game 3 t10 (2026-12-21 night): the opening (program 4994, track 18, 7 lines) is subtitled. It is loaded by the boot
  program, not the game's loader, so the card check now (r1_cardcheck build(then=...), game 3 only; game 1 output
  unchanged) reads the engine image after the program and enters BOOT past its JSR REST (the loader isn't installed
  yet), with $F8-$FF = the program's read arguments.
  Freeze found and fixed: the opening keeps a once-only flag at $3FFF (0 at power-on -> it checks the save memory,
  then stores $FF). That byte was the high byte of the engine's sprite-hook vector, so the hook jumped into the BIOS at
  the dojo->close-up change. Game 3's engine variables now end at $3FFE (r3_engine: OPEN3FFF pad) and $3FFF is 0.
  Also (game 3 only): RSYNC skips CD_SUBQ while the drive is busy (BSY): the opening loads with a per-sector callback
  that runs its animation, so a hook can run inside a CD_READ. Verified: power-on -> opening -> cave on the JP card
  with all 7 cards (captures/r3_boot10).
- Game 3 lines that had no room, placed (t10): 9154 "No ordinary gambler" joined to "I am the Gambling King." (flashes
  5.5-7.4 s); 10178 "Where am I?" starts 0.26 s early (a black at 8.54); 7298 Mousse lines given split points (the
  second starts 1 s late: VRAM); 5410 Kodachi: "I look forward to it. / When the match is over, Ranma darling will be
  mine! Farewell!" from 28.5 s as two cards (no free VRAM at all 30.9-36.5 s while she leaves). 0 dropped lines now.
- Game 3 t11: the captions of the opening's second half (program 3330, Happosai's return: 9 strings of 12 BIOS-font
  cells) are English (tools/r3_captions.py): text rendered centred over the same 12 cells, cells with ink get codes
  $F0nn, GLYPH (in the T3 image) answers them from a chunk table that T3INIT reads to work RAM $3000-$356A (sector
  10954). Super RAM bank $7B could NOT be used: the opening's second half writes it. Lines: Master...! / Long time no
  see! / Back then, / leaving me alive / was your mistake! / May you rest in peace... / It's not too late, even now! /
  Beat me, / and this is your reward!  Proof: docs/proof/r3_opening2_captions_t11.png.
  Same strings also sit in program 4802 (sector 4838): not changed yet (open item).
- Game 3 t12 (2026-12-22 night): the opening's cast-picture name labels use the Viz names (tools/r3_labels.py):
  RYOUGA -> RYOGA, UKYOU -> UKYO, HAPPOUSAI -> HAPPOSAI (letter cut, letters after it moved left; the labels are no
  longer exactly centred, by half a letter, which keeps the data small), KUNOU -> KUNO (U erased, collar filled in),
  MOOSE -> MOUSSE, KOUCHOU -> PRINCIPAL (built from the game's own letters: the label font's G/R/A/Y from RYOUGA, N/U
  from SOUN, C from KOUCHOU, M/O/S/E from MOOSE; P, I and L drawn in the same style from R), OBABA -> GRANNY (user's
  choice; drawn into Cologne's sprite cells over her robe, old name erased from the surrounding colours).
  How: the pictures are compressed and shown through a mosaic transition that copies each frame from a second copy
  of the tiles elsewhere in VRAM. A 3.9 KB routine + data block is read by T3INIT to Super RAM $7F:$1000-$1FFF (the
  only free RAM there: the program's start-up load fills $68-$7F up to $7F:$0FFF; snapshots showed the rest unused
  through the opening and title) and runs before each of the program's 9 vsync waits and at the fade-in: for each
  picture whose map (two signature cells) is on screen it writes the new tiles (into the mosaic's source copy where
  there is one), the new map cells and Cologne's 6 sprite cells. Picture 8220's reference was re-dumped from its
  settled state (the old dump was a mid-mosaic frame). Cost: the opening runs frame-for-frame as before (checked).
  Proofs: captures/r3_labels12 (strips of each picture's arrival).
- Game 3 t13 (2026-12-22, ~02:00): two fixes found while tracing where the opening's caption strings also live.
  1. Program 4834 (22 sectors) is the game's own copy of the opening's second half + title for System Cards without
     Super RAM (4994 picks it only then). It also is what the game loads to return to the title (password screen 9986
     with $D3=$FF, programs 6178, 6530, 9954). Those 5 loads now load 3330 (31 sectors, as 4994 does on a 3.0 card),
     so the title is always the English one. 3330 handles $D3=$FF the same way (title without the opening): checked,
     captures/r3_t13_title_sheet.png. The translation needs System Card 3.0 anyway, so 4834 is never needed.
  2. Engine bug (game 3 only, present in t11/t12): BOOT finds the loaded program in a scene table of 6-byte rows
     with an 8-bit index, which reaches 42 rows; game 3 has 46 scenes. Any program at sector >= 5120 that is not in
     the first 42 rows made the scan wrap forever: the password/continue screen 9986 (loaded after every Game Over
     and cutscene that offers a password), scenes 9058, 9154, 10178 and every other high program froze on load. Fix:
     the table is stored as 6 columns (r1_engine SCN_SPLIT, set by r3_engine), so the index counts scenes, up to 255.
     Games 1 and 2 are unchanged (game 1: same code, 20 scenes, and an assert now stops a non-split table above 42;
     game 2 has its own 16-bit scan). Verified: 9986 shows its screen and continues into the stage on t13.
  Note: tools/r1_build.py now stops early because captures/rec/index.json was cleaned up; build_t42 (game 1's
  candidate) is already built, so this only matters if game 1 has to be rebuilt (the index would need re-recording).
- Game 3 t14 (2026-12-22): the big red まさに悲劇 / GAME OVER sign at the end of all 13 losing scenes is subtitled
  'Sign: "Truly a tragedy..."' (r3_script.SIGNS, note SIGN). Times found from the original-disc recordings by the
  sign's own red (182,0,0) pixels (work/r3_gameover_times.json): from 0.4 s after it lands (and after the last spoken
  line) to 0.3 s before the end-of-scene fade. Most signs outlast their CD track: fine, the engine counts frames
  when the CD is no longer in the scene's track. Checked on t14: 4802 and 9058 (captures/r3_t14_*_sheet.png).
  Not subtitled (logged for review): the 18禁 card in 9058 (a 0.4 s flash between two cuts, too short to read a
  card), and the deed sheets 天道家 / 茶の間 / 天道早雲 in 9154 (up only while the Gambling King talks without a
  gap; his line "The Tendo house is now under my control" says what they are).
- Game 3 t15: ending credits (programs 8386 / 8482) in English: tools/r3_credits.py, wording docs/credits3_draft.md
  (for review; uncertain readings marked). The game draws each credit character as a 16x16 sprite from the BIOS
  font; now each cell holds two characters of an 8x16 font (Consolas Bold 14) and the program's glyph routine
  ($5F6E) copies them from a font table that rides at the end of the scene's subtitle blob in Super RAM bank $78
  (mapped only while it copies). Page texts and sprite records are rewritten in place (3482 of 3492 bytes), headers
  (Cast, Game Part, Visual Part, Graphic Designers, Special Thanks) stay on screen for the pages after them as in
  the original (their SAT clear points patched to the new header sizes). Limits respected per page: <= 64 sprites,
  <= 16 per row, VRAM $6000-$7200 (the original's own range).
- Game 3 t18: bug found in 9154 (the Gambling King special) and fixed. Its shared "vsync + palette upload" routine at
  $5137 is also what the SPECIAL PART card's cycling squares and the sunburst behind the deed sheets call every frame.
  The build sent every palette-upload vsync to FADEV (hide the card: a fade is coming), so each card there was taken
  down the frame it was shown: the card title, "Ranma Saotome!", "You seem to have come a little too late" and
  "Behold! The Tendo house..." never appeared (t13-t17). Found by tracing VRAM writes to the card's sprite table
  (work/r3_satbp.py). Fix: r3_build FADE_AS_FRAME = {9154: {$5137}} (that site runs the normal FRAME hook; the cue
  times keep cards clear of the real fades). Checked on t18: all 9154 cards show (captures/r3_t18_9154_all.png).
  To find any other scene with the same trap, work/r3_fadecheck.py runs every scene and logs each fade-hide that
  comes more than 15 frames before the card's own end.
- Game 3 t16/t17: the hidden "cursed software" screen (10338: このソフトは呪われているぞ / このソフトで遊び続けた者は /
  やがて死ぬ・・・・・) in English: "This software is cursed! / Those who keep playing it / will die before long....."
  (tools/r3_curse.py; same 8x16 font trick as the credits, font in the program's unused padding). The black blocks
  on the face are the original's own (captures: docs/proof/r3_curse_t17.png, original above, English below).
- Game 3 t19: work/r3_fadecheck.py on t18 (all 46 scenes) found the 9154 fault in 5602, 6018, 6114, 6754, 8002, 8578,
  8674 and 8962 too (cards taken down a few frames after showing). Every program has the same shared palette-upload
  routine (`JSR $E07B / TIA ...,$0404,$0400 / RTS`); it is never a fade loop (those have DEC $2E9D after the TIA).
  r3_build now sends all such sites to FRAME (46 sites across the subtitled scenes); the 98 counted fade loops stay
  FADEV. Results: captures/r3_fadecheck_t18.json (before) and _t19.json (after).
- Game 3 t20: password screens in English (docs/proof/r3_password_t20.png).
  * 9986 / 9954 (the dragon screens; their menus were already English): header 密碼的畫面 -> "PASSWORD SCREEN" in a
    hand-drawn bold 11-px font over the key pattern (tools/r3_pwscreen.py; tiles in the raw VRAM image at 10018).
  * 9378 (the yellow screen after a Game Over): header -> "PASSWORD SCREEN", the panda's sign パスワード / ボヨーン ->
    "PASSWORD / BOING!" (tools/r3_pwyellow.py). Its tiles are stored inside the program (and in an identical copy at
    sector 9452, plus a variant at 10011 with the same header and another sign: header patched there too). Some kanji
    tiles are reused at several places and the map is built by code, so the old lettering is wiped everywhere and
    the English goes on cells with tiles of their own: the header is a single 8-px line (smaller than the kanji),
    with the gap between the words on the one shared column.
- Game 3 t23: more text found by a Shift-JIS scan of the whole data track (work/r3_sjis_scan.txt):
  * 9282: the Tendo house room list (14 rooms) -> English (tools/r3_biostext.py; same font trick as the credits).
  * 10658: the Gambling King's reward for beating him (how to enter the two hidden modes) -> English.
  * Opening (4994): 飛騨山中 -> sign card "Deep in the Hida Mountains" (22.15-23.55, after the black); the dojo board
    (無差別格闘流 天道道場) is only up under "Hup! Hah! Hyaah!", so that card reads "Hup! Hah! Hyaah! / Sign: "Tendo Dojo"".
  * 9250 (the Old Maid offer) was never subtitled before (no cut maps for its result tracks t63-65); t62 now is.
  * Left for the user: program 6274's developer message (dated 1990-09-30, NCS Hiroshi Minami: thanks for buying,
    the Masaya mandala and hidden-mode codes, the telephone-service recordings on the last track). It is the same
    data, at the same sector, as in game 1 (where it isn't translated either) - leftover from game 1; no load of it
    was found in game 3.
- Game 3 t21 on the US card (TurboGrafx Super System Card 3.0): every scene run by work/r3_fadecheck.py
  (captures/r3_fadecheck_t21_us.json). 44 of 46 reach the next program's load; the two others, the epilogues 8578
  and 8674, wait for a button on their last screen (the original disc does the same: no load within 18004 frames).
  No card is hidden early except by the two short "Indeed." fades and 9154's last card (real fades).
- Game 3 t24: 9282 is the Old Maid game the Gambling King plays for the Tendo house: after each lost round a floor
  plan shows and the room's name (from the room list, now English, e.g. "Entrance") flies to the room. The plan's
  header 天道家平面図 ("Tendo house floor plan", raw tiles at sector 9340) is redrawn as "TENDO HOUSE" (thin font,
  original underline kept; the 1F/2F labels are already Latin). tools/r3_floorplan.py.
- Game 3 t25: the red card before the opening (中国では / みんなで遊ぶ、/ みんなで楽しい。) redrawn in English, horizontal:
  "In China, / everyone plays, / everyone has fun." (tools/r3_redcard.py: its map is a run stream in program 4994
  at $66C9, re-encoded with the old text cells back to the pattern; 76 of the text's 86 tiles reused).
- Game 3 t26: BUG FIXED - in 9250 (the Gambling King's Old Maid offer), answering YES switches the CD from track 62 to
  the card game's music (track 15) without the BIOS play call, and leaves the drive busy; the subtitle clock kept
  running, so t62's later lines ("Why do you hesitate?", "I grow tired of waiting.") showed over the card game.
  The engine (game 3 only, r1_engine LEAVE_STOP) now stops a scene's subtitles once synced if CD_SUBQ reports
  another audio track, or the drive stays busy on 3 tries in a row; it also resyncs on the first frame after any
  black. Games 1/2 code is unchanged (the new code is only generated with LEAVE_STOP set).
- Opening Hida caption end 23.55 -> 23.85 s (the kanji stay up until ~24.0 s).
- Game 3 t27: the "other audio track" stop was wrong (5954: track 60 ends before its sign card "Truly a tragedy..." is
  due; the drive then reports the next track). Only the busy rule stays: once synced, the drive busy on 3 tries in a
  row = our track was cut off (9250's YES). t26 regression otherwise clean; Hida caption end 23.35 s (its fade at
  23.43 s); 9250's "I grow tired of waiting." ends 31.60 s (picture change at 31.66 s).
- Game 3 t28/t29: 9250's result voices, found by playing the original disc (tools/r3_altpath.py, presses):
  NO -> t63 "A pity!"; win at Old Maid -> t64; loss -> t65. In all three the screen fades out about 1.5-2 s into the
  voice and the next program's load cuts the CD audio (seen: t63 stops at 2.1 s, t64 at 1.6 s). So only the first
  line of each is ever heard and subtitled ("A pity!", "You beat me?!", "You lose."); the "As promised, ..." lines
  are never played and are left out. The paths' VRAM/SAT/transfer surveys are merged into 9250's surveys after the
  main timeline (tools/r3_altmerge.py; main files backed up in work/r3alt). "You lose." goes at the top: at the
  bottom it sat on the player's Joker card (r1_params PREFER_TOP).
- 2026-12-22 evening: SURVEY BUG (games 1 and 3; game 2 places its subtitles differently): the memory surveys counted
  a sprite's cells as base..base+n-1, but the VDC lays cells out 2 wide, so a 16x32 sprite shows cells p and p+2
  (16x64: p, p+2, p+4, p+6). Their lower cells were taken as unused, and subtitles could be put there.
  Seen: game 1 scene 5570 (end of the first school day): the flying debris (16x32 sprites: white streak + blank
  lower half) showed pieces of our letters ("ar", "e t") - the user also saw it in the test window; game 3 9250: "Ho"
  under the card game's hand pointer. Fix: tools/r1_params.tall16_refs recomputes those cells from the sprite-table
  snapshots (every 10 frames) and marks them as shown; the survey tools now use the right layout for future runs.
  Effect: game 1 only 5570 changes (two short card pairs became single two-line cards: "Akane, make sure you / take
  Ranma to school." and "Happens every day."; the blob moved to Super RAM); game 3 only 9154 and 9250.
  Game 1 rebuild: captures/rec/index.json (deleted in a cleanup) remade by work/r1_reidx.py (same loop as
  captures/rec_all.py, no video); checked: a build with the old rule (NO_TALL16=1) is byte-identical to build_t42.
  New game 1 candidate: work/build_t43 (5570 checked on screen: no letters; 5698, whose blob sectors also moved,
  identical screenshots and timings to t42). Proofs docs/proof/r1_5570_letters_t42_before.png, r1_5570_fixed_t43.png.
- Game 3 9250 alternate paths (r3_altmerge): a path's VRAM writes and transfers before its first button press are
  the main timeline again (the scene's start-up loads); they had been counted as rewrites AFTER the main cards, so
  the opening cards took the VRAM of the King's faces shown after Old Maid (his face came out in blocks after a
  win). Now ignored before the branch. t32: face clean, "You beat me?!" shows (docs/proof/r3_9250_win_t32.png).
- 2026-12-22 (user): the 1990 developer message (program 6274) stays untranslated in games 1 and 3; game 3 wordings approved.
- 2026-12-22: v1.0 released on GitHub for all three games (user's go-ahead). Commits as shadwolf-labs (no-reply address).
- 2026-12-22 (after v1.0, user played game 3): missing lines found by checking every track's audio AFTER its last
  card (the first speech pass had stopped short there): 5154 bathhouse, girl Ranma after the cold water
  "てめえ!何しやがる!" -> "You...! What's the big idea?!" (the line the user reported); 5410 gymnastics announcer
  "青コーナー…九能小太刀" (card was 1.4 s late; now from 23.35, with "Blue corner") and the unsubtitled
  "赤コーナー、風林館高校代表、早乙女らんま" -> "Red corner, for Furinkan High: Ranma Saotome!". Other tails were
  music, laughs, the King's "Gambling King" names (already signs) or Whisper noise. Proofs r3_bath_shout_t33.png,
  r3_gym_announcer_t34.png.
- Game 3 had no every-frame tile survey (game 1 did): a background pose shown ~6 frames (5410: Akane's sideways
  glance + Ryoga's hand, under "What did you say?! No way!") used VRAM the card took -> a black bar of our glyphs over
  her eyes (also in v1.0). tools/vsurvey_dense.py now runs for game 3 too (RGAME=3 -> work/r3survey/s*_dense.npy,
  picked up by r1_params automatically).
- 2026-12-22/23 full game 3 subtitle audit (user: "all in the game need to be audited"): work/r3_audit_asr.py (Whisper
  large-v3 word times + Silero voice detector over every voiced track) -> work/r3_audit.py (each card's text matched
  to the heard words; speech no card covers) -> each flag checked on a work/r3_review.py sheet (original-disc frames
  every 0.5 s, voice loudness, words, cards). Whisper's word times run up to 1 s early, so times come from the
  loudness. Found and fixed (tools/r3_script.py AUDIT_ADD / AUDIT_DROP): ~30 unsubtitled lines in 15 tracks (Kasumi's
  "bath won't be fixed" in both after-stage-1 variants, Ukyo "This never gets old!", "It's Kuno!" in variant 36,
  Mousse "Curse you...", Shampoo/Happosai after the pill, Happosai blown away "Ranma! Remember this! / Next time we
  meet...", Granny "What fighting spirit!", the ending's "It's over." / "Ranma!" / "What a beautiful sunset." /
  "Yeah... Look at the time." / "We're home!", "Hold it right there! / Now you're up against me!" before the King)
  and late/partial cards (t30 "Ucchan, quit playing games with my body!" was 2.4 s late and lacked "Ucchan"; t45
  "Ranma, you very strong!" 0.7 s late; both endings' "Everyone, please go to the bathhouse again today." was 2.4 s
  late and partial). Left unsubtitled: grunts, laughs, screams, and an unclear "はーい" under the ending music.
  Most "late" flags were Whisper's early word times; on the sheets those cards start with the voice.
- Data-track room: the extra cards no longer fit before the title data (10940); blobs may now also use 10957-10965
  (empty on the original disc, after the cast labels; 10966-10967 stay reserved) - tools/r3_build.FREE2.
- 5410 blink (v1.0 bug, the black bar over Akane's eyes): the game blinks by switching ~15 screen-map cells to tiles
  $661-$66F for ~6 frames, which no survey sample catches; the last sprite of "What did you say?! No way!" was put
  at $6680. Fix: r1_params.TRACK_BUSY keeps every card of 5410 track 23 off $6610-$66FF. (A first guess, the PART 2
  title overlapping tiles $28A-$29D, was wrong and was undone: the title is as in v1.0.)
- New check, work/r3_vtrace.py: traces every VRAM/map write of a scene with the emulator's trace log, on the
  original and on a build, rebuilds VRAM frame by frame and compares every visible map cell and game sprite.
  It catches anything a card does to the picture, even for one frame. It found Kodachi's blink damaged too
  (5410 frames ~982 and ~1184, scrambled / black bar over her eyes). Run on every subtitled scene of t38.
- Still open (since v1.0, screen limits): 9250 "As promised, I grant you two credits." / "...take one of your
  credits." are spoken after the scene hands over to the next program (black 3.5 s, then the "Ranma 1/2" eyecatch)
  -> no card possible there (never across a black). Two cards are shown late for lack of free VRAM: "The man who will
  marry Shampoo!" (1.0 s) and "True. At your present level, you cannot win." (1.5 s).
- 2026-12-23: the builder now knows every frame. work/r3_vtrace.py traced all 47 subtitled scenes on the original
  disc; `dense` turns each trace into work/r3survey/s<sec>_dense.npy (every tile/sprite cell the game shows between
  two survey samples; each sample matched to its trace frame by tile overlap, as survey frame numbers drift), which
  r1_params already ORs into the survey. Cards can no longer sit on graphics shown for a few frames (blinks, mouth
  flaps). Picture check of the whole build (every visible map cell + game sprite vs the original, frame by frame):
  no foreign graphics anywhere except the English PART titles/credits; 14 one-frame flags on black or off-screen
  cells, pixel-identical in screenshots.
- That check found two more v1.0 defects, both from the same cause: a black block over Ranma's chest under
  "No way." (8194) and over the speaker's mouth under "Fool!" (9058). With exact data neither line has room at its
  own time, so: "Hand over the bracelet! - No way." (track 54, one card from 3.07) and "You lose. Fool!" (track 69,
  2.30-4.30, gone just before "Fool!" is said - nothing can be shown while his mouth moves).
- Timing sheet pass on every flag over 1.2 s: all start with the voice (Whisper's times run early) except the
  Jusenkyo guide's duck legend (tracks 44/45): the first card ended mid-sentence and the second came ~1.5 s early ->
  split moved to the sentence end (31.10/31.40 and 30.45/30.75).

## 2026-12-23 game 3 audit: t41 regression, t42
- t41 full regression: fade check on JP and US cards identical to v1.0 (t32) - all 47 scenes reach the next program, LEAVE 0; the same three EARLY hides as v1.0 (7650, 7746, 9154).
- t41 picture check: foreign cells only at the PART titles and English credits; the 24 flags lasting more than one frame were screenshotted in both discs (work/r3_vtpix.py): every one is 0 differing pixels outside the subtitle rows, except 8674 frame 1589, a scene cut caught one frame apart (its twin 8578 matches exactly, and no cell is foreign).
- 5410 "Then, one week from now." waited 0.75 s for VRAM once the builder saw every frame; reworded to "In one week, then." (same meaning, shorter): now on time at 23.55, slot 14, nothing borrowed. Build t42; 5410 rechecked (fade check both cards, picture check): clean.
- Left as in v1.0: 7298 "The man who will marry Shampoo!" starts 1.0 s late (voice 13.75, only 1 free sprite pair until 14.7 - no shorter text or merge fits); 6338 "Ranma, let me introduce her properly." LATE 0.6 s.
- Fight pause caption 一時的停止 -> "PAUSE" (user report with their save state, work/r3pause): 19 uncompressed BG tiles in each of the 12 fight stages' data, redrawn in the same colour gradient (tools/r3_pause.py). Build t43.
- User: keep the original's own English "Who's this man?" cast label; leave the bathhouse stage's background ad signs untranslated.
- SERIOUS v1.0 defect (user, real play, 2026-12-23): no subtitles in scenes that follow a fight. Each fight program
  (sectors 26 + 128k, 12 of them) builds its own scene loader at $201A (TII $2039 args; SEI JSR CD_READ; TAM #2;
  JMP $4000) and never goes through $2616, so the subtitle engine never loaded: 35 loads (wins, losses, game overs,
  endings). All test tools entered scenes through $2616 (jump.state), so none saw it. Fix (tools/r3_build.py, t44):
  those loaders now set MPR2 and JMP $2616, the resident loader that loads the program and the engine.
  Lesson: test the real hand-off from every kind of program that loads a scene, not only the main loader.
- Swept every direct CD_READ call on the disc (2026-12-23): besides the 35 fight loaders, only the fight-program copies
  at 2050/2306 (nothing found that loads them) load subtitled scenes directly: sent through $2616 too (t45). The last
  fight program's load of the opening 4994 is left as is (same as the boot path, which shows the opening's subtitles).
- Save states made on builds before t44 do not load on t44+ (Geargrafx checks the start of the data track, where the
  stage 1 fight program sits). New work/r3_t44/jump.state made with r3_jump.py mkstate; copy it into later builds.

### Game 3, 2026-12-23: chapter-card logo (user report)
- User: the between-chapter cards (9474, 9634, 9762: Ranma and Happosai etc. under a small らんま½) still showed the
  Japanese logo. It is 4 sprites of 32x64, byte for byte game 1's bonus-screen logo, so tools/r3_eyelogo.py reuses
  game 1's English "Ranma" (r1_eyelogo). Patched: 8 exact copies (7906, 8786, 9506, 9552, 9666, 9730, 9776, 9922),
  an older draft at 9608+1683 (25 bytes differ inside the kana) and a partial copy (sprites 2-4 only) at 9640+2024.
- Build t46 = t45 + this. 9474 and 9634 verified on screen. A direct jump into 9762 garbles the picture on t45
  too (jump artefact), so 9762 is checked through a real hand-off from scene 7554.
