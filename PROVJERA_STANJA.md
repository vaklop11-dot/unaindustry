# FabAgent – provjera stanja i plan (22.11.2026)

Način rada: GREŠKA → STOP → POPRAVAK → DALJE. Nesigurno → STOP – NEMAM POTVRDU → rješenje zajedno → DALJE.
Provjera = pokretanje `Pokreni_FabAgent.bat` i rad u aplikaciji kao korisnik (ne vlastite test skripte).

## Provjereno do sada (stvarno pokrenuto)
| Stavka | Rezultat |
|---|---|
| `Pokreni_FabAgent.bat` (root) | Radi. Server odgovara tek nakon ~10–20 s (sporo pokretanje) – `/health` ok, kod „19.11. 14:33“ |
| Kolona **Radni ekran** (`/radni`) | Učitava se: alati, Cuts/Layers, Laser panel |
| Alat pravougaonik (pravi miš) | Sloj 00 se pojavi (Line, 6000, 20 %), ALI oblik se na stolu ne vidi jasno – **NEMAM POTVRDU** da li je greška prikaza; treba provjeriti uvećanjem |

## Nije još provjereno
Šabloni, Razgovor, Upload, Arhive, Test mreža, Kamera, Laser, Istorija; tok posla između kolona; fizički laser (zahtijeva tebe).

## Plan (po redu, svaki korak: provjera u aplikaciji → popravak → ponovna provjera)
1. Završiti obilazak svih kolona i zapisati šta radi / ne radi.
2. Tok posla: završen posao vodi na sljedeću kolonu.
   - Bez kamere → **Radni ekran**.
   - Sa kamerom (detekcija i praćenje) → **Laser**.
3. **Arhiva**: popraviti šta obilazak pokaže.
4. **AI asistent (ML, uči)**: tek nakon potvrde šta znači „MIT“ (vidi pitanja).
5. Priprema za prodaju (UnaLab Studio) – nakon što je alat funkcionalan.

## Otvorena pitanja (STOP – nemam potvrdu)
1. „AI asistent radi po principu MIT“ – znači li to **MIT licencu** (open-source), ili nešto drugo?
2. Šta tačno asistent treba da uči (npr. postavke brzine/snage iz tvojih završenih poslova, materijale, ili nešto drugo)?
3. Tačan redoslijed kolona za tok posla (Šabloni/Upload/Razgovor → Radni ekran/Laser → Arhiva?).
