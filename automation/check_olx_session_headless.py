import argparse
import json
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description="Sprawdza sesje OLX na podstawie zapisanej sesji Playwright.")
    parser.add_argument(
        "--state",
        default="session/olx_storage_state.json",
        help="Sciezka do pliku storage_state.json",
    )
    parser.add_argument(
        "--out",
        default="session/olx_session_status.json",
        help="Sciezka do pliku wynikowego JSON",
    )
    args = parser.parse_args()

    state_path = Path(args.state).resolve()
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    result = {
        "checked_at": datetime.now().isoformat(timespec="seconds"),
        "active": False,
        "reason": "",
        "final_url": "",
        "page_title": "",
    }

    if not state_path.exists():
        result["reason"] = f"Brak pliku sesji: {state_path}"
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("[NIEAKTYWNA] Brak pliku sesji Playwright.")
        raise SystemExit(2)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=str(state_path))
        page = context.new_page()
        page.goto("https://www.olx.pl/moj-olx/", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

        final_url = page.url
        title = page.title()

        result["final_url"] = final_url
        result["page_title"] = title

        if "login.olx.pl" in final_url.lower():
            result["active"] = False
            result["reason"] = "Przekierowanie do strony logowania."
        else:
            result["active"] = True
            result["reason"] = "Brak przekierowania do login.olx.pl."

        browser.close()

    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    state_txt = "AKTYWNA" if result["active"] else "NIEAKTYWNA"
    print(f"[{state_txt}] {result['reason']}")
    print(f"URL: {result['final_url']}")
    print(f"Tytul strony: {result['page_title']}")
    print(f"Wynik JSON: {out_path}")
    raise SystemExit(0 if result["active"] else 3)


if __name__ == "__main__":
    main()
