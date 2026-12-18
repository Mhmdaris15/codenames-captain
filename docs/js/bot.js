// A JavaScript copy of student/strategy.py for the practice page.
// It gives the same clues as the Python bot on the same board (tools/check_web_bot.mjs checks this).
// Data comes from docs/data/bot.json, made by tools/export_web_data.py.

export const MAX_COUNT = 3;
export const ASSASSIN_WEIGHT = 1.25;

const norm = w => w.toLowerCase().replaceAll('ё', 'е');

// Same as student/vectors.py: for each word, how many topic lines it shares with every other word.
export function train(lines) {
  const model = new Map();
  for (const line of lines) {
    const words = [...new Set(line.toLowerCase().split(/\s+/).filter(Boolean))];
    const cardWords = [...new Set(words.map(norm))];
    for (const hint of words) {
      if (!model.has(hint)) model.set(hint, new Map());
      const counts = model.get(hint);
      for (const w of cardWords) counts.set(w, (counts.get(w) || 0) + 1);
    }
  }
  return model;
}

export function makeBot(data) {
  const model = train(data.lines);
  const cardFamilies = new Map(Object.entries(data.cards));
  const candFamilies = Object.entries(data.cands);

  // closest_match: the strongest link between a hint and any word on these cards.
  const closest = (hint, cards) => {
    const counts = model.get(hint.toLowerCase());
    if (!counts) return 0;
    let best = 0;
    for (const card of cards) for (const w of norm(card).split(/\s+/)) best = Math.max(best, counts.get(w) || 0);
    return best;
  };

  // allowed_words: no family shared with any card on the board, including opened ones.
  const allowed = board => {
    const blocked = new Set();
    for (const card of board.all) for (const f of cardFamilies.get(card) || []) blocked.add(f);
    return candFamilies.filter(([, fams]) => !fams.some(f => blocked.has(f))).map(([w]) => w);
  };

  const danger = (word, board) => Math.max(
    closest(word, [...board.opponents, ...board.neutral]),
    ASSASSIN_WEIGHT * closest(word, board.assassin));

  // Python compares tuples left to right; this does the same for arrays of numbers and strings.
  const greater = (a, b) => {
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] > b[i];
    return false;
  };

  function group(cands, board) {
    let best = null;
    for (const word of cands) {
      const risk = danger(word, board);
      const links = new Map(board.ours.map(c => [c, closest(word, [c])]));
      let cards = board.ours.filter(c => links.get(c) > risk);
      if (!cards.length) continue;
      cards = cards.sort((a, b) => links.get(b) - links.get(a)).slice(0, MAX_COUNT);
      const weakest = Math.min(...cards.map(c => links.get(c)));
      const key = [cards.length, weakest - risk, -risk, word];
      if (!best || greater(key, best.key)) best = {word, cards, key, risk};
    }
    return best && {method: 'group', word: best.word, count: best.cards.length, targets: best.cards};
  }

  function single(cands, board) {
    let best = null;
    for (const word of cands) {
      const own = closest(word, board.ours);
      const black = closest(word, board.assassin);
      if (own === 0 || ASSASSIN_WEIGHT * black >= own) continue;
      const key = [own - danger(word, board), word];
      if (!best || greater(key, best.key)) best = {word, key};
    }
    if (!best) return null;
    const target = [...board.ours].sort((a, b) => closest(best.word, [b]) - closest(best.word, [a]))[0];
    return {method: 'single', word: best.word, count: 1, targets: [target]};
  }

  function filler(cands, board) {
    if (!cands.length) return null;
    let best = null;
    for (const word of cands) {
      const key = [danger(word, board), word];
      if (!best || greater(best.key, key)) best = {word, key};
    }
    return {method: 'filler', word: best.word, count: 1, targets: []};
  }

  // The best candidates the way group_clue ranks them, for the "why this clue" panel.
  function reasons(board, top = 5) {
    const rows = [];
    for (const word of allowed(board)) {
      const risk = danger(word, board);
      const links = new Map(board.ours.map(c => [c, closest(word, [c])]));
      const cards = board.ours.filter(c => links.get(c) > risk).sort((a, b) => links.get(b) - links.get(a)).slice(0, MAX_COUNT);
      if (cards.length) rows.push({word, cards, margin: Math.min(...cards.map(c => links.get(c))) - risk, risk});
    }
    rows.sort((a, b) => greater([b.cards.length, b.margin, -b.risk, b.word], [a.cards.length, a.margin, -a.risk, a.word]) ? 1 : -1);
    return rows.slice(0, top);
  }

  // get_clue without the Qwen step (the page offers Qwen separately).
  function getClue(board) {
    const cands = allowed(board);
    return group(cands, board) || single(cands, board) || filler(cands, board);
  }

  const isCandidate = w => Object.hasOwn(data.cands, w);
  return {getClue, closest, danger, reasons, allowed, isCandidate, pack: data.pack};
}
