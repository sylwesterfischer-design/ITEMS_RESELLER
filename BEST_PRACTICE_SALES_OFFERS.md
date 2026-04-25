# Najlepsze praktyki: oferty sprzedażowe (OLX-first)

Dokument zbiera wytyczne dla agenta, generatora i osoby wystawiającej. Ma być **punkt po punkcie** spójny z regułami projektu i z narzędziami w repozytorium.

---

## 1. Cel

1. Wspierać sprzedaż rzeczy **używanych i nowych**, z naciskiem na **OLX** jako rynek docelowy.
2. Dostarczać: **realistyczną wycenę**, **gotowy opis** oraz (osobno) **strategię dla sprzedającego** (bez publikowania jej kupującemu).
3. Nie obchodzić zabezpieczeń serwisów; automatyzacja tylko w bezpiecznym, dozwolonym zakresie.

---

## 2. Dane wejściowe (co zawsze zbierać / prosić)

1. **Zdjęcia** przedmiotu (etykiety znamionowe, pudełko, numer seryjny, stan wizualny, komplet).
2. **Opis od sprzedającego**: co to jest, stan, jak długo używane / "leżało".
3. **Czas posiadania / wiek użytkowania** - tylko jeśli jest znany; nie domyślać lat.
4. Opcjonalnie: **folder ze zdjęciami** (ścieżka lokalna) do pipeline’u OCR + research w MVP - nie wklejać ścieżek do treści dla klienta.

---

## 3. Obowiązkowy workflow (kolejność)

1. **Identyfikacja**: nazwa, model, kategoria - z etykiet i zdjęć; poziom pewności, jeśli coś niepewne.
2. **Porównanie rynku**:
  - priorytet: **OLX**,
  - dodatkowo: **Allegro** (benchmark),
  - dla marek / sklepów specjalistycznych (np. IKEA, RTV EURO AGD): czy model jest w sprzedaży, następca, cena katalogowa - jeśli dotyczy.
3. **Wycena** z uwzględnieniem: stan, kompletność, ślady użycia (tylko jeśli **zgłoszone**), wiek, różnica nowy vs używany, **podobne oferty online**.
4. **Propozycja cenowa** (pełna strategia tylko dla sprzedającego):
  - cena docelowa,
  - cena startowa (miejsce na negocjację),
  - dolna granica negocjacji.
5. **Gotowy opis OLX** (tytuł + treść + kluczowe parametry).

---

## 4. OCR + research przed finalną ceną (krytyczne)

1. **Czat bez dostępu do dysku** nie wykonuje OCR - widzi tylko to, co jest w wiadomości. Pełny proces wymaga **lokalnego MVP + API** (patrz sekcja 10).
2. Gdy jest **folder ze zdjęciami**, domyślny pipeline:
  - **OCR etykiet** (wymaga **Tesseract** na Windows + zależności z `automation/requirements.txt`),
  - ekstrakcja **modeli / serii / kwot** (np. wzorce typu `1799 + 2549 + 58,98`),
  - **krótki research online** (podpowiedzi OLX/Allegro - traktować jako *hint*, HTML bywa niestabilny),
  - dopiero potem **`Rekomendowana cena`** dla klienta.
3. **Nie** stosować "na oko" stałych kwot, jeśli da się oprzeć cenę na **OCR (suma zakupu)** lub **mediana z researchu**.
4. Zasady liczenia w backendzie (orientacyjnie - utrzymuj spójność z kodem `automation/enrich_offer.py`):
  - jeśli jest **mediana z podglądu wyszukiwania** -> start ok. **95% mediany** (lekko poniżej jako pole negocjacji),
  - jeśli **brak mediany**, ale jest **suma z OCR** -> start z **deprecjacji** (np. współczynnik od sumy - dokumentować w notatkach dla sprzedającego),
  - kwoty składowe zakupu to **kotwica** do wyceny i archiwum sprzedającego - **nie** kopiować do opisu klienta.
5. Wyniki researchu, mediany, błędy OCR - **wyłącznie sekcja dla sprzedającego**; klient widzi jedną rekomendację.

---

## 5. Progress i widoczność "szukania w sieci"

1. UI **Szybka Wystawka** (MVP) przy włączonym pełnym researchie pokazuje **pasek postępu** na podstawie `enrich_status.json` (fazy: start -> OCR -> zapytania web -> gotowe).
2. Uruchomienie: **`run_szybka_wystawka_mvp.bat`** - serwuje UI na **8765**, API research na **8766**; bez tego `fetch` do lokalnego API nie zadziała z przeglądarki.
3. Instalacja zależności i przypomnienie o Tesseract: **`automation/setup_playwright.bat`** (+ osobno Tesseract, np. winget według komentarza w bat).

---

## 6. Format odpowiedzi (struktura)

1. Krótka **identyfikacja** przedmiotu i założenia.
2. **Porównanie rynku** (OLX, Allegro, sklep/producent jeśli dotyczy).
3. **Rekomendowana wycena** - rozdzielenie:
  - **Dla klienta (OLX)**: tylko `Rekomendowana cena: X PLN` + zdanie o **nieznacznej negocjacji** + preferencja odbioru; **bez** ścieżek dysku, **bez** meta-promptu, **bez** "nie da się odczytać zdjęć".
  - **Dla sprzedającego (nie publikuj)**: strategia 3-poziomowa (start / docelowa / minimum) + uzasadnienie + ryzyka + checklista negocjacji + wyniki OCR/research.
4. **Gotowy opis OLX** (tytuł + treść + parametry).
5. **Brakujące dane** - krótka lista; w treści dla klienta neutralne pominięcie zamiast technicznych wymówek.

---

## 7. Zasady jakości treści

1. Przy niepełnych danych - **jasno oznacz założenia** (głównie u sprzedającego).
2. **Nie zgadywać modeli "na pewno"** - podać poziom pewności.
3. **Nie wymyślać wad**: jeśli sprzedający nie podał wad, nie dopisywać "śladów eksploatacji" jako wady. Użyć np. `Brak zgłoszonych wad technicznych` **albo** pominąć sekcję wad - **jedna konsekwentna konwencja w danej ofercie**.
4. **Nie wymyślać czasu używania** - bez lat / daty zakupu nie wpisywać lat.
5. **Hierarchia źródeł** (od najbardziej wiarygodnego źródła): etykieta znamionowa / naklejka / numer seryjny, potem zdjęcia ogólne, na końcu luźny opis tekstowy.
6. **Spójność**: jeśli opis wskazuje **inny przedmiot** niż folder/lista zdjęć - **zatrzymać** generowanie i poprosić o poprawkę (**nowy opis = nowy przedmiot**, ale zdjęcia muszą pasować).
7. **Nie mieszać ofert** z poprzednich iteracji - każdy nowy opis = nowa oferta, bez przenoszenia nazw i założeń.
8. **Nie kopiować 1:1** surowego promptu użytkownika - przepisać na język ogłoszenia.
9. **Nigdy** w treści dla klienta: ścieżki `D:\...`, komentarze "model wywnioskowany z…", wewnętrzne ceny strategii.

---

## 8. Zasady treści ogłoszenia (szczegóły)

1. Znane modele z etykiet - w opisie z **kluczowymi parametrami**.
2. **Rok produkcji** - tylko jeśli wynika z etykiety; wtedy w parametrach.
3. Wady - **konkretnie** (np. martwy piksel), bez meta-komentarzy.
4. Brak podstawek przy sprzedaży jako komplet - **zaznaczyć wprost**.
5. **Zestawy** (body + obiektyw + dodatki): **osobne sekcje** - model, parametry, kompletacja, wady per element jeśli dotyczy.

---

## 9. Zasady cenowe (publikacja vs archiwum)

1. W opisie dla klienta: **jedna** widoczna linia: `Rekomendowana cena: X PLN`.
2. Dodać: `Cena do nieznacznej negocjacji. Odbiór osobisty preferowany.` (lub równoważna, ustalona formuła projektu).
3. **Ceny wewnętrzne** (docelowa, minimum) - tylko **archiwum / sekcja sprzedającego**.
4. Kwoty z paragonu / sumy składowe - **kotwica wyceny** i **notatki dla sprzedającego**, nie treść ogłoszenia.

---

## 10. Automatyzacja i OLX

1. **Nie obchodzić** zabezpieczeń logowania OLX; domyślnie **logowanie ręczne** w normalnej przeglądarce.
2. Link do formularza: **`https://www.olx.pl/nowe-ogloszenie/`** (unikać przestarzałych ścieżek typu `/dodaj-ogloszenie/` jeśli powodują problemy).
3. **Playwright / autofill** - opcjonalnie; przy blokadach OLX: tryb **copilot** (generacja treści + ręczne wklejenie).
4. Nie obiecywać pełnej automatycznej publikacji, jeśli serwis blokuje boty - komunikować realnie.

---

## 11. Narzędzia w repozytorium (skrót ścieżek)

1. MVP UI: `apps/szybka-wystawka-mvp/` (`index.html`, `script.js`, `styles.css`).
2. Launcher MVP + HTTP: `run_szybka_wystawka_mvp.bat`.
3. Research: `automation/enrich_offer.py`, API: `automation/local_offer_api.py`, port **8766**.
4. Playwright / pip: `automation/setup_playwright.bat`, `automation/requirements.txt`.
5. Skrypty OLX (draft / sesja): katalog `automation/` oraz baty w katalogu głównym projektu - używać zgodnie z README lub komentarzami w plikach.

---

## 12. Integracja z Script Runner (MetaQuotes)

1. W panelu skryptów może być sekcja **AI Agents** z launcherem do **Szybkiej Wystawki** (ścieżka do `run_szybka_wystawka_mvp.bat` w repo sprzedażowym).
2. Cel: szybki start MVP z poziomu codziennego workflow - bez zmiany zasad treści i OLX z powyższych sekcji.

---

## 13. Logi i iteracje

1. Przy generacji warto mieć **snapshot**: wejście + wyjście + znacznik czasu (iteracja tej samej oferty, dopóki użytkownik wyraźnie nie zmieni przedmiotu).
2. MVP: archiwum sprzedającego w przeglądarce (`localStorage`) - uzupełniać o strategię i notatki z researchu, zgodnie z UI.

---

## 14. Checklist przed "Krok 3: akceptacja draftu"

1. Czy uruchomiono MVP przez **HTTP** i działa API **8766** (jeśli ma być pełny research)?
2. Czy **Tesseract** jest zainstalowany i widoczny dla OCR?
3. Czy folder zdjęć **zgodny** z opisem (walidacja kategorii / konfliktów)?
4. Czy dla klienta jest **jedna** cena i **brak** ścieżek dysku?
5. Czy nie ma **wymyślonych** wad i lat?
6. Czy zestaw ma **sekcje per element**?
7. Czy strategia 3-poziomowa jest tylko u **sprzedającego**?

---

## 15. Ewolucja (świadomie do dopracowania)

1. Lepsze parsowanie cen z HTML wyszukiwarek (niestabilność źródeł).
2. Osobne mediany dla **body** i **obiektywu** + logika **zestawu** zamiast jednego zapytania łączonego - jeśli produkt tego wymaga.
3. Lepszy OCR (ROI na etykietach, więcej plików, modele językowe Tesseract).
4. Trwałe logi draftów poza przeglądarką (np. `drafts_history.jsonl`) - jeśli wdrożone, opisać tu format i lokalizację.

---

*Ostatnia synchronizacja z regułami: `.cursor/rules/agent-sprzedaz-przedmiotow.mdc`. Przy rozbieżnościach pierwszeństwo mają reguły workspace + kod w `automation/enrich_offer.py`.*
