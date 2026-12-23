# Ranma ½ PC Engine CD trilogy - English translation notes (shadwolf-labs)

Order: game 1 first (user, 2026-12-17). Keep each game's ORIGINAL System Card requirement (game 1 = CD-ROM²,
no Super RAM) unless we hit a wall; then fall back to System Card 3.0.
Reuse: D:\claude\Uchuu Senkan Yamato (NOTES/REVIEW_LOG, subs.py engine, CDDA mode), D:\claude\macross eternal love
song (subeng.py CD-audio scene engine, vcdiff.py, make_release.py), Gunbuster PCE (gg.py Geargrafx MCP client).

## Discs (all tracks verified against Redump, tools/verify_redump.py; pages in work/redump/)
| game | redump | serial | tracks | data track 2 |
|---|---|---|---|---|
| r1 Ranma ½ (1990) | 31785 | NSCD 0004 | 55 | 11,384 sectors |
| r2 Toraware no Hanayome (1991) | 31786 | NSCD 1006 | 37 | 39,181 |
| r3 Datou, Ganso Musabetsu Kakutou-ryuu! (1992) | 33546 | NSCD 2009 | 72 | 10,968 |
work/orig/<name>.bin/.cue = chdman extract (single bin). work/rN_data.bin = track 2 user data from INDEX 01
(tools/extract_data.py). Sector numbers below are relative to INDEX 01 of track 2.

## Game 1 (Ranma ½, 1990) - findings
- IPL: loads 16 sectors from 4994 to $4000 (banks $80-$83), exec $4000 = opening/title program.
- Opening = track 43 (3:24) with Japanese caption strings in program 4994 ($4A1E.., table at $4834:
  8-byte entries [text ptr][7C00][?][?]), drawn with the System Card font. Cast cards: name strings ($4B62 ...).
- Title: logo (graphics), menu START / KAO PASS / 熱闘MODE (熱闘 is graphics).
- Cutscenes: fully voiced CD-DA. One program block per scene on the disc (5154, 5282, 5410, 5570, 5698, 5794,
  5922, 6018, ... 11074): each plays ONE audio track to its end (tools/scenes.py -> work/r1_cdplay.json).
  Stage music: sectors 2..3842 (blocks every 128 sectors) play tracks 45-55.
- Scene 5154 (PART.1 'らんまの秘密' title card, then track 12): CD reads at start only: 4 sectors 5154 -> bank $80
  (mode 2), 30 sectors 5186 -> VRAM $0900 (mode $FF), 10 sectors 5250 -> $6000 (mode 1). Shot changes come
  from RAM (no CD reads during the audio).
- Free space: program 4994 has only small gaps ($6087 121 B, $7164 115, $7E9C 150, $BB74 86, $BFB2 78).
- Whisper large-v3 over all audio tracks: work/asr/r1/trackNN.json (speech in most of tracks 3-41).
- Geargrafx: tools/ggserve.py (one session; requests via tools/ggrun.py), captures/lib_r1.py helpers.
  CD_READ ZP: F8 count, FA/FB address or bank, FC-FE sector, FF mode (1 addr, 2-6 MPR bank, $FF VRAM).

## Subtitle rule (the biggest lesson from Yamato)
Cues must end before any fade/black/load and start just after it; split a sentence at a sensible word if it spans
one. No cue may be prepared, shown or cleared during a black. The build tool must refuse violations.
