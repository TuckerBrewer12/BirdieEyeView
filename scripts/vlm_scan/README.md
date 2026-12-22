# Zero-shot open-model scan eval

Runs open vision models on the scan eval cases as they are, before any fine-tuning, so we know the baseline to beat.

Each model reads the photo and writes the same 22-column Markdown table the Gemini merge step produces today. That table goes through the real `/extract` route (parser and assembly), and the cells are graded exactly as in `scripts/quick_scan_eval.py`. The only thing swapped out is Mistral OCR plus the Gemini merge.

Models: `Qwen/Qwen3.5-4B` and `google/gemma-4-E4B-it`, served with vLLM on a Modal GPU.

## Run it

```bash
.venv/bin/pip install modal==1.7.1
.venv/bin/modal setup
.venv/bin/python -m scripts.vlm_scan_eval --suite quick --model qwen3.5-4b
.venv/bin/python -m scripts.vlm_scan_eval --results-dir eval-results/vlm
```

The first command after setup is a cheap smoke test on 3 images. The second runs both models on the large suite (14 images, 22 cases) and writes `<model>.json` and `<model>.md` in the format of the existing eval results. No Mistral or Google key is needed.

The Modal app runs only while the script runs and stops when it exits. Model weights are cached in the Modal volume `birdieeyeview-vlm-scan-weights`, so only the first run downloads them.

## Cost

Modal bills the GPU per second: L40S is $0.000553/s, A10 $0.000275/s (`--gpu A10`). One model on the large suite should take about 5 to 10 GPU minutes, most of it starting the container and loading the model, so roughly $0.20 to $0.35 on an L40S. Both models together should stay under $1. Modal's Starter plan includes $30 of credit a month.

The report prints the measured inference time per image, an estimated cost per scan on a warm GPU, and an upper bound for the run.
