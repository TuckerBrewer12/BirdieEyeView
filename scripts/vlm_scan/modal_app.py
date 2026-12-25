import base64
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import modal

APP_NAME = "birdieeyeview-vlm-scan"
VLLM_VERSION = "0.35.0"
MAX_MODEL_LEN = 16_384
MAX_OUTPUT_TOKENS = 3_000
FINE_DETAIL_IMAGE_OPTIONS: dict[str, dict[str, Any]] = {
    "google/gemma-4-E4B-it": {"max_soft_tokens": 1120},
    "openbmb/MiniCPM-V-4.6": {"max_slice_nums": 36},
}

TRANSCRIBE_PROMPT = """\
Transcribe this golf scorecard photo into one Markdown table.

Use exactly these 22 columns, in this order:
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN | TOT |

Rules:
- Write one row for every row on the card: each tee, par, handicap, and every player or stat row \
(scores, putts, shots to green). Start each row with the label written on the card: the tee name, \
Par, Handicap, or the player's name or initials.
- When the front nine and back nine are printed as separate tables, join them so each label has one \
row covering all 18 holes.
- Copy every cell exactly as written. Keep + and - signs. Write a circled number as a circled digit \
(① to ⑨).
- Never compute a total or fill in a missing value. Leave that cell empty.
- Reply with the table only.
"""

app = modal.App(APP_NAME)
image = modal.Image.debian_slim(python_version="3.12").uv_pip_install(f"vllm=={VLLM_VERSION}")
weights = modal.Volume.from_name(f"{APP_NAME}-weights", create_if_missing=True)


@app.function(image=image, volumes={"/root/.cache/huggingface": weights}, timeout=30 * 60)
def download(model_id: str) -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(model_id)
    weights.commit()


@app.cls(
    image=image,
    gpu="L40S",
    volumes={"/root/.cache/huggingface": weights},
    timeout=30 * 60,
    startup_timeout=15 * 60,
    scaledown_window=20,
    max_containers=1,
)
class Reader:
    model_id: str = modal.parameter()

    @modal.enter()
    def load(self) -> None:
        from vllm import LLM, SamplingParams

        started = time.perf_counter()
        self.llm = LLM(
            model=self.model_id,
            max_model_len=MAX_MODEL_LEN,
            limit_mm_per_prompt={"image": 1},
            gpu_memory_utilization=0.9,
            mm_processor_kwargs=FINE_DETAIL_IMAGE_OPTIONS.get(self.model_id),
        )
        self.sampling = SamplingParams(temperature=0, max_tokens=MAX_OUTPUT_TOKENS)
        self.load_seconds = time.perf_counter() - started

    @modal.method()
    def wait_until_loaded(self) -> None:
        return

    @modal.method()
    def transcribe(self, image_bytes: bytes) -> dict[str, Any]:
        data_url = "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode("ascii")
        messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": data_url}},
                {"type": "text", "text": TRANSCRIBE_PROMPT},
            ],
        }]
        started = time.perf_counter()
        output = self.llm.chat(messages, self.sampling, chat_template_kwargs={"enable_thinking": False})[0]
        completion = output.outputs[0]
        return {
            "text": completion.text,
            "seconds": time.perf_counter() - started,
            "output_tokens": len(completion.token_ids),
            "load_seconds": self.load_seconds,
        }


@contextmanager
def open_readers(gpu: str, model_ids: list[str]) -> Iterator[Callable[[str], Callable[[bytes], dict[str, Any]]]]:
    with modal.enable_output(), app.run():
        list(download.map(model_ids))
        sized = Reader.with_options(gpu=gpu)

        def reader_for(model_id: str) -> Callable[[bytes], dict[str, Any]]:
            reader = sized(model_id=model_id)
            reader.wait_until_loaded.remote()
            return reader.transcribe.remote

        yield reader_for
