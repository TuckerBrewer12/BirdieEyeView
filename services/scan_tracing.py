import sentry_sdk

SCAN_STEP_OP = "scan.step"


def scan_step(step: str):
    return sentry_sdk.start_span(op=SCAN_STEP_OP, name=f"scan.{step}")
