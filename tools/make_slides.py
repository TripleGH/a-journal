#!/usr/bin/env python3
"""
Make the Come to the Fire slides. The garden look: soft painted flowers, and storybook type: an upright
serif (Lora), flush left, with one big swash letter opening each slide (December 23, 2026).

This is the one maker for every post, weekday and weekend (the weekend posts had their own copy until
December 23, 2026). The flowers are Mom's choice. Gregg, December 5, 2026: she "much prefers" the flowery
pictures and the calligraphy-like letters, so "do all of them like that."

    python3 tools/make_slides.py slides.json out_dir [--no-record] [--weekend]
    python3 tools/make_slides.py --list            (prints the picture types and the colour stories)

--weekend is for the Saturday and Sunday posts. Same maker, same look. The only difference is the
picture log it writes to: weekend/looks.json in place of looks.json. Both logs are always read, so no
post copies another, weekday or weekend.

slides.json:   {"seed": 20261207, "slides": ["text one", "text two", ...]}
  seed    the post date as a number (YYYYMMDD). It decides which pictures get painted.
  slides  the words. A line break inside a slide splits off a verse reference,
          which is set smaller, below the words.
  looks   optional. [{"family": "trellis", "mood": "blush"}, null, ...] picks a picture by hand
          (null lets the tool choose). Run with --list to see the names.

What this tool guarantees. It stops with a plain message instead of making a bad slide.
  1. Every slide gets its own picture, painted by code (tools/garden.py): flowers, leaves, garlands,
     lattice, stripes, fine gold lines. No photos, no AI pictures, no people, nothing that looks like paper.
  2. No picture type and no colour story is used twice in one set. No set repeats another set, weekday
     or weekend (looks.json and weekend/looks.json). The first slide never repeats the picture type of
     the first slides of the five posts before it or the two posts after it.
  3. The words are the SAME SIZE on every slide of the set, as big as the longest slide allows.
  4. The words stay inside a safe box, with room on every side and the most room at the bottom.
  5. No flower, leaf or line ever sits behind a word. Strong contrast, measured on the finished slide.
  6. Light pictures only. The two dark colour stories are used only when picked by hand with "looks".

It writes:
  out_dir/feed/slide-01.jpg ...    1080 x 1350, Instagram's 4:5 portrait size
  out_dir/story/story-01.jpg ...   1080 x 1920, a story picture for EVERY slide, painted the same way,
                                   with the words inside the story safe zone
  out_dir/sheet.jpg                every feed slide side by side, for a quick look
  out_dir/sheet-stories.jpg        every story picture side by side
  out_dir/report.txt               the checks and their numbers
"""
import html
import io
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
import garden  # noqa: E402

F = np.float32
TOOLS = Path(__file__).parent
REPO = TOOLS.parent
FONT_DIR = TOOLS / "fonts"
LOOKS_FILE = REPO / "looks.json"
WEEKEND_LOOKS_FILE = REPO / "weekend" / "looks.json"      # the log of the Saturday and Sunday posts
FONT_ITALIC, FONT_TEXT = "EBGaramond-Italic-600.woff2", "Lora-600.woff2"      # the big first letter and the references; the words

# The safe boxes. Words never leave them.
#   Feed: Instagram's profile grid crops a 4:5 post to its middle 3:4, and older views crop to a
#         square. This box sits inside both crops.
#   Story: Instagram covers the top (name bar) and the bottom (reply bar) of a story.
FEED = dict(name="feed", W=1080, H=1350, left=110, right=90, top=150, bottom=190)
STORY = dict(name="story", W=1080, H=1920, left=110, right=90, top=270, bottom=400)

FONT_MAX, FONT_MIN = 80, 64           # px on a 1080 px wide slide
ROOM = 110                            # px of the safe box left free, top and bottom together, so the picture has room.
ROOM_MIN_FONT = 70                    # the words give up that room before they drop below this size
LINE_H = 1.30
CAP_H = 1.98                          # height of the big first letter, as a part of the text size: the top of line 1 to the foot of line 2
CAP_GAP = 0.07
HANG = 48                             # px an opening quote mark may hang into the left margin
SLACK = 10                            # px kept free inside the box for ink that overhangs (swashes, quote marks)
REF_SIZE, REF_GAP = 0.60, 0.55        # verse reference: size and gap, as parts of the main size
MAX_CHARS = 170
TRIES = 4                             # pictures tried per slide before giving up
MIN_TYPICAL, MIN_WORST = 6.0, 4.0     # contrast floors (the web standard for big type is 3.0)
PLAIN_CAPS = set("IJ")                # capitals that stay plain: their swash forms are easy to misread

WEAK_END = {"a", "an", "the", "of", "to", "in", "on", "at", "and", "or", "but", "for", "with", "my", "our",
            "your", "his", "her", "its", "their", "be", "is", "are", "was", "were", "that", "this", "we", "i",
            "he", "she", "it", "as", "by", "from", "so", "if", "not", "no"}

# Words in a slide that nudge the choice of colour story or picture. A nudge, never a rule.
MOOD_HINTS = [
    (r"\b(morning|dawn|sunrise|awake|awakens|joy|rejoice|praise|glory|light|shine|thank|thanks)\b", ["butter", "peach", "blush", "ivory"]),
    (r"\b(night|midnight|dark|darkness|sleep|star|stars)\b", ["midnight", "plum", "lilac", "porcelain"]),
    (r"\b(peace|rest|still|calm|quiet|water|waters|river)\b", ["sky", "sage", "mint", "porcelain"]),
    (r"\b(love|loved|heart|grace|mercy|tender|comfort|comforts)\b", ["blush", "rosewater", "peach"]),
    (r"\b(pray|prayer|prayed|presence|holy|spirit|worship)\b", ["lilac", "dove", "ivory", "porcelain"]),
    (r"\b(pain|suffer|suffered|suffering|sorrow|grief|hurt|trial|trouble|fear|afraid)\b", ["dove", "sage", "lilac", "sky"]),
    (r"\b(grow|growth|seed|garden|fruit|vine|harvest|plant|root|roots)\b", ["sage", "mint", "butter"]),
]
FAMILY_HINTS = [
    (r"\b(garden|grow|growth|seed|plant|harvest|sow)\b", ["border", "trellis"]),
    (r"\b(branch|branches|vine|tree|abide|root|roots)\b", ["branch", "trellis"]),
    (r"\b(crown|king|kingdom|throne|glory|holy)\b", ["frame", "arch"]),
    (r"\b(home|house|door|gate|welcome)\b", ["arch", "trellis"]),
]


def stop(msg):
    print("STOPPED: " + msg)
    sys.exit(1)


# --------------------------------------------------------------------------- setting the words

BASE_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family:'CTF Text'; font-weight:600; src:url('{fonts}/{text}') format('woff2'); }}
@font-face {{ font-family:'CTF Cap'; font-weight:600; src:url('{fonts}/{ital}') format('woff2'); }}
html,body {{ margin:0; padding:0; background:transparent; }}
#c {{ position:relative; overflow:hidden; }}
.txt {{ font-family:'CTF Text',Georgia,serif; font-weight:600; font-kerning:normal; font-feature-settings:"kern","liga","lnum"; }}
.ln {{ position:absolute; white-space:nowrap; line-height:1; }}
.cap {{ font-family:'CTF Cap'; font-weight:600; }}
.ref {{ position:absolute; white-space:nowrap; line-height:1; }}
.cap {{ font-feature-settings:"kern","swsh"; }}
.cap.plain {{ font-feature-settings:"kern"; }}
.ref {{ font-feature-settings:"kern","liga","lnum"; }}
#m {{ position:absolute; left:-20000px; top:0; white-space:nowrap; font-size:100px; }}
</style></head><body></body></html>"""

MEASURE_JS = """async ([words, refs, caps]) => {
  await document.fonts.load("600 100px 'CTF Text'");
  await document.fonts.load("600 100px 'CTF Cap'");
  await document.fonts.ready;
  const host = document.createElement('div');
  host.id = 'm'; host.className = 'txt';
  document.body.appendChild(host);
  const w = h => { host.innerHTML = '<span>' + h + '</span>'; return host.firstChild.getBoundingClientRect().width; };
  const out = {words: words.map(w), refs: refs.map(w), space: w('n n') - w('nn')};
  const cv = document.createElement('canvas').getContext('2d');
  const probe = document.createElement('canvas'); probe.width = 900; probe.height = 700;
  host.remove();
  return out;
}"""


def cap_of(text):
    """Split off the big first letter: (opening quote mark, letter, what is left of the first word)."""
    m = re.match(r"^([\u201c\u2018\"']*)([A-Za-z])(\S*)", text)
    return (m.group(1), m.group(2).upper(), m.group(3)) if m else ("", "", "")


def split_slide(text):
    parts = text.strip().split("\n")
    if len(parts) > 1:
        return " ".join(" ".join(parts[:-1]).split()), parts[-1].strip()
    return " ".join(text.split()), ""


def short_beats(words):
    """Short sentences in a row ("One month. Six months. Eighteen months.") each get a line of their own.
    Returns the places where a line has to turn."""
    ends = [i + 1 for i, w in enumerate(words) if w.rstrip("\u201d\u2019\"'")[-1:] in ".!?"]
    runs = list(zip([0] + ends[:-1], ends))
    turns = set()
    for (a, b), (c, d) in zip(runs, runs[1:]):
        if b - a <= 4 and d - c <= 4:
            turns.update((a, b, d))
    return turns - {0, len(words)}


def break_lines(words, widths, space, maxw, indent):
    """Flush-left lines. The first two lines are shorter by `indent`, to make room for the big first letter.
    Fewest lines that fit, then the narrowest even column, turning after punctuation where it can and never
    leaving a small word such as 'the' or 'of' at the end of a line."""
    n = len(words)
    turns = short_beats(words)
    pre = [0.0]
    for w in widths:
        pre.append(pre[-1] + w)

    def lw(i, j):
        return pre[j] - pre[i] + space * (j - i - 1)

    def solve(col, L):
        room = [col - (indent if l < 2 else 0.0) for l in range(L)]
        INF = float("inf")
        best = [[INF] * (L + 1) for _ in range(n + 1)]
        back = [[-1] * (L + 1) for _ in range(n + 1)]
        best[0][0] = 0.0
        for l in range(1, L + 1):
            for j in range(l, n + 1):
                for i in range(l - 1, j):
                    if best[i][l - 1] == INF:
                        continue
                    w = lw(i, j)
                    if w > room[l - 1] or any(i < t < j for t in turns):
                        continue
                    gap = (room[l - 1] - w) / maxw
                    c = best[i][l - 1] + (gap ** 2 if j < n else 0.25 * gap ** 2)
                    if j < n:
                        last = words[j - 1]
                        if last.lower().strip("\u201c\u201d\"'\u2018\u2019.,;:!?()") in WEAK_END:
                            c += 0.02
                        if last[-1:] in ",;:":
                            c -= 0.012
                        if last[-1:] == "—":
                            c -= 0.30
                        if last.rstrip("\u201d\u2019\"'")[-1:] in ".!?":
                            c -= 0.05
                        elif j - 2 >= i and words[j - 2].rstrip("\u201d\u2019\"'")[-1:] in ".!?":
                            c += 0.06
                    elif j - i == 1 and L > 2:
                        c += 0.05                       # no single word alone on the last line
                    if c < best[j][l]:
                        best[j][l], back[j][l] = c, i
        if best[n][L] == INF:
            return None
        out, j, l = [], n, L
        while l > 0:
            i = back[j][l]
            out.append((i, j))
            j, l = i, l - 1
        return out[::-1], best[n][L]

    for L in range(2 if n > 1 else 1, 16):
        if solve(maxw, L):
            break
    else:
        return None
    choice = None
    col = maxw
    while col > maxw * 0.62:                            # draw the column in while it still takes the same number of lines
        r = solve(col, L)
        if not r:
            break
        if choice is None or r[1] <= choice[1] + 1e-9:
            choice = r
        col -= maxw * 0.02
    return choice[0]


def layout(slide, size, maxw):
    """Lines for one slide at one size: a list of (first word, last word + 1), and the height."""
    k = size / 100.0
    spans = break_lines(slide["words"], [w * k for w in slide["widths"]], slide["space"] * k, maxw, slide["indent"] * k)
    if spans is None or slide["refw"] * k * REF_SIZE > maxw:
        return None, 0.0
    h = max(2, len(spans)) * size * LINE_H + ((REF_GAP + REF_SIZE * 1.25) * size if slide["ref"] else 0.0)
    return spans, h


def layer_html(spec, slide, spans, size, top, colour, cap_colour):
    """The big first letter, then every line from the same left edge."""
    k, L, out = size / 100.0, spec["left"], []
    base1 = top + size * 0.95                            # foot of the first line
    c = slide["cap"]
    if c["letter"]:
        fs = c["fs"] * k
        out.append(f'<svg style="position:absolute;left:0;top:0;overflow:visible" width="{spec["W"]}" height="{spec["H"]}">'
                   f'<text class="cap{" plain" if c["letter"] in PLAIN_CAPS else ""}" x="{L - c["x0"] * k:.2f}" y="{base1 + size * LINE_H - c["tail"] * k:.2f}" '
                   f'font-size="{fs:.2f}" fill="{cap_colour}">{c["letter"]}</text></svg>')
        if c["quote"]:
            out.append(f'<div class="ln" style="left:{L - 0.60 * size:.1f}px;top:{base1 - size * 1.12:.1f}px;font-size:{size * 1.3:.1f}px;color:{cap_colour}">{c["quote"]}</div>')
    for l, (i, j) in enumerate(spans):
        x = L + (slide["indent"] * k if l < 2 else 0.0)
        out.append(f'<div class="ln" style="left:{x:.2f}px;top:{base1 + l * size * LINE_H - size * 0.866:.2f}px"><span class="l">'
                   + " ".join(slide["marks"][i:j]) + "</span></div>")
    if slide["ref"]:
        y = base1 + (max(2, len(spans)) - 1) * size * LINE_H + size * (REF_GAP + 0.05)
        out.append(f'<div class="ref" style="left:{L}px;top:{y:.2f}px;font-size:{size * REF_SIZE:.2f}px;color:{cap_colour}"><span class="l">{html.escape(slide["ref"])}</span></div>')
    return (f'<div id="c" class="txt" style="width:{spec["W"]}px;height:{spec["H"]}px;font-size:{size}px;color:{colour}">{"".join(out)}</div>')


LINES_JS = "() => [...document.querySelectorAll('.l')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })"


def cap_colour_of(mood):
    """A deep flower colour for the big first letter, darkened until it reads at 4.5 to 1 on the ground."""
    pal = garden.MOODS[mood]
    ramp = max(pal["flowers"] + [pal["accent"]], key=lambda r: colour_sat(r.deep))
    ground = colour_lum(pal["ground"])
    for t in range(0, 11):
        c = garden.mix(ramp.deep, pal["ink"], t / 10)
        a, b = sorted((colour_lum(c), ground))
        if (b + 0.05) / (a + 0.05) >= 4.8:
            return c
    return pal["ink"]


def colour_sat(h):
    c = [int(h[i:i + 2], 16) for i in (1, 3, 5)]
    return max(c) - min(c)


def shoot_words(page, spec, slide, spans, size, colour, cap_colour=None):
    """Set the words, photograph them on a clear background, and centre the ink up and down in the safe box.
    The left edge never moves. Returns the picture of the words (RGBA, 0..1), where the ink is, and a box for each line."""
    W, H = spec["W"], spec["H"]
    box_h = H - spec["top"] - spec["bottom"]
    h = max(2, len(spans)) * size * LINE_H + ((REF_GAP + REF_SIZE * 1.25) * size if slide["ref"] else 0.0)
    page.set_viewport_size({"width": W, "height": H})
    page.evaluate("h => { document.body.innerHTML = h; }", layer_html(spec, slide, spans, size, spec["top"] + (box_h - h) / 2, colour, cap_colour or colour))
    page.evaluate("document.fonts.ready")
    lines = page.evaluate(LINES_JS)
    png = page.screenshot(type="png", omit_background=True, clip={"x": 0, "y": 0, "width": W, "height": H})
    layer = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA")).astype(F) / 255.0
    glyph = (layer[..., 3] > 0.5).astype(np.uint8)
    ys, xs = np.nonzero(glyph)
    if len(ys) == 0:
        stop("no letters were drawn. Are the font files missing from tools/fonts?")
    dy = int(round(spec["top"] + box_h / 2 - (ys.min() + ys.max() + 1) / 2))
    if dy:
        layer = np.roll(layer, dy, axis=0)
        if dy > 0:
            layer[:dy] = 0
        else:
            layer[dy:] = 0
        glyph = (layer[..., 3] > 0.5).astype(np.uint8)
        ys, xs = np.nonzero(glyph)
    ink = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    k = size / 100.0
    lines = [(spec["left"] - 6 if n < 2 else a, b + dy, c, d + dy) for n, (a, b, c, d) in enumerate(lines)]
    return dict(layer=layer, glyph=glyph, ink=ink, lines=lines, n_lines=len(spans))


def cap_metrics(page, letters):
    """For each big first letter, at text size 100: the font size that makes it CAP_H tall above the line,
    where its ink starts, and how wide the ink is."""
    out = {}
    for ch in letters:
        cls = "cap plain" if ch in PLAIN_CAPS else "cap"
        page.set_viewport_size({"width": 900, "height": 700})
        page.evaluate("h => { document.body.innerHTML = h; }",
                      f'<svg width="900" height="700"><text class="{cls}" x="300" y="450" font-size="300">{ch}</text></svg>')
        page.evaluate("document.fonts.load(\"600 100px 'CTF Cap'\")")
        png = page.screenshot(type="png", omit_background=True)
        al = np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))[..., 3] > 128
        ys, xs = np.nonzero(al)
        up, down = 450 - ys.min(), max(0, ys.max() + 1 - 450)
        tail = down if down > 0.12 * up else 0           # a letter with a real tail (J, Q) is fitted tail and all
        k = CAP_H * 100 / (up + tail)
        out[ch] = (300 * k, (xs.min() - 300) * k, (xs.max() + 1 - xs.min()) * k, tail * k)
    return out


def ink_fits(spec, ink):
    x0, y0, x1, y1 = ink
    return (x0 >= spec["left"] - HANG and spec["W"] - x1 >= spec["right"] - 3
            and y0 >= spec["top"] - 3 and spec["H"] - y1 >= spec["bottom"] - 3)


# --------------------------------------------------------------------------- choosing the pictures

def hints_for(text):
    fams, moods = set(), set()
    low = text.lower()
    for pat, ms in MOOD_HINTS:
        if re.search(pat, low):
            moods.update(ms)
    for pat, fs in FAMILY_HINTS:
        if re.search(pat, low):
            fams.update(fs)
    return fams, moods


def choose_looks(slides, seed, before, after, forced, fit):
    """One picture type and one colour story for each slide. Different within the set, and different
    from the posts around it. `before` and `after` hold the pictures of the other posts in date order,
    weekend posts included. `fit(i, family, mood)` says whether a picture suits slide i."""
    fams = list(garden.FAMILIES)
    moods = [m for m in garden.MOODS if not garden.is_dark(m)]       # light pictures only; a dark one only by hand
    recent_first = [h[0].get("family") for h in before[-5:] + after[:2] if h]
    recent_first_mood = [h[0].get("mood") for h in before[-3:] + after[:1] if h]
    recent_pairs = {(l.get("family"), l.get("mood")) for h in before[-2:] + after[:1] for l in h}
    yesterday = {l.get("family") for l in before[-1]} if before else set()
    old = {tuple((l.get("family"), l.get("mood")) for l in h) for h in before + after}
    pins = {}                                                        # pictures picked by hand
    for i in range(len(slides)):
        if forced and i < len(forced) and forced[i]:
            f, mo = forced[i].get("family"), forced[i].get("mood")
            if f not in garden.FAMILIES or mo not in garden.MOODS:
                stop(f'slide {i + 1}: "{f}" / "{mo}" is not a picture this tool knows. Run with --list to see the names.')
            pins[i] = (f, mo)
    for attempt in range(120):
        rng = np.random.default_rng([int(seed), 91, attempt])
        used_f, used_m = {f for f, _ in pins.values()}, {mo for _, mo in pins.values()}
        out, ok = [], True
        for i, s in enumerate(slides):
            if i in pins:
                f, mo = pins[i]
            else:
                hf, hm = hints_for(s["text"])
                best = None
                for f in fams:
                    if f in used_f and len(used_f) < len(fams):
                        continue
                    if i == 0 and f in recent_first and len(set(recent_first)) < len(fams) - 2:
                        continue
                    for mo in moods:
                        if mo in used_m and len(used_m) < len(moods):
                            continue
                        if not fit(i, f, mo):
                            continue
                        sc = rng.random() + (0.4 if f in hf else 0.0) + (0.35 if mo in hm else 0.0) \
                            - (0.5 if f in yesterday else 0.0) - (0.6 if (f, mo) in recent_pairs else 0.0) \
                            - (0.5 if i == 0 and mo in recent_first_mood else 0.0)
                        if best is None or sc > best[0]:
                            best = (sc, f, mo)
                if best is None:
                    ok = False
                    break
                f, mo = best[1], best[2]
            used_f.add(f)
            used_m.add(mo)
            out.append({"family": f, "mood": mo})
        if ok and tuple((l["family"], l["mood"]) for l in out) not in old:
            return out
    stop("could not find a picture for every slide. Shorten the longest slides a little and run again.")


# --------------------------------------------------------------------------- light and contrast

def to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lum(lin):
    return 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]


def colour_lum(hex_colour):
    c = np.array([int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)], np.float64) / 255.0
    return float(lum(to_lin(c)))


def contrast_of(final, glyph, text_lum):
    """Contrast between the letters and the picture right around them: (typical, worst)."""
    ring = cv2.dilate(glyph, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) \
        & (1 - cv2.dilate(glyph, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))))
    L = cv2.GaussianBlur(lum(to_lin(final.astype(np.float64))).astype(F), (0, 0), 1.5)
    p5, p50, p95 = np.percentile(L[ring > 0], [5, 50, 95])

    def ratio(a, b):
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)

    worst_bg = p5 if text_lum < p50 else p95       # dark words fear dark spots, light words fear light spots
    return ratio(text_lum, p50), ratio(text_lum, worst_bg)


def open_browser(p):
    """Chromium as Playwright finds it, or the copy that is already on the computer."""
    try:
        return p.chromium.launch()
    except Exception:
        if Path("/opt/pw-browsers/chromium").exists():
            return p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        raise


def shoot_art(page, svg, W, H):
    page.set_viewport_size({"width": W, "height": H})
    page.evaluate("h => { document.body.innerHTML = h; }", svg)
    png = page.screenshot(type="png", clip={"x": 0, "y": 0, "width": W, "height": H})
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(F) / 255.0


def art_box(family, spec, ink):
    """Where the painter may not go. A panel is always the full width of the text column, so it sits in the
    middle of the slide although the words are flush left."""
    if family in garden.OPEN:
        return ink
    return (min(ink[0], spec["left"]), ink[1], spec["W"] - spec["left"], ink[3])


def make_one(page, spec, words, look, seed, n, first=None):
    """Paint one picture round the words of slide n and check it. Returns (image 0..255 uint8, facts).
    `first` is the version to try first: a story picture starts with the version its feed slide used."""
    W, H = spec["W"], spec["H"]
    x0, y0, x1, y1 = words["ink"]
    margins = dict(left=x0, right=W - x1, top=y0, bottom=H - y1)
    for side in ("left", "right", "top", "bottom"):
        if margins[side] < spec[side] - (HANG if side == "left" else 3):
            stop(f"slide {n}: the words reach {margins[side]} px from the {side} edge on the {spec['name']} picture; "
                 f"the rule is {spec[side]} px. Shorten slide {n}.")
    text_lum = colour_lum(garden.ink_colour(look["mood"]))
    a = words["layer"][..., 3:4]
    last = None
    order = list(range(TRIES)) if first is None else [first] + [j for j in range(TRIES) if j != first]
    for j in order:
        art = shoot_art(page, garden.paint_svg(look["family"], look["mood"], seed + 1000 * j, W, H, art_box(look["family"], spec, words["ink"]), words["lines"]), W, H)
        final = art * (1 - a) + words["layer"][..., :3] * a
        typ, worst = contrast_of(final, words["glyph"], text_lum)
        last = (final, typ, worst, j)
        if typ >= MIN_TYPICAL and worst >= MIN_WORST:
            break
    else:
        stop(f"slide {n}: could not reach the contrast floor on the {spec['name']} picture, a {look['family']} / {look['mood']} one "
             f"(typical {last[1]:.1f}, worst {last[2]:.1f}). Pick another picture for slide {n} with \"looks\".")
    final, typ, worst, j = last
    # a whisper of grain, so the soft washes of colour do not show bands
    grain = np.random.default_rng(seed).normal(0.0, 0.006, final.shape[:2]).astype(F)[..., None]
    img = (np.clip(final + grain, 0, 1) * 255 + 0.5).astype(np.uint8)
    return img, dict(lines=words["n_lines"], margins=margins, typical=typ, worst=worst, variant=j)


# --------------------------------------------------------------------------- main

def load_history(log):
    if log.exists():
        return json.loads(log.read_text())
    return {"sets": []}


def neighbours(hist, other_log, seed):
    """The pictures of every other post, in date order: (the posts before this one, the posts after it).
    `hist` is the log this post is written to. `other_log` is the other one (weekday or weekend), which is
    only read. Weekend posts are painted ahead of time, so there can be posts 'after' this one."""
    sets = [(int(s["seed"]), 0, s["looks"]) for s in hist.get("sets", []) if int(s["seed"]) != seed]
    try:
        other = json.loads(other_log.read_text()).get("sets", [])
        sets += [(int(s["seed"]), 1, s["looks"]) for s in other]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass                                  # no other log, or one this tool cannot read: go on without it
    sets.sort(key=lambda t: (t[0], t[1]))
    return [l for d, _, l in sets if d < seed], [l for d, _, l in sets if d >= seed]


def contact_sheet(pictures, path, th, cols):
    """Every picture side by side, for a quick look."""
    gap = 12
    tw = int(round(th * pictures[0].shape[1] / pictures[0].shape[0]))
    cols = min(len(pictures), cols)
    rows = (len(pictures) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * gap, rows * th + (rows + 1) * gap), (70, 66, 64))
    for i, img in enumerate(pictures):
        sheet.paste(Image.fromarray(img).resize((tw, th), Image.LANCZOS),
                    (gap + (i % cols) * (tw + gap), gap + (i // cols) * (th + gap)))
    sheet.save(path, quality=90)


def print_list():
    print("Picture types (family):")
    for k in garden.FAMILIES:
        print(f"  {k:10s} {garden.NOTES.get(k, '')}")
    print("Colour stories (mood):")
    print("  " + ", ".join(k + (" (dark: only by hand)" if garden.is_dark(k) else "") for k in garden.MOODS))
    print('Example: "looks": [null, {"family": "trellis", "mood": "blush"}]')


def main(argv):
    if "--list" in argv:
        print_list()
        return
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        stop("usage: python3 tools/make_slides.py slides.json out_dir [--no-record] [--weekend]   (or --list)")
    record = "--no-record" not in argv
    log, other_log = (WEEKEND_LOOKS_FILE, LOOKS_FILE) if "--weekend" in argv else (LOOKS_FILE, WEEKEND_LOOKS_FILE)
    spec_in = json.loads(Path(args[0]).read_text())
    out = Path(args[1]).resolve()
    seed = int(spec_in.get("seed", 0))
    texts = [t for t in spec_in["slides"] if t.strip()]
    if not seed:
        stop('slides.json needs "seed": the post date as a number, like 20261207.')
    if not 3 <= len(texts) <= 10:
        stop(f"{len(texts)} slides. Use 8 to 10 (never fewer than 3 or more than 10).")
    for name in (FONT_ITALIC, FONT_TEXT):
        if not (FONT_DIR / name).exists():
            stop(f"the font file tools/fonts/{name} is missing.")
    slides = []
    for i, t in enumerate(texts, 1):
        main_text, ref = split_slide(t)
        if len(main_text) > MAX_CHARS:
            stop(f"slide {i} has {len(main_text)} characters. The limit is {MAX_CHARS}. Shorten it.")
        quote, letter, rest = cap_of(main_text)
        ws = main_text.split()
        lone = bool(letter) and not rest                 # "I think": the big letter is the whole first word
        if letter:
            ws = ws[1:] if lone else [rest] + ws[1:]
        slides.append(dict(text=main_text, ref=ref, words=ws, marks=[html.escape(w) for w in ws], cap=dict(quote=quote, letter=letter, lone=lone)))

    hist = load_history(log)
    before, after = neighbours(hist, other_log, seed)

    for d in ("feed", "story", "work"):
        (out / d).mkdir(parents=True, exist_ok=True)
    for left_over in list((out / "feed").glob("slide-*.jpg")) + list((out / "story").glob("story-*.jpg")):
        left_over.unlink()                    # no picture from an earlier run can ride along with this post
    base = out / "work" / "base.html"
    base.write_text(BASE_HTML.format(fonts=FONT_DIR.as_uri(), ital=FONT_ITALIC, text=FONT_TEXT))
    report, story_report = [], []
    with sync_playwright() as p:
        browser = open_browser(p)
        page = browser.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
        page.goto(base.as_uri())
        flat = [m for s in slides for m in s["marks"]]
        m = page.evaluate(MEASURE_JS, [flat, [html.escape(s["ref"]) for s in slides], []])
        k = 0
        for s, rw in zip(slides, m["refs"]):
            s["widths"], s["space"], s["refw"] = m["words"][k:k + len(s["words"])], m["space"], rw
            k += len(s["words"])
        caps = cap_metrics(page, sorted({s["cap"]["letter"] for s in slides if s["cap"]["letter"]}))
        for s in slides:
            c = s["cap"]
            if c["letter"]:
                c["fs"], c["x0"], wide, c["tail"] = caps[c["letter"]]
                s["indent"] = wide + CAP_GAP * 100 + (s["space"] * 0.75 if c["lone"] else 0.0)
            else:
                s["indent"] = 0.0

        # one size for the whole set: the biggest at which every slide still fits its box, measured on the real ink
        box_w = FEED["W"] - FEED["left"] - FEED["right"]
        box_h = FEED["H"] - FEED["top"] - FEED["bottom"]
        size = None
        # first try to leave ROOM for the picture; give that room up before the words get small
        plans = [(c, box_h - ROOM) for c in range(FONT_MAX, ROOM_MIN_FONT - 1, -1)] + [(c, box_h) for c in range(FONT_MAX, FONT_MIN - 1, -1)]
        for cand, max_h in plans:
            lay = [layout(s, cand, box_w - SLACK) for s in slides]
            if not all(sp is not None and h <= max_h for sp, h in lay):
                continue
            shots = [shoot_words(page, FEED, s, sp, cand, "#000000") for s, (sp, _) in zip(slides, lay)]
            if not all(ink_fits(FEED, w["ink"]) for w in shots):
                continue
            story_shots = [shoot_words(page, STORY, s, sp, cand, "#000000") for s, (sp, _) in zip(slides, lay)]
            if not all(ink_fits(STORY, w["ink"]) for w in story_shots):
                continue
            size, spans = cand, [sp for sp, _ in lay]
            break
        if size is None:
            worst_i = max(range(len(slides)), key=lambda i: len(slides[i]["text"]))
            stop(f"slide {worst_i + 1} is too long to fit at the smallest text size ({FONT_MIN}). Shorten it.")

        def fit(i, fam, mood):
            a, b = shots[i], story_shots[i]
            return (garden.fits(fam, mood, FEED["W"], FEED["H"], art_box(fam, FEED, a["ink"]), a["lines"])
                    and garden.fits(fam, mood, STORY["W"], STORY["H"], art_box(fam, STORY, b["ink"]), b["lines"]))

        looks = choose_looks(slides, seed, before, after, spec_in.get("looks"), fit)

        # every slide is painted twice: once for the feed, once tall for the stories
        feed, stories = [], []
        for i, (s, sp, look) in enumerate(zip(slides, spans, looks), 1):
            colour = garden.ink_colour(look["mood"])
            img, facts = make_one(page, FEED, shoot_words(page, FEED, s, sp, size, colour, cap_colour_of(look["mood"])), look, seed * 100 + i, i)
            Image.fromarray(img).save(out / "feed" / f"slide-{i:02d}.jpg", quality=92, subsampling=0, optimize=True)
            feed.append(img)
            mg = facts["margins"]
            report.append(f"slide {i:2d}: {look['family']:9s} {look['mood']:10s} {len(s['text']):3d} chars, {facts['lines']} lines, "
                          f"margins L{mg['left']} R{mg['right']} T{mg['top']} B{mg['bottom']}, "
                          f"contrast typical {facts['typical']:.1f} worst {facts['worst']:.1f}")
            tall, facts = make_one(page, STORY, shoot_words(page, STORY, s, sp, size, colour, cap_colour_of(look["mood"])), look, seed * 100 + i, i,
                                   first=facts["variant"])
            Image.fromarray(tall).save(out / "story" / f"story-{i:02d}.jpg", quality=92, subsampling=0, optimize=True)
            stories.append(tall)
            mg = facts["margins"]
            story_report.append(f"story {i:2d}: {look['family']:9s} {look['mood']:10s} margins L{mg['left']} R{mg['right']} "
                                f"T{mg['top']} B{mg['bottom']}, contrast typical {facts['typical']:.1f} worst {facts['worst']:.1f}")
        browser.close()

    contact_sheet(feed, out / "sheet.jpg", 675, 5)
    contact_sheet(stories, out / "sheet-stories.jpg", 640, 5)

    # count what is on the disk: a feed slide and a story picture for every slide, each the right size
    n = len(slides)
    for kind, spec in (("feed/slide", FEED), ("story/story", STORY)):
        for i in range(1, n + 1):
            pic = out / f"{kind}-{i:02d}.jpg"
            if not pic.exists() or Image.open(pic).size != (spec["W"], spec["H"]):
                stop(f"{pic.name} is missing or the wrong size. Delete the out folder and run again.")
    if len(list((out / "feed").glob("slide-*.jpg"))) != n or len(list((out / "story").glob("story-*.jpg"))) != n:
        stop("the out folder holds more pictures than slides. Delete the out folder and run again.")

    fams = [l["family"] for l in looks]
    mds = [l["mood"] for l in looks]
    head = [f"text size on every slide: {size} px (limits {FONT_MIN} to {FONT_MAX})",
            "letters: Lora semi-bold, flush left; first letter EB Garamond swash italic",
            f"picture types: {', '.join(fams)}",
            f"colour stories: {', '.join(mds)}",
            f"no picture type repeated: {'yes' if len(set(fams)) == len(fams) else 'NO'}",
            f"no colour story repeated: {'yes' if len(set(mds)) == len(mds) else 'NO'}",
            f"contrast floors: typical {MIN_TYPICAL}, worst {MIN_WORST} (web standard for big type: 3.0)",
            f"story pictures: {n}, one for every slide (story/story-01.jpg to story-{n:02d}.jpg)"]
    text = "\n".join(head + report + story_report) + "\n"
    (out / "report.txt").write_text(text)
    (out / "looks.json").write_text(json.dumps(looks, indent=1) + "\n")
    print(text, end="")
    if record:
        hist["sets"] = [s for s in hist["sets"] if int(s["seed"]) != seed] + [{"seed": seed, "looks": looks}]
        log.write_text(json.dumps(hist, indent=1) + "\n")
        print(f"recorded this set in {log.relative_to(REPO)} (commit it with the pictures)")
    print("look at sheet.jpg (the feed slides) and sheet-stories.jpg (the story pictures) in the out folder")
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main(sys.argv[1:])
