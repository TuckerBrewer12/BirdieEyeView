from __future__ import annotations

import sys
from pathlib import Path

AGENT_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "agents"
if str(AGENT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(AGENT_SCRIPTS))

from line_delta import table, tally


def test_splits_code_tests_and_generated_and_skips_binary_files():
    numstat = "\n".join([
        "10\t120\tservices/mistral_scorecard_parser.py",
        "40\t0\tservices/scorecard_rows.py",
        "25\t5\ttests/test_scorecard_rows.py",
        "3\t1\tfrontend/src/pages/rounds/tests/rounds.spec.ts",
        "900\t800\tfrontend/src/types/api.gen.ts",
        "-\t-\tfrontend/src/pages/rounds/tests/rounds.spec.ts-snapshots/rounds-linux.png",
    ])

    assert tally(numstat) == {"code": (50, 120), "tests": (28, 6), "generated": (900, 800)}


def test_table_shows_signed_net_per_kind():
    rendered = table({"code": (50, 120), "tests": (28, 6), "generated": (0, 0)})

    assert "| Code | +50 | -120 | -70 |" in rendered
    assert "| Tests | +28 | -6 | +22 |" in rendered
    assert "| Generated | +0 | -0 | +0 |" in rendered
