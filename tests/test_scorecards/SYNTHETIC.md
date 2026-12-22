# Synthetic scorecards

The synthetic suite has 343 cases on 291 cards. Each card is a blank scorecard a course publishes,
filled with generated handwriting, with an answer key for every case. They are kept apart from the
real cards so real-card scores stay comparable:

- every id and image starts with `syn_`
- they run only with `--suite synthetic`, never in the quick or large suite
- `synthetic_sources.json` names the course and the page each blank card came from

The images and answer keys are not in this repository. The cards are the courses' own designs, and
keeping the answers private keeps them out of any model's training data. They live in the private repo
`TuckerBrewer12/birdieeyeview-scorecard-eval-private` (`images/`), with the blank cards and the generator.
Copy them into this folder (they are git-ignored) before running:

```bash
cp ../birdieeyeview-scorecard-eval-private/images/syn_*.jpg \
   ../birdieeyeview-scorecard-eval-private/images/synthetic_*.json tests/test_scorecards/
.venv/bin/python -m scripts.quick_scan_eval --suite synthetic
```

`tests/test_synthetic_eval_cases.py` checks the keys when they are copied in and skips those checks
otherwise, so CI runs without the private repo.

## Labels and whole-card keys

Each case has `labels`: `orientation` (landscape or portrait), `layout` (`18_hole`, `nine_hole_twice` or
`split_panel`), `capture` (photo, scan or clean), `sideways`, `player_count`, `row_style` and `net_filled`.
The report breaks the headline accuracy down by these labels.

`synthetic_card_keys.json` (also private) has a key for every cell written on each card, not just the graded player:
every player's hole cells as written (`strokes`, `to_par`, `putts`, `shots_to_green`), the out/in/total
boxes they filled, which holes have a crossed-out score, and the card's full labels. The generator never
writes handicap, net, fairway or green cells, so those labels are always false.

The headline numbers still grade one player per case, so they stay comparable. To also grade every other
player on the cards (one more extraction per player, 364 on this suite), add `--all-players`; they are
reported in their own section and left out of `--results-json`.

What varies: US, Canadian, UK, Irish, European, Australian and South African layouts; landscape and
portrait cards (holes down the page); 9-hole cards played twice; 27-hole cards with two nines;
split panels; rows above and below the par row; name columns, name boxes and A/B/C/Marker labels;
blue, black, red, green ink and pencil; birdie circles and bogey squares; crossed-out scores;
totals; raw strokes or scores to par; putts and shots-to-green rows; putts in the box corner;
photo-like (perspective, shadow, lighting, background, sometimes sideways), scan-like and clean images.

What they don't cover: the handwriting is drawn stroke by stroke, so it is tidier and more uniform
than real pens, and names are block capitals. Pens never bleed or skip, there is no glare, and
no card has a second person's scribbles over the same box.
