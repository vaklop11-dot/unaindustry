"""Radni ekran (/radni): stranica i JSON API za crtanje, geometriju, tekst, uvoz i G-code.

Sve POST rute traze Content-Type: application/json (isto pravilo kao /api/* u api.py). Server samo
racuna - na laser salje browser preko Web Serial-a.
"""

from __future__ import annotations

import base64
import binascii
from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse

from fabagent.core import config as C
from fabagent.core import polybool as PB
from fabagent.core import workspace as W
from fabagent.core.errors import FabError, InvalidParam, MissingParam
from fabagent.web.api import _err, _json_body

RING_DECIMALS = 4
TRACE_THRESHOLD_DEFAULT = 128         # polazna vrijednost u dijalogu "Trasiraj sliku" (korisnik je mijenja)


def _rings_out(rings) -> list:
    return [[[round(float(x), RING_DECIMALS), round(float(y), RING_DECIMALS)] for x, y in r] for r in rings]


def _shrink_for_trace(raw: bytes) -> bytes:
    """Sliku sa vise piksela od config.IMAGE_MAX_PIXELS smanji (sa usrednjavanjem) i vrati kao PNG."""
    import math

    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        return raw                                   # neka je odbije trasiranje sa svojom porukom
    h, w = img.shape[:2]
    if w * h <= C.IMAGE_MAX_PIXELS:
        return raw
    k = math.sqrt(C.IMAGE_MAX_PIXELS / (w * h))
    small = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".png", small)[1].tobytes()


LAYER_INDEX = {"ENGRAVE": 0, "SCORE": 1, "CUT": 2}      # kao boje u LightBurn-u: C00 crno, C01 plavo, C02 crveno
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".bmp": "image/bmp"}


def _job_for_workspace(store, job_id: str) -> dict:
    """Posao iz razgovora/uploada -> sadrzaj za Radni ekran: oblici ili slika, plus postavke slojeva.
    Koordinate ostaju kakve su u poslu (gornji lijevi ugao dokumenta = gornji lijevi ugao stola)."""
    from fabagent.laser.svg_builder import rings_to_d
    rec = store.get(job_id)
    if rec["type"] not in ("laser", "upload", "raster"):
        raise InvalidParam(f"posao '{rec['type']}' se ne otvara na radnom ekranu (samo vektorski i slika za graviranje)")
    postavke, izvor = store.layer_settings(rec)
    layers = []
    for ime in (n for n in C.LAYER_EXECUTION_ORDER if n in postavke):
        s = postavke[ime]
        layers.append({"index": LAYER_INDEX[ime], "name": ime, "mode": "Fill" if s["mode"] == "Engrave" else "Line",
                       "speed": round(float(s["speed_mm_s"]) * 60.0, 3), "power": float(s["power_pct"]),
                       "passes": int(s["passes"]), "interval": float(s.get("interval_mm") or 0.1),
                       "output": True, "show": True})
    notes = [f"postavke slojeva: {izvor}"] + list(rec.get("notes") or [])
    out = {"ok": True, "layers": layers, "items": [], "images": [], "notes": notes, "warnings": list(rec.get("warnings") or []),
           "job": {"id": rec["job_id"], "slug": rec.get("slug", ""), "template": rec.get("template", ""),
                   "type": rec["type"], "status": rec.get("status", "")}}
    if rec["type"] == "raster":
        nx, ny = rec["raster"]["pixels"]
        step = float(rec["raster"]["interval_mm"])
        izvor_ime = (rec.get("sources") or [""])[0]
        raw = store.file_path(job_id, izvor_ime).read_bytes()
        p = rec["params"]
        mode = p.get("mode") or "grayscale"
        out["images"].append({
            "data": f"data:{IMAGE_MIME.get(Path(izvor_ime).suffix.lower(), 'image/png')};base64," + base64.b64encode(raw).decode(),
            "layer": LAYER_INDEX["ENGRAVE"], "w_mm": round(nx * step, 4), "h_mm": round(ny * step, 4),
            "opts": {"mode": mode, "algorithm": p.get("algorithm") or "jarvis",
                     "threshold": int(p.get("threshold") if p.get("threshold") is not None else 128),
                     "negative": bool(p.get("negative")),
                     "power_min_pct": float(p.get("power_min_pct") or 0.0)}})
        return out
    designs = store.designs(rec)
    if len(designs) != 1:
        raise InvalidParam("posao ima vise ploca - otvori ga sa stranice Laser (raspored ploca je automatski)")
    out["doc_mm"] = [designs[0].width, designs[0].height]
    out["on_bed"] = bool(store.on_bed(rec))
    out["items"] = [{"d": rings_to_d(it.rings), "layer": LAYER_INDEX[it.layer], "label": it.label}
                    for it in designs[0].items if it.rings]
    return out


def register(app, page, store) -> None:
    @app.get("/api/ws/job/{job_id}")
    def ws_job(job_id: str):
        try:
            return _job_for_workspace(store, job_id)
        except FabError as exc:
            return _err(exc)

    def _listovi_posla(job_id: str) -> list[str]:
        """URL-ovi svih SVG listova jednog posla, redom.

        Posao iz razgovora ili iz arhive moze biti razdijeljen na vise ploca.
        Bez ovoga operater zavrsi razgovor i nema gdje dalje - crtez ostane u
        istoriji, a radna povrsina prazna.
        """
        job = app.state.store.get(job_id)
        listovi = job.get("sheets")
        if not listovi:
            svgs = [n for n in job.get("outputs", []) if n.endswith(".svg")]
            listovi = [{"svg": n} for n in svgs]
        return [f"/jobs/{job_id}/{sh['svg']}" for sh in listovi if sh.get("svg")]

    @app.get("/radni", response_class=HTMLResponse)
    def workspace_page(request: Request):
        lo, hi = (v * 60.0 for v in C.LAYER_SPEED_RANGE_MM_S)
        cfg = {"bed": list(C.LASER_WORK_AREA_MM), "baud": C.GRBL_BAUD_RATE, "home": C.GRBL_HOME_CMD,
               "layerCount": W.LAYER_COUNT, "modes": list(W.MODES), "imageModes": list(C.RASTER_MODES),
               "dither": list(C.DITHER_ALGORITHMS), "machine": C.LASER_MACHINE_NAME,
               "ranges": {"speed": [lo, hi], "power": list(C.LAYER_POWER_RANGE_PCT),
                          "passes": list(C.LAYER_PASSES_RANGE), "interval": list(C.LAYER_INTERVAL_RANGE_MM)},
               "textHeight": list(W.TEXT_HEIGHT_RANGE_MM), "traceThreshold": TRACE_THRESHOLD_DEFAULT,
               "jogFeed": C.GRBL_TRAVEL_FEED_MM_MIN}
        posao = (request.query_params.get("job") or "").strip()
        if posao:
            try:
                listovi = _listovi_posla(posao)
            except Exception:                                   # noqa: BLE001
                listovi = []                                    # posao obrisan ili bez SVG-a
            if listovi:
                try:
                    n = int(request.query_params.get("list") or 1)
                except ValueError:
                    n = 1
                n = min(max(n, 1), len(listovi))
                cfg["posao"] = posao
                cfg["listovi"] = listovi
                cfg["list"] = n
                cfg["ucitaj"] = listovi[n - 1]
        return page(request, "workspace.html", {"ws_cfg": cfg})

    @app.get("/api/ws/fonts")
    def ws_fonts():
        return {"ok": True, "fonts": W.list_fonts()}

    @app.post("/api/ws/text")
    async def ws_text(request: Request):
        try:
            body = await _json_body(request)
            return dict(W.text_path(body.get("text"), body.get("font"), body.get("height_mm")), ok=True)
        except FabError as exc:
            return _err(exc)

    @app.post("/api/ws/boolean")
    async def ws_boolean(request: Request):
        """{"op": "union"|"intersection"|"difference", "shapes": [[prsten, ...], ...]} - prsten = [[x, y], ...]"""
        try:
            body = await _json_body(request)
            op, shapes = body.get("op"), body.get("shapes")
            if not isinstance(shapes, list) or len(shapes) < 2:
                raise InvalidParam("shapes: potrebna su bar 2 oblika")
            if op == "union":
                rings = PB.union(shapes)
            elif len(shapes) != 2:
                raise InvalidParam("presjek i oduzimanje rade sa tacno 2 oblika")
            else:
                rings = PB.boolean(shapes[0], shapes[1], op)
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "rings": _rings_out(rings), "area_mm2": round(PB.area(rings), 3) if rings else 0.0}

    @app.post("/api/ws/offset")
    async def ws_offset(request: Request):
        """{"rings": [prsten, ...], "distance": mm} - plus prema van, minus prema unutra."""
        try:
            body = await _json_body(request)
            rings = PB.offset(body.get("rings"), body.get("distance"))
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "rings": _rings_out(rings)}

    @app.post("/api/ws/gcode")
    async def ws_gcode(request: Request):
        """{"layers": [...], "shapes": [...], "images": [...], "frame": false} -> G-code (tekst) i statistika."""
        try:
            body = await _json_body(request)
            frame = body.get("frame", False)
            if not isinstance(frame, bool):
                raise InvalidParam("frame mora biti true/false")
            res = W.frame(body) if frame else W.generate(body)
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "frame": frame, "gcode": res.text, "stats": res.stats}

    @app.post("/api/ws/convert")
    async def ws_convert(request: Request):
        """{"name": "crtez.dxf", "data": "<base64>", "dxf_units": "mm"} -> SVG tekst (DXF / PDF sa vektorima)."""
        from fabagent.core import converter
        try:
            body = await _json_body(request)
            name, data = body.get("name"), body.get("data")
            if not isinstance(name, str) or not isinstance(data, str) or not name or not data:
                raise MissingParam("uvoz", ["name", "data"])
            try:
                raw = base64.b64decode(data, validate=True)
            except (binascii.Error, ValueError):
                raise InvalidParam("data: neispravan base64") from None
            conv = converter.convert(name, raw, dxf_units=body.get("dxf_units") or None)
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "svg": conv.svg.decode("utf-8", errors="replace"), "notes": conv.notes,
                "format": conv.source_format}

    @app.post("/api/ws/lbrn")
    async def ws_lbrn(request: Request):
        """{"name": "posao.lbrn2", "data": "<base64>"} -> slojevi, oblici (SVG putanje u mm) i slike iz LightBurn projekta."""
        from fabagent.core import lbrn
        try:
            body = await _json_body(request)
            data = body.get("data")
            if not isinstance(data, str) or not data:
                raise MissingParam("uvoz", ["data"])
            try:
                raw = base64.b64decode(data, validate=True)
            except (binascii.Error, ValueError):
                raise InvalidParam("data: neispravan base64") from None
            return dict(lbrn.parse(raw), ok=True)
        except FabError as exc:
            return _err(exc)

    @app.post("/api/ws/trace")
    async def ws_trace(request: Request):
        """{"data": "data:image/...;base64,...", "threshold": 0..255, "width_mm": mm} -> SVG kontura slike.
        Slika veca od config.IMAGE_MAX_PIXELS se prije trasiranja smanji (trasiranje je sporo na velikim slikama)."""
        from fabagent.core import converter
        try:
            body = await _json_body(request)
            raw = _shrink_for_trace(W.decode_data_url(body.get("data")))
            threshold = body.get("threshold")
            if isinstance(threshold, bool) or not isinstance(threshold, int):
                raise InvalidParam("threshold: mora biti cijeli broj 0..255")
            width = body.get("width_mm")
            if isinstance(width, bool) or not isinstance(width, (int, float)):
                raise InvalidParam("width_mm: mora biti broj")
            conv = converter.image_to_svg(raw, threshold, float(width))
        except FabError as exc:
            return _err(exc)
        return {"ok": True, "svg": conv.svg.decode("utf-8"), "notes": conv.notes}
