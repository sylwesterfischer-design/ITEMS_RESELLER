import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Jednorazowe logowanie OLX i zapis sesji.")
    parser.add_argument(
        "--state",
        default="session/olx_storage_state.json",
        help="Sciezka do pliku storage state.",
    )
    parser.add_argument(
        "--browser",
        default="brave",
        choices=["brave", "chrome", "edge", "chromium"],
        help="Przegladarka do uruchomienia (domyslnie brave).",
    )
    args = parser.parse_args()

    state_path = Path(args.state).resolve()
    state_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        launch_kwargs = {"headless": False, "slow_mo": 120}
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
        context = browser.new_context()
        page = context.new_page()

        page.goto("https://www.olx.pl/", wait_until="domcontentloaded")
        print("\nZaloguj sie recznie do OLX w otwartym oknie.")
        input("Po zalogowaniu nacisnij ENTER tutaj, aby zapisac sesje... ")

        context.storage_state(path=str(state_path))
        print(f"Zapisano sesje do: {state_path}")
        browser.close()


if __name__ == "__main__":
    main()
