"""EcoBalcon social art direction: editorial photography or illustrated practical guides."""
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
PALETTES = [
    ("#f0eadd", "#22382f", "#9eaf94", "#b86045"),
    ("#e6efee", "#223b46", "#a9c5c7", "#ad674e"),
    ("#f1e2d5", "#482d27", "#e7aa8b", "#9c4431"),
    ("#e6ecdb", "#253b26", "#aac18e", "#956349"),
]


def font(size, serif=False, bold=True):
    family = "DejaVuSerif" if serif else "DejaVuSans"
    return ImageFont.truetype(f"{family}{'-Bold' if bold else ''}.ttf", size)


def headline(draw, text, width, max_lines, max_size=100):
    for size in range(max_size, 35, -2):
        f = font(size, serif=True)
        rows = [""]
        for word in re.sub(r" +(?=[?!:;])", lambda _: "\u202f", text).split(" "):
            attempt = f"{rows[-1]} {word}".strip()
            if rows[-1] and draw.textlength(attempt, font=f) > width:
                rows.append(word)
            else:
                rows[-1] = attempt
        if len(rows) <= max_lines and all(draw.textlength(row, font=f) <= width for row in rows):
            return rows, f, round(size * 1.16)
    raise ValueError(f"Titre trop long pour le visuel : {text[:80]}")


def wordmark(draw, ink, x=68, y=70):
    draw.text((x, y), "E C O B A L C O N", fill=ink, font=font(27), anchor="lt")


def footer(draw, ink, h):
    y = h - 81
    draw.line((68, y - 25, 932, y - 25), fill=ink, width=2)
    draw.text((68, y), "LE JARDIN CÔTÉ BALCON", fill=ink, font=font(21), anchor="lt")
    draw.text((932, y), "ecobalcon.com", fill=ink, font=font(23, bold=False), anchor="rt")


def photo_cover(pin, height):
    with Image.open(ROOT / pin["photo"]) as raw:
        canvas = ImageOps.fit(ImageOps.exif_transpose(raw).convert("RGB"), (1000, height),
                              Image.Resampling.LANCZOS, centering=(0.50, 0.39))
    # Preserve the light in the photograph, darkening only the text areas.
    gradient = Image.new("L", (1, height))
    gradient.putdata([max(round(108 * max(0, 1-y/(height*.24))**2),
                          round(242 * max(0, (y/height-.41)/.59)**1.25)) for y in range(height)])
    canvas = Image.composite(Image.new("RGB", canvas.size, "#14251b"), canvas,
                             gradient.resize(canvas.size))
    draw = ImageDraw.Draw(canvas)
    wordmark(draw, "#fffdf2")
    title = pin.get("visual_title") or pin["title"]
    rows, f, leading = headline(draw, title, 864, 3, 92)
    y = height - 157 - len(rows)*leading
    draw.rounded_rectangle((70, y - 80, 313, y - 33), radius=22, fill="#ecdfb0")
    draw.text((191, y - 56), "CÔTÉ BALCON", fill="#283726", font=font(21), anchor="mm")
    for row in rows:
        draw.text((66, y), row, fill="#fffdf3", font=f, anchor="lt",
                  stroke_width=1, stroke_fill="#27362b")
        y += leading
    footer(draw, "#fffdf3", height)
    return canvas


def botanic_illustration(d, cx, cy, radius, palette, motif):
    _, ink, accent, terracotta = palette
    x, y = cx, cy
    d.ellipse((x-radius, y-radius, x+radius, y+radius), fill=accent)
    def pp(px, py):
        return x + round(px*radius/100), y + round(py*radius/100)
    def shape(poly, color):
        d.polygon([pp(a, b) for a,b in poly], fill=color)
    def trace(points, color, width=4):
        d.line([pp(a,b) for a,b in points], fill=color, width=max(2, round(width*radius/100)), joint="curve")
    def oval(box, color):
        d.ellipse((*pp(*box[:2]), *pp(*box[2:])), fill=color)
    oval((-64,57,65,66), "#7b927b")
    trace([(0,41),(-3,-8),(1,-54)], ink)
    for bx, by, dx in [(-8,-49,-1), (12,-57,1), (0,-29,-1), (11,-17,1), (0,0,-1)]:
        side = 31*dx
        trace([(0,by+26),(bx+side,by)], ink)
        shape([(bx,by),(bx+side//2,by-11),(bx+side,by-8),
               (bx+side,by+3),(bx+8*dx,by+16),(bx,by+13)], "#597d62" if dx>0 else ink)
    shape([(-46,21),(46,21),(35,61),(-35,61)], terracotta)
    for yy in (29,37,45,53):
        trace([(-39+(yy-29)//5, yy),(38-(yy-29)//5, yy-2)], "#e2ad89", 2)
    shape([(-49,17),(49,17),(49,27),(-49,27)], "#e9c0a3")
    for px, py in ((-64,-38),(56,-45),(69,-10),(-61,5)):
        if motif == "frost":
            for dx, dy in ((10,0),(6,8),(6,-8)):
                trace([(px-dx,py-dy),(px+dx,py+dy)], "#fbfcf1", 1.6)
        elif motif == "water":
            shape([(px,py-10),(px-6,py+2),(px,py+7),(px+6,py+2)], "#fbfcf1")
        else:
            oval((px-3,py-3,px+3,py+3), "#fbfcf1")


def illustrated_cover(pin, height, style):
    palette = PALETTES[style % len(PALETTES)]
    bg, ink, accent, terracotta = palette
    canvas = Image.new("RGB", (1000, height), bg)
    d = ImageDraw.Draw(canvas)
    wordmark(d, ink)
    title = pin.get("visual_title") or pin["title"]
    points = pin.get("visual_steps") or []
    motif = pin.get("visual_motif") or ("water" if any(w in pin["slug"] for w in ("eau","arroser","humide")) else "garden")
    d.line((68,125,932,125), fill=ink, width=2)
    if points:
        radius = 158 if height == 1250 else 205
        y = 181
        rows, f, leading = headline(d, title, 610, 3, 89)
        botanic_illustration(d, 784, y+radius+35, radius, palette, motif)
        for row in rows:
            d.text((68,y),row,fill=ink,font=f,anchor="lt")
            y += leading
        start = 620 if height == 1250 else 778
        for i, step in enumerate(points[:3], 1):
            y = start+(i-1)*142
            d.rounded_rectangle((68,y,932,y+112), radius=24, fill="#fffaf0")
            d.ellipse((92,y+24,156,y+88), fill=ink)
            d.text((124,y+56), f"0{i}", fill="#fffaf0", font=font(25), anchor="mm")
            ff = next(font(size) for size in range(37, 17, -2) if d.textlength(step,font=font(size))<705)
            d.text((183,y+56),step,fill=ink,font=ff,anchor="lm")
    else:
        radius = 228 if height == 1250 else 293
        botanic_illustration(d, 500, 177+radius, radius, palette, motif)
        y = 202+radius*2
        d.text((70,y), "LE GUIDE PRATIQUE", fill=ink, font=font(24), anchor="lt")
        rows, f, leading = headline(d,title,864,3,80 if height == 1250 else 93)
        y += 55
        for row in rows:
            d.text((65,y),row,fill=ink,font=f,anchor="lt")
            y += leading
    footer(d, ink, height)
    return canvas


def layout(pin):
    if pin.get("visual_format"):
        return pin["visual_format"]
    if pin.get("visual_steps"):
        return "illustration"
    if pin.get("photo") and pin.get("credit"):
        return "photo"
    return "tip"


def fit_text(d, text, width, max_size=34):
    for size in range(max_size, 19, -1):
        f = font(size)
        if d.textlength(text, font=f) <= width:
            return f
    raise ValueError(f"Texte trop long pour le visuel : {text[:80]}")


def comparison_cover(pin, height):
    canvas = Image.new("RGB", (1000, height), "#1c3932")
    d = ImageDraw.Draw(canvas)
    wordmark(d, "#f7eecf")
    d.text((68, 153), "TROIS OPTIONS", fill="#f1cc79", font=font(27), anchor="lt")
    title = pin.get("visual_title") or pin["title"]
    rows, f, leading = headline(d, title, 864, 3, 92)
    for i, row in enumerate(rows):
        d.text((65,210+i*leading), row, fill="#fff7df", font=f, anchor="lt")
    start = max(485, 230+len(rows)*leading)
    if len(pin.get("visual_choices") or []) != 3:
        raise ValueError("Un comparatif doit proposer trois choix.")
    spread = (height-155-start)//3
    for i, (label, detail) in enumerate(pin["visual_choices"]):
        y = start + i*spread
        bg = ("#d5e0bb", "#f7eecf", "#efbd96")[i]
        d.rounded_rectangle((64,y,936,y+spread-18), radius=24, fill=bg)
        d.text((96,y+30), label, fill="#1c3932", font=fit_text(d,label,680,41), anchor="lt")
        d.text((96,y+77), detail, fill="#1c3932", font=fit_text(d,detail,680,31), anchor="lt")
        # A greenhouse, a window and a covered balcony are distinct actual choices.
        if pin.get("slug") == "hiverner-citronnier-pot-balcon":
            cy = y+(spread-18)//2
            def icon(points):
                d.line([(845+x,cy+dy) for x,dy in points], fill="#1c3932", width=5, joint="curve")
            if i == 0:
                icon([(-29,26),(-29,-3),(0,-31),(29,-3),(29,26),(-29,26)])
                icon([(0,-28),(0,26)])
            elif i == 1:
                icon([(-25,-26),(25,-26),(25,26),(-25,26),(-25,-26)])
                icon([(0,-26),(0,26)])
                icon([(-25,0),(25,0)])
            else:
                icon([(-28,-20),(29,-20),(29,22)])
                icon([(-28,22),(29,22)])
                icon([(-24,22),(-24,2),(4,2),(4,22)])
    footer(d, "#f7eecf", height)
    return canvas


def tip_cover(pin, height, style):
    bg, ink, accent, terracotta = PALETTES[style % len(PALETTES)]
    canvas = Image.new("RGB", (1000, height), ink)
    d = ImageDraw.Draw(canvas)
    wordmark(d, bg)
    d.text((68, 148), "JARDINER EN VILLE", fill=accent, font=font(27), anchor="lt")
    title = pin.get("visual_title") or pin["title"]
    rows, f, leading = headline(d,title,840,4,91 if height == 1250 else 97)
    end = 215+len(rows)*leading
    diagram = pin.get("slug") == "balcon-venteux-plantes-protection-pots"
    top = max(int(height*(.66 if diagram else .59)), end+88)
    shift = 0 if diagram else min(115,max(0,(top-end)//3))
    for i, row in enumerate(rows):
        d.text((65,215+shift+i*leading),row,fill=bg,font=f,anchor="lt")
    if diagram:
        # Simplified plan: open rail on the left, shelter against the wall on the right.
        y = (end+top)//2
        d.line((890,y-136,890,y+120,569,y+120), fill=accent, width=11, joint="curve")
        d.line((557,y+120,117,y+120), fill=accent, width=2)
        for cx,cy,r in ((823,y+62,33),(750,y+65,28),(811,y-12,25)):
            d.ellipse((cx-r,cy-r,cx+r,cy+r), fill=bg, outline=terracotta, width=6)
        for yy, stop in ((y-65,655),(y-12,553),(y+40,430)):
            d.line((136,yy,stop,yy), fill=accent, width=4)
            d.line((stop-15,yy-9,stop,yy,stop-15,yy+9),fill=accent,width=4)
        d.text((136,y-111),"RAFALES",fill=bg,font=font(22),anchor="lt")
        d.text((881,y+134),"ANGLE ABRITÉ",fill=bg,font=font(22),anchor="rt")
    d.rounded_rectangle((64,top,936,height-139),radius=26,fill=accent)
    note = pin.get("visual_note")
    if not note:
        desc = pin.get("desc", "")
        first = re.split(r"(?<=[.!?])\s+", desc, maxsplit=1)[0]
        note = first if 16 <= len(first) <= 108 and not first.endswith("?") else "À lire sur EcoBalcon"
    rows, f, leading = headline(d,note,786,3,56)
    center = (top+height-139)//2
    for i, row in enumerate(rows):
        d.text((100,center-(len(rows)*leading)//2+i*leading),row,fill=ink,font=f,anchor="lt")
    footer(d,bg,height)
    return canvas


def render(pin, path, style, *, instagram=False):
    height = 1250 if instagram else 1500
    kind = layout(pin)
    if kind == "photo":
        if not (pin.get("photo") and pin.get("credit")):
            raise ValueError("Photo ou provenance manquante")
        canvas = photo_cover(pin, height)
    elif kind == "comparison":
        canvas = comparison_cover(pin, height)
    elif kind == "illustration":
        canvas = illustrated_cover(pin, height, style)
    else:
        canvas = tip_cover(pin, height, style)
    if instagram:
        canvas = canvas.resize((1080, 1350), Image.Resampling.LANCZOS)
    canvas.save(path, quality=92, optimize=True)
