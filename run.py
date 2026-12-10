"""Clean command-line entry point for LeadFlow AI."""

from backend.main import run_application
from backend.utils.exceptions import LeadFlowError


def main() -> int:
    """Start the backend and report startup failures safely."""
    try:
        run_application()
        return 0
    except LeadFlowError as exc:
        print(f"LeadFlow AI startup failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
