"""
Enrich offer: OCR local images + quick web hints + draft JSON for Szybka Wystawka UI.

Notes:
- Requires Tesseract OCR installed on Windows and on PATH (or set TESSERACT_CMD).
- Web lookup is best-effort (HTML parsing). OLX may block automated access; treat as hints only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from urllib.parse import quote_plus

import requests
from PIL import Image
import pytesseract


STATUS_VERSION = 2
STATUS_LOG_MAX = 120
PIPELINE_LOG = Path(__file__).resolve().parents[1] / "_logs" / "enrich_pipeline.log"


def _append_pipeline_log(phase: str, percent: int, line: str) -> None:
    try:
        PIPELINE_LOG.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        with PIPELINE_LOG.open("a", encoding="utf-8") as f:
            f.write(f"{stamp}  [{phase}] {percent}%  {line}\n")
    except Exception:
        pass


def write_status(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    data = {"version": STATUS_VERSION, "updated_at": time.time(), **payload}
    text = json.dumps(data, ensure_ascii=False, indent=2)
    last_err: OSError | None = None
    for _ in range(10):
        try:
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(path)
            return
        except PermissionError as e:
            last_err = e
            time.sleep(0.15)
    if last_err:
        raise last_err


def iter_images(folder: Path, trace=None) -> list[Path]:
    exts = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
    files: list[Path] = []
    scanned = 0
    for p in folder.rglob("*"):
        scanned += 1
        if trace and scanned % 400 == 0:
            trace(scanned, p)
        if p.is_file() and p.suffix.lower() in exts:
            files.append(p)
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[:25]


def ocr_image(path: Path) -> str:
    img = Image.open(path).convert("RGB")
    return pytesseract.image_to_string(img, lang="pol+eng")


def extract_models(text: str) -> dict[str, str | None]:
    t = text
    out: dict[str, str | None] = {}
    m = re.search(r"D7200", t, flags=re.I)
    out["nikon_body"] = "Nikon D7200" if m else None
    m2 = re.search(r"Micro\s+NIKKOR\s+105mm|105mm\s+1:2\.8|105mm\s+f/2\.8", t, flags=re.I)
    out["lens"] = "AF-S VR Micro-NIKKOR 105mm f/2.8G IF-ED" if m2 else None
    return out


def extract_sum_expression(text: str) -> float | None:
    """
    Looks for patterns like: 1799 + 2549 + 58,98
    """
    t = text.replace("\u00a0", " ")
    t = re.sub(r"(\d),(\d{2})\b", r"\1.\2", t)
    # Najpierw szukaj jawnych wyrazen typu "1799 + 2549 + 58.98" (2-5 skladnikow).
    exprs = re.findall(r"((?:\d{2,5}(?:\.\d{1,2})?\s*\+\s*){1,4}\d{2,5}(?:\.\d{1,2})?)", t)
    candidates: list[float] = []
    for expr in exprs:
        vals: list[float] = []
        for tok in re.split(r"\s*\+\s*", expr):
            try:
                val = float(tok)
            except ValueError:
                vals = []
                break
            if 30 <= val <= 6000:
                vals.append(val)
            else:
                vals = []
                break
        if len(vals) >= 2:
            s = float(sum(vals))
            # Odrzucamy absurdalne sumy z halucynacji OCR.
            if 100 <= s <= 12000:
                candidates.append(s)
    if not candidates:
        return None
    candidates.sort()
    return candidates[0]


def fallback_search_terms(combined: str, notes: str) -> str:
    """
    Gdy nie udalo sie dopasowac modeli regexem, wez krotki fragment tekstu OCR/notatek
    do ogolnego zapytania (best-effort).
    """
    t = (combined + "\n" + notes).replace("\n", " ")
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 120:
        t = t[:120].rsplit(" ", 1)[0]
    return t


def ddg_html(query: str) -> str:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    r = requests.get(
        url,
        timeout=25,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        },
    )
    r.raise_for_status()
    return r.text


def extract_prices_from_html(html: str) -> list[int]:
    prices: list[int] = []
    for m in re.finditer(r"(\d{3,5})\s*zł", html, flags=re.I):
        prices.append(int(m.group(1)))
    # de-dup + clamp
    out = sorted({p for p in prices if 200 <= p <= 20000})
    return out[:40]


@dataclass
class EnrichResult:
    folder: str
    models: dict[str, str | None]
    purchase_sum_pln: float | None
    median_hint_pln: int | None
    recommended_start_pln: int
    notes_for_seller: list[str]


def _recommend_price(*, purchase_sum: float | None, median_hint: int | None) -> tuple[int, list[str]]:
    """
    Prefer market median when available (slightly below as negotiation headroom).
    Fallback: conservative depreciation from OCR purchase sum.
    """
    lines: list[str] = []
    if median_hint:
        start = max(99, int(round(median_hint * 0.93)))
        lines.append(
            f"Cena startowa: ok. 93% mediany z podgladu wyszukiwania (~{median_hint} PLN) -> {start} PLN."
        )
        return start, lines
    if purchase_sum:
        start = max(99, int(round(purchase_sum * 0.68)))
        lines.append(
            f"Brak mediany rynkowej; start z deprecjacji kwot z OCR (suma ~{purchase_sum:.2f} PLN * 0.68) -> {start} PLN."
        )
        return start, lines
    lines.append("Brak danych OCR (suma) i brak mediany z wyszukiwania; ustawiono bezpieczny domysl.")
    return 150, lines


def _median(values: list[int]) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return int(s[len(s) // 2])


def run_enrich(*, folder: Path, notes: str, out_path: Path, status_path: Path) -> EnrichResult:
    log_lines: list[str] = []

    def emit(phase: str, percent: int, message: str, detail: str = "") -> None:
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {message}"
        if detail:
            line += f" | {detail}"
        log_lines.append(line)
        if len(log_lines) > STATUS_LOG_MAX:
            del log_lines[: len(log_lines) - STATUS_LOG_MAX]
        pct = max(0, min(100, int(percent)))
        write_status(
            status_path,
            {
                "phase": phase,
                "percent": pct,
                "message": message,
                "detail": detail,
                "log": list(log_lines),
            },
        )
        _append_pipeline_log(phase, pct, line)

    emit("start", 5, "Start research", str(folder.resolve()))

    if not folder.exists() or not folder.is_dir():
        _append_pipeline_log("error", 0, f"Brak folderu: {folder}")
        write_status(
            status_path,
            {
                "phase": "error",
                "percent": 0,
                "message": f"Brak folderu: {folder}",
                "detail": "",
                "log": log_lines + [f"Blad: brak folderu {folder}"],
            },
        )
        raise FileNotFoundError(str(folder))

    emit("start", 7, "Skanuje drzewo katalogow (rglob)...", "duzy folder moze chwile trwac")

    def trace_rglob(scanned: int, last_path: Path) -> None:
        pct = min(14, 7 + min(7, scanned // 2000))
        emit("start", pct, f"Skanuje strukture: {scanned} wpisow", str(last_path))

    images = iter_images(folder, trace=trace_rglob)
    names_preview = ", ".join(p.name for p in images[:5])
    if len(images) > 5:
        names_preview += f" ... (+{len(images) - 5})"
    emit("ocr", 18, f"Znaleziono {len(images)} zdjec do OCR (max 25)", names_preview or "(brak plikow)")

    combined = ""
    if not images:
        emit("ocr", 22, "Brak plikow graficznych do OCR", "dodaj JPG/PNG do folderu lub sprawdz sciezke")

    for idx, img in enumerate(images, start=1):
        emit(
            "ocr",
            18 + int(38 * (idx - 1) / max(1, len(images))),
            f"OCR {idx}/{len(images)} (Tesseract)...",
            img.name,
        )
        try:
            combined += "\n" + ocr_image(img)
        except Exception as e:
            combined += f"\n[OCR_FAIL {img.name}: {e}]"
            emit("ocr", 18 + int(38 * idx / max(1, len(images))), f"OCR blad: {img.name}", repr(e)[:200])
        else:
            emit(
                "ocr",
                18 + int(38 * idx / max(1, len(images))),
                f"OCR zakonczony: {img.name}",
                "tekst wyciagniety",
            )

    models = extract_models(combined + "\n" + notes)
    purchase_sum = extract_sum_expression(combined + "\n" + notes)
    emit(
        "parse",
        56,
        "Parsuje modele i kwoty z OCR + notatek",
        f"body={models.get('nikon_body')!s} lens={models.get('lens')!s} suma={purchase_sum!s}",
    )

    emit(
        "web",
        60,
        "Szukam porownywalnych ofert (OLX/Allegro, best-effort)...",
        "pobieranie HTML moze trwac ~25s na zapytanie",
    )

    median_hint = None
    notes_for_seller: list[str] = []

    def median_from_query(q: str) -> int | None:
        html_local = ddg_html(q)
        prices_local = extract_prices_from_html(html_local)
        if not prices_local:
            return None
        return int(sorted(prices_local)[len(prices_local) // 2])

    try:
        body = (models.get("nikon_body") or "").strip()
        lens = (models.get("lens") or "").strip()
        used_terms = ["uzywany", "używany"]

        component_defs: list[tuple[str, str]] = []
        if body:
            component_defs.append(("body", body))
        if lens:
            component_defs.append(("lens", lens))

        component_medians: dict[str, int] = {}
        if component_defs:
            all_queries: list[tuple[str, str]] = []
            for key, phrase in component_defs:
                all_queries.extend(
                    [
                        (key, f"site:olx.pl {phrase} {used_terms[0]}"),
                        (key, f"site:olx.pl {phrase} {used_terms[1]}"),
                        (key, f"site:allegro.pl {phrase} {used_terms[0]}"),
                        (key, f"site:allegro.pl {phrase} {used_terms[1]}"),
                    ]
                )

            comp_prices: dict[str, list[int]] = {k: [] for k, _ in component_defs}
            for qi, (key, q) in enumerate(all_queries, start=1):
                emit(
                    "web",
                    62 + int(18 * qi / max(1, len(all_queries))),
                    f"Zapytanie {qi}/{len(all_queries)} ({key})",
                    (q[:140] + "...") if len(q) > 140 else q,
                )
                m = median_from_query(q)
                if m:
                    comp_prices[key].append(m)

            for key, _ in component_defs:
                cm = _median(comp_prices.get(key, []))
                if cm:
                    component_medians[key] = cm

            if component_medians:
                median_hint = sum(component_medians.values())
                notes_for_seller.append(
                    "Research per element: "
                    + ", ".join(f"{k}~{v} PLN" for k, v in component_medians.items())
                    + f" => razem ~{median_hint} PLN"
                )
            else:
                notes_for_seller.append("Brak czytelnych cen per element z podgladu wyszukiwania.")
        else:
            hint = fallback_search_terms(combined, notes)
            queries: list[str] = []
            if hint:
                queries.append(f"site:olx.pl {hint}")
                queries.append(f"site:allegro.pl {hint}")
            medians: list[int] = []
            for qi, q in enumerate(queries, start=1):
                emit(
                    "web",
                    62 + int(18 * qi / max(1, len(queries))),
                    f"Zapytanie fallback {qi}/{len(queries)}",
                    (q[:140] + "...") if len(q) > 140 else q,
                )
                m = median_from_query(q)
                if m:
                    medians.append(m)
            median_hint = _median(medians)
            notes_for_seller.append(
                f"Fallback mediana z podgladu wyszukiwania: {median_hint} PLN"
                if median_hint
                else "Brak czytelnych cen z fallback zapytan."
            )
    except Exception as e:
        notes_for_seller.append(f"Web lookup failed: {e}")

    recommended, price_lines = _recommend_price(purchase_sum=purchase_sum, median_hint=median_hint)
    notes_for_seller.extend(price_lines)
    recommended = max(99, min(recommended, 20000))

    result = EnrichResult(
        folder=str(folder),
        models=models,
        purchase_sum_pln=purchase_sum,
        median_hint_pln=median_hint,
        recommended_start_pln=recommended,
        notes_for_seller=notes_for_seller,
    )

    emit("finalize", 99, "Zapisuje wynik JSON...", str(out_path.name))
    write_status(
        status_path,
        {
            "phase": "done",
            "percent": 100,
            "message": "Gotowe.",
            "detail": "",
            "log": log_lines + [f"[{time.strftime('%H:%M:%S')}] Zakonczono research."],
            "result": asdict(result),
        },
    )
    out_path.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", required=True, help="Folder with images")
    parser.add_argument("--notes", default="", help="Raw notes text")
    parser.add_argument("--out", default="", help="Output JSON path")
    parser.add_argument("--status", default="", help="Status JSON path")
    args = parser.parse_args()

    folder = Path(args.folder).resolve()
    out_path = Path(args.out).resolve() if args.out else folder / "enriched_draft.json"
    default_status = Path(__file__).resolve().parents[1] / "_logs" / "enrich_status.json"
    status_path = Path(args.status).resolve() if args.status else default_status

    result = run_enrich(folder=folder, notes=args.notes, out_path=out_path, status_path=status_path)
    print(str(out_path))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # best-effort status
        try:
            p = Path(sys.argv[sys.argv.index("--status") + 1]) if "--status" in sys.argv else Path("_logs/enrich_status.json")
            write_status(
                p.resolve(),
                {
                    "phase": "error",
                    "percent": 0,
                    "message": str(e),
                    "detail": "",
                    "log": [str(e)],
                },
            )
        except Exception:
            pass
        raise
