"""Lector del marcador de Baseball5 (grafico WBSC: abajo a la derecha).

  TPE [ 1 ] o   OUTS (o)(o)
  CUB [ 0 ] o   ▼ 2

- carreras: numero negro sobre recuadro dorado (puede tener 2 cifras)
- punto chico al lado de cada equipo: dorado = gano un set
- OUTS: dos circulos, dorado = out hecho (el 3er out cierra la media entrada)
- ▲ / ▼ y el numero de la entrada (alta / baja)

Se recorta siempre la misma zona en proporcion al tamano del video y se lleva a
160x120: las coordenadas de abajo son de ese recorte (video de 1280x720).
"""
import subprocess
from pathlib import Path

import cv2
import numpy as np

CROP = (0.84375, 0.77778, 0.125, 0.16667)   # x, y, w, h (fraccion del cuadro)
W, H = 160, 120
FPS = 4
X0, Y0 = 1080, 560                          # origen del recorte en 1280x720
TPL = Path(__file__).with_name("b5_templates.npz")


def _box(f, x0, y0, x1, y1):
    return f[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]


def gold(a):
    a = a.astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return float(((r > 120) & (g > 100) & (b < 110) & (r - b > 60)).mean())


class _Glyphs:
    def __init__(self, labels, mats, max_err):
        self.labels = [str(x) for x in labels]
        self.mat = np.asarray(mats, bool)
        self.max_err = max_err

    def best(self, m):
        d = (self.mat ^ m.ravel()).sum(1)
        j = int(np.argmin(d))
        return self.labels[j] if d[j] < self.max_err else "?"


def _components(b, min_h, max_h, min_area):
    n, lab, st, _ = cv2.connectedComponentsWithStats(b.astype(np.uint8))
    cs = [k for k in range(1, n) if min_h <= st[k][3] <= max_h and 3 <= st[k][2] <= 30 and st[k][4] > min_area]
    cs.sort(key=lambda k: st[k][0])
    return [cv2.resize((lab[st[k][1]:st[k][1] + st[k][3], st[k][0]:st[k][0] + st[k][2]] == k).astype(np.uint8) * 255,
                       (16, 24), interpolation=cv2.INTER_AREA) > 127 for k in cs]


class B5Board:
    def __init__(self):
        z = np.load(TPL)
        self.score = _Glyphs(z["score_labels"], z["score"], 70)
        self.inning = _Glyphs(z["inning_labels"], z["inning"], 70)

    def read(self, f):
        """f: recorte RGB de 120x160. Devuelve un dict (None si no hay marcador)."""
        ga, gh = gold(_box(f, 1090, 566, 1140, 610)), gold(_box(f, 1090, 624, 1140, 668))
        if ga < 0.5 or gh < 0.5:
            return None
        gray = f.astype(np.float32).mean(2)
        out = {}
        for k, (y0, y1) in (("away", (566, 610)), ("home", (624, 668))):
            p = gray[y0 - Y0:y1 - Y0, 1090 - X0:1140 - X0]
            ds = [self.score.best(m) for m in _components(p < 100, 18, 40, 25)]
            out[k] = None if not ds else ("".join(ds) if "?" in ds else str(int("".join(ds))))
        o1, o2 = gold(_box(f, 1180, 590, 1194, 608)), gold(_box(f, 1209, 590, 1223, 608))
        out["outs"] = str(int(o1 > 0.5) + int(o2 > 0.5))
        out["set_away"] = gold(_box(f, 1149, 571, 1159, 582)) > 0.4
        out["set_home"] = gold(_box(f, 1149, 629, 1159, 640)) > 0.4
        ar = gray[628 - Y0:660 - Y0, 1172 - X0:1202 - X0] > 150
        rows = ar.sum(1)
        if rows.sum() < 60:
            out["half"] = None
        else:
            top, bot = rows[: len(rows) // 2].sum(), rows[len(rows) // 2:].sum()
            out["half"] = "B" if top > bot * 1.3 else "T" if bot > top * 1.3 else None
        dig = _components(gray[628 - Y0:660 - Y0, 1202 - X0:1232 - X0] > 150, 12, 30, 20)
        out["inning"] = self.inning.best(dig[-1]) if dig else None
        if out["inning"] == "?":
            out["inning"] = None
        return out


def frames(path, fps=4, start=None, duration=None):
    x, y, w, h = CROP
    from ..ffmpeg import ffmpeg_exe
    cmd = [ffmpeg_exe(), "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vf", f"fps={fps},crop=iw*{w}:ih*{h}:iw*{x}:ih*{y},scale={W}:{H}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    n = W * H * 3
    try:
        while True:
            b = p.stdout.read(n)
            if len(b) < n:
                break
            yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
    finally:
        p.kill()


def read_video(path, fps=FPS, start=None, duration=None, progress=None):
    """Lee todo el video: listas por cuadro (t, presente y cada campo)."""
    rd = B5Board()
    keys = ("away", "home", "outs", "inning", "half", "set_away", "set_home")
    raw = {k: [] for k in keys}
    raw["present"] = []
    raw["fps"] = fps
    for i, f in enumerate(frames(path, fps, start, duration)):
        r = rd.read(f)
        raw["present"].append(r is not None)
        for k in keys:
            raw[k].append(r[k] if r else None)
        if progress and i % 400 == 0:
            progress(i)
    return raw
