# FabAgent – baza znanja za AI asistenta

Ovo je polazna tačka za svakog AI asistenta (Claude, Copilot...) koji radi na ovom projektu. Čitaj prije prve izmjene.
Piše samo ono što je provjereno u kodu ili što je operater (vlasnik) potvrdio. Što nije – piše „NEMAM POTVRDU“.

## Šta je FabAgent
Lokalni alat „kao LightBurn“ za dioidni laser operatera (S.P. UnaLab Studio): crtanje, slojevi (Cuts / Layers), uvoz
(LBRN/LBRN2, SVG, DXF, PDF, slike), G-code i upravljanje laserom (GRBL, USB, Web Serial). Radi 100 % offline na `127.0.0.1`.

## Pravila rada (operater ih je više puta ponovio)
1. Ne pretpostavljaj i ne dodavaj nezatražene funkcije. Nejasno → pitaj prije koda.
2. Aplikacija nema API ključeva, mrežnih poziva ni vanjskih AI servisa. Asistent u aplikaciji (`razgovor.py`, `asistent.py`) radi po pravilima i računu.
3. „Radi“ se kaže tek kad je pokrenuto kroz `Pokreni_FabAgent.bat` i probano u aplikaciji kao korisnik. Što se ne može probati (fizički laser) → „nije provjereno“.
4. Petlja: GREŠKA → STOP → POPRAVAK → DALJE. Sve testove pokrenuti prije izvještaja (`.venv\Scripts\python.exe -m pytest -q`).
5. Odgovori na bosanskom, kratko. Operater plaća vrijeme i tokene – bez dugih objašnjenja.
6. Posao se radi na računaru operatera (ovaj folder), ne u oblaku.

## Mašina (config.py + predaja 18.11.2026.)
GRBL, „ArgoLaser MK20“ (20 W dioda), radna površina 400 × 400 mm (u config.py označeno PROVJERITI), ishodište dolje-lijevo,
115200 baud, `$30=1000` (100 % = S1000), `$32=1` laser mod → `M4`, air assist `M8` pali / `M9` gasi, homing `$H`.
Brzine: u aplikaciji sloj ima mm/min (kao LightBurn), interno se računa mm/s (`speed_mm_s`). Kerf polazno 0,1 mm dok se ne izmjeri.
Operater je izmjerio materijale test-mrežom (vidi `laser/mjerenja.py`, `laser/presets.py`). Otvoreno: raster na M4 vs LightBurn,
zalet 5 % potvrđen samo na 8000 mm/min, da li soft-reset gasi zrak (M9) – NEMAM POTVRDU.

## Tok posla
Razgovor / Upload / Šabloni → posao u `jobs/` → Radni ekran (`/radni?job=<id>`) → **Odobri posao** → Frame (laser ugašen) → Start.
- Razgovor se pamti u `razgovor_tekuci.json` dok se posao ne odobri ili operater ne klikne „Novi razgovor“.
- Brzina/snaga/prolazi dogovoreni u razgovoru upisuju se u postavke slojeva posla (`layer_settings`).
- Radni ekran pamti crtež i vezani posao u browseru (`localStorage` ključ `fabagent.radni`); projekti se čuvaju kao `.fabagent`.
- Start na laseru je blokiran za posao koji nije odobren; Frame je uvijek dozvoljen.

## Gdje je šta (`fabagent/`)
- `core/` – `gcode.py` (G-code), `raster.py` (slike), `converter.py`, `svg_fixer.py`, `image_trace.py`, `polybool.py` (spajanje, oduzimanje,
  presjek, offset), `lbrn.py` (čitač LightBurn projekata), `workspace.py` (G-code i tekst radnog ekrana), `razgovor.py`, `asistent.py`, `config.py`.
- `web/` – `app.py` (stranice i razgovor), `api.py` (JSON API, laser), `workspace_api.py` (`/radni`, `/api/ws/*`), `jobs.py` (JobStore),
  `templates/`, `static/` (`workspace.js`, `workspace_laser.js`, fabric.js lokalno).
- `tests/`, `web/tests/` – pytest. Nova funkcija = novi test.

## Pokretanje i zaustavljanje
`Pokreni_FabAgent.bat` (server na portu 8000, otvara Chrome na `/radni`), `Zaustavi_FabAgent.bat`. Zapisnici: `pokretanje.log`, `server.log`.
Laser radi samo u Chrome ili Edge; LightBurn mora biti zatvoren (isti COM port).

## Dvije kopije koda (stanje 04.12.2026.)
`Desktop\FabAgent` – kopija koju operater pokreće (nije git). `Desktop\image-to-lightburn-svg\FabAgent` – git radno stablo
(remote `github.com/vaklop11-dot/unaindustry`). Svaku izmjenu napraviti u obje ili ih uskladiti prije kraja rada.
