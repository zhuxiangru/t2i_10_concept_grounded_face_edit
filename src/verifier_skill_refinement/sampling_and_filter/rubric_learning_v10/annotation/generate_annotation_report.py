"""Render a saved sample result with a judgment review form."""
from src.reporting.generate_html_report import main as report_main


def main(argv=None) -> int:
    return report_main(argv, annotate=True)


if __name__ == '__main__':
    raise SystemExit(main())
