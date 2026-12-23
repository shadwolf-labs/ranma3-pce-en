# Game 2 (Toraware no Hanayome, Redump 31786) - first notes (2026-12-19, overnight)

- Kind of game: menu-driven adventure (verb icons on the left, picture above, 3-line text box below). Voiced.
  Title: はじめて (new game) / つづきから (continue; goes to "ロードファイルを選んで下さい" = choose a save file).
  Proof: captures/r2_new (new game, first lines of the school morning scene).
- Script text is on the disc, not compressed: e.g. sector 417 holds the first scene:
  "#104_00 ... 乱馬I!!*L特別I朝礼BE何Ir? #104_01 ..." - kanji are standard Shift-JIS (2 bytes), kana are 1-byte
  codes (a custom table: e.g. "!*L" in なあ、あかね), lines are tagged "#<scene>_<line>" (likely the voice clip
  id, like game 1's cue tables). Speaker names appear as SJIS (乱馬, あかね) before 「」 lines.
- So game 2 is a classic script translation: decode the 1-byte kana table, dump all "#nnn_nn" blocks, translate,
  then put English back with an English font (the text box is about 20 full-width characters x 3 lines; an 8x8 or
  variable-width font roughly doubles that). Lines are spoken, so the text box and the voice play together.
- Earlier play_r2 run picked つづきから by mistake (stuck on the load screen) - ignore captures/play_r2.
- Decoder: tools/r2_text.py (decodes perfectly for scene 104: python -X utf8 tools/r2_text.py 417).
  Control codes seen: 0a 03/04 01 07/0b <speaker> 01 0f 1e <text> 1f 00 (speaker box + 「」 text), 03 01 = wait
  for button, 06 = new line, 00 = end. Narration lines have no speaker part.
- Size: 1007 unique "#nnn_nn" voiced lines in 133 scenes (1874 copies on disc, sectors 417-38463), plus unvoiced
  text (verb menu, item names, save/load screens) still to be surveyed.
- Menus: "セーブ" text found as SJIS at sector 385 (18 copies); 話す at 5007. The load-screen prompt
  ロードファイルを選んで下さい and the title's はじめて/つづきから were not found as text (probably graphics, or a
  third encoding) - to check later.
