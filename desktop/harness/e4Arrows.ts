/** EXPLAIN-4 D: the arrows of the owner's four cases and a sample (e4_arrows_fixtures.json, written by
 *  review/scratch/explain4/d_cases.py from core/card.py's cards), each board as Review draws it with the legend under it.
 *  ?off=1 draws the same boards with no marks (the pixel diff's "before"); ?case=M4 one case. */
import { mount } from 'svelte'
import 'chessground/assets/chessground.base.css'
import 'chessground/assets/chessground.cburnett.css'
import '../src/lib/styles/fonts.css'
import '../src/lib/styles/tokens.css'
import '../src/app.css'
import E4Arrows from './E4Arrows.svelte'

mount(E4Arrows, { target: document.getElementById('app')! })
