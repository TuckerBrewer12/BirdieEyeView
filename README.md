# BirdieEyeView

**[birdie-eye-view.com](https://www.birdie-eye-view.com/)**

Take a photo of your scorecard after your round. BirdieEyeView reads it, checks it, and stores it. Track your handicap, compare scores with friends, and see stats on your game.

![Dashboard](frontend/public/demo-tour/dashboard-wide.png)

## Ways to keep score

Golfers fill in paper cards differently, and the scanner reads the common ways. Before a scan you tell the app your name, whether scores are written as strokes or to par, and which extra rows the card has (putts, shots to green) and in what order.

![Two real scorecards. On the first, Tucker's row of strokes is highlighted: a circled 4 on hole 1 is 4 strokes. On the second, G's rows are highlighted: a score of 1 to par on a par-4 hole 1 is 5 strokes, with 3 shots to reach the green and 2 putts.](docs/assets/ways-to-score.png)

## What it does

**Scan a card.** Photograph any course's scorecard, handwritten. The scanner reads hole-by-hole scores (written as strokes or to par), putts and shots to green, and picks your rows out of a card with several players on it.

**Review.** Scores the scanner is unsure of are ringed so you can take a second look. Fix anything, pick the tee box you played, and save. Try a scan out on the [site](https://www.birdie-eye-view.com/) with no account needed.

**Rounds and courses.** Compare this round to your previous ones. Each course page shows your record there, your score trend, and your average and greens per hole.

**Analytics.** Five sections: Profile, Scoring, Ball striking, Putting and Approach. Headline figures (scoring average, greens, putts, scrambling, three-putt rate) show their move over your last five rounds.

**Handicap.** A WHS handicap index from your rounds. Calculates course handicap and net score on a round if possible.

**Friends.** Add friends by code, see their handicap and last round, and put your profile side by side with theirs on the radar chart.

![Analytics profile](frontend/public/demo-tour/profile-wide.png)

## How a scan works

```mermaid
flowchart LR
    A[Photo] --> B[Mistral OCR<br/>tables as HTML]
    B --> C[Table clean-up<br/>merged cells, row alignment]
    C --> D[Parser<br/>find rows, player, holes]
    D --> E[Assembly<br/>to-par to strokes, cross-checks]
    E --> F[Review screen<br/>unsure cells flagged]
    E -. table looks broken .-> G[Gemini Flash-Lite<br/>stitch the table once]
    G -. kept only if better .-> E
```

Mistral OCR reads the card into tables. From there, extracting the course information and your score(s) is plain code. When that read shows a broken table, such as a row that slid over by a hole, Gemini gets one try at stitching it, and its answer is kept only if it reads better than the first one.

Here's a real card from the eval set. Two golfers, G and T, scores written to par, with shots to green and putts under each score row:

![A scorecard photo with its hole, tee, par, score, shots-to-green and putts rows highlighted, each linked to the matching row of the same round on the app's review screen](docs/assets/scan-card.png)

The rows check each other. A hole's shots to green plus putts should equal its score. When they don't, the hole is ringed for review. When they settle a misread, like the circled −1 on hole 2 that OCR might sometimes read as 1, the scanner uses them to fix it.

## Evaluation

Changes to the scanner are measured against a collection of scorecards.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/scan-eval-dark.svg">
  <img alt="Scan eval on 22 cases and 1,116 graded cells. Mistral OCR + Gemini, the current pipeline: 94.4% of cells correct, 9 cases 100% correct, about 7 seconds and $0.006 per scan. Claude Sonnet 5.5 with thinking on: 99.2%, 16 cases 100% correct, 16.4 seconds and $0.034 per scan. Claude Sonnet 5.5 with effort low: 93.5%, 13 cases 100% correct, 9.1 seconds and $0.024 per scan." src="docs/assets/scan-eval-light.svg">
</picture>

The eval set is 22 player cases on 14 cards, each from a different course. The layouts vary: split front and back nines, to-par handwriting, several players per card, and putts and shots-to-green rows in different orders. Grading is per cell: every hole's score, putts and shots to green is compared to the answer key.

The Sonnet rows are the same eval with Sonnet doing the whole scan: one Claude Sonnet 5.5 call gets the photo and the golfer's notes and returns the course, tees and the golfer's scores as JSON, graded against the same answer key. With thinking on, Sonnet reads 99.2% of cells correctly, but it is about **2.3 times slower** and about **6 times the cost**. With effort set to low, it is about **1.3 times slower** at about **4 times the cost**, and less accurate than the current pipeline.

To run, add the `run-scan-evals` label to a PR. Each run is saved as JSON on the [`eval-results`](https://github.com/TuckerBrewer12/BirdieEyeView/tree/eval-results) branch.

## Built with

FastAPI, PostgreSQL (asyncpg) and Pydantic on the backend; React, TypeScript, Vite and Tailwind on the frontend, with D3 for the charts. Scanning uses Mistral OCR and Gemini 3.1 Flash-Lite, and course data comes from GolfCourseAPI.
