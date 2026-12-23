# Game 3 (Datou, Ganso Musabetsu Kakutou-ryuu!, 1992, Redump 33546) - notes

Started 2026-12-20 (user: "get to crackin' on game 3, carry it as far forward as possible").

## What kind of game
- Side-scrolling fighter/brawler ("RANMA VS HAPPOSAI" HUD, already English) with voiced visual scenes between
  stages, like game 1. Same studio/kit as game 1: ~1/3 of data sectors identical to game 1, same CD loader at
  $2616 (copied from each program's $400A; its saved vars are at $269C-$269F, one lower than game 1, plus SEI/CLI).
- IPL: sector 4994 (17) at $4000. Title program 3330 (31). Opening = 4994 (track 18 voice + BIOS-font captions).
- Title screen: らんま½ logo + "打倒、元祖無差別格闘流!" + menu START / KAO PASS / 練闘MODE (graphics).
- START -> program 5154: Kasumi ("everyone to the bathhouse", track 19), PART.1 card "バトル・ザ・銭湯",
  bath scenes, then stage program 1410 (gameplay). Captures: captures/r3_j5154_sheet.png.
- On-screen Japanese seen so far: red vertical-text scroll card in the opening, "飛騨山中" location caption,
  BIOS-font captions in the opening (お師匠さま・・・ / 久しぶりじゃのー ...: SJIS in sectors 3335/4838),
  panda sign in the opening, PART cards (graphics), title logo subtitle + menu, Happosai's hidden-mode message
  (SJIS sector 10660), house room list (SJIS 9282: 玄関, 廊下・階段 ... - some map/mode).

## Audio
- 70 audio tracks. t04-t14 (82 s) = stage music. Speech (Whisper large-v3, work/r3_asr/*.json) in
  t03 (PC Engine warning gag), t18-t69 (story scenes), t71 short. Several near-duplicate pairs (20/21, 36/37,
  38/39, 44/45, 48/49, 54/55, 56/58, 50/61) - probably variants (to check which plays when).
- CD_PLAY sites: work/r3_cdplay.json (played track = end_track - 1 for the "play to" calls).
  Program loads: work/r3_loads.json.

## Tools / states (original disc)
- work/r3_watch.py (boot + presses + program log), work/r3_jump.py (jump to any program via the loader).
- States: work/r3st/o_title.state (title, original disc), work/r3st/o_jump.state (stopped at $2616, loading
  3330; set ZP F8=count, FC-FE=sector, FF=2 and continue).

## Engine facts (2026-12-20)
- Loader: only 11 copies on disc (game 1: 32). Program 4994 (opening/title) installs a 0x7F-byte loader with
  SEI/CLI around CD_READ, vars at $269C; scene programs never install one, so 4994's copy stays resident for
  most of the game. Stage-loader copies (vars $2FE4) at 2178 2434 2562 2690 2818 2946 3714; game-1 leftovers
  ('other', $2E31) at 1087/5888; 6530 ($269D). Scenes are loaded with JMP $2616 (455 sites).
- Super RAM: game 3 USES the 3.0 card's Super RAM: EX_GETVER ($E05A) X>=3 -> EX_MEMOPEN ($E0DE) + 8 -> banks
  from $70 (stage programs, 3330, 4994). Our data must go into banks it never touches (to survey: $68-$6F?).
- 150 empty sectors at the end of the data track (10818-10967), same as game 1.
- Scene programs: CD_PLAY / vsync / SAT-DMA calls like game 1; game-1 patch planner finds 2-4 vsync sites per
  scene and rejects others that are real code reached through jump tables (e.g. 5154 $54E4 wait loop).
- 3202 is a mosaic (pixelated) copy of the bath scene that loops; only loaded by itself: not used, skipped.
- Script: tools/r3_script.py (331 lines, 53 tracks; 6 lines still CHECK, all in the Gambling King bonus scenes).
- Title menu: START / KAO PASS / 熱闘MODE (game 1 precedent: BATTLE MODE). KAO PASS screen header "密碼的畫面"
  (Chinese: password screen) + ACTION GAME / VISUAL SCENE (English). NETTOH MODE screen already English.
  Title subtitle 打倒、元祖無差別格闘流! = "Down with the Founder of Anything-Goes Martial Arts!" (the founder = Happosai).
- Super RAM test (title -> START, 8000 frames): game wrote banks $68-$77; $78-$7F untouched -> our data there.

## Super RAM is optional for the game (2026-12-20)
All 33 Super RAM checks (JSR $E05A; CPX #$03; BCC/BMI) patched to CPX #$04 (work/r3_nosuper.py): the game boots,
plays the opening, PART 1 and stage 1 normally and never touches $68-$7F. So its Super RAM use is only a
cache/speed-up (the 2.x path loads from CD instead). Fallback if we ever run short of room: free more banks by
narrowing the game's use, at the cost of the original's 3.0-card load times. Not used now.
