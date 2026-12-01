"""Analisis de un partido de Baseball5: marcador -> jugadas -> clips."""
import json
import time
from pathlib import Path

from . import board, events

HALF_NAMES = {"T": "alta", "B": "baja"}
PRE_S = 12.0          # el marcador cambia 1-3 s despues de la jugada; la jugada dura pocos segundos
PRE_RUN_S = 24.0      # carreras: el marcador suma despues de la repeticion
POST_S = 4.0
SET_END_S = 60.0      # despues de la ultima jugada de un set: festejo y tabla del set
GAME_END_S = 100.0    # despues de la ultima jugada del partido: festejos, saludos y resultado


def _half_key(s, inning, half):
    return f"S{s}-{inning}{half}"


def _half_label(s, inning, half):
    return f"Set {s} · {inning}ª {HALF_NAMES.get(half, half)}"


def _score(st):
    return f"{st[0]}-{st[1]}" if st else ""


def build_clips(evs, states, duration, raw, t0=0.0):
    """Clips y medias entradas en el formato del panel."""
    clips, halves = [], {}
    fps = raw["fps"]
    # el marcador del partido (estable) aparece al empezar; antes es la previa
    first = states[0][0] if states else next((t0 + i / fps for i, p in enumerate(raw["present"]) if p), None)

    def add_half(key, label, t):
        h = halves.setdefault(key, {"key": key, "label": label, "start": t, "end": t, "clips": []})
        h["start"], h["end"] = min(h["start"], t), max(h["end"], t)
        return h

    n = 0
    plays = [e for e in evs if e["type"] != "fin_set"]
    # previa: himnos y presentacion antes de que aparezca el marcador
    if first and first > 90:
        c = {"id": "P1", "half": "PRE", "halfLabel": "Previa", "type": "previa",
             "title": "Previa: himnos y presentación", "detail": "antes de que aparezca el marcador",
             "priority": 40, "suggested": False, "runs": 0,
             "start": round(max(0.0, first - 330), 2), "end": round(first - 10, 2), "timing": "previa"}
        c["pitchTime"] = c["scorebugTime"] = c["start"]
        c["duration"] = round(c["end"] - c["start"], 2)
        clips.append(c)
        add_half("PRE", "Previa", c["start"])["clips"].append("P1")
        halves["PRE"]["end"] = c["end"]
    for k, e in enumerate(plays):
        n += 1
        cid = f"{n:02d}"
        s, inning, half = e["set"], e["inning"], e["half"]
        t = e["t"]
        late = False
        # una carrera del equipo que ya no batea: el marcador la puso tarde
        # (despues del 3er out): la jugada fue antes
        if e["type"] == "carrera":
            batting_now = "away" if e["after"][4] == "T" else "home"
            scored_away = e["after"][0] > e["before"][0]
            scorer = "away" if scored_away else "home"
            if scorer != batting_now:
                prev_third = next((x for x in reversed(plays[:k]) if x["type"] == "tercer_out"), None)
                if prev_third:
                    t, inning, half, late = prev_third["t"] - 15, prev_third["inning"], prev_third["half"], True
        # una carrera se anota en el marcador despues de la repeticion: la jugada
        # empieza bastante antes que en un out
        start, end = max(0.0, t - (PRE_RUN_S if e["type"] == "carrera" else PRE_S)), t + POST_S
        typ = e["type"]
        titles = {"carrera": "Carrera" if e["runs"] == 1 else f"{e['runs']} carreras", "out": "Out",
                  "doble_play": "Doble play", "tercer_out": "3er out"}
        title = titles.get(typ, typ)
        if typ == "carrera":
            title += f" · {_score(e['after'])}"
        nxt = plays[k + 1] if k + 1 < len(plays) else None
        set_over = any(x["type"] == "fin_set" and x["set"] == s for x in evs) and (nxt is None or nxt["set"] != s)
        if nxt is None:
            end = min(duration or (t + GAME_END_S), t + GAME_END_S)
            title += " · FINAL del partido"
        elif set_over:
            end = t + SET_END_S
            title += f" · fin del set {s}"
        c = {"id": cid, "half": _half_key(s, inning, half), "halfLabel": _half_label(s, inning, half),
             "type": typ, "title": title,
             "detail": f"{_score(e['before'])} → {_score(e['after'])} · {e['after'][2]} out" + (" · el marcador la puso tarde" if late else ""),
             "priority": {"carrera": 80, "doble_play": 85, "tercer_out": 50, "out": 30}.get(typ, 30) + (20 if (nxt is None or set_over) else 0),
             "suggested": typ in ("carrera", "doble_play") or nxt is None or set_over,
             "runs": e.get("runs", 0), "set": s,
             "start": round(start, 2), "end": round(end, 2), "duration": round(end - start, 2),
             "pitchTime": round(max(0.0, t - 8), 2), "scorebugTime": round(e["t"], 2), "timing": "marcador",
             "before": {"away": e["before"][0], "home": e["before"][1], "outs": e["before"][2]},
             "after": {"away": e["after"][0], "home": e["after"][1], "outs": e["after"][2]}}
        clips.append(c)
        add_half(c["half"], c["halfLabel"], start)["clips"].append(cid)
        add_half(c["half"], c["halfLabel"], end)
    hs = sorted(halves.values(), key=lambda h: h["start"])
    for h in hs:
        h["status"] = "ok"
    return clips, hs


def analyze_video(video, run_dir, duration, prog):
    """Lee el marcador de todo el video y arma los clips."""
    t0 = time.time()
    total = max(1, int((duration or 1) * board.FPS))

    def p(i):
        prog("scorebug", min(0.75, 0.75 * i / total), f"Leyendo el marcador ({int(100 * i / total)}%)")
    raw = board.read_video(video, progress=p)
    prog("historia", 0.76, "Armando la historia del partido")
    evs, states = events.story(raw)
    clips, halves = build_clips(evs, states, duration, raw)
    work = Path(run_dir) / "trabajo"
    work.mkdir(parents=True, exist_ok=True)
    (work / "historia.json").write_text(json.dumps({"events": evs}, default=str, ensure_ascii=False), encoding="utf-8")
    last = next((e for e in reversed(evs) if e["type"] != "fin_set"), None)
    sets = []
    for e in evs:
        if e["type"] == "fin_set":
            sets.append(_score(e["before"]))
    if last:
        sets.append(_score(last["after"]))
    return clips, halves, {"sets": sets, "seconds": round(time.time() - t0, 1)}
