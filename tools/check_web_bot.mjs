// Check that docs/js/bot.js gives the same clues as student/strategy.py.
// Run from the project folder:
//   python tools/export_web_data.py
//   python tools/python_clues.py 150 > tools/.cache/python_clues.json
//   node tools/check_web_bot.mjs
import {readFileSync} from 'node:fs';
import {makeBot} from '../docs/js/bot.js';

const data = JSON.parse(readFileSync(new URL('../docs/data/bot.json', import.meta.url), 'utf8'));
const cases = JSON.parse(readFileSync(new URL('./.cache/python_clues.json', import.meta.url), 'utf8'));
const bot = makeBot(data);
let same = 0;
for (const {board, clue} of cases) {
  const c = bot.getClue(board);
  const js = `${c.word} ${c.count}`;
  if (js === clue) same++;
  else console.log(`DIFFERENT: python "${clue}" vs js "${js}" (${c.method}) ours=${board.ours.join(',')}`);
}
console.log(`${same} of ${cases.length} boards give the same clue`);
process.exit(same === cases.length ? 0 : 1);
