"""Normalize BEST_PRACTICE_SALES_OFFERS.md for editor compatibility."""
from __future__ import annotations

from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    p = root / "BEST_PRACTICE_SALES_OFFERS.md"
    t = p.read_text(encoding="utf-8")
    repl = [
        ("\u2014", " - "),  # em dash
        ("\u2013", "-"),  # en dash
        ("\u201e", '"'),  # „
        ("\u201d", '"'),  # ”
        ("\u201c", '"'),  # “
        ("\u201a", ","),  # ‚
        ("\ufeff", ""),
    ]
    for a, b in repl:
        t = t.replace(a, b)
    for z in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u00ad"):
        t = t.replace(z, "")
    p.write_text(t, encoding="utf-8", newline="\n")
    print("OK", p, "chars", len(t))


if __name__ == "__main__":
    main()
