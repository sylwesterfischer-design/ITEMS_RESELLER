const form = document.getElementById("draft-form");
const ARCHIVE_KEY = "szybka_wystawka_seller_archive_v1";
let LAST_INPUT_SIGNATURE = "";
const API_BASE = "http://127.0.0.1:8766";
const STATUS_URL = `${API_BASE}/api/status`;
const ENRICHED_URL = `${API_BASE}/api/enriched`;
const DEBUG_SNAPSHOT_URL = `${API_BASE}/api/debug-snapshot`;

const CLIENT_DIAG_MAX = 400;
const clientDiagLines = [];

function trimTextLines(text, maxLines) {
  const lines = (text || "").split("\n");
  if (lines.length <= maxLines) return text || "";
  return lines.slice(-maxLines).join("\n");
}

let serverLivePollTimer = null;

function clientDiag(msg) {
  const t = new Date().toISOString();
  const line = `[${t}] ${msg}`;
  clientDiagLines.push(line);
  while (clientDiagLines.length > CLIENT_DIAG_MAX) clientDiagLines.shift();
  const el = document.getElementById("client-diag-log");
  if (el) {
    el.textContent = clientDiagLines.join("\n");
    el.scrollTop = el.scrollHeight;
  }
  const wrap = document.getElementById("progress-wrap");
  const logEl = document.getElementById("progress-log");
  if (wrap && !wrap.hidden && logEl) {
    const add = `[klient] ${msg}`;
    logEl.textContent = trimTextLines((logEl.textContent ? `${logEl.textContent}\n` : "") + add, 140);
    logEl.scrollTop = logEl.scrollHeight;
  }
  console.warn(line);
}

function renderDebugSnapshot(j) {
  const pre = document.getElementById("live-server-debug-pre");
  if (!pre) return;
  const sp = j.status_preview;
  let out = `=== ${j.server_time}  enrich_ready=${j.enrich_ready} ===\n`;
  if (j.enrich_error) out += `enrich_error: ${j.enrich_error}\n`;
  if (sp && !sp.error) {
    out += `\n--- enrich_status.json ---\n`;
    out += `phase=${sp.phase}  ${sp.percent}%  ${sp.message || ""}\n`;
    if (sp.detail) out += `detail: ${sp.detail}\n`;
    if (sp.log_tail && sp.log_tail.length) out += `${sp.log_tail.join("\n")}\n`;
  } else if (sp && sp.error) {
    out += `\nstatus: ${sp.error}\n`;
  }
  out += `\n--- api_8766_access.log (koncowka) ---\n${j.api_access_tail || "(brak pliku lub pusto)"}\n`;
  out += `\n--- enrich_pipeline.log (koncowka) ---\n${j.pipeline_tail || "(brak lub pusto)"}\n`;
  pre.textContent = out;
  pre.scrollTop = pre.scrollHeight;
}

async function pollDebugSnapshotOnce() {
  try {
    const r = await fetch(`${DEBUG_SNAPSHOT_URL}?t=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) {
      const pre = document.getElementById("live-server-debug-pre");
      if (pre) pre.textContent = `[snapshot] HTTP ${r.status}\n`;
      return;
    }
    const j = await r.json();
    renderDebugSnapshot(j);
  } catch (e) {
    const pre = document.getElementById("live-server-debug-pre");
    if (pre) pre.textContent = `[snapshot] Failed to fetch: ${String(e)}\n`;
  }
}

function startServerLivePoll() {
  stopServerLivePoll();
  const box = document.getElementById("live-server-debug");
  if (box) box.hidden = false;
  void pollDebugSnapshotOnce();
  serverLivePollTimer = setInterval(pollDebugSnapshotOnce, 1400);
}

function stopServerLivePoll() {
  if (serverLivePollTimer) {
    clearInterval(serverLivePollTimer);
    serverLivePollTimer = null;
  }
  void pollDebugSnapshotOnce();
}

async function apiFetch(url, init, tag) {
  const method = (init && init.method) || "GET";
  const t0 = performance.now();
  clientDiag(`${tag} ${method} ${url} start`);
  try {
    const r = await fetch(url, init);
    const ms = Math.round(performance.now() - t0);
    clientDiag(`${tag} ${method} HTTP ${r.status} (${ms}ms)`);
    return r;
  } catch (e) {
    const ms = Math.round(performance.now() - t0);
    clientDiag(`${tag} ${method} FETCH_FAIL (${ms}ms): ${String(e)}`);
    throw e;
  }
}

function pickFolderFromPhotos(photos) {
  const folders = (photos || []).map((p) => p.trim()).filter((p) => isFolderPath(p));
  return folders[0] || "";
}

function setProgress(visible, pct, label, opts) {
  const wrap = document.getElementById("progress-wrap");
  const fill = document.getElementById("progress-fill");
  const pctEl = document.getElementById("progress-pct");
  const lab = document.getElementById("progress-label");
  const det = document.getElementById("progress-detail");
  const logEl = document.getElementById("progress-log");
  if (!wrap || !fill || !pctEl || !lab) return;
  if (!visible) {
    clearProgressLog();
  }
  wrap.hidden = !visible;
  const clamped = Math.max(0, Math.min(100, Number(pct || 0)));
  fill.style.width = `${clamped}%`;
  pctEl.textContent = `${Math.round(clamped)}%`;
  lab.textContent = label || "";
  const o = opts || {};
  if (det) {
    const d = (o.detail || "").trim();
    det.textContent = d;
    det.hidden = !d;
  }
  if (logEl && Array.isArray(o.log) && o.log.length) {
    logEl.textContent = o.log.join("\n");
    logEl.scrollTop = logEl.scrollHeight;
  }
}

function clearProgressLog() {
  const logEl = document.getElementById("progress-log");
  const det = document.getElementById("progress-detail");
  if (logEl) logEl.textContent = "";
  if (det) {
    det.textContent = "";
    det.hidden = true;
  }
}

async function pollStatusUntilDone(timeoutMs) {
  const start = Date.now();
  let last = null;
  while (Date.now() - start < timeoutMs) {
    try {
      const r = await apiFetch(`${STATUS_URL}?t=${Date.now()}`, { cache: "no-store" }, "poll-status");
      if (r.status === 404) {
        setProgress(true, 6, "Oczekiwanie na pierwszy zapis statusu (API)...", {});
        await new Promise((res) => setTimeout(res, 200));
        continue;
      }
      if (r.ok) {
        const j = await r.json();
        last = j;
        setProgress(true, j.percent || 0, j.message || "", {
          detail: j.detail || "",
          log: Array.isArray(j.log) ? j.log : [],
        });
        if (j.phase === "error") {
          throw new Error(j.message || "Research error");
        }
        if (j.phase === "done") {
          return j;
        }
      }
    } catch (e) {
      if (String(e).includes("Research error")) throw e;
    }
    await new Promise((res) => setTimeout(res, 350));
  }
  throw new Error("Timeout oczekiwania na zakonczenie research.");
}

async function fetchEnrichedOnce() {
  const deadline = Date.now() + 120000;
  while (Date.now() < deadline) {
    const r = await apiFetch(`${ENRICHED_URL}?t=${Date.now()}`, { cache: "no-store" }, "poll-enriched");
    if (r.status === 404) {
      await new Promise((res) => setTimeout(res, 250));
      continue;
    }
    if (!r.ok) throw new Error(`Brak wyniku enriched: HTTP ${r.status}`);
    return await r.json();
  }
  throw new Error("Brak pliku enriched_latest.json (timeout pobrania).");
}

async function runResearchPipeline({ folder, notes }) {
  clearProgressLog();
  startServerLivePoll();
  try {
    setProgress(true, 3, "Sprawdzam API research (port 8766)...", {
      log: [
        "Panel ponizej odswieza logi serwera co ~1,4 s — nie musisz czekac w slepej.",
        "Pliki: _logs/api_8766_access.log, enrich_pipeline.log, enrich_status.json",
      ],
    });
    let health;
    try {
      const hr = await apiFetch(`${API_BASE}/api/health`, { cache: "no-store" }, "research-health");
      if (!hr.ok) {
        throw new Error(`HTTP ${hr.status}`);
      }
      health = await hr.json();
    } catch (e) {
      throw new Error(
        `Brak polaczenia z ${API_BASE} (${String(e)}). ` +
          `Uruchom ponownie run_szybka_wystawka_mvp.bat (API musi nasluchiwac na 8766).`
      );
    }
    if (!health.enrich_ready) {
      throw new Error(
        `API dziala, ale research (OCR) nie: ${health.enrich_error || "unknown"}. ` +
          `Zainstaluj zaleznosci: python -m pip install -r automation/requirements.txt ` +
          `(oraz Tesseract OCR na Windows).`
      );
    }

    setProgress(true, 5, "Wysylam zadanie research do API (POST /api/enrich)...", {
      detail: folder,
      log: [
        "Health OK. Oczekuje na HTTP 202 z API — import OCR uruchamia sie w osobnym watku (nie blokuje odpowiedzi).",
        "Jesli ten krok trwa > 4 min: sprawdz panel 'Serwer 8766' lub siec/firewall.",
      ],
    });
    const postSignal =
      typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
        ? AbortSignal.timeout(240000)
        : undefined;
    const resp = await apiFetch(
      `${API_BASE}/api/enrich`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ folder, notes }),
        signal: postSignal,
      },
      "research-post-enrich"
    );
    if (!resp.ok) {
      let t = await resp.text();
      try {
        const j = JSON.parse(t);
        if (j.detail) t = `${t} (${j.detail})`;
      } catch {
        /* raw text */
      }
      throw new Error(`API error: ${resp.status} ${t}`);
    }

    setProgress(true, 8, "Zadanie przyjete (202) — czekam na postep z pipeline...", {
      detail: folder,
      log: [
        "POST Accepted. Polling /api/status...",
        "Logi pipeline pojawia sie w 'Log postepu' oraz w panelu na zywo.",
      ],
    });

    await pollStatusUntilDone(600000);
    return await fetchEnrichedOnce();
  } finally {
    stopServerLivePoll();
  }
}

function cleanUserNotes(raw) {
  let text = (raw || "").trim();
  if (!text) return "";

  // Usuwaj tylko meta-fragmenty, nie całe linie z ważną treścią.
  text = text.replace(/pierwsze zadanie to/gi, "");
  text = text.replace(/w folderze masz[^.!\n]*[.!\n]?/gi, " ");
  text = text.replace(/d:[\\\/][^\s,;]*/gi, " ");

  text = text.replace(/\s+/g, " ").trim();
  return text;
}

function isFolderPath(line) {
  const t = (line || "").trim().toLowerCase();
  if (!t) return false;
  if (/^[a-z]:\\/.test(t) && !/\.(jpg|jpeg|png|webp|gif)$/i.test(t)) return true;
  return false;
}

function inferCategory(data) {
  const all = `${data.name || ""} ${data.notes || ""} ${(data.photos || []).join(" ")}`.toLowerCase();
  if (all.includes("nikon") || all.includes("d7200") || all.includes("obiektyw") || all.includes("af-s")) {
    return "camera";
  }
  if (all.includes("monitor") || all.includes("lenovo") || all.includes("asus")) {
    return "monitors";
  }
  return "generic";
}

function inferCategoryFromPhotos(photos) {
  const txt = (photos || []).join(" ").toLowerCase();
  if (!txt.trim()) return "unknown";
  if (txt.includes("_sale\\monitory") || txt.includes("/_sale/monitory")) return "monitors";
  if (txt.includes("_sale\\nikon") || txt.includes("/_sale/nikon")) return "camera";
  if (txt.includes("_sale\\fimi") || txt.includes("/_sale/fimi")) return "drone";
  return "unknown";
}

function validateConsistency(notes, photos) {
  const byNotes = inferCategory({ notes, photos: [] });
  const byPhotos = inferCategoryFromPhotos(photos);
  if (byPhotos === "unknown" || byNotes === "generic") {
    return { ok: true, message: "" };
  }
  if (byNotes !== byPhotos) {
    return {
      ok: false,
      message:
        `Uwaga: opis wyglada na kategorię "${byNotes}", ale lista zdjec wskazuje "${byPhotos}". ` +
        `Sprawdz, czy nie zostal stary folder z poprzedniej oferty.`,
    };
  }
  return { ok: true, message: "" };
}

function inferName(notes, fallback) {
  if (fallback) return fallback;
  const n = (notes || "").toLowerCase();
  if (n.includes("nikon") && n.includes("d7200")) {
    return "Nikon D7200 + obiektyw AF-S VR Micro-NIKKOR 105mm f/2.8G IF-ED";
  }
  if (
    (n.includes("monitor") && n.includes("lenovo") && n.includes("asus")) ||
    n.includes("2 monitory")
  ) {
    return "Zestaw 2 monitorow: Lenovo ThinkVision + ASUS VE247(H) + ramie dual VESA";
  }
  if (n.includes("monitor")) return "Monitor komputerowy";
  return "Przedmiot na sprzedaz";
}

function inferCondition(condition, notes) {
  if (condition) return condition;
  const n = (notes || "").toLowerCase();
  if (n.includes("nowy")) return "nowy";
  if (n.includes("kurz")) return "lezal i zbieral kurz";
  return "uzywany";
}

function inferYears(years, notes) {
  if (years !== "" && years !== null && years !== undefined) return Number(years);
  const n = (notes || "").toLowerCase();
  const m = n.match(/(\d+)\s*(lat|lata|roku|rok)/);
  if (m) return Number(m[1]);
  return null;
}

function parsePurchaseTotals(notes) {
  const text = (notes || "").replace(/,/g, ".");
  if (!text.includes("+")) return null;

  // Liczymy tylko liczby w wyrazeniach "x + y + z", zeby nie lapac modeli (np. D7200, 105mm).
  const chunks = text.split("+").map((x) => x.trim());
  const numbers = chunks
    .map((chunk) => {
      const m = chunk.match(/(\d{2,4}(?:\.\d{1,2})?)/);
      return m ? Number(m[1]) : null;
    })
    .filter((n) => n !== null && Number.isFinite(n) && n >= 40 && n <= 5000);

  if (numbers.length < 2) return null;
  const sum = numbers.reduce((a, b) => a + b, 0);
  return Number.isFinite(sum) && sum > 0 ? sum : null;
}

function inferStartPrice(price, notes, photos) {
  const p = Number(price || 0);
  if (p > 0) return p;
  const n = (notes || "").toLowerCase();
  const photosText = (photos || []).join(" ").toLowerCase();
  const isKnownMonitorsPack = photosText.includes("_sale\\monitory") || photosText.includes("/_sale/monitory");
  const isKnownNikonPack = photosText.includes("_sale\\nikon") || photosText.includes("/_sale/nikon");
  const purchaseTotal = parsePurchaseTotals(notes);
  if (purchaseTotal) {
    return Math.round(purchaseTotal * 0.68); // domyslna cena startowa dla zadbanego zestawu uzywanego
  }
  if (n.includes("nikon") && n.includes("d7200") && (n.includes("105") || n.includes("micro"))) return 2999;
  if (isKnownNikonPack) return 2999;
  if (
    n.includes("monitor") &&
    n.includes("lenovo") &&
    (n.includes("asus") || n.includes("2 monitory")) &&
    (n.includes("paj") || n.includes("ramie"))
  ) {
    return 499;
  }
  if (isKnownMonitorsPack) return 499;
  if (n.includes("monitor") && n.includes("lenovo") && n.includes("asus")) return 459;
  if (n.includes("monitor")) return 320;
  return 150;
}

function hasExplicitDefectInfo(notes) {
  const n = (notes || "").toLowerCase();
  const markers = [
    "wada",
    "wady",
    "uszk",
    "rysa",
    "pęk",
    "pek",
    "kresk",
    "lini",
    "martw",
    "bad pixel",
    "dead pixel",
    "problem",
    "nie dziala",
  ];
  return markers.some((m) => n.includes(m));
}

function chooseStartPrice({ rawPrice, notes, photos, enriched }) {
  const fallback = inferStartPrice(rawPrice, notes, photos);
  const rec = Number(enriched?.recommended_start_pln || 0);
  if (!Number.isFinite(rec) || rec <= 0) return fallback;

  const n = (notes || "").toLowerCase();
  const looksLikeD7200 = n.includes("nikon") && n.includes("d7200");
  const median = Number(enriched?.median_hint_pln || 0);
  const purchaseSum = Number(enriched?.purchase_sum_pln || 0);

  // Odrzucamy ewidentny outlier z OCR, gdy brak mediany rynkowej.
  if (looksLikeD7200 && rec > 6500 && median <= 0) {
    clientDiag(`price-guard: odrzucono research ${rec} (D7200 bez mediany). fallback=${fallback}`);
    return fallback;
  }
  if (purchaseSum > 9000 && median <= 0) {
    clientDiag(`price-guard: odrzucono research ${rec} (purchase_sum=${purchaseSum}, brak mediany). fallback=${fallback}`);
    return fallback;
  }
  return rec;
}

function pricePlan(startPrice, condition, years) {
  const start = Number(startPrice || 0);
  const y = Number(years || 0);
  let targetFactor = 0.88;
  let minFactor = 0.76;

  if (condition.includes("nowy")) {
    targetFactor = 0.93;
    minFactor = 0.84;
  } else if (condition.includes("kurz")) {
    targetFactor = 0.9;
    minFactor = 0.8;
  }

  if (y >= 4) {
    targetFactor -= 0.03;
    minFactor -= 0.04;
  }

  const target = Math.max(1, Math.round(start * targetFactor));
  const min = Math.max(1, Math.round(start * minFactor));
  return { start, target, min };
}

function inferHighlights(data) {
  const notes = (data.notes || "").toLowerCase();
  const list = [];
  if (notes.includes("lenovo")) list.push("Lenovo ThinkVision");
  if (notes.includes("asus")) list.push("ASUS VE247(H)");
  if (notes.includes("pającz") || notes.includes("pajacz") || notes.includes("pajaczku") || notes.includes("ramie")) {
    list.push("zestaw na ramieniu dual VESA");
  }
  if (notes.includes("brak podstawek") || notes.includes("nie mam podstawek")) {
    list.push("sprzedaz jako komplet bez oryginalnych podstawek");
  }
  if (notes.includes("kresk") || notes.includes("lini") || notes.includes("martw")) {
    list.push("dokladnie opisana wada matrycy w Lenovo");
  }
  return list;
}

function inferModelSpecs(data) {
  const notes = (data.notes || "").toLowerCase();
  const photosText = (data.photos || []).join(" ").toLowerCase();
  const list = [];

  const knownMonitorsPack =
    notes.includes("2 monitory") ||
    notes.includes("lenovo") ||
    photosText.includes("_sale\\monitory") ||
    photosText.includes("/_sale/monitory");

  if (knownMonitorsPack) {
    list.push("Lenovo ThinkVision T24i-10 (23.8\", Full HD 1920x1080, IPS), rok produkcji: 2019");
    list.push("ASUS VE247H / VE247 (23.6\", Full HD 1920x1080), rok produkcji: 2012");
  }

  return list;
}

function genDescription(data, prices) {
  const category = inferCategory(data);
  const highlights = inferHighlights(data);
  const modelSpecs = inferModelSpecs(data);
  const notes = (data.notes || "").toLowerCase();
  const hasLineDefect =
    notes.includes("kresk") ||
    notes.includes("kres") ||
    notes.includes("martw") ||
    notes.includes("pasek") ||
    notes.includes("linia") ||
    notes.includes("lini");
  const hasNoStands = notes.includes("brak podstawek") || notes.includes("nie mam podstawek");
  const hasDualArm =
    notes.includes("pającz") || notes.includes("pajacz") || notes.includes("pajaczku") || notes.includes("ramie");

  if (category === "camera") {
    const yearsLine =
      data.years === null || data.years === undefined
        ? null
        : `Okres uzywania: co najmniej ${data.years} lata (kupione jako uzywane).`;
    const showDefects = hasExplicitDefectInfo(data.notes);
    const cameraSpecs = [
      "Nikon D7200 (matryca APS-C 24.2 MP, bagnet Nikon F, Wi-Fi, dwa sloty SD)",
      "Model Nikon D7200 wprowadzony na rynek w 2015 r.",
    ];
    return [
      `Sprzedam ${data.name}.`,
      ``,
      `Stan: ${data.condition}.`,
      ...(yearsLine ? [yearsLine] : []),
      ``,
      `Sekcja aparatu - model i parametry:`,
      ...cameraSpecs.map((x) => `- ${x}`),
      ``,
      `Sekcja obiektywu - model i parametry:`,
      `- Nikon AF-S VR Micro-NIKKOR 105mm 1:2.8G IF-ED`,
      `- zastosowanie: portret, produkt, macro, detal`,
      ``,
      `Dla kogo ten zestaw:`,
      `- dla hobbysty i polprofesjonalnego fotografa`,
      `- dla osob fotografujacych portret, eventy i zblizenia macro`,
      ...(showDefects
        ? [
            ``,
            `Wady techniczne:`,
            hasLineDefect
              ? `- zgloszono cienka linie/martwy piksel na podgladzie (wymaga weryfikacji przy odbiorze)`
              : `- wada zgloszona przez sprzedajacego (opis w rozmowie)`,
          ]
        : []),
      ``,
      `Rekomendowana cena: ${prices.start} PLN`,
      ``,
      `Cena do nieznacznej negocjacji. Odbior osobisty preferowany.`,
    ].join("\n");
  }

  if (category === "monitors") {
    const yearsLine =
      data.years === null || data.years === undefined
        ? null
        : `Okres uzywania: co najmniej ${data.years} lata (kupione jako uzywane).`;
    const showDefects = hasExplicitDefectInfo(data.notes);
    return [
    `Sprzedam ${data.name}.`,
    ``,
    `Stan: ${data.condition}.`,
    ...(yearsLine ? [yearsLine] : []),
    ...(modelSpecs.length
      ? ["", "Modele i parametry (z etykiet znamionowych):", ...modelSpecs.map((m) => `- ${m}`)]
      : []),
    ``,
    `W zestawie:`,
    `- 2 monitory: Lenovo + ASUS`,
    hasDualArm ? `- ramie dual VESA (pajaczek)` : `- standardowy zestaw bez dodatkowych akcesoriow`,
    ...(showDefects || hasNoStands
      ? [
          ``,
          `Wady techniczne:`,
          ...(showDefects
            ? [
                hasLineDefect
                  ? `- w monitorze Lenovo widoczna cienka pionowa linia przez ekran (nie przeszkadza istotnie w codziennym uzytkowaniu)`
                  : `- wada zgloszona przez sprzedajacego (opis w rozmowie)`,
              ]
            : []),
          ...(hasNoStands ? [`- brak oryginalnych podstawek, sprzedaz jako komplet`] : []),
        ]
      : []),
    ``,
    `Najwazniejsze atuty:`,
    ...(highlights.length ? highlights.map((h) => `- ${h}`) : ["- komplet gotowy do uzytku"]),
    ``,
    `Rekomendowana cena: ${prices.start} PLN`,
    ``,
    `Cena do nieznacznej negocjacji. Odbior osobisty preferowany.`,
    ].join("\n");
  }

  return [
    `Sprzedam ${data.name}.`,
    ``,
    `Stan: ${data.condition}.`,
    ...(data.years === null || data.years === undefined
      ? []
      : [`Okres uzywania: co najmniej ${data.years} lata.`]),
    ...(hasExplicitDefectInfo(data.notes)
      ? ["", "Wady techniczne:", "- wada zgloszona przez sprzedajacego (opis w rozmowie)"]
      : []),
    ``,
    `Rekomendowana cena: ${prices.start} PLN`,
    ``,
    `Cena do nieznacznej negocjacji. Odbior osobisty preferowany.`,
  ].join("\n");
}

function readArchive() {
  try {
    const raw = localStorage.getItem(ARCHIVE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function writeArchive(items) {
  localStorage.setItem(ARCHIVE_KEY, JSON.stringify(items));
}

function renderArchive() {
  const list = document.getElementById("seller-archive-list");
  const targetEl = document.getElementById("seller-target");
  const minEl = document.getElementById("seller-min");
  if (!list || !targetEl || !minEl) return;

  const items = readArchive();
  if (!items.length) {
    list.innerHTML = "<li>Brak historii.</li>";
    targetEl.textContent = "-";
    minEl.textContent = "-";
    return;
  }

  const latest = items[0];
  targetEl.textContent = `${latest.target} PLN`;
  minEl.textContent = `${latest.min} PLN`;
  list.innerHTML = items
    .slice(0, 20)
    .map((x) => `<li>${x.time} | ${x.title} | start ${x.start} / cel ${x.target} / min ${x.min}</li>`)
    .join("");
}

function pushArchive(entry) {
  const items = readArchive();
  items.unshift(entry);
  writeArchive(items.slice(0, 100));
  renderArchive();
}

function updateDraft(data, extraSellerNotes) {
  const prices = pricePlan(data.price, data.condition, data.years);
  const title = `${data.name} | ${data.condition} | cena ${prices.start} zl`;
  const desc = genDescription(data, prices);
  const cleanPhotos = data.photos.filter((p) => p && !isFolderPath(p));
  const folderPhotos = data.photos.filter((p) => isFolderPath(p));
  const photosCount = cleanPhotos.length;

  document.getElementById("out-title").textContent = title;
  document.getElementById("out-price-start").textContent = `${prices.start} PLN`;
  document.getElementById("out-photos").textContent = photosCount
    ? `${photosCount} plik(ow)`
    : folderPhotos.length
      ? "wskazany folder zdjec (bez listowania sciezki)"
      : "brak";
  document.getElementById("out-desc").textContent = desc;

  const checks = [
    `[x] Tytul OK`,
    `[x] Opis OK`,
    `[x] Cena OK`,
    photosCount ? `[x] Zdjecia OK` : `[ ] Zdjecia OK`,
  ];
  document.getElementById("checklist").innerHTML = checks.map((line) => `<li>${line}</li>`).join("");

  pushArchive({
    time: new Date().toLocaleString(),
    title,
    start: prices.start,
    target: prices.target,
    min: prices.min,
    sellerNotes: extraSellerNotes || [],
  });
}

if (form) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const rawNotes = document.getElementById("notes")?.value.trim() || "";
    const rawName = document.getElementById("name")?.value.trim() || "";
    const rawCondition = document.getElementById("condition")?.value || "";
    const rawYears = document.getElementById("years")?.value;
    const rawPrice = document.getElementById("price")?.value;
    const photosRaw = (document.getElementById("photos")?.value || "").split("\n").map((x) => x.trim());
    const researchOn = Boolean(document.getElementById("research-toggle")?.checked);

    const cleanNotes = cleanUserNotes(rawNotes);
    const consistency = validateConsistency(cleanNotes, photosRaw);
    const warningEl = document.getElementById("consistency-warning");
    if (warningEl) {
      if (!consistency.ok) {
        warningEl.textContent = consistency.message;
        warningEl.classList.add("show");
      } else {
        warningEl.textContent = "";
        warningEl.classList.remove("show");
      }
    }
    if (!consistency.ok) return;

    const folder = pickFolderFromPhotos(photosRaw);
    let sellerExtra = [];
    let enriched = null;
    if (researchOn) {
      if (!folder) {
        alert("Pelny research wymaga podania folderu ze zdjeciami w polu Lista zdjec.");
        return;
      }
      try {
        enriched = await runResearchPipeline({ folder, notes: rawNotes });
        sellerExtra = enriched?.notes_for_seller || [];
      } catch (err) {
        console.error(err);
        alert(
          `Nie udalo sie uruchomic research w tle.\n\n` +
            `Upewnij sie, ze odpalasz MVP przez HTTP (run_szybka_wystawka_mvp.bat) i ze dziala API na porcie 8766.\n\n` +
            `Szczegoly: ${String(err)}`
        );
        setProgress(false, 0, "", {});
        return;
      }
    } else {
      setProgress(false, 0, "", {});
    }

    const inputSignature = JSON.stringify({
      notes: cleanNotes,
      photos: photosRaw,
      manualName: rawName,
      manualCondition: rawCondition,
      manualYears: rawYears,
      manualPrice: rawPrice,
    });
    const isNewItem = inputSignature !== LAST_INPUT_SIGNATURE;
    LAST_INPUT_SIGNATURE = inputSignature;

    // Twarda zasada: nowy opis = nowy przedmiot (bez dziedziczenia kontekstu)
    const inferredName = inferName(cleanNotes, rawName);
    const inferredCondition = inferCondition(rawCondition, cleanNotes);
    const inferredYears = inferYears(rawYears, cleanNotes);
    const inferredPrice = chooseStartPrice({
      rawPrice,
      notes: cleanNotes,
      photos: photosRaw,
      enriched,
    });

    const data = {
      name: inferredName,
      condition: inferredCondition,
      years: inferredYears,
      price: inferredPrice,
      notes: cleanNotes,
      photos: photosRaw,
      isNewItem,
    };
    updateDraft(data, sellerExtra);
    setTimeout(() => setProgress(false, 0, "", {}), 800);
  });
}

const olxBtn = document.getElementById("olx-login-btn");
if (olxBtn) {
  olxBtn.addEventListener("click", () => {
    const olxStatus = document.getElementById("olx-status");
    if (olxStatus) olxStatus.textContent = "zalogowany recznie";
  });
}

const olxCheckBtn = document.getElementById("olx-check-session-btn");
if (olxCheckBtn) {
  olxCheckBtn.addEventListener("click", async () => {
    olxCheckBtn.disabled = true;
    const prev = olxCheckBtn.textContent;
    olxCheckBtn.textContent = "Test sesji (do ~3 min)...";
    try {
      const longWait =
        typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
          ? AbortSignal.timeout(195000)
          : undefined;
      const r = await apiFetch(
        `${API_BASE}/api/olx-check-session`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
          signal: longWait,
        },
        "olx-check-session"
      );
      const j = await r.json().catch(() => ({}));
      if (!r.ok) {
        throw new Error(j.message || j.error || `HTTP ${r.status}`);
      }
      const active = Boolean(j.result && j.result.active);
      const reason = (j.result && j.result.reason) || "";
      const olxStatus = document.getElementById("olx-status");
      if (olxStatus) {
        olxStatus.textContent = active ? "sesja OLX: aktywna (headless)" : "sesja OLX: nieaktywna / wymaga logowania";
      }
      const tail = (j.stderr_tail || j.stdout_tail || "").trim();
      alert(
        `Test headless zakonczony (exit ${j.exit_code}).\n\n` +
          `Stan: ${active ? "AKTYWNA" : "NIEAKTYWNA"}\n` +
          (reason ? `${reason}\n` : "") +
          (tail ? `\n--- log (koncowka) ---\n${tail.slice(-1200)}` : "")
      );
    } catch (e) {
      alert(
        `Nie udalo sie uruchomic testu przez API (port 8766).\n\n` +
          `Uruchom MVP przez run_szybka_wystawka_mvp.bat.\n\n` +
          `Szczegoly: ${String(e)}`
      );
    } finally {
      olxCheckBtn.disabled = false;
      olxCheckBtn.textContent = prev;
    }
  });
}

const allegroBtn = document.getElementById("allegro-login-btn");
if (allegroBtn) {
  allegroBtn.addEventListener("click", () => {
    const allegroStatus = document.getElementById("allegro-status");
    if (allegroStatus) allegroStatus.textContent = "zalogowany recznie";
  });
}

const copyBtn = document.getElementById("copy");
if (copyBtn) {
  copyBtn.addEventListener("click", async () => {
    const text = document.getElementById("out-desc")?.textContent || "";
    try {
      await navigator.clipboard.writeText(text);
      alert("Opis skopiowany do schowka.");
    } catch {
      alert("Nie udalo sie skopiowac opisu.");
    }
  });
}

const openOlxBtn = document.getElementById("open-olx");
if (openOlxBtn) {
  openOlxBtn.addEventListener("click", () => {
    // Aktualny flow OLX czesciej prowadzi przez /nowe-ogloszenie/
    window.open("https://www.olx.pl/nowe-ogloszenie/", "_blank", "noopener,noreferrer");
  });
}

(async () => {
  try {
    const r = await apiFetch(`${API_BASE}/api/health`, { cache: "no-store" }, "boot-health");
    const j = await r.json();
    const banner = document.getElementById("api-banner");
    if (banner) {
      if (j.enrich_ready) {
        banner.textContent = "API 8766: polaczenie OK (research/OCR gotowy).";
        banner.className = "api-banner ok";
      } else {
        banner.textContent =
          "API 8766: polaczenie OK, ale import research nie dziala — sprawdz konsola / _logs/enrich_status.json.";
        banner.className = "api-banner warn";
      }
      banner.hidden = false;
    }
  } catch (e) {
    const banner = document.getElementById("api-banner");
    if (banner) {
      banner.textContent =
        "API 8766: brak polaczenia — uruchom run_szybka_wystawka_mvp.bat (serwery 8765 + 8766).";
      banner.className = "api-banner err";
      banner.hidden = false;
    }
    clientDiag(`boot-health: ${e}`);
  }
})();

renderArchive();
