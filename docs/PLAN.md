# Plan - game 1 (Ranma ½, 1990)
1. Map: every cutscene program block -> audio track, how scenes chain, stages in between. Jump states per scene.
2. Record each scene on the original disc (video+audio): shot cuts, blacks, VRAM/sprite use, CPU load.
3. Japanese script: Whisper transcripts -> cleaned cue lists (timed); on-screen text (captions, cast cards,
   PART cards, menus, credits, in-game text) catalogued in script/.
4. Subtitle engine for CD-ROM² (no Super RAM): clock from the CD audio / vsync, sprites in free VRAM,
   code+font+cues loaded with each scene program (free space in the scene's own banks). Simulator checks.
5. English: cues + captions + graphics (PART cards, title menu, logo?), narrow 8x16 font.
6. Test builds, review with the user (2 scenes per viewing), then xdelta release vs Redump.
Open decisions: see docs/progress.md.
