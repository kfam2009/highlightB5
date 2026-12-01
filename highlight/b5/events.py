"""Historia de un partido de Baseball5 a partir del marcador.

Cada cambio confirmado del marcador es una jugada:
- sube la carrera de un equipo  -> carrera (las que sean)
- sube un out                   -> out (2 de golpe = doble play)
- cambia la media entrada       -> el 3er out (el marcador no lo muestra: pasa de 2 outs a la otra mitad)
- el marcador vuelve a 0-0      -> empieza otro set
En B5 el marcador se actualiza 1-3 s despues de la jugada y cada jugada dura
pocos segundos: el clip va de ~12 s antes del cambio a ~4 s despues.
"""
FIELDS = ("away", "home", "outs", "inning", "half")
STABLE = 3        # cuadros seguidos iguales para dar por bueno un valor
PRE_S = 12.0      # segundos antes del cambio del marcador
POST_S = 4.0


def _ok(v):
    return v is not None and "?" not in str(v)


def confirmed_states(raw, t0=0.0):
    """[(t, estado)] con los estados que se vieron estables (STABLE cuadros)."""
    fps = raw["fps"]
    n = len(raw["present"])
    out, run, last = [], 0, None
    for i in range(n):
        if not raw["present"][i]:
            run, last = 0, None
            continue
        st = tuple(raw[k][i] for k in FIELDS)
        if not all(_ok(v) for v in st):
            run, last = 0, None
            continue
        st = (int(st[0]), int(st[1]), int(st[2]), int(st[3]), st[4])
        if st == last:
            run += 1
        else:
            last, run = st, 1
        if run == STABLE and (not out or out[-1][1] != st):
            out.append((round(t0 + (i - STABLE + 1) / fps, 2), st))
    return out


def story(raw, t0=0.0, end_gap_s=300.0):
    """Eventos (jugadas) en orden, con set, entrada y media.

    - El 3er out: el marcador primero pone los outs en 0 y despues cambia la
      media entrada (a veces en dos pasos: media y luego entrada). Se toma el
      primero de esos cambios y los demas se juntan en el mismo evento.
    - Si el marcador desaparece mas de end_gap_s, el partido termino: lo que
      viene despues (resumenes, entregas de premios) no se lee.
    """
    states = confirmed_states(raw, t0)
    events, set_no, prev, last_t = [], 1, None, None
    third_at = None          # (t, set, inning, half) del ultimo 3er out marcado
    for t, st in states:
        if last_t is not None and t - last_t > end_gap_s and events:
            break
        last_t = t
        away, home, outs, inning, half = st
        if prev is None:
            prev = st
            continue
        pa, ph, po, pi, pha = prev
        if (away < pa or home < ph) and not (away == 0 and home == 0):
            prev = st
            continue
        if away == 0 and home == 0 and (pa + ph) > 0:
            events.append({"t": t, "type": "fin_set", "set": set_no, "before": prev, "after": st})
            set_no += 1
            prev, third_at = st, None
            continue
        runs_a, runs_h = away - pa, home - ph
        half_changed = (inning, half) != (pi, pha)
        base = {"t": t, "set": set_no, "inning": pi, "half": pha, "before": prev, "after": st,
                "runs": runs_a + runs_h, "batting": "away" if pha == "T" else "home"}
        if runs_a + runs_h > 0:
            ev = dict(base, type="carrera")
            if not half_changed:
                ev["inning"], ev["half"] = inning, half
        elif half_changed:
            if third_at and third_at[1] == set_no and t - third_at[0] < 40:
                prev = st      # el 3er out ya se marco (outs a 0); esto es el cambio de media
                continue
            ev = dict(base, type="tercer_out")
            third_at = (t, set_no)
        elif po == 2 and outs == 0:
            ev = dict(base, type="tercer_out")
            third_at = (t, set_no)
        elif outs - po >= 2:
            ev = dict(base, type="doble_play")
        elif outs > po:
            ev = dict(base, type="out")
        else:
            prev = st
            continue
        if ev["type"] == "tercer_out":
            ev["inning"], ev["half"] = pi, pha
        events.append(ev)
        prev = st
    return events, states


def label(ev):
    if ev["type"] == "fin_set":
        return f"Fin del set {ev['set']}"
    half = "alta" if ev["half"] == "T" else "baja"
    return f"Set {ev['set']} · {ev['inning']}ª {half}"
