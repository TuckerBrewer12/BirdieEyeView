# Zero-shot open-model scan eval

Runs open vision models on the scan eval cases as they are, before any fine-tuning, so we know the baseline to beat.

Each model reads the photo and writes the same 22-column Markdown table the Gemini merge step produces today. That table goes through the real `/extract` route (parser and assembly), and the cells are graded exactly as in `scripts/quick_scan_eval.py`. The only thing swapped out is Mistral OCR plus the Gemini merge.

Models: `Qwen/Qwen3.5-2B`, `Qwen/Qwen3.5-4B`, `google/gemma-4-E4B-it` and `openbmb/MiniCPM-V-4.6`, served with vLLM on a Modal GPU. Gemma and MiniCPM shrink photos hard by default, so they run at the image detail their model cards recommend for reading small text (1,120 image tokens and 36 slices).

## Results

Large suite, December 22, 2026, no training, one photo at a time on an L40S:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/vlm-scan-eval-dark.svg">
  <img alt="Scan eval on 22 cases and 1,116 graded cells. Current pipeline: 94.4% of cells correct. Claude Sonnet 5.5 with thinking on: 99.2%. Qwen3.5-4B: 44.4%, 2 cases 100% correct, 20.7 seconds and $0.0115 per scan. Qwen3.5-2B: 25.1%, 1 case, 11.3 seconds and $0.0063. Gemma 4 E4B: 12.3%, 0 cases, 15.9 seconds and $0.0088. MiniCPM-V 4.6: 4.2%, 0 cases, 3.1 seconds and $0.0017." src="../../docs/assets/vlm-scan-eval-light.svg">
</picture>

Most lost cells are on cards the app rejects, because it can't find the player's row or a hole is missing from it. A rejected case scores zero even when much of it was read correctly:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/vlm-scan-losses-dark.svg">
  <img alt="Of 1,116 cells: Qwen3.5-4B 495 correct, 135 wrong, 486 on 9 rejected cases. Qwen3.5-2B 280, 80 and 756 on 14. Gemma 4 E4B 137, 385 and 594 on 11. MiniCPM-V 4.6 47, 61 and 1,008 on 20. Correct on accepted cases: 79%, 78%, 26% and 44%." src="../../docs/assets/vlm-scan-losses-light.svg">
</picture>

These are from the first full run. A repeat run got 492, 284, 126 and 19 cells for Qwen3.5-4B, Qwen3.5-2B, Gemma and MiniCPM, in the same order. Cost per scan is GPU time on a container that is already warm; it leaves out CPU, memory, loading and idle time.

## Run it

```bash
.venv/bin/pip install modal==1.7.1
.venv/bin/modal setup
.venv/bin/python -m scripts.vlm_scan_eval --suite quick --model qwen3.5-4b
.venv/bin/python -m scripts.vlm_scan_eval --results-dir eval-results/vlm
```

The first command after setup is a cheap smoke test on 3 images. The second runs all four models on the large suite (14 images, 22 cases) and writes `<model>.json` and `<model>.md` in the format of the existing eval results, plus each model's raw replies in `<model>-replies.json`. No Mistral or Google key is needed.

The Modal app runs only while the script runs and stops when it exits. Model weights are cached in the Modal volume `birdieeyeview-vlm-scan-weights`, so only the first run downloads them, on a CPU container before any GPU starts. If a model fails to load, the run stops there; results already written are kept, and `--model` picks up the rest.

## Cost

Modal bills the GPU per second: L40S is $0.000553/s, A10 $0.000275/s (`--gpu A10`). One model on the large suite takes about 4 to 8 minutes, 2 to 3 of them loading the model. All four together metered $0.95 on an L40S, CPU and memory included. Modal's Starter plan includes $30 of credit a month.

The report prints the measured inference time per image, an estimated cost per scan on a warm GPU, and an upper bound for the run.
