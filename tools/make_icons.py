#!/usr/bin/env python3
"""Генератор іконок usbpeek (синьо-жовтий Type-C).

Створює файли у вказаній теці (за замовчуванням — поточна):
  usbpeek.ico / usbpeek.png  — головна іконка й спокійний стан у треї: біле поле, риска
  plug.ico / charge.ico / alert.ico — стани в треї: підключено, заряджається, увага
  yoy.ico                    — іконка попередження «йой»: дві білі «й» + рот-«о» (Type-C на ребрі)
  oops.ico                   — те саме для англійської версії: слово «oops» одним рядком,
                               де «o», «o» і «p» зроблені з роз'ємів Type-C

Потрібно: pip install cairocffi pillow  (+ системна бібліотека cairo; шрифт «Open Sans» Bold).
Це довідковий скрипт: на Windows cairo ставиться важко, простіше запускати в Linux/хмарному середовищі.
Запуск:  python make_icons.py [тека_виводу]
"""
import io, math, os, sys
import cairocffi as cairo
from PIL import Image



# ── Спільний стиль «Горизонт» (однаковий в usbpeek і oykey), сітка 64×64 ─────
INK, SKY_BLUE, GOLD, PAPER = "0B1F3A", "0057B7", "FFD700", "FFFFFF"
GREEN, SKY, ORANGE, GREY = "35C77B", "7FD0FF", "FF6A3D", "C9CED6"


def tile(size, body, fill, marks, small_marks):
    """body — (x, y, ширина, висота, радіус) предмета; marks — [(колір, товщина, [ламані])].
    До 20 пікселів беремо small_marks: їхні краї лягають рівно на пікселі, тому знак не розмитий."""
    small = size <= 20
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(surf)
    c.scale(size / 64, size / 64)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)

    def color(value):
        c.set_source_rgb(*(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)))

    def box(x, y, w, h, r):
        c.new_sub_path()
        for cx, cy, a in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                          (x + r, y + h - r, 90), (x + r, y + r, 180)):
            c.arc(cx, cy, r, math.radians(a), math.radians(a + 90))
        c.close_path()

    c.save()
    box(0, 0, 64, 64, 15)
    c.clip()
    for value, y in ((SKY_BLUE, 0), (GOLD, 32)):
        color(value)
        c.rectangle(0, y, 64, 32)
        c.fill()
    c.restore()
    box(*body[small])
    color(fill)
    c.fill_preserve()
    color(INK)
    c.set_line_width(4 if small else 5)
    c.stroke()
    for value, width, lines in (small_marks if small else marks):
        color(value)
        c.set_line_width(width)
        for points in lines:
            c.new_path()
            for x, y in points:
                c.line_to(x, y)
            if len(points) == 1:                # крапка — лінія нульової довжини з круглими кінцями
                c.line_to(points[0][0] + .01, points[0][1])
            c.stroke()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return Image.open(buf).convert("RGBA")


# ── usbpeek: роз'єм Type-C, поле всередині показує стан ──────────────────────
PLUG = ((5, 16, 54, 32, 16), (6, 18, 52, 28, 14))
STATES = {
    "usbpeek": (PAPER, [(INK, 7, [[(21, 32), (43, 32)]])], [(INK, 8, [[(20, 32), (44, 32)]])]),
    "plug": (GREEN, [(INK, 8, [[(20, 32)], [(32, 32)], [(44, 32)]])], [(INK, 8, [[(20, 32)], [(32, 32)], [(44, 32)]])]),
    "charge": (SKY, [(INK, 7, [[(32, 24), (32, 40)], [(24, 32), (40, 32)]])],
               [(INK, 8, [[(32, 28), (32, 36)], [(22, 32), (42, 32)]])]),
    "alert": (ORANGE, [(PAPER, 7, [[(32, 23), (32, 31)], [(32, 40.5)]])],
              [(PAPER, 8, [[(32, 25), (32, 28)]]), (PAPER, 6, [[(32, 39)]])]),
}


def icon_state(name, S):
    fill, marks, small = STATES[name]
    return tile(S, PLUG, fill, marks, small)


# ── Кольори для «йой» та «oops» ───────────────────────────────────────────────
BLUE   = (0x00/255, 0x57/255, 0xB7/255)
YELLOW = (0xFF/255, 0xD7/255, 0x00/255)
NAVY   = (0x0B/255, 0x1F/255, 0x3A/255)
WHITE  = (1, 1, 1)

# ── Параметри (одиниці — на сітці 256×256) ────────────────────────────────────
YOY_FONT, YOY_LW = 88, 6                     # «й»: розмір шрифту, товщина контуру
YOY_EYES_DX, YOY_EYES_Y = 47, 76             # «й»: зсув від центру по X, висота центру по Y
YOY_MOUTH = dict(cy=180, L=84, H=60, rot=90) # рот-«о»: Type-C, повернутий на 90°
OOPS = dict(cy=114, L=104, H=52, step=46, tail=40, s_lw=13.5)  # «oops»: висота центру, висота й ширина літер,
                                             # крок між ними, хвостик «p», товщина лінії «s»
SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]


def rrect(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x+w-r, y+r, r, -math.pi/2, 0); ctx.arc(x+w-r, y+h-r, r, 0, math.pi/2)
    ctx.arc(x+r, y+h-r, r, math.pi/2, math.pi); ctx.arc(x+r, y+r, r, math.pi, 1.5*math.pi)
    ctx.close_path()


def to_img(surf, S):
    return Image.frombuffer("RGBA", (S, S), bytes(surf.get_data()), "raw", "BGRA", 0, 1)


def connector(ctx, k, cx, cy, L, H, R=3000, rot=0.0):
    """Силует Type-C: біла «оболонка» з темним контуром і темним «язичком».
    L, H — повні розміри разом з контуром; R — радіус вигину (3000 ≈ пряма «пігулка»); rot — поворот у градусах."""
    O = H*0.14; W = H-2*O; TW = H*0.225
    Lc = L-H; span = Lc/R; sag = R*(1-math.cos(span/2))
    ccy = cy+sag/2-R
    a0 = math.pi/2-span/2; a1 = math.pi/2+span/2
    ctx.save()
    ctx.translate(cx*k, cy*k); ctx.rotate(math.radians(rot)); ctx.translate(-cx*k, -cy*k)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)

    def arc(width, a, b, col):
        ctx.new_path(); ctx.set_source_rgb(*col); ctx.set_line_width(max(width*k, 1.0))
        ctx.arc(cx*k, ccy*k, R*k, a, b); ctx.stroke()

    arc(H, a0, a1, NAVY); arc(W, a0, a1, WHITE)
    tspan = (0.59*L-TW)/R
    arc(TW, math.pi/2-tspan/2, math.pi/2+tspan/2, NAVY)
    ctx.restore()


def letter(ctx, text, cx, cy, fs, lw, k):
    """Біла літера з темним контуром (у стилі роз'єму)."""
    ctx.set_font_size(fs*k); xb, yb, w, h, _, _ = ctx.text_extents(text)
    ctx.move_to(cx*k-w/2-xb, cy*k-h/2-yb); ctx.text_path(text)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_source_rgb(*WHITE); ctx.fill_preserve()
    ctx.set_source_rgb(*NAVY); ctx.set_line_width(max(lw*k, 1.0)); ctx.stroke()


def icon_yoy(S):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S); ctx = cairo.Context(surf); k = S/256
    rrect(ctx, 4*k, 4*k, 248*k, 248*k, 52*k); ctx.set_source_rgb(*BLUE); ctx.fill()
    m = 22*k; rrect(ctx, 4*k+m, 4*k+m, 248*k-2*m, 248*k-2*m, 36*k); ctx.set_source_rgb(*YELLOW); ctx.fill()
    ctx.select_font_face("Open Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    letter(ctx, "й", 128-YOY_EYES_DX, YOY_EYES_Y, YOY_FONT, YOY_LW, k)
    letter(ctx, "й", 128+YOY_EYES_DX, YOY_EYES_Y, YOY_FONT, YOY_LW, k)
    m_ = YOY_MOUTH
    connector(ctx, k, 128, m_["cy"], m_["L"], m_["H"], rot=m_["rot"])
    return to_img(surf, S)


def icon_oops(S):
    """«oops» одним рядком. «o», «o», «p» — роз'єми на ребрі («p» ще має хвостик), «s» — лінія тієї ж висоти.
    Спершу темний контур усіх літер, потім біле: сусідні контури зливаються, і слово читається навіть дрібним."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S); ctx = cairo.Context(surf); k = S/256
    rrect(ctx, 4*k, 4*k, 248*k, 248*k, 52*k); ctx.set_source_rgb(*BLUE); ctx.fill()
    m = 22*k; rrect(ctx, 4*k+m, 4*k+m, 248*k-2*m, 248*k-2*m, 36*k); ctx.set_source_rgb(*YELLOW); ctx.fill()
    ctx.scale(k, k); ctx.set_line_cap(cairo.LINE_CAP_ROUND); ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    cy, L, H = OOPS["cy"], OOPS["L"], OOPS["H"]
    O = H*0.14; W = H-2*O; TW = H*0.225                      # ті самі пропорції, що в connector()
    o1, o2, p, s = [128+(i-1.5)*OOPS["step"] for i in range(4)]

    def line(x, y0, y1, width):
        ctx.new_path(); ctx.move_to(x, y0); ctx.line_to(x, y1); ctx.set_line_width(width); ctx.stroke()

    def shapes(extra):
        for x in (o1, o2, p):
            line(x, cy-(L-H)/2, cy+(L-H)/2, W+extra)
        stem = (W-TW)/2*1.12
        line(p-W/2+stem/2, cy, cy+L/2-O+OOPS["tail"]-stem/2, stem+extra)
        lw = OOPS["s_lw"]; r = (W-lw)/2; h = (L-2*O-lw)/2; a = h*0.30
        ctx.new_path(); ctx.move_to(s+r, cy-h+r*1.15)
        ctx.arc_negative(s, cy-h+r, r, 0, -math.pi)
        ctx.curve_to(s-r, cy-a*0.35, s-r*0.2, cy-a*0.12, s, cy)
        ctx.curve_to(s+r*0.2, cy+a*0.12, s+r, cy+a*0.35, s+r, cy+h-r)
        ctx.arc(s, cy+h-r, r, 0, math.pi); ctx.line_to(s-r, cy+h-r*1.15)
        ctx.set_line_width(lw+extra); ctx.stroke()

    ctx.set_source_rgb(*NAVY); shapes(2*O)
    ctx.set_source_rgb(*WHITE); shapes(0)
    ctx.set_source_rgb(*NAVY)
    t = (0.59*L-TW)/2
    for x in (o1, o2, p):
        line(x, cy-t, cy+t, TW)
    return to_img(surf, S)


def save_ico(fn, render):
    imgs = [render(s) for s in SIZES]
    imgs[-1].save(fn, sizes=[(s, s) for s in SIZES], append_images=imgs[:-1])


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    for name in STATES:
        save_ico(os.path.join(out, name + ".ico"), lambda S: icon_state(name, S))
    icon_state("usbpeek", 256).save(os.path.join(out, "usbpeek.png"))
    save_ico(os.path.join(out, "yoy.ico"), icon_yoy)
    save_ico(os.path.join(out, "oops.ico"), icon_oops)
    print("ok ->", out)
