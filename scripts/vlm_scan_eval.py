from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

from scripts import quick_scan_eval as quick_eval

MODELS = {
    "qwen3.5-2b": "Qwen/Qwen3.5-2B",
    "qwen3.5-4b": "Qwen/Qwen3.5-4B",
    "gemma-4-e4b": "google/gemma-4-E4B-it",
    "minicpm-v-4.6": "openbmb/MiniCPM-V-4.6",
}
GPU_DOLLARS_PER_SECOND = {
    "L4": 0.000206,
    "A10": 0.000275,
    "L40S": 0.000553,
    "A100-80GB": 0.000747,
    "H100": 0.001192,
}
CURRENT_PIPELINE_DOLLARS_PER_SCAN = 0.006

_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)

Reader = Callable[[bytes], dict[str, Any]]


class ModelReplyError(ValueError):
    ...


@dataclass
class InferenceLog:
    seconds: list[float] = field(default_factory=list)
    output_tokens: list[int] = field(default_factory=list)
    load_seconds: Optional[float] = None
    replies: dict[str, str] = field(default_factory=dict)


def table_from_reply(text: str) -> str:
    rows = [line.strip() for line in _THINKING.sub("", text).splitlines() if line.strip().startswith("|")]
    if not rows:
        raise ModelReplyError("model reply held no Markdown table")
    return "\n".join(rows)


def model_prefetch(read: Reader, log: InferenceLog) -> quick_eval.PrefetchCallable:
    async def prefetch(upload: Any) -> dict[str, str]:
        reply = await asyncio.to_thread(read, await upload.read())
        log.replies[upload.filename] = reply["text"]
        log.seconds.append(float(reply["seconds"]))
        log.output_tokens.append(int(reply["output_tokens"]))
        if log.load_seconds is None and reply.get("load_seconds") is not None:
            log.load_seconds = float(reply["load_seconds"])
        return {"ocr_text": table_from_reply(reply["text"])}

    return prefetch


async def run_model(cases: Iterable[quick_eval.EvalCase], read: Reader) -> tuple[quick_eval.SuiteRun, InferenceLog]:
    from api.request_models import ScanExtractRequest
    from api.routers.scan import extract_scan

    async def route_extract(upload: Any, *, db: Any, current_user: Any, **fields: Any) -> Any:
        return await extract_scan(ScanExtractRequest(file=upload, **fields), db=db, current_user=current_user)

    log = InferenceLog()
    run = await quick_eval.run_suite(cases, prefetch=model_prefetch(read, log), extract=route_extract)
    return run, log


def render_cost(model_id: str, gpu: str, log: InferenceLog, wall_seconds: float) -> str:
    rate = GPU_DOLLARS_PER_SECOND[gpu]
    lines = ["", f"Model cost: {model_id} on {gpu} (${rate:.6f}/s on Modal)"]
    if not log.seconds:
        return "\n".join([*lines, "  No image reached the model."])
    per_scan = statistics.mean(log.seconds)
    lines += [
        f"  Inference per image: mean {per_scan:.2f}s, median {statistics.median(log.seconds):.2f}s, "
        f"slowest {max(log.seconds):.2f}s",
        f"  Output tokens per image: mean {statistics.mean(log.output_tokens):.0f}, most {max(log.output_tokens)}",
        f"  Estimated cost per scan on a warm GPU: ${per_scan * rate:.4f} "
        f"(current pipeline: ~${CURRENT_PIPELINE_DOLLARS_PER_SCAN:.3f})",
        f"  This run, upper bound from wall time: {wall_seconds:.0f}s, about ${wall_seconds * rate:.2f}",
    ]
    if log.load_seconds is not None:
        lines.append(f"  Model load after container start: {log.load_seconds:.0f}s")
    return "\n".join(lines)


def _metadata(model_id: str, suite: str) -> dict[str, Any]:
    return {**quick_eval.results_metadata({**os.environ, "SCAN_EVAL_SUITE": suite}),
            "models": {"ocr": model_id, "merge": "none"}}


def _export(
    run: quick_eval.SuiteRun, log: InferenceLog, *, suite: str, model_key: str, model_id: str, results_dir: Path,
) -> None:
    from scripts.eval_results import encode

    payload = quick_eval.results_payload(run, suite=suite, metadata=_metadata(model_id, suite))
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / f"{model_key}.json").write_bytes(encode(payload))
    (results_dir / f"{model_key}.md").write_text(quick_eval.render_markdown(payload), encoding="utf-8")
    replies = json.dumps(log.replies, indent=2, ensure_ascii=False)
    (results_dir / f"{model_key}-replies.json").write_text(replies, encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run open vision models zero-shot on the scan eval, on Modal.")
    parser.add_argument("--model", choices=MODELS, action="append", dest="models")
    parser.add_argument("--suite", choices=quick_eval.SUITE_MANIFEST_PATHS, default="large")
    parser.add_argument("--gpu", choices=GPU_DOLLARS_PER_SECOND, default="L40S")
    parser.add_argument("--results-dir", type=Path)
    args = parser.parse_args(argv)
    model_keys = args.models or list(MODELS)
    load_dotenv(quick_eval.ROOT_DIR / ".env")

    try:
        cases = quick_eval.load_cases(quick_eval.SUITE_MANIFEST_PATHS[args.suite])
    except quick_eval.EvalConfigurationError as exc:
        print(f"VLM scan evaluation could not start: {exc}", file=sys.stderr)
        return 2

    from scripts.vlm_scan.modal_app import open_readers

    exit_code = 0
    with open_readers(args.gpu, [MODELS[key] for key in model_keys]) as reader_for:
        for model_key in model_keys:
            model_id = MODELS[model_key]
            started = time.perf_counter()
            run, log = asyncio.run(run_model(cases, reader_for(model_id)))
            print(f"Model: {model_id}")
            print(quick_eval.render_report(run, suite=args.suite))
            print(render_cost(model_id, args.gpu, log, time.perf_counter() - started))
            if args.results_dir:
                _export(
                    run, log, suite=args.suite, model_key=model_key, model_id=model_id, results_dir=args.results_dir,
                )
            exit_code = max(exit_code, quick_eval.exit_code_for_run(run))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
