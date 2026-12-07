"""Render the Wire Harness Should-Cost portfolio video (1920x1080, 30 fps, H.264 + AAC).

Run from the repository root:

    python docs/media/video/source/build_video.py            # full render
    python docs/media/video/source/build_video.py --stills   # key frames only, as PNG, for review

Inputs: narration.json (script); the dashboard tables in dashboard/data (every chart and figure
on screen is read from them, and the spoken figures are checked against them); the negotiation
playbook (reports/negotiation_playbook.md); the generator truth (data/processed/
generator_truth.json); the dashboard captures (dashboard/powerbi/screenshots), the analysis
figures (reports/figures) and the hero photo; assets/sa-monogram-1024.png (SA monogram).

Narration: for each scene, narration/scene_<id>.mp3 with its character timings is used when
present (ElevenLabs take). Otherwise a draft clip per cue is made with the Windows System.Speech
voice named by --draft-voice. Timing, subtitles and motion follow the takes.

Needs: Python 3.11+, Pillow, numpy, pandas, imageio-ffmpeg; IBM Plex Sans, IBM Plex Mono and
Newsreader installed (Windows font folders are searched). duckdb is not needed: the copper
exposure is recomputed from the dashboard tables with the project's own cost tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import types
import wave
from dataclasses import dataclass, field
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
ROOT = SRC.parents[3]
SHOTS = ROOT / "dashboard" / "powerbi" / "screenshots"
FIGS = ROOT / "reports" / "figures"
HERO = ROOT / "dashboard" / "powerbi" / "assets" / "brand" / "p1-hero-harness.jpg"
DATA = ROOT / "dashboard" / "data"
PLAYBOOK = ROOT / "reports" / "negotiation_playbook.md"
TRUTH = ROOT / "data" / "processed" / "generator_truth.json"
CACHE = SRC / ".cache"
NARR = SRC / "narration"
FF = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS, SR = 1920, 1080, 30, 48000
NAME = "wire-harness-should-cost-portfolio"
PROJECT = "Wire Harness Should-Cost"

# SA Design System 2.0 (brief values; text, muted and grid from the design system tokens)
FOREST, SAGE, IVORY, BRONZE = "#06402B", "#8FAF9E", "#F6F3E8", "#C97A3A"
TEXT, MUTED, GRID, APPBG = "#2B2F2E", "#4F615A", "#E2DCCB", "#FBF9F4"
MINUS = "−"

# timing (seconds)
LEAD, GAP, TAIL, XFADE = 0.4, 0.25, 0.45, 0.4
# narration clean-up: rumble high-pass at 80 Hz, light non-local-means denoise (removes the
# clone's mic hiss in pauses without dulling speech), loudness to -16 LUFS. The denoiser is
# ffmpeg's anlmdn (s=0.0005, p=0.002, r=0.006, m=15) reimplemented in numpy (`nlmeans`), because
# anlmdn in the bundled ffmpeg 9.0.2 crashes intermittently with heap corruption on Windows.
NLM = {"s": 0.0005, "p": 0.002, "r": 0.006, "m": 15.0}


# ----------------------------------------------------------------------------- helpers
def hexrgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def mix(c1: str, c2: str, a: float) -> tuple[int, int, int]:
    """Colour c1 blended over c2 with opacity a."""
    a = max(0.0, min(1.0, a))
    x, y = hexrgb(c1), hexrgb(c2)
    return tuple(round(y[i] + (x[i] - y[i]) * a) for i in range(3))  # type: ignore[return-value]


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)  # smootherstep


def fade(t: float, t0: float, dur: float = 0.45) -> float:
    return ease((t - t0) / dur)


def lerp(a: float, b: float, e: float) -> float:
    return a + (b - a) * e


def ffpipe(args: list, data: np.ndarray | None) -> bytes:
    """Run ffmpeg with mono float32 PCM on stdin (when data is given) or stdout (when not)."""
    cmd = [FF, "-y", "-hide_banner", "-loglevel", "error"]
    if data is not None:
        cmd += ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", *map(str, args)]
        stdin = data.astype(np.float32).tobytes()
    else:
        cmd += [*map(str, args), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
        stdin = None
    return subprocess.run(cmd, input=stdin, capture_output=True, check=True).stdout


def nlmeans(
    x: np.ndarray,
    s: float = NLM["s"],
    p: float = NLM["p"],
    r: float = NLM["r"],
    m: float = NLM["m"],
) -> np.ndarray:
    """Audio non-local means, as ffmpeg's anlmdn computes it (libavfilter/af_anlmdn.c).

    Each sample becomes a weighted mean of the samples within +/- r seconds whose surrounding
    patch (+/- p seconds) is similar: weight exp(-ssd * sw), sw = 65536 / (4K + 2) / sqrt(s),
    dropped when ssd * sw >= m. Checked against anlmdn's own output on the FlowForge narration:
    correlation 0.99999, residual -52 dB, same pause noise (anlmdn adds an 8 ms delay, this
    does not).
    """
    k, srch = round(p * SR), round(r * SR)
    sw = (65536.0 / (4 * k + 2)) / math.sqrt(s)
    pad = k + srch
    xp = np.concatenate([np.zeros(pad), x.astype(np.float64), np.zeros(pad)])
    n = len(xp)
    num, den = xp.copy(), np.ones(n)
    for d in range(1, srch + 1):
        c = np.concatenate([[0.0], np.cumsum((xp[: n - d] - xp[d:]) ** 2)])
        i = np.arange(k, n - d - k)
        w = np.zeros(n - d)
        ssd = (c[i + k + 1] - c[i - k]) * sw
        w[k : n - d - k] = np.where(ssd < m, np.exp(-np.minimum(ssd, m)), 0.0)
        num[: n - d] += w * xp[d:]
        den[: n - d] += w
        num[d:] += w * xp[: n - d]
        den[d:] += w
    return (num / den)[pad : pad + len(x)].astype(np.float32)


def ffrun(*args: object) -> None:
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True)


_FONT_DIRS = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
    Path("C:/Windows/Fonts"),
    Path.home() / ".fonts",
    Path("/usr/share/fonts"),
    Path("/Library/Fonts"),
]
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(file: str, size: int) -> ImageFont.FreeTypeFont:
    key = (file, size)
    if key not in _font_cache:
        for d in _FONT_DIRS:
            hits = list(d.rglob(file)) if d.is_dir() else []
            if hits:
                _font_cache[key] = ImageFont.truetype(str(hits[0]), size)
                break
        else:
            sys.exit(f"Font {file} not found; install IBM Plex Sans/Mono and Newsreader.")
    return _font_cache[key]


def serif(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Medium.ttf", s)


def serif_i(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Italic.ttf", s)


def sans(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Regular.ttf", s)


def sans_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Medium.ttf", s)


def sans_sb(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-SemiBold.ttf", s)


def mono(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Regular.ttf", s)


def mono_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Medium.ttf", s)


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def tracked(d: ImageDraw.ImageDraw, xy, text, f, fill, track=0.12, anchor="l"):
    """Letter-spaced text (mono kickers). anchor: l, m or r on the x axis; y is the top."""
    x, y = xy
    total = sum(f.getlength(c) for c in text) + track * f.size * (len(text) - 1)
    x = x - total / 2 if anchor == "m" else x - total if anchor == "r" else x
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += f.getlength(c) + track * f.size
    return total


# ----------------------------------------------------------------------------- data
@dataclass
class Deal:
    supplier: str
    plant: str
    zopa: bool
    floor: float  # supplier's floor (its cost without margin), price change vs today
    walk: float  # buyer's walk-away (alternatives' TCO), price change vs today
    target: float = 0.0
    opening: float = 0.0


@dataclass
class Facts:
    n_suppliers: int
    n_materials: int
    n_lines: int
    first_order: pd.Timestamp
    last_order: pd.Timestamp
    since: pd.Timestamp  # start of the last 12 months of orders
    spend_12m: float
    gap_all: float
    savings: float
    savings_flagged_share: float
    sup: pd.DataFrame  # suppliers with gap, flagged, country
    planted: list[str]
    exposure: float
    exposure_share: float
    exposure_harness_share: float
    clause: pd.DataFrame
    clause_months: tuple[pd.Timestamp, pd.Timestamp]
    copper: pd.Series
    deals: dict[str, Deal] = field(default_factory=dict)

    @property
    def flagged(self) -> list[str]:
        return list(self.sup[self.sup.flagged].sort_values("gap", ascending=False).index)


def copper_exposure(lines: pd.DataFrame, copper: pd.Series, move: float = 0.10) -> float:
    """Change in spend for a copper price `move` higher (src/gap.py copper_exposure, from CSVs).

    Uses the project's own cost tree (src/should_cost.py) and checks that it reproduces the
    should-cost stored with every order line before trusting the shocked value.
    """
    if "duckdb" not in sys.modules:
        try:
            import duckdb  # noqa: F401
        except ImportError:  # only type hints need it on the import path of src.should_cost
            stub = types.ModuleType("duckdb")
            stub.DuckDBPyConnection = object  # type: ignore[attr-defined]
            stub.connect = None  # type: ignore[attr-defined]
            sys.modules["duckdb"] = stub
    sys.path.insert(0, str(ROOT))
    from src import should_cost as sc

    def ex_works(r, k: float) -> float:
        prem = sc.BY_FAMILY[r.family]
        lab = sc.LABOR_USD_H[r.country]
        return sc.cost_tree(prem, r.cu * k, lab, copper_g=r.copper_g_per_unit)["ex_works"]

    lines = lines.copy()
    lines["cu"] = [copper[m - pd.DateOffset(months=3)] for m in lines["month"]]
    base = np.array([ex_works(r, 1.0) for r in lines.itertuples()])
    if np.abs(base - lines["should_cost_usd"].to_numpy()).max() > 1e-4:
        sys.exit("The cost tree no longer reproduces dashboard/data/fact_po_lines.csv.")
    shock = np.array([ex_works(r, 1 + move) for r in lines.itertuples()])
    lines["exposure_usd"] = lines["qty"].to_numpy() * (shock - base)
    return lines


def parse_playbook() -> dict[str, Deal]:
    deals: dict[str, Deal] = {}
    pct = r"(-?\d+(?:\.\d+)?)%"
    for block in re.split(r"^## ", PLAYBOOK.read_text(encoding="utf-8"), flags=re.M)[1:]:
        head = re.match(r"(S\d{3}) \(plant in (\w+)", block)
        if not head:
            continue
        sid, plant = head.groups()
        z = re.search(rf"floor at {pct} to the buyer's walk-away at {pct}\. Target {pct}", block)
        if z:
            o = re.search(rf"open at {pct}", block)
            deals[sid] = Deal(
                sid, plant, True, float(z[1]), float(z[2]), float(z[3]), float(o[1]) if o else 0
            )
            continue
        n = re.search(rf"TCO is {pct} vs today, below this supplier's own floor \({pct}\)", block)
        if not n:
            sys.exit(f"Playbook section {sid} has neither a ZOPA nor a no-ZOPA line.")
        deals[sid] = Deal(sid, plant, False, float(n[2]), float(n[1]))
    return deals


def load_facts() -> Facts:
    po = pd.read_csv(DATA / "fact_po_lines.csv", parse_dates=["order_date", "month"])
    sup = pd.read_csv(DATA / "dim_supplier.csv").set_index("supplier_id")
    mat = pd.read_csv(DATA / "dim_material.csv")
    clause = pd.read_csv(DATA / "clause_metrics.csv").set_index("design")
    prices = pd.read_csv(DATA / "clause_prices.csv", parse_dates=["month"])
    cu = pd.read_csv(DATA / "copper_monthly.csv", parse_dates=["month"])
    copper = cu.set_index("month")["copper_usd_t"]
    truth = json.loads(TRUTH.read_text(encoding="utf-8"))

    last = po["order_date"].max()
    since = last.to_period("M").to_timestamp() - pd.DateOffset(months=11)
    recent = po[po["order_date"] >= since]
    pairs = recent.groupby(["material_id", "supplier_id"])[["spend_usd", "should_spend_usd"]].sum()
    pairs = pairs[pairs.spend_usd / pairs.should_spend_usd - 1 > 0.10]
    above = pairs.spend_usd - pairs.should_spend_usd
    flagged = set(sup.index[sup.flagged])
    in_flagged = above[above.index.get_level_values("supplier_id").isin(flagged)].sum()

    lines = recent.merge(mat[["material_id", "family", "copper_g_per_unit"]], on="material_id")
    lines = lines.merge(sup[["country"]], left_on="supplier_id", right_index=True)
    exp = copper_exposure(lines, copper)
    harness = exp.loc[exp.family.str.startswith("harness"), "exposure_usd"].sum()

    return Facts(
        n_suppliers=len(sup),
        n_materials=len(mat),
        n_lines=len(po),
        first_order=po["order_date"].min(),
        last_order=last,
        since=since,
        spend_12m=float(recent.spend_usd.sum()),
        gap_all=float(po.spend_usd.sum() / po.should_spend_usd.sum() - 1),
        savings=float(above.sum()),
        savings_flagged_share=float(in_flagged / above.sum()),
        sup=sup,
        planted=sorted(truth["overpriced_suppliers"]),
        exposure=float(exp.exposure_usd.sum()),
        exposure_share=float(exp.exposure_usd.sum() / recent.spend_usd.sum()),
        exposure_harness_share=float(harness / exp.exposure_usd.sum()),
        clause=clause,
        clause_months=(prices.month.min(), prices.month.max()),
        copper=copper,
        deals=parse_playbook(),
    )


def check_narration(f: Facts) -> None:
    """The narration states these figures in words; stop if the data no longer supports them."""
    q = f.clause.loc["Quarterly, 3-month lag"]
    gaps = f.sup.loc[f.flagged, "gap"]
    checks = {
        "three overpriced suppliers planted": len(f.planted) == 3,
        "four suppliers stand out": len(f.flagged) == 4,
        "including all three planted ones": set(f.planted) <= set(f.flagged),
        "flagged 11% to 16% above (on screen)": round(gaps.min() * 100) == 11
        and round(gaps.max() * 100) == 16,
        "paid prices 4.3 percent above should-cost": round(f.gap_all * 100, 1) == 4.3,
        "about 570 thousand dollars a year": round(f.savings / 1e4) == 57,
        "ten percent copper rise adds about 1.3 million": round(f.exposure / 1e5) == 13,
        "four copper clauses": len(f.clause) == 4,
        "backtested from 2016 to 2026": (f.clause_months[0].year, f.clause_months[1].year)
        == (2016, 2026),
        "quarterly: no negative supplier margin since 2016": q.margin_min > 0,
        "quarterly budget drift 1.7% (on screen)": round(q.budget_deviation * 100, 1) == 1.7,
        "fixed annual margin went negative (on screen)": f.clause.loc["Fixed annual", "margin_min"]
        < 0,
        "a playbook target for each flagged supplier": set(f.deals) == set(f.flagged),
        "60 suppliers, 300 materials (on screen)": (f.n_suppliers, f.n_materials) == (60, 300),
    }
    bad = [k for k, ok in checks.items() if not ok]
    if bad:
        sys.exit(f"Narration no longer matches the data: {bad}")
    print(f"narration figures verified against the data ({len(checks)} checks)")


# ----------------------------------------------------------------------------- audio
def draft_tts(text: str, voice: str, rate: int) -> Path:
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    out = CACHE / f"tts_{key}.wav"
    if out.exists():
        return out
    CACHE.mkdir(exist_ok=True)
    txt = CACHE / f"tts_{key}.txt"
    txt.write_text(text, encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SelectVoice('{voice}');$s.Rate={rate};"
        f"$s.SetOutputToWaveFile('{out}');"
        f"$s.Speak([IO.File]::ReadAllText('{txt}'));$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return out


def decode(path: Path) -> np.ndarray:
    """Decode any audio file to 48 kHz mono float32 (cached)."""
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    wav = CACHE / f"pcm_{key}.wav"
    if not wav.exists():
        CACHE.mkdir(exist_ok=True)
        ffrun("-i", path, "-ac", 1, "-ar", SR, "-sample_fmt", "s16", wav)
    with wave.open(str(wav)) as w:
        return (
            np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        )


def edge_fades(a: np.ndarray, ms: float = 25) -> np.ndarray:
    """Short raised-cosine fades so no clip starts or stops on a non-zero sample."""
    n = min(int(SR * ms / 1000), len(a) // 2)
    if n:
        r = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n, dtype=np.float32))
        a = a.copy()
        a[:n] *= r
        a[-n:] *= r[::-1]
    return a


def trim_quiet(a: np.ndarray, thr_db: float = -50, pad: float = 0.12) -> np.ndarray:
    """Trim leading/trailing silence with a low threshold and a generous pad (draft clips)."""
    loud = np.flatnonzero(np.abs(a) > 10 ** (thr_db / 20))
    if len(loud):
        p = int(pad * SR)
        a = a[max(0, loud[0] - p) : loud[-1] + p]
    return edge_fades(a)


@dataclass
class Cue:
    id: str
    text: str
    caption: str
    start: float = 0.0
    end: float = 0.0
    show_end: float = 0.0  # subtitle end: 0.15 s after speech, never past the next cue


@dataclass
class Scene:
    id: str
    cues: list[Cue]
    start: float = 0.0
    end: float = 0.0
    segments: list[tuple[float, np.ndarray]] = field(default_factory=list)

    def c(self, i: int) -> float:
        """Start time of the scene's i-th cue, relative to the scene."""
        return self.cues[i].start - self.start


def scene_text(scene: dict) -> str:
    return " ".join(c["text"] for c in scene["cues"])


def recorded_label() -> str:
    meta = NARR / "voice.json"
    if meta.exists():
        m = json.loads(meta.read_text(encoding="utf-8"))
        return f"{m['provider']} voice '{m['voice']}' ({m['model_id']}, one take per scene)"
    return "recorded takes"


def elevenlabs_takes(
    voice_name: str, model: str, stability: float, similarity: float, speed: float
) -> None:
    """Write narration/scene_<id>.mp3 and its character timings for scenes that have no take yet.

    One continuous take per scene keeps the prosody natural; the character timestamps place the
    subtitles. The API key is read from ELEVENLABS_API_KEY and never stored. Delete a scene's
    .mp3 and .json to regenerate it.
    """
    import base64
    import urllib.error
    import urllib.request

    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("Set ELEVENLABS_API_KEY in this shell to generate ElevenLabs narration.")
    hdr = {
        "xi-api-key": key,
        "Content-Type": "application/json",
        "User-Agent": "portfolio-video/1.0",
    }

    def call(req):
        try:
            with urllib.request.urlopen(req) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            sys.exit(
                f"ElevenLabs {e.code} on {req.full_url.split('?')[0]}: "
                f"{e.read().decode(errors='replace')[:500]}"
            )

    voices = json.loads(
        call(urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers=hdr))
    )["voices"]
    match = [v for v in voices if v["name"].strip().lower() == voice_name.strip().lower()]
    if not match:
        sys.exit(f"Voice {voice_name!r} not found. Voices: {[v['name'] for v in voices]}")
    vid = match[0]["voice_id"]
    scenes = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))["scenes"]
    texts = [scene_text(sc) for sc in scenes]
    NARR.mkdir(exist_ok=True)
    settings = {
        "stability": stability,
        "similarity_boost": similarity,
        "style": 0.0,
        "use_speaker_boost": False,
        "speed": speed,
    }
    for i, sc in enumerate(scenes):
        mp3, js = NARR / f"scene_{sc['id']}.mp3", NARR / f"scene_{sc['id']}.json"
        if mp3.exists() and js.exists():
            continue
        body = {
            "text": texts[i],
            "model_id": model,
            "voice_settings": settings,
            "previous_text": texts[i - 1] if i else None,
            "next_text": texts[i + 1] if i + 1 < len(texts) else None,
        }
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
        res = json.loads(
            call(
                urllib.request.Request(
                    url, data=json.dumps(body).encode(), headers=hdr, method="POST"
                )
            )
        )
        mp3.write_bytes(base64.b64decode(res["audio_base64"]))
        js.write_text(
            json.dumps({"text": texts[i], "alignment": res["alignment"]}), encoding="utf-8"
        )
        print(f"  ElevenLabs take for scene {sc['id']} written")
    (NARR / "voice.json").write_text(
        json.dumps(
            {
                "provider": "ElevenLabs",
                "voice": voice_name,
                "model_id": model,
                **settings,
                "takes": "one per scene, with character timestamps",
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def build_timeline(voice: str, rate: int) -> tuple[list[Scene], float, str]:
    spec = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))
    scenes, t, sources = [], 0.0, set()
    for s in spec["scenes"]:
        cues = [Cue(c["id"], c["text"], c.get("caption", c["text"])) for c in s["cues"]]
        sc = Scene(s["id"], cues, start=t)
        t += LEAD
        mp3, js = NARR / f"scene_{s['id']}.mp3", NARR / f"scene_{s['id']}.json"
        if mp3.exists() and js.exists():
            sources.add(recorded_label())
            al = json.loads(js.read_text(encoding="utf-8"))
            text, st, en = (
                al["text"],
                al["alignment"]["character_start_times_seconds"],
                al["alignment"]["character_end_times_seconds"],
            )
            if text != scene_text(s):
                sys.exit(
                    f"Scene {s['id']}: narration.json changed; "
                    f"delete {mp3.name} and {js.name} to regenerate."
                )
            audio = decode(mp3)
            t0 = max(0.0, st[0] - 0.15)
            t1 = min(len(audio) / SR, en[-1] + 0.35)
            seg = edge_fades(audio[int(t0 * SR) : int(t1 * SR)], 30)
            pos = 0
            for cue, c in zip(cues, s["cues"], strict=True):
                i = text.index(c["text"], pos)
                j = i + len(c["text"]) - 1
                pos = j + 1
                cue.start, cue.end = t + st[i] - t0, t + en[j] - t0
            sc.segments.append((t, seg))
            t += len(seg) / SR
        else:
            for cue, c in zip(cues, s["cues"], strict=True):
                rec = next(
                    (p for e in ("wav", "mp3", "m4a") if (p := NARR / f"{c['id']}.{e}").exists()),
                    None,
                )
                sources.add("recorded clips" if rec else f"draft ({voice})")
                seg = trim_quiet(decode(rec or draft_tts(c["text"], voice, rate)))
                cue.start, cue.end = t + 0.1, t + len(seg) / SR - 0.1
                sc.segments.append((t, seg))
                t += len(seg) / SR + GAP
            t -= GAP
        t += TAIL + float(s.get("hold", 0))
        sc.end = t
        scenes.append(sc)
    allc = [c for sc in scenes for c in sc.cues]
    for c, nxt in zip(allc, [*allc[1:], None], strict=True):
        c.show_end = c.end + 0.15 if nxt is None else min(c.end + 0.15, nxt.start - 0.04)
    return scenes, t, " + ".join(sorted(sources))


def write_narration(scenes: list[Scene], total: float) -> Path:
    buf = np.zeros(int(math.ceil(total * SR)) + SR, dtype=np.float32)
    for s in scenes:
        for t, seg in s.segments:
            i = int(round(t * SR))
            buf[i : i + len(seg)] += seg
    pcm = (np.clip(buf[: int(total * SR)], -1, 1) * 32767).astype(np.int16)
    out = CACHE / "narration_raw.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    clean = CACHE / "narration.wav"
    hp = ffpipe(["-i", out, "-af", "highpass=f=80"], None)
    den = nlmeans(np.frombuffer(hp, np.float32))
    ffpipe(["-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", SR, "-c:a", "pcm_s16le", clean], den)
    return clean


def ts(t: float, sep: str) -> str:
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def write_subtitles(scenes: list[Scene]) -> None:
    """SRT and VTT: at most two lines of about 46 characters; longer cues are split in time."""
    import textwrap

    srt, vtt, n = [], ["WEBVTT", ""], 0
    for c in (c for s in scenes for c in s.cues):
        lines = textwrap.wrap(c.caption, 46)
        chunks = [lines[i : i + 2] for i in range(0, len(lines), 2)]
        total = sum(len(" ".join(ch)) for ch in chunks)
        t0, span = c.start, c.show_end - c.start
        for ch in chunks:
            t1 = t0 + span * len(" ".join(ch)) / total
            n += 1
            srt += [str(n), f"{ts(t0, ',')} --> {ts(t1, ',')}", *ch, ""]
            vtt += [f"{ts(t0, '.')} --> {ts(t1, '.')}", *ch, ""]
            t0 = t1
    (OUT / f"{NAME}.en.srt").write_text("\n".join(srt), encoding="utf-8")
    (OUT / f"{NAME}.en.vtt").write_text("\n".join(vtt), encoding="utf-8")


# ----------------------------------------------------------------------------- visuals
_img_cache: dict[str, Image.Image] = {}
PAD = 600


def source(name: str) -> Image.Image:
    """A capture or photo, padded with its own edge colour so the camera can leave its edges."""
    if name not in _img_cache:
        path = HERO if name == "hero" else SHOTS / f"{name}.jpg"
        im = Image.open(path).convert("RGB")
        bg = Image.new(
            "RGB", (im.width + 2 * PAD, im.height + 2 * PAD), im.getpixel((4, im.height - 4))
        )
        bg.paste(im, (PAD, PAD))
        _img_cache[name] = bg
    return _img_cache[name]


LOGO = Image.open(SRC / "assets" / "sa-monogram-1024.png").convert("RGBA")
LOGO = LOGO.crop(LOGO.getbbox())
_logo_cache: dict[int, Image.Image] = {}


def logo(h: int) -> Image.Image:
    if h not in _logo_cache:
        _logo_cache[h] = LOGO.resize((round(LOGO.width * h / LOGO.height), h), Image.LANCZOS)
    return _logo_cache[h]


# panel (image viewport) geometry
PX, PY, PW, PH = 688, 168, 1136, 720
LX, LW = 96, 520  # left text column


@dataclass
class Cam:
    cx: float
    cy: float
    w: float


def cam_at(a: Cam, b: Cam, e: float) -> Cam:
    return Cam(lerp(a.cx, b.cx, e), lerp(a.cy, b.cy, e), lerp(a.w, b.w, e))


def draw_panel(img: Image.Image, name: str, cam: Cam, hl: list[tuple[tuple, float]]) -> None:
    """Image viewport with highlight boxes given in source pixels and opacity."""
    src = source(name)
    h = cam.w * PH / PW
    x0, y0 = cam.cx - cam.w / 2 + PAD, cam.cy - h / 2 + PAD
    view = src.resize((PW, PH), Image.BICUBIC, box=(x0, y0, x0 + cam.w, y0 + h))
    if any(a > 0 for _, a in hl):
        ov = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        k = PW / cam.w
        for (bx0, by0, bx1, by1), a in hl:
            if a <= 0:
                continue
            r = [(bx0 + PAD - x0) * k, (by0 + PAD - y0) * k]
            r += [(bx1 + PAD - x0) * k, (by1 + PAD - y0) * k]
            od.rounded_rectangle(r, radius=10, outline=(*hexrgb(BRONZE), round(255 * a)), width=5)
        view = Image.alpha_composite(view.convert("RGBA"), ov).convert("RGB")
    img.paste(view, (PX, PY))
    ImageDraw.Draw(img).rectangle((PX - 1, PY - 1, PX + PW, PY + PH), outline=GRID, width=1)


def chrome(img: Image.Image, d: ImageDraw.ImageDraw) -> None:
    lg = logo(46)
    img.paste(lg, (LX, 52), lg)
    x = LX + lg.width + 18
    d.text((x, 50), PROJECT, font=sans_sb(23), fill=FOREST)
    tracked(d, (x, 82), "SIGNAL & STRUCTURE", mono(15), MUTED, 0.18)
    label, f = "SYNTHETIC PURCHASE DATA", mono_m(16)
    wch = f.getlength(label) + 0.16 * 16 * (len(label) - 1) + 40
    d.rounded_rectangle((W - 96 - wch, 56, W - 96, 92), radius=18, outline=BRONZE, width=2)
    tracked(d, (W - 96 - wch / 2, 64), label, f, BRONZE, 0.16, anchor="m")


def kicker(d, t, t0, num, label, y=210):
    a = fade(t, t0)
    tracked(d, (LX, y), f"{num}  {label}", mono_m(18), mix(BRONZE, IVORY, a), 0.2)


def text_block(d, t, t0, xy, text, f, color, width, lh=1.22, rise=14):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return xy[1]
    x, y = xy
    y += (1 - a) * rise
    for line in wrap(text, f, width):
        d.text((x, y), line, font=f, fill=mix(color, IVORY, a))
        y += f.size * lh
    return y


def stat(d, t, t0, x, y, value, label, color=FOREST, size=64, width=LW):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return
    y += (1 - a) * 12
    d.text((x, y), value, font=serif(size), fill=mix(color, IVORY, a))
    yy = y + size * 1.08
    for line in wrap(label, sans(21), width):
        d.text((x, yy), line, font=sans(21), fill=mix(MUTED, IVORY, a))
        yy += 28


def caption(d: ImageDraw.ImageDraw, scenes: list[Scene], T: float) -> None:
    for s in scenes:
        for c in s.cues:
            if c.start - 0.05 <= T <= c.show_end:
                a = min(fade(T, c.start - 0.05, 0.12), 1 - fade(T, c.show_end - 0.12, 0.12))
                f = sans_m(36)
                lines = wrap(c.caption, f, 1500)
                y = 1012 - len(lines) * 46
                for ln in lines:
                    d.text((W / 2, y), ln, font=f, fill=mix(FOREST, IVORY, a), anchor="ma")
                    y += 46
                return


def card(d, box, a: float) -> None:
    d.rectangle(box, fill=mix(APPBG, IVORY, a), outline=mix(GRID, IVORY, a))


def pct(v: float, signed: bool = True) -> str:
    s = f"{abs(v) * 100:.1f}%"
    return (MINUS if v < 0 else "+" if signed else "") + s


# ---- charts drawn from the dashboard tables
def gap_chart(d, f: Facts, box, grow: float, hl: float, rows: int = 12) -> None:
    """Spend-weighted gap over should-cost for the suppliers with the largest gap."""
    x0, y0, x1, y1 = box
    d.text((x0, y0), "Price above should-cost, by supplier", font=serif(32), fill=FOREST)
    sub = (
        f"Spend-weighted gap, orders {f.first_order:%b %Y} to {f.last_order:%b %Y}. "
        f"Top {rows} of {f.n_suppliers} suppliers."
    )
    d.text((x0, y0 + 46), sub, font=sans(19), fill=MUTED)
    top = f.sup.sort_values("gap", ascending=False).head(rows)
    lx, bx0, bx1 = x0, x0 + 150, x1 - 250
    vmax = 0.18
    ry0, ry1 = y0 + 116, y1 - 30
    step = (ry1 - ry0) / rows
    xs = lambda v: bx0 + (bx1 - bx0) * v / vmax  # noqa: E731
    for v in (0, 0.05, 0.10, 0.15):
        d.line((xs(v), ry0 - 6, xs(v), ry1), fill=GRID, width=1)
        d.text((xs(v), ry1 + 6), f"{v * 100:.0f}%", font=mono(16), fill=MUTED, anchor="ma")
    xm = xs(0.10)
    for yy in range(int(ry0 - 6), int(ry1), 16):
        d.line((xm, yy, xm, min(yy + 8, ry1)), fill=MUTED, width=2)
    d.text((xm + 8, ry0 - 30), "10% materiality", font=mono(16), fill=MUTED)
    for i, (sid, r) in enumerate(top.iterrows()):
        g = ease((grow - i * 0.05) / 0.5)
        yc = ry0 + step * (i + 0.5)
        bh = step * 0.62
        col = SAGE
        tag = ""
        if r.flagged:
            col = mix(BRONZE, SAGE, hl) if sid in f.planted else mix("#E4C0A0", SAGE, hl)
            tag = "planted markup" if sid in f.planted else "false positive"
        d.text((lx, yc), f"{sid}  {r.country}", font=mono_m(18), fill=TEXT, anchor="lm")
        if g > 0:
            d.rectangle((bx0, yc - bh / 2, xs(r.gap * g), yc + bh / 2), fill=col)
            d.text((xs(r.gap * g) + 10, yc), pct(r.gap), font=mono_m(17), fill=TEXT, anchor="lm")
        if tag and hl > 0:
            d.text((bx1 + 96, yc), tag, font=sans(17), fill=mix(TEXT, APPBG, hl), anchor="lm")


def copper_chart(d, f: Facts, box, grow: float) -> None:
    x0, y0, x1, y1 = box
    d.text((x0, y0), "Copper price, monthly", font=serif(32), fill=FOREST)
    d.text(
        (x0, y0 + 46),
        "LME copper, USD per tonne. World Bank Pink Sheet (public data).",
        font=sans(19),
        fill=MUTED,
    )
    s = f.copper[(f.copper.index >= f.clause_months[0]) & (f.copper.index <= f.clause_months[1])]
    top, bottom, lft = y0 + 110, y1 - 34, x0 + 70
    vmax = 16000
    ys = lambda v: bottom - (bottom - top) * v / vmax  # noqa: E731
    for v in (0, 5000, 10000, 15000):
        d.line((lft, ys(v), x1, ys(v)), fill=GRID, width=1)
        d.text((lft - 12, ys(v)), f"{v // 1000}k", font=mono(16), fill=MUTED, anchor="rm")
    n = len(s)
    xs = lambda i: lft + (x1 - lft) * i / (n - 1)  # noqa: E731
    for i, m in enumerate(s.index):
        if m.month == 1 and m.year % 2 == 0:
            d.text((xs(i), bottom + 8), str(m.year), font=mono(16), fill=MUTED, anchor="ma")
    k = max(2, int(n * ease(grow)))
    pts = [(xs(i), ys(v)) for i, v in enumerate(s.to_numpy()[:k])]
    d.line(pts, fill=FOREST, width=4, joint="curve")
    if k == n:
        d.text(
            (pts[-1][0] - 8, pts[-1][1] - 12),
            f"{s.iloc[-1]:,.0f}",
            font=mono_m(17),
            fill=FOREST,
            anchor="rs",
        )


CLAUSE_ROWS = ["Fixed annual", "Monthly pass-through", "Quarterly, 3-month lag", "±5% band"]


def clause_table(d, f: Facts, box, a: float, hl: float) -> None:
    x0, y0, x1, _ = box
    cols = [
        (x0, "Clause design", "l"),
        (x0 + 520, "Budget drift", "r"),
        (x0 + 720, "Price changes", "r"),
        (x1, "Worst supplier margin", "r"),
    ]
    for x, lab, an in cols:
        d.text((x, y0), lab, font=sans_m(18), fill=mix(MUTED, APPBG, a), anchor=f"{an}a")
    d.line((x0, y0 + 32, x1, y0 + 32), fill=mix(GRID, APPBG, a), width=1)
    for i, name in enumerate(CLAUSE_ROWS):
        r = f.clause.loc[name]
        y = y0 + 46 + i * 40
        q = name.startswith("Quarterly")
        if q and hl > 0:
            d.rectangle((x0 - 12, y - 6, x1 + 12, y + 30), fill=mix("#F3E4D6", APPBG, hl))
            d.rectangle((x0 - 12, y - 6, x0 - 7, y + 30), fill=mix(BRONZE, APPBG, hl))
        fnt = sans_sb(20) if q and hl > 0.5 else sans(20)
        vals = [name, pct(r.budget_deviation, False), f"{r.price_changes:.0f}", pct(r.margin_min)]
        for (x, _, an), v in zip(cols, vals, strict=True):
            col = BRONZE if (v.startswith(MINUS) and x == x1) else TEXT
            d.text((x, y), v, font=fnt, fill=mix(col, APPBG, a), anchor=f"{an}a")


def zopa_chart(d, f: Facts, box, a1: float, a2: float, a3: float) -> None:
    """S003's zone of possible agreement and the plan for every flagged supplier."""
    x0, y0, x1, y1 = box
    deal = next(v for v in f.deals.values() if v.zopa and v.walk - v.floor > 0.05 * 100)
    d.text((x0, y0), f"{deal.supplier}: zone of possible agreement", font=serif(32), fill=FOREST)
    d.text(
        (x0, y0 + 46),
        "Price change against today's price, from the negotiation playbook.",
        font=sans(19),
        fill=MUTED,
    )
    ax0, ax1, ay = x0 + 20, x1 - 20, y0 + 220
    lo, hi = -25.0, 0.0
    xs = lambda v: ax0 + (ax1 - ax0) * (v - lo) / (hi - lo)  # noqa: E731
    d.line((ax0, ay, ax1, ay), fill=GRID, width=2)
    for v in range(-25, 1, 5):
        d.line((xs(v), ay - 6, xs(v), ay + 6), fill=GRID, width=2)
        lab = "today" if v == 0 else f"{MINUS}{abs(v)}%"
        d.text((xs(v), ay + 36), lab, font=mono(16), fill=MUTED, anchor="ma")
    if a1 > 0:
        d.rectangle(
            (xs(deal.floor), ay - 26, xs(deal.walk), ay + 26 - 52 * (1 - a1)),
            fill=mix(SAGE, APPBG, 0.55 * a1),
        )
        for v, lab, up in (
            (deal.floor, "supplier floor", True),
            (deal.walk, "buyer walk-away", True),
        ):
            d.line((xs(v), ay - 40, xs(v), ay + 26), fill=mix(FOREST, APPBG, a1), width=3)
            d.text(
                (xs(v), ay - 48),
                f"{lab} {MINUS}{abs(v):.1f}%",
                font=sans(17),
                fill=mix(TEXT, APPBG, a1),
                anchor="ms" if up else "ma",
            )
    if a2 > 0:
        xt = xs(deal.target)
        d.ellipse((xt - 11, ay - 11, xt + 11, ay + 11), fill=mix(BRONZE, APPBG, a2))
        d.text(
            (xt, ay - 92),
            f"target {MINUS}{abs(deal.target):.1f}%",
            font=sans_sb(20),
            fill=mix(BRONZE, APPBG, a2),
            anchor="ms",
        )
        d.text((xt, ay - 70), "should-cost", font=sans(17), fill=mix(MUTED, APPBG, a2), anchor="ms")
    if a3 <= 0:
        return
    ty = y0 + 330
    cols = [
        (x0, "Supplier", "l"),
        (x0 + 150, "Plant", "l"),
        (x0 + 330, "Gap", "r"),
        (x0 + 380, "Plan", "l"),
    ]
    for x, lab, an in cols:
        d.text((x, ty), lab, font=sans_m(18), fill=mix(MUTED, APPBG, a3), anchor=f"{an}a")
    d.line((x0, ty + 32, x1, ty + 32), fill=mix(GRID, APPBG, a3), width=1)
    for i, sid in enumerate(f.flagged):
        dl, r = f.deals[sid], f.sup.loc[sid]
        if dl.zopa and dl.floor <= dl.target <= dl.walk:
            plan = f"Target should-cost, {dl.target:.1f}% (zone {dl.floor:.0f}% to {dl.walk:.0f}%)"
        elif dl.zopa:
            plan = f"Target the walk-away, {dl.walk:.1f}% (zone from {dl.floor:.1f}%)"
        else:
            plan = "No zone: alternatives cost less; move volume in stages"
        plan = re.sub(r"-(?=\d)", MINUS, plan)
        y = ty + 48 + i * 44
        vals = [sid, r.country, pct(r.gap), plan]
        for (x, _, an), v in zip(cols, vals, strict=True):
            fnt = mono_m(19) if x == x0 else sans(19)
            col = BRONZE if sid == deal.supplier and x == x0 else TEXT
            d.text((x, y), v, font=fnt, fill=mix(col, APPBG, a3), anchor=f"{an}a")


# ----------------------------------------------------------------------------- scenes
def sc_problem(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "01", "THE PROBLEM")
    text_block(
        d,
        t,
        s.c(0),
        (LX, 262),
        "Copper-heavy parts. Prices move with copper, currency and supplier concentration.",
        sans(26),
        MUTED,
        LW,
        1.35,
    )
    text_block(
        d,
        t,
        s.c(1) - 0.4,
        (LX, 400),
        "Quotes arrive without an independent cost reference.",
        sans(26),
        MUTED,
        LW,
        1.35,
    )
    y = text_block(d, t, s.c(1) + 0.2, (LX, 530), "What should a", serif(60), FOREST, LW, 1.1)
    text_block(d, t, s.c(1) + 0.45, (LX, y), "wire harness cost?", serif_i(60), BRONZE, LW, 1.1)
    e = ease(t / (s.end - s.start))
    draw_panel(img, "hero", cam_at(Cam(1960, 340, 1060), Cam(1900, 350, 960), e), [])


def sc_data(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "02", "THE DATA")
    text_block(d, t, 0.2, (LX, 262), "Synthetic orders, public prices.", serif(46), FOREST, LW)
    xs = [LX, LX + 270]
    stat(d, t, s.c(1), xs[0], 400, f"{f.n_suppliers}", "suppliers", size=64, width=240)
    stat(d, t, s.c(1) + 0.15, xs[1], 400, f"{f.n_materials}", "materials", size=64, width=240)
    stat(
        d,
        t,
        s.c(1) + 0.3,
        xs[0],
        540,
        f"{f.n_lines:,}",
        "order lines, 24 months",
        size=64,
        width=240,
    )
    stat(
        d,
        t,
        s.c(1) + 0.45,
        xs[1],
        540,
        f"${f.spend_12m / 1e6:.1f}M",
        "spend, last 12 months",
        size=64,
        width=240,
    )
    rows = [
        ("SYNTHETIC", "Orders, suppliers, materials (seed 42)", s.c(1) + 0.9),
        ("PUBLIC", "Copper: World Bank Pink Sheet", s.c(2)),
        ("PUBLIC", "Imports: Comex Stat (MDIC), 3 NCM codes", s.c(2) + 0.25),
    ]
    for i, (tag, txt, t0) in enumerate(rows):
        a = fade(t, t0)
        if a <= 0:
            continue
        y = 710 + i * 52
        col = BRONZE if tag == "SYNTHETIC" else FOREST
        tracked(d, (LX, y + 3), tag, mono_m(15), mix(col, IVORY, a), 0.16)
        d.text((LX + 130, y), txt, font=sans(21), fill=mix(TEXT, IVORY, a))
    e1 = ease((t - 0.2) / max(1.0, s.c(2)))
    cam = cam_at(Cam(720, 382, 1180), Cam(720, 420, 1120), e1)
    hl = [((24, 285, 721, 513), fade(t, s.c(2) + 0.1)), ((735, 285, 1418, 513), fade(t, s.c(2)))]
    draw_panel(img, "03_market", cam, hl)


METHOD = [
    (
        "01  BUILD",
        "Bottom-up cost tree",
        "Copper, other material, labor by plant country, overhead, SG&A, margin, freight and duty.",
        "cost_tornado",
        (0, 64, 1212, 560),
    ),
    (
        "02  CALIBRATE",
        "Public import prices",
        "Harness should-cost checked against Brazil's import price per kg, by origin.",
        "should_cost_calibration",
        (0, 56, 1143, 515),
    ),
    (
        "03  BACKTEST",
        "Four copper clauses",
        "Fixed annual, monthly, quarterly and a ±5% band, on real copper since 2016.",
        "clause_backtest",
        (0, 40, 1334, 470),
    ),
]
_thumb_cache: dict[int, Image.Image] = {}


def sc_method(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "03", "METHOD")
    text_block(
        d,
        t,
        0.2,
        (LX, 262),
        "Rebuild the cost, then test it against the market.",
        serif(46),
        FOREST,
        LW,
        1.12,
    )
    text_block(
        d,
        t,
        0.5,
        (LX, 430),
        "Every order line is compared with its should-cost at the same date, with copper "
        "lagged three months.",
        sans(22),
        MUTED,
        LW,
        1.4,
    )
    cw, gap = (PW - 2 * 28) / 3, 28
    starts = [s.c(0) - 0.1, s.c(0) + 1.6, s.c(1) - 0.1]
    for i, (k, title, body, name, box) in enumerate(METHOD):
        a = fade(t, starts[i], 0.55)
        if a <= 0:
            continue
        x = PX + i * (cw + gap)
        y = PY + (1 - a) * 22
        card(d, (x, y, x + cw, y + 610), a)
        tracked(d, (x + 26, y + 28), k, mono_m(16), mix(BRONZE, IVORY, a), 0.18)
        yy = y + 64
        for ln in wrap(title, serif(32), cw - 52):
            d.text((x + 26, yy), ln, font=serif(32), fill=mix(FOREST, IVORY, a))
            yy += 38
        yy += 10
        for ln in wrap(body, sans(19), cw - 52):
            d.text((x + 26, yy), ln, font=sans(19), fill=mix(MUTED, IVORY, a))
            yy += 27
        if i not in _thumb_cache:
            im = Image.open(FIGS / f"{name}.png").convert("RGB").crop(box)
            im = im.resize((int(cw - 24), round(im.height * (cw - 24) / im.width)), Image.LANCZOS)
            _thumb_cache[i] = im
        th = _thumb_cache[i]
        tx, ty = int(x + (cw - th.width) / 2), int(y + 330)
        if a >= 1:
            img.paste(th, (tx, ty))
        else:
            region = img.crop((tx, ty, tx + th.width, ty + th.height))
            img.paste(Image.blend(region, th, a), (tx, ty))


def sc_demo(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "04", "THE REPORT")
    text_block(d, t, 0.2, (LX, 262), "Six pages, one should-cost model.", serif(46), FOREST, LW)
    text_block(
        d,
        t,
        0.5,
        (LX, 430),
        "Power BI report generated from a model spec, a DAX file and a page spec. Every "
        "measure was checked against the Python numbers.",
        sans(22),
        MUTED,
        LW,
        1.4,
    )
    text_block(
        d,
        t,
        s.c(0) + 1.4,
        (LX, 640),
        "Flagged: gap above 10% and more than two robust standard deviations above the "
        "median supplier.",
        sans(21),
        FOREST,
        LW,
        1.4,
    )
    e1 = ease((t - 0.2) / (s.c(0) + 1.2))
    cam = cam_at(Cam(720, 330, 1180), Cam(470, 562, 880), e1)
    kpi = ((587, 186, 852, 272), fade(t, 0.5) * (1 - fade(t, s.c(0) + 1.2)))
    rows = ((29, 591, 704, 688), fade(t, s.c(0) + 1.4))
    draw_panel(img, "04_should_cost", cam, [kpi, rows])


def sc_findings(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "05", "FINDINGS")
    stat(
        d,
        t,
        s.c(0) + 0.2,
        LX,
        262,
        pct(f.gap_all),
        "paid above should-cost, all orders (spend-weighted)",
        size=76,
    )
    gaps = f.sup.loc[f.flagged, "gap"]
    others = [x for x in f.flagged if x not in f.planted]
    stat(
        d,
        t,
        s.c(1) + 0.1,
        LX,
        452,
        f"{len(f.flagged)} of {f.n_suppliers}",
        f"suppliers flagged, {gaps.min() * 100:.0f}% to {gaps.max() * 100:.0f}% above; all "
        f"three planted markups found, plus one false positive ({', '.join(others)})",
        color=BRONZE,
        size=76,
    )
    stat(
        d,
        t,
        s.c(2) + 0.2,
        LX,
        676,
        f"${f.savings / 1e6:.2f}M a year",
        f"potential: spend above should-cost for pairs above 10%, last 12 months; "
        f"{f.savings_flagged_share * 100:.0f}% with the flagged suppliers",
        size=76,
    )
    card(d, (PX, PY, PX + PW, PY + PH), 1)
    gap_chart(
        d, f, (PX + 40, PY + 36, PX + PW - 40, PY + PH - 10), grow=t / 1.6, hl=fade(t, s.c(1) + 0.1)
    )


def sc_copper(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "06", "COPPER RISK")
    stat(
        d,
        t,
        s.c(0) + 0.3,
        LX,
        262,
        f"${f.exposure / 1e6:.2f}M",
        f"a year for a 10% rise in copper, {f.exposure_share * 100:.1f}% of 12-month spend, "
        f"{f.exposure_harness_share * 100:.0f}% of it in harnesses",
        size=76,
    )
    q, fx = f.clause.loc["Quarterly, 3-month lag"], f.clause.loc["Fixed annual"]
    stat(
        d,
        t,
        s.c(1) + 0.1,
        LX,
        470,
        pct(q.budget_deviation, False),
        "budget drift within the year, with price following the previous quarter's average copper",
        color=BRONZE,
        size=76,
    )
    stat(
        d,
        t,
        s.c(1) + 1.2,
        LX,
        670,
        pct(q.margin_min),
        f"worst monthly supplier margin under that clause, against {pct(fx.margin_min)} under "
        "a fixed annual price",
        size=76,
    )
    card(d, (PX, PY, PX + PW, PY + PH), 1)
    copper_chart(d, f, (PX + 40, PY + 36, PX + PW - 40, PY + 420), grow=t / 2.2)
    clause_table(
        d,
        f,
        (PX + 52, PY + 470, PX + PW - 52, PY + PH - 20),
        a=fade(t, s.c(1) - 0.3),
        hl=fade(t, s.c(1) + 0.1),
    )


def sc_negotiate(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "07", "NEGOTIATION SUPPORT")
    text_block(d, t, 0.2, (LX, 262), "A target for each flagged supplier.", serif(46), FOREST, LW)
    text_block(
        d,
        t,
        0.6,
        (LX, 430),
        "The BATNA is the lowest-TCO alternative for the same items. The zone runs from "
        "the supplier's floor, its cost without margin, to the buyer's walk-away price.",
        sans(22),
        MUTED,
        LW,
        1.4,
    )
    card(d, (PX, PY, PX + PW, PY + PH), 1)
    zopa_chart(
        d,
        f,
        (PX + 40, PY + 36, PX + PW - 40, PY + PH - 20),
        a1=fade(t, 0.5),
        a2=fade(t, 1.3),
        a3=fade(t, 2.1),
    )


def sc_close(img, d, s: Scene, t, f: Facts):
    a = fade(t, 0.15, 0.6)
    if a > 0:
        lg = logo(150).copy()
        lg.putalpha(lg.getchannel("A").point(lambda v: round(v * a)))
        img.paste(lg, (W // 2 - lg.width // 2, 210), lg)
    d.text((W / 2, 400), PROJECT, font=serif(96), fill=mix(FOREST, IVORY, a), anchor="ma")
    rw = 160 * ease((t - 0.4) / 0.6)
    if rw > 0:
        d.rectangle((W / 2 - rw / 2, 548, W / 2 + rw / 2, 552), fill=BRONZE)
    b = fade(t, s.c(0) + 0.6)
    tracked(
        d, (W / 2, 578), "SIGNAL & STRUCTURE", mono_m(28), mix(FOREST, IVORY, b), 0.3, anchor="m"
    )
    d.text(
        (W / 2, 640),
        "Should-cost, copper clause backtest and negotiation support for wire "
        "harnesses and connectors",
        font=sans(24),
        fill=mix(MUTED, IVORY, b),
        anchor="ma",
    )
    c = fade(t, s.c(1))
    d.text(
        (W / 2, 724),
        "github.com/stephanyalves-eng/p1-wire-harness-should-cost   ·   "
        "Power BI report linked in the README",
        font=mono(22),
        fill=mix(MUTED, IVORY, c),
        anchor="ma",
    )
    d.text(
        (W / 2, 770),
        "Synthetic purchase data; public market data (Comex Stat, World Bank). "
        "Results are estimates, not realized savings.",
        font=sans_m(22),
        fill=mix(BRONZE, IVORY, c),
        anchor="ma",
    )


SCENES = {
    "problem": sc_problem,
    "data": sc_data,
    "method": sc_method,
    "demo": sc_demo,
    "findings": sc_findings,
    "copper": sc_copper,
    "negotiate": sc_negotiate,
    "close": sc_close,
}


def scene_frame(s: Scene, T: float, f: Facts) -> Image.Image:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    SCENES[s.id](img, d, s, T - s.start, f)
    return img


def frame(scenes: list[Scene], T: float, f: Facts, captions: bool) -> Image.Image:
    i = next((k for k, s in enumerate(scenes) if s.end > T), len(scenes) - 1)
    s = scenes[i]
    img = scene_frame(s, T, f)
    if i > 0 and T - s.start < XFADE:
        prev = scene_frame(scenes[i - 1], T, f)
        img = Image.blend(prev, img, ease((T - s.start) / XFADE))
    if captions:
        caption(ImageDraw.Draw(img), scenes, T)
    return img


# ----------------------------------------------------------------------------- outputs
def thumbnail(f: Facts) -> None:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    chrome(img, d)
    tracked(d, (LX, 222), "PROCUREMENT  ·  COST INTELLIGENCE", mono_m(20), BRONZE, 0.2)
    y = 272
    for ln, fnt, col in (
        ("What should a", serif(84), FOREST),
        ("wire harness", serif(84), FOREST),
        ("cost?", serif_i(84), BRONZE),
    ):
        d.text((LX, y), ln, font=fnt, fill=col)
        y += 94
    gaps = f.sup.loc[f.flagged, "gap"]
    for i, ln in enumerate(
        (
            "Bottom-up should-cost on synthetic orders.",
            f"{len(f.flagged)} suppliers flagged, {gaps.min() * 100:.0f}% to "
            f"{gaps.max() * 100:.0f}% above.",
            f"Copper clauses backtested {f.clause_months[0].year} to {f.clause_months[1].year}.",
        )
    ):
        d.text((LX, y + 40 + i * 42), ln, font=sans(27), fill=MUTED)
    card(d, (PX, PY, PX + PW, PY + PH + 120), 1)
    gap_chart(d, f, (PX + 40, PY + 36, PX + PW - 40, PY + PH + 100), grow=9, hl=1)
    img.save(OUT / f"{NAME}-thumbnail.png", optimize=True)


def render(scenes, total, f, captions, out: Path, audio: Path) -> None:
    n = int(round(total * FPS))
    tmp = out.with_suffix(".partial.mp4")
    cmd = [
        FF,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-i",
        str(audio),
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "18",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-pix_fmt",
        "yuv420p",
        "-g",
        str(FPS * 2),
        "-bf",
        "2",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-t",
        f"{n / FPS:.3f}",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert p.stdin
    for k in range(n):
        p.stdin.write(frame(scenes, k / FPS, f, captions).tobytes())
        if k % (FPS * 5) == 0:
            print(f"  {k / FPS:5.1f}s / {total:.1f}s", flush=True)
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    try:
        os.replace(tmp, out)
    except PermissionError:
        sys.exit(
            f"{out.name} is open in another program; close it and rename {tmp.name} to {out.name}."
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft-voice", default="Microsoft Zira Desktop")
    ap.add_argument("--draft-rate", type=int, default=0)
    ap.add_argument(
        "--elevenlabs-voice", help="generate missing clips with this ElevenLabs voice name"
    )
    ap.add_argument("--elevenlabs-model", default="eleven_multilingual_v2")
    ap.add_argument("--stability", type=float, default=0.55)
    ap.add_argument("--similarity", type=float, default=0.7)
    ap.add_argument(
        "--speed", type=float, default=1.12, help="ElevenLabs speaking speed (0.7 to 1.2)"
    )
    ap.add_argument("--stills", action="store_true", help="write key frames to .cache/stills only")
    ap.add_argument(
        "--no-captions",
        action="store_true",
        help="also render a version without burned-in captions",
    )
    a = ap.parse_args()
    f = load_facts()
    check_narration(f)
    if a.elevenlabs_voice:
        elevenlabs_takes(a.elevenlabs_voice, a.elevenlabs_model, a.stability, a.similarity, a.speed)
    scenes, total, source = build_timeline(a.draft_voice, a.draft_rate)
    print(f"narration: {source}; duration {total:.2f} s")
    if a.stills:
        st = CACHE / "stills"
        st.mkdir(parents=True, exist_ok=True)
        for s in scenes:
            for k, T in enumerate((s.start + 0.2, (s.start + s.end) / 2, s.end - 0.1)):
                frame(scenes, T, f, True).save(st / f"{s.id}_{k}.png")
        thumbnail(f)
        return
    audio = write_narration(scenes, total)
    write_subtitles(scenes)
    thumbnail(f)
    render(scenes, total, f, True, OUT / f"{NAME}.mp4", audio)
    if a.no_captions:
        render(scenes, total, f, False, OUT / f"{NAME}-nocaptions.mp4", audio)
    (OUT / f"{NAME}.render.json").write_text(
        json.dumps(
            {
                "duration_s": round(total, 3),
                "fps": FPS,
                "size": [W, H],
                "narration": source,
                "cues": [
                    {"id": c.id, "start": round(c.start, 3), "end": round(c.end, 3)}
                    for s in scenes
                    for c in s.cues
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("done")


if __name__ == "__main__":
    main()
