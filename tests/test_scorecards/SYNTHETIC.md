# Synthetic scorecards

`synthetic_eval_cases.json` holds 343 cases on 291 cards. Each card is a blank scorecard a course
publishes, filled with generated handwriting, with an answer key for every case. They are kept apart
from the real cards so real-card scores stay comparable:

- every id and image starts with `syn_`
- they run only with `--suite synthetic`, never in the quick or large suite
- `synthetic_sources.json` names the course and the page each blank card came from

The images are not in this repository: the cards are the courses' own designs. They live in the private
repo `TuckerBrewer12/birdieeyeview-scorecard-eval-private` (`images/`), with the blank cards and the generator.
Copy the `syn_*.jpg` files into this folder (they are git-ignored) before running:

```bash
.venv/bin/python -m scripts.quick_scan_eval --suite synthetic
```

What varies: US, Canadian, UK, Irish, European, Australian and South African layouts; landscape and
portrait cards (holes down the page); 9-hole cards played twice; 27-hole cards with two nines;
split panels; rows above and below the par row; name columns, name boxes and A/B/C/Marker labels;
blue, black, red, green ink and pencil; birdie circles and bogey squares; crossed-out scores;
totals; raw strokes or scores to par; putts and shots-to-green rows; putts in the box corner;
photo-like (perspective, shadow, lighting, background, sometimes sideways), scan-like and clean images.

What they don't cover: the handwriting is drawn stroke by stroke, so it is tidier and more uniform
than real pens, and names are block capitals. Pens never bleed or skip, there is no glare, and
no card has a second person's scribbles over the same box.
