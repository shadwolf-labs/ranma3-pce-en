"""Which game the survey/build tools work on: env RGAME=1 (default, game 1) or 3 (game 3, Datou).
Game 1 values are exactly the old hard-coded ones, so game 1 tools behave as before."""
import os
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
G = os.environ.get('RGAME', '1')
W = os.path.join(P, 'work')
if G == '3':
    DATA = os.path.join(W, 'r3_data.bin')
    CUE = os.path.join(W, 'orig', 'Ranma 1-2 - Datou Ganso Musabetsu Kakutou-ryuu (Japan).cue')
    JUMP = os.path.join(W, 'r3st', 'o_jump.state')
    VAR = '69C'                       # loader's saved FC/FD/FE/F8 at $269C (game 1: $269D)
    SURVEY = os.path.join(W, 'r3survey')
    SATS = os.path.join(W, 'r3satsurvey')
    ADS = os.path.join(W, 'r3_adsurvey.json')
    VRR = os.path.join(W, 'r3_vrrsurvey.json')
    RECIDX = os.path.join(P, 'captures', 'r3rec', 'index.json')
    CUTS = os.path.join(W, 'r3cuts')
    ALLBAT = os.path.join(W, 'r3allbat')
    PARAMS = os.path.join(W, 'r3_sceneparams.json')
    # 3202 left out: a mosaic copy of 5154 that loops and is only ever loaded by itself
    # cutscene programs with voice: sector -> sector count (largest load seen)
    SC = dict([(4770, 30), (4802, 18), (4994, 17), (5122, 31), (5154, 32), (5250, 17), (5282, 12),
               (5346, 13), (5410, 30), (5602, 26), (5698, 22), (5762, 32), (5858, 30), (5954, 5), (6018, 32),
               (6114, 12), (6306, 18), (6338, 31), (6434, 30), (6658, 32), (6754, 31), (6850, 30), (6946, 30),
               (7042, 32), (7138, 32), (7234, 22), (7298, 32), (7394, 17), (7426, 32), (7554, 32), (7650, 29),
               (7746, 29), (7938, 27), (8002, 29), (8098, 32), (8194, 31), (8290, 31), (8386, 19), (8482, 17),
               (8578, 31), (8674, 31), (8866, 11), (8962, 8), (9058, 12), (9154, 31), (9250, 20), (9378, 19),
               (10178, 32), (10338, 22)])
else:
    DATA = os.path.join(W, 'r1_data.bin')
    CUE = os.path.join(W, 'orig', 'Ranma 1-2 (Japan).cue')
    JUMP = os.path.join(P, 'captures', 'jump_base.state')
    VAR = '69D'
    SURVEY = os.path.join(W, 'survey')
    SATS = os.path.join(W, 'satsurvey')
    ADS = os.path.join(W, 'adsurvey.json')
    VRR = os.path.join(W, 'vrrsurvey.json')
    RECIDX = os.path.join(P, 'captures', 'rec', 'index.json')
    CUTS = os.path.join(W, 'cuts')
    ALLBAT = os.path.join(W, 'allbat')
    PARAMS = os.path.join(W, 'r1_sceneparams.json')
    SC = None                         # tools keep their own game-1 lists
