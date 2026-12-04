"""JSON API (za skripte i asistenta), editor rasporeda i upravljanje laserom.

* POST zahtjevi na /api/* moraju imati Content-Type: application/json - browser to ne moze poslati
  sa druge stranice bez CORS preflight-a (koji ovaj server ne odobrava), pa strane web stranice ne
  mogu pokretati build-ove na ovom racunaru.
* Slanje G-code-a na laser radi browser (Web Serial) - server samo generise G-code. G-code za
  rezanje/graviranje se izdaje samo za ODOBRENE jobove; Frame (laser ugasen) za sve.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from fabagent.core import config as C
from fabagent.core.errors import FabError, InvalidParam, OutputError, UnknownTemplate
from fabagent.web.jobs import STATUS_APPROVED

HTTP_UNPROCESSABLE = 422
HTTP_CONFLICT = 409
HTTP_UNSUPPORTED_MEDIA = 415
HTTP_NOT_FOUND = 404


def _err(exc: FabError, status: int = HTTP_UNPROCESSABLE) -> JSONResponse:
    return JSONResponse(dict(exc.to_dict(), ok=False, exit_code=exc.exit_code), status_code=status)


async def _json_body(request: Request) -> dict:
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype != "application/json":
        raise _MediaType()
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise InvalidParam("tijelo zahtjeva nije ispravan JSON") from None
    if not isinstance(body, dict):
        raise InvalidParam("tijelo zahtjeva mora biti JSON objekat")
    return body


class _MediaType(Exception):
    pass


def job_summary(store, rec: dict) -> dict:
    d = store.jobs_dir / rec["job_id"]
    files = {n: str(d / n) for n in rec["outputs"]}
    gc = rec.get("gcode") or []
    if isinstance(gc, str):          # test mreza cuva samo ime .nc fajla
        files[gc] = str(d / gc)
    else:
        files.update({g["file"]: str(d / g["file"]) for g in gc})
    out = {"ok": True, "job_id": rec["job_id"], "type": rec["type"], "template": rec["template"],
           "status": rec["status"], "params": rec["params"], "files": files,
           "production_dir": rec.get("production_dir"), "warnings": rec.get("warnings", []),
           "blocking": rec.get("blocking", []), "estimates": rec.get("estimates"),
           "summary": rec.get("summary"), "urls": {"pregled": f"/history/{rec['job_id']}"}}
    if store.is_laser_job(rec):
        out["urls"]["laser"] = f"/machine?job={rec['job_id']}"
        if rec["type"] in ("laser", "upload") and len(rec.get("sheets") or [None]) == 1:
            out["urls"]["editor"] = f"/editor/{rec['job_id']}"
    return out


def register(app, store, page, error_view, preview_ctx) -> None:
    from fabagent.web.app import KINDS

    @app.exception_handler(_MediaType)
    async def _media(request: Request, exc: _MediaType):
        return JSONResponse({"ok": False, "error": "UnsupportedMediaType",
                             "message": "POST na /api/* mora imati Content-Type: application/json"},
                            status_code=HTTP_UNSUPPORTED_MEDIA)

    # ------------------------------------------------------------ JSON API
    @app.get("/api/templates")
    def api_templates():
        out = {}
        for kind, (_, specs) in KINDS.items():
            for name, spec in specs.items():
                out[name] = {"type": kind, "description": spec.description, "example": spec.example,
                             "params": {p.name: {"type": p.type, "required": p.required, "min": p.min,
                                                 "max": p.max, "choices": list(p.choices), "default": p.default,
                                                 "unit": p.unit} for p in spec.params}}
        return out

    @app.get("/api/presets")
    def api_presets():
        from fabagent.laser.presets import PRESETS
        return [preset.as_dict() for preset in PRESETS.values()]

    @app.post("/api/kerf")
    async def api_kerf(request: Request):
        """{"paths": ["M...Z", ...], "kerf_mm": 0.2, "direction": "in"|"out"}."""
        try:
            body = await _json_body(request)
            raw_paths = body.get("paths")
            if not isinstance(raw_paths, list) or not all(isinstance(d, str) for d in raw_paths):
                raise InvalidParam("paths mora biti lista SVG path stringova")
            from svgpathtools import parse_path
            from fabagent.core.kerf import offset_paths
            result = offset_paths(
                [parse_path(d) for d in raw_paths],
                body.get("kerf_mm"),
                body.get("direction"),
            )
        except FabError as exc:
            return _err(exc)
        except (TypeError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": "InvalidParam", "message": str(exc)},
                                status_code=HTTP_UNPROCESSABLE)
        except RuntimeError as exc:
            return JSONResponse({"ok": False, "error": "DependencyUnavailable", "message": str(exc)},
                                status_code=503)
        return {"ok": True, "paths": [path.d() for path in result]}

    @app.post("/api/slots")
    async def api_slots(request: Request):
        """Create slots from SVG text or use the legacy rectangle-dimensions request."""
        try:
            body = await _json_body(request)
            if "svg" in body:
                from fabagent.laser.slots import SlotGenerator, add_tabs_to_svg
                svg = body.get("svg")
                if not isinstance(svg, str) or not svg.strip():
                    raise InvalidParam("svg mora biti neprazan SVG tekst")
                try:
                    generator = SlotGenerator(
                        material_thickness_mm=body.get("material_thickness_mm", 3.0),
                        slot_width_mm=body.get("slot_width_mm"),
                    )
                    result_svg = add_tabs_to_svg(
                        svg,
                        generator,
                        n_tabs_per_side=body.get("n_tabs_per_side", 2),
                    )
                except (TypeError, ValueError) as exc:
                    raise InvalidParam(str(exc)) from exc
                return {"ok": True, "svg": result_svg}

            from fabagent.laser.slots import generate_slot_edges
            result = generate_slot_edges(
                rect_w=body.get("rect_w"),
                rect_h=body.get("rect_h"),
                material_mm=body.get("material_mm"),
                slot_width_mm=body.get("slot_width_mm"),
                n_tabs=body.get("n_tabs", 4),
            )
        except FabError as exc:
            return _err(exc)
        except (TypeError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": "InvalidParam", "message": str(exc)},
                                status_code=HTTP_UNPROCESSABLE)
        return {"ok": True, "paths": [path.d() for path in result]}

    @app.post("/api/build")
    async def api_build(request: Request):
        """{"type": "laser"|"print", "template": "...", "params": {...}, "use_defaults": false, "approve": false}"""
        try:
            body = await _json_body(request)
            kind, template = body.get("type"), body.get("template")
            if kind not in KINDS:
                raise InvalidParam(f"type: '{kind}' nije dozvoljeno, izbor: {list(KINDS)}")
            if template not in KINDS[kind][1]:
                raise UnknownTemplate(f"nepoznat sablon '{template}', dostupno: {sorted(KINDS[kind][1])}")
            params = body.get("params") or {}
            if not isinstance(params, dict):
                raise InvalidParam("params mora biti JSON objekat")
            use_defaults = body.get("use_defaults", False)
            approve = body.get("approve", False)
            if not isinstance(use_defaults, bool) or not isinstance(approve, bool):
                raise InvalidParam("use_defaults i approve moraju biti true/false")
            rec = store.create_preview(kind, template, params, use_defaults)
            if approve:
                rec = store.approve(rec["job_id"])
        except FabError as exc:
            return _err(exc)
        return job_summary(store, rec)

    @app.post("/api/upload-svg")
    async def api_upload_svg(request: Request):
        """Create a laser job from SVG text: {"svg": "...", "filename": "design.svg", "materijal": "..."}."""
        try:
            body = await _json_body(request)
            svg = body.get("svg")
            filename = body.get("filename", "dizajn.svg")
            materijal = body.get("materijal", "sperploca_3mm")
            if not isinstance(svg, str) or not svg.strip():
                raise InvalidParam("svg mora biti neprazan SVG tekst")
            if len(svg.encode("utf-8")) > 5 * 1024 * 1024:
                raise InvalidParam("SVG tekst ne smije biti veći od 5 MiB")
            if (not isinstance(filename, str) or not filename.strip()
                    or Path(filename).name != filename or Path(filename).suffix.lower() != ".svg"):
                raise InvalidParam("filename mora biti naziv .svg datoteke bez putanje")
            if not isinstance(materijal, str):
                raise InvalidParam("materijal mora biti tekstualni ključ preseta")
            rec = store.create_upload(filename, svg.encode("utf-8"), materijal)
        except FabError as exc:
            return _err(exc)
        return job_summary(store, rec)

    @app.get("/api/jobs/{job_id}")
    def api_job(job_id: str):
        try:
            return job_summary(store, store.get(job_id))
        except FabError as exc:
            return _err(exc, HTTP_NOT_FOUND)

    @app.post("/api/jobs/{job_id}/approve")
    async def api_approve(job_id: str, request: Request):
        try:
            await _json_body(request)
            return job_summary(store, store.approve(job_id))
        except FabError as exc:
            return _err(exc)

    @app.post("/api/jobs/{job_id}/skloni")
    async def api_skloni(job_id: str, request: Request):
        """Premjesta probni posao u Desktop\\ZA-BRISANJE (nista se ne brise)."""
        try:
            await _json_body(request)
            return {"ok": True, "job_id": job_id, "premjesteno_u": store.skloni(job_id)}
        except FabError as exc:
            return _err(exc)

    @app.get("/api/jobs/{job_id}/provjera")
    def api_provjera(job_id: str):
        """Provjera prije Starta: lista stavki {kljuc, status: ok|upozorenje|blokira, tekst}.

        Samo cita postojece podatke posla - nista ne mijenja i nista ne salje laseru.
        Greska u jednoj provjeri postaje "upozorenje", ne 500.
        """
        try:
            rec = store.get(job_id)
            if not store.is_laser_job(rec):
                raise InvalidParam("provjera prije Starta postoji samo za laserske jobove")
        except FabError as exc:
            return _err(exc, HTTP_NOT_FOUND)
        stavke = []

        def stavka(kljuc, status, tekst):
            stavke.append({"kljuc": kljuc, "status": status, "tekst": tekst})

        def provjeri(kljuc, fn):
            try:
                fn()
            except Exception as exc:   # jedna pokvarena provjera ne smije srusiti cijelu listu
                stavka(kljuc, "upozorenje", f"provjera nije uspjela: {type(exc).__name__}")

        tip = rec.get("type")
        mreza = tip == "test_mreza"

        def odobren():
            if rec.get("status") == STATUS_APPROVED:
                stavka("odobren", "ok", "Posao je odobren")
            else:
                stavka("odobren", "blokira", "Posao nije odobren - pritisni Odobri posao")

        def blokade():
            b = rec.get("blocking") or []
            if b:
                stavka("blokade", "blokira", "; ".join(str(x) for x in b[:2]))
            else:
                stavka("blokade", "ok", "Nema blokirajucih gresaka")

        def slojevi():
            broj = {layer: 0 for layer in C.LAYERS}
            for des in store.designs(rec):
                for layer in C.LAYERS:
                    otv = des.otvorene(layer) if hasattr(des, "otvorene") else []
                    broj[layer] += len(des.rings(layer) or []) + len(otv or [])
            cut, eng = broj.get("CUT", 0), broj.get("ENGRAVE", 0)
            if cut == 0 and eng > 0:
                stavka("slojevi", "upozorenje",
                       "Nema rezne (CUT) konture - sve ce se gravirati, nista izrezati. "
                       "Ako je ovo kutija/dio za rezanje, provjeri boje u SVG-u.")
            else:
                stavka("slojevi", "ok", f"CUT {cut}, ENGRAVE {eng}, SCORE {broj.get('SCORE', 0)}")

        def zrak():
            # M8 je u zaglavlju sva tri generatora (gcode.py, raster.py, test_mreza.py)
            stavka("zrak", "ok", f"Air assist: {C.GRBL_AIR_ASSIST_ON} na pocetku posla")

        def materijal():
            from fabagent.laser.presets import get_preset
            params = rec.get("params") or {}
            kljuc = rec.get("preset") or params.get("materijal") or params.get("preset")
            if not kljuc:
                stavka("materijal", "upozorenje", "Materijal nije zadat")
                return
            try:
                preset = get_preset(str(kljuc))
            except FabError:
                stavka("materijal", "upozorenje", "Materijal nije zadat")
                return
            ops = {"CUT": preset.cut, "ENGRAVE": preset.engrave, "SCORE": preset.score}
            koristeni = [ops[layer] for layer in store.used_layers(rec) if ops.get(layer) is not None]
            mjereno = bool(preset.verified) or (bool(koristeni) and
                                                all(getattr(op, "izmjereno", False) for op in koristeni))
            if mjereno:
                stavka("materijal", "ok", f"{preset.name}: postavke izmjerene na ovoj masini")
            else:
                stavka("materijal", "upozorenje",
                       "Postavke za ovaj materijal nisu mjerene na ovoj masini - uradi test mrezu")

        def celije():
            stavka("mreza", "ok", f"Test mreza: {len(rec.get('celije') or [])} celija")

        try:
            provjeri("odobren", odobren)
            provjeri("blokade", blokade)
            if mreza:
                provjeri("mreza", celije)
            elif tip in ("laser", "upload"):
                provjeri("slojevi", slojevi)
            provjeri("zrak", zrak)
            if not mreza:
                provjeri("materijal", materijal)
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "stavke": stavke,
                "masina": {"s_max": C.GRBL_S_MAX, "laser_mode": 1}}

    @app.get("/api/jobs/{job_id}/layers")
    def api_layers(job_id: str):
        try:
            rec = store.get(job_id)
            if not store.is_laser_job(rec):
                raise InvalidParam("postavke slojeva postoje samo za laserske jobove")
            settings, source = store.layer_settings(rec)
            return {"ok": True, "layers": settings, "source": source, "used": store.used_layers(rec),
                    "modes": list(C.LAYER_MODES), "colors": C.LAYER_COLORS,
                    "ranges": {"speed_mm_s": C.LAYER_SPEED_RANGE_MM_S, "power_pct": C.LAYER_POWER_RANGE_PCT,
                               "passes": C.LAYER_PASSES_RANGE, "interval_mm": C.LAYER_INTERVAL_RANGE_MM},
                    "locked_interval": rec["raster"]["interval_mm"] if rec["type"] == "raster" else None}
        except FabError as exc:
            return _err(exc)

    @app.put("/api/jobs/{job_id}/layers")
    async def api_save_layers(job_id: str, request: Request):
        try:
            body = await _json_body(request)
            rec = store.save_layer_settings(job_id, body.get("layers") or {})
            return {"ok": True, "layers": rec["layer_settings"]}
        except FabError as exc:
            return _err(exc)

    @app.post("/api/jobs/{job_id}/gcode")
    async def api_gcode(job_id: str, request: Request):
        """{"x": mm, "y": mm, "sheet": 1, "frame": false}. Rezanje/graviranje samo za odobrene jobove."""
        try:
            body = await _json_body(request)
            rec = store.get(job_id)
            frame = body.get("frame", False)
            if not isinstance(frame, bool):
                raise InvalidParam("frame mora biti true/false")
            if not frame and rec["status"] != STATUS_APPROVED:
                return JSONResponse({"ok": False, "error": "NotApproved",
                                     "message": "Job nije odobren - odobri ga prije slanja na laser "
                                                "(Frame je dozvoljen jer je laser ugasen)."},
                                    status_code=HTTP_CONFLICT)
            offset = None
            if body.get("x") is not None or body.get("y") is not None:
                try:
                    offset = (float(body["x"]), float(body["y"]))
                except (KeyError, TypeError, ValueError):
                    raise InvalidParam("x i y moraju oba biti brojevi (mm)") from None
            sheet = body.get("sheet", 1)
            if not isinstance(sheet, int):
                raise InvalidParam("sheet mora biti cijeli broj")
            sidro = str(body.get("sidro") or "").strip()
            res = store.make_gcode(job_id, offset, sheet=sheet, frame=frame, sidro=sidro)
        except FabError as exc:
            return _err(exc)
        out = {"ok": True, "frame": frame, "stats": res["stats"], "lines": res["text"].count("\n")}
        if res["file"]:
            out.update(file=res["file"], path=res["path"], url=f"/api/jobs/{job_id}/gcode/{res['file']}")
        else:
            out["gcode"] = res["text"]
        return out

    @app.get("/api/jobs/{job_id}/gcode/{name}")
    def api_gcode_file(job_id: str, name: str):
        try:
            path = store.gcode_path(job_id, name)
        except FabError as exc:
            return _err(exc, HTTP_NOT_FOUND)
        return PlainTextResponse(path.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    @app.post("/api/jobs/{job_id}/layout")
    async def api_layout(job_id: str, request: Request):
        try:
            body = await _json_body(request)
            rec = store.create_layout(job_id, body.get("items"))
        except FabError as exc:
            return _err(exc)
        return job_summary(store, rec)

    @app.get("/api/jobs/{job_id}/editor-data")
    def api_editor_data(job_id: str):
        from fabagent.laser.svg_builder import rings_to_d
        try:
            rec = store.get(job_id)
            if rec["type"] not in ("laser", "upload"):
                raise InvalidParam("editor je samo za vektorske laserske jobove")
            designs = store.designs(rec)
            if len(designs) != 1:
                raise InvalidParam("job ima vise ploca - raspored je vec automatski")
            d = designs[0]
            items = [{"index": i, "layer": it.layer, "label": it.label, "d": rings_to_d(it.rings)}
                     for i, it in enumerate(d.items)]
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "bed_mm": list(C.LASER_WORK_AREA_MM), "doc_mm": [d.width, d.height],
                "items": items, "colors": C.LAYER_COLORS, "on_bed": store.on_bed(rec)}

    # ------------------------------------------------------------ stranice
    @app.get("/editor/{job_id}", response_class=HTMLResponse)
    def editor_page(request: Request, job_id: str):
        rec = store.get(job_id)
        return page(request, "editor.html", {"job": rec})

    @app.get("/machine", response_class=HTMLResponse)
    def machine_page(request: Request, job: str = ""):
        """Bez ?job= uzmi najnoviji laserski posao.

        Ranije je "Laser" u meniju vodio na prazan ekran: posao napravljen u
        razgovoru ostajao je na svojoj stranici, a ovdje su Frame i Start bili
        iskljuceni bez objasnjenja. Operater koji stoji uz masinu ne smije
        traziti svoj posao po spisku - zadnji napravljen je skoro uvijek taj.
        """
        rec = store.get(job) if job else None
        sam_izabrao = False
        if rec is None:
            laserski = [j for j in store.list() if store.is_laser_job(j)]
            if laserski:
                rec = store.get(laserski[0]["job_id"])
                sam_izabrao = True
        ctx = {"job": rec, "baud": C.GRBL_BAUD_RATE, "home_cmd": C.GRBL_HOME_CMD,
               "bed": C.LASER_WORK_AREA_MM, "origin": C.MACHINE_ORIGIN,
               "sam_izabrao": sam_izabrao, "s_max": C.GRBL_S_MAX}
        if rec is not None:
            if not store.is_laser_job(rec):
                raise OutputError(f"job {job} nije laserski")
            ctx["on_bed"] = store.on_bed(rec)
            ctx["sheet_count"] = len(rec.get("sheets") or [None])
        ctx["laser_jobs"] = [j for j in store.list() if store.is_laser_job(j)][:20]
        return page(request, "machine.html", ctx)

    @app.post("/job/approve", response_class=HTMLResponse)
    async def job_approve(request: Request):
        """Generic odobravanje (raster, litofanija, raspored) - vraca na stranicu joba."""
        form = dict(await request.form())
        job_id = str(form.get("job_id", ""))
        rec = store.get(job_id)
        try:
            store.approve(job_id)
        except FabError as exc:
            return page(request, result_template(rec), dict(preview_ctx(rec), banner=error_view(exc)[0]),
                        HTTP_UNPROCESSABLE)
        return RedirectResponse(f"/history/{job_id}", status_code=303)


def result_template(rec: dict) -> str:
    return {"raster": "raster_result.html", "litho": "litho_result.html", "upload": "upload_result.html"}.get(
        rec["type"], "layout_result.html")
