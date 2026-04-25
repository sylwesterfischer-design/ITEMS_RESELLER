import argparse
import json
from pathlib import Path
from typing import Iterable
from playwright.sync_api import sync_playwright, Page


def resolve_browser_executable(browser_name: str) -> str | None:
    browser_name = browser_name.lower()
    candidates = {
        "brave": [
            Path(r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"),
            Path(r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ],
        "chrome": [
            Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
            Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
        ],
        "edge": [
            Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
            Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        ],
    }
    for path in candidates.get(browser_name, []):
        if path.exists():
            return str(path)
    return None


def first_existing_file(paths: Iterable[Path]) -> list[str]:
    return [str(p.resolve()) for p in paths if p.exists() and p.is_file()]


def load_payload(payload_path: Path) -> dict:
    return json.loads(payload_path.read_text(encoding="utf-8"))


def try_fill(page: Page, selectors: list[str], value: str) -> bool:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                locator.fill(value)
                return True
        except Exception:
            continue
    return False


def try_set_files(page: Page, selectors: list[str], files: list[str]) -> bool:
    if not files:
        return False
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if locator.count() > 0:
                locator.set_input_files(files)
                return True
        except Exception:
            continue
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Autowypelnienie draftu OLX z JSON.")
    parser.add_argument("--payload", required=True, help="Sciezka do draft_olx_payload.json")
    parser.add_argument(
        "--state",
        default="session/olx_storage_state.json",
        help="Sciezka do pliku storage state z login_once_olx.py",
    )
    parser.add_argument(
        "--images-dir",
        default=None,
        help="Nadpisanie folderu ze zdjeciami (opcjonalne)",
    )
    parser.add_argument(
        "--browser",
        default="brave",
        choices=["brave", "chrome", "edge", "chromium"],
        help="Przegladarka do uruchomienia (domyslnie brave).",
    )
    args = parser.parse_args()

    payload_path = Path(args.payload).resolve()
    state_path = Path(args.state).resolve()

    if not payload_path.exists():
        raise FileNotFoundError(f"Brak payload: {payload_path}")
    if not state_path.exists():
        raise FileNotFoundError(f"Brak sesji logowania: {state_path}")

    payload = load_payload(payload_path)
    images_dir = Path(args.images_dir).resolve() if args.images_dir else Path(payload.get("images_dir", "")).resolve()
    image_files = first_existing_file(sorted(images_dir.glob("*"))) if images_dir.exists() else []

    with sync_playwright() as p:
        launch_kwargs = {"headless": False, "slow_mo": 80}
        if args.browser != "chromium":
            executable = resolve_browser_executable(args.browser)
            if executable:
                launch_kwargs["executable_path"] = executable
                print(f"Uruchamianie przegladarki: {args.browser} ({executable})")
            else:
                print(f"Nie znaleziono {args.browser}. Fallback do playwright chromium.")
        else:
            print("Uruchamianie playwright chromium.")

        browser = p.chromium.launch(**launch_kwargs)
        context = browser.new_context(storage_state=str(state_path))
        page = context.new_page()
        page.goto("https://www.olx.pl/dodaj-ogloszenie/", wait_until="domcontentloaded")

        # Tytul
        try_fill(
            page,
            [
                "input[name='title']",
                "input#title",
                "input[placeholder*='Tytu']",
            ],
            str(payload.get("title", "")),
        )

        # Opis
        try_fill(
            page,
            [
                "textarea[name='description']",
                "textarea#description",
                "textarea[placeholder*='opis']",
            ],
            str(payload.get("description", "")),
        )

        # Cena
        price = payload.get("price_start")
        if price is not None:
            try_fill(
                page,
                [
                    "input[name='price']",
                    "input#price",
                    "input[placeholder*='Cena']",
                ],
                str(price),
            )

        # Zdjecia
        uploaded = try_set_files(
            page,
            [
                "input[type='file']",
                "input[accept*='image']",
            ],
            image_files,
        )

        print("=== OLX autofill status ===")
        print(f"Payload: {payload_path}")
        print(f"Sesssion: {state_path}")
        print(f"Images found: {len(image_files)}")
        print(f"Images upload attempted: {'TAK' if uploaded else 'NIE'}")
        print("\nSprawdz formularz, uzupelnij brakujace pola i opublikuj recznie.")
        input("Nacisnij ENTER, aby zamknac przegladarke... ")

        browser.close()


if __name__ == "__main__":
    main()
