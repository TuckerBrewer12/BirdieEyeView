import json
from pathlib import Path

import pytest

import scripts.vlm_scan_eval as vlm_eval
from scripts.quick_scan_eval import SUITE_MANIFEST_PATHS, load_cases
from scripts.vlm_scan_eval import InferenceLog, ModelReplyError, render_cost, run_model, table_from_reply

CAPTURE = Path(__file__).parent / "integration" / "fixtures" / "mistral" / "eaglevins_90.json"


def eagle_vines_markdown():
    from services.mistral_ocr_service import MistralOCRService

    return MistralOCRService.extract_markdown_text(json.loads(CAPTURE.read_text()))


def test_table_from_reply_drops_thinking_fences_and_prose():
    reply = "<think>rows first</think>\nHere it is:\n```markdown\n| HOLE | 1 |\n| Par | 4 |\n```\nDone."

    assert table_from_reply(reply) == "| HOLE | 1 |\n| Par | 4 |"


def test_table_from_reply_rejects_a_reply_without_a_table():
    with pytest.raises(ModelReplyError):
        table_from_reply("I can't read this card.")


@pytest.mark.asyncio
async def test_model_reply_runs_through_the_real_extract_route_and_logs_inference():
    cases = [case for case in load_cases(SUITE_MANIFEST_PATHS["quick"]) if case.case_id == "eagle_vines_tucker"]
    reply = f"<think>ok</think>\n```markdown\n{eagle_vines_markdown()}\n```"
    seen = []

    def read(image_bytes):
        seen.append(image_bytes)
        return {"text": reply, "seconds": 2.5, "output_tokens": 400, "load_seconds": 40.0}

    run, log = await run_model(cases, read)

    assert [result.operational_error for result in run.case_results] == [None]
    assert run.case_results[0].matched_cells == run.case_results[0].total_cells == 18
    assert seen and seen[0][:2] == b"\xff\xd8"
    assert (log.seconds, log.output_tokens, log.load_seconds) == ([2.5], [400], 40.0)
    assert list(log.replies.values()) == [reply]


@pytest.mark.asyncio
async def test_a_reply_without_a_table_is_an_operational_error_for_that_image():
    cases = [case for case in load_cases(SUITE_MANIFEST_PATHS["quick"]) if case.case_id == "eagle_vines_tucker"]

    run, _ = await run_model(cases, lambda image_bytes: {"text": "no table", "seconds": 1.0, "output_tokens": 3})

    assert "no Markdown table" in (run.case_results[0].operational_error or "")


def test_cost_uses_mean_inference_time_and_the_gpu_rate():
    log = InferenceLog(seconds=[4.0, 6.0], output_tokens=[300, 500], load_seconds=45.0)

    report = render_cost("Qwen/Qwen3.5-4B", "L40S", log, wall_seconds=120.0)

    assert "mean 5.00s" in report
    assert "mean 400, most 500" in report
    assert f"${5.0 * vlm_eval.GPU_DOLLARS_PER_SECOND['L40S']:.4f}" in report
    assert f"about ${120.0 * vlm_eval.GPU_DOLLARS_PER_SECOND['L40S']:.2f}" in report
    assert "Model load after container start: 45s" in report


def test_cost_without_inference_says_so():
    assert "No image reached the model." in render_cost("m", "A10", InferenceLog(), wall_seconds=5.0)


def test_main_runs_each_model_and_exports_results_without_modal(monkeypatch, tmp_path, capsys):
    import sys
    import types
    from contextlib import contextmanager

    from scripts.quick_scan_eval import SuiteRun, grade_case

    case = load_cases(SUITE_MANIFEST_PATHS["quick"])[0]
    graded = grade_case(case, [{"hole_number": n, **{f: v[n] for f, v in case.expected.items()}} for n in range(1, 19)])
    opened = []

    @contextmanager
    def open_readers(gpu, model_ids):
        opened.append((gpu, model_ids))
        yield lambda model_id: model_id

    async def fake_run(cases, read):
        return SuiteRun([graded], {case.image: 1.0}, 2.0), InferenceLog(
            seconds=[3.0], output_tokens=[350], replies={case.image: "| HOLE |"},
        )

    monkeypatch.setitem(sys.modules, "scripts.vlm_scan.modal_app", types.SimpleNamespace(open_readers=open_readers))
    monkeypatch.setattr(vlm_eval, "run_model", fake_run)
    monkeypatch.setattr(vlm_eval, "load_dotenv", lambda *args: None)

    assert vlm_eval.main(["--suite", "quick", "--gpu", "A10", "--results-dir", str(tmp_path)]) == 0

    out = capsys.readouterr().out
    model_ids = ["Qwen/Qwen3.5-2B", "Qwen/Qwen3.5-4B", "google/gemma-4-E4B-it", "openbmb/MiniCPM-V-4.6"]
    assert opened == [("A10", model_ids)]
    assert [line.removeprefix("Model: ") for line in out.splitlines() if line.startswith("Model: ")] == model_ids
    exported = json.loads((tmp_path / "qwen3.5-4b.json").read_text())
    assert exported["run"]["models"] == {"ocr": "Qwen/Qwen3.5-4B", "merge": "none"}
    assert (tmp_path / "gemma-4-e4b.md").is_file()
    assert json.loads((tmp_path / "gemma-4-e4b-replies.json").read_text()) == {case.image: "| HOLE |"}
