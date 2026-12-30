import os
import subprocess

import modal

MODEL = "PaddlePaddle/PaddleOCR-VL-1.6"
PORT = 8000

app = modal.App("birdieeyeview-paddle-ocr")
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install("vllm==0.35.0")
weights = modal.Volume.from_name("birdieeyeview-paddle-ocr-weights", create_if_missing=True)


@app.function(
    image=image,
    gpu=["L4", "A10"],
    volumes={"/root/.cache/huggingface": weights},
    secrets=[modal.Secret.from_local_environ(["PADDLE_OCR_API_KEY"])],
    max_containers=1,
    scaledown_window=300,
    timeout=600,
)
@modal.concurrent(max_inputs=8)
@modal.web_server(PORT, startup_timeout=600)
def serve() -> None:
    subprocess.Popen(
        ["vllm", "serve", MODEL, "--port", str(PORT), "--max-model-len", "16384", "--gpu-memory-utilization", "0.85",
         "--limit-mm-per-prompt", '{"image": 1}', "--mm-processor-cache-gb", "0"],
        env={**os.environ, "VLLM_API_KEY": os.environ["PADDLE_OCR_API_KEY"]},
    )
