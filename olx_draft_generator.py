import argparse
import json
from datetime import datetime
from pathlib import Path


def build_description(data: dict) -> str:
    item_name = data.get("item_name", "Przedmiot")
    condition = data.get("condition", "uzywany")
    years_used = data.get("years_used")
    selling_mode = data.get("selling_mode", "komplet")
    defects = data.get("defects", [])
    included = data.get("included", [])
    notes = data.get("notes", [])
    pickup = data.get("pickup", "Odbior osobisty preferowany.")

    lines = [
        f"Sprzedam {item_name}.",
        "",
        "Stan:",
        f"- {condition}",
    ]

    if years_used is not None:
        lines.append(f"- uzywany od ok. {years_used} lat")

    if defects:
        lines.append("- wady:")
        for defect in defects:
            lines.append(f"  - {defect}")

    if included:
        lines.append("")
        lines.append("W zestawie:")
        for inc in included:
            lines.append(f"- {inc}")

    lines.extend(
        [
            "",
            "Uwagi:",
            f"- sprzedaz: {selling_mode}",
        ]
    )

    for note in notes:
        lines.append(f"- {note}")

    lines.extend(
        [
            "",
            pickup,
            "",
            "Cena do negocjacji.",
        ]
    )

    return "\n".join(lines)


def build_output(data: dict) -> dict:
    title = data.get("title", data.get("item_name", "Przedmiot na sprzedaz"))
    prices = data.get("price_recommendation", {})
    payload = {
        "title": title,
        "price_start": prices.get("start"),
        "price_target": prices.get("target"),
        "price_min": prices.get("min"),
        "category_hint": data.get("category_hint", "Elektronika"),
        "description": build_description(data),
        "images_dir": data.get("images_dir"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    return payload


def save_outputs(payload: dict, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    txt_path = output_dir / "draft_olx.txt"
    json_path = output_dir / "draft_olx_payload.json"

    txt_content = (
        f"Tytul: {payload['title']}\n"
        f"Cena startowa: {payload['price_start']} PLN\n"
        f"Cena docelowa: {payload['price_target']} PLN\n"
        f"Minimum negocjacji: {payload['price_min']} PLN\n"
        f"Kategoria (hint): {payload['category_hint']}\n"
        f"Zdjecia: {payload['images_dir']}\n"
        f"Wygenerowano: {payload['generated_at']}\n\n"
        f"Opis:\n{payload['description']}\n"
    )

    txt_path.write_text(txt_content, encoding="utf-8")
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return txt_path, json_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generator draftu ogloszenia OLX.")
    parser.add_argument(
        "--input",
        required=True,
        help="Sciezka do pliku JSON z danymi oferty.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Folder wyjsciowy; domyslnie folder pliku input.",
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Nie znaleziono pliku input: {input_path}")

    data = json.loads(input_path.read_text(encoding="utf-8"))
    payload = build_output(data)

    output_dir = Path(args.output_dir).resolve() if args.output_dir else input_path.parent
    txt_path, json_path = save_outputs(payload, output_dir)

    print("Gotowe. Wygenerowano:")
    print(f"- {txt_path}")
    print(f"- {json_path}")


if __name__ == "__main__":
    main()
