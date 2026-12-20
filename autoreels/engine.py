"""한백대리점 부산대점 릴스 제작 엔진 v1
사용법:
  python3 engine.py render spec.json out.mp4      # 영상 + 같은 이름의 .srt, _script.txt
  python3 engine.py stills spec.json outdir t1 t2 # 지정 시점 정지화면 PNG
기획서(spec.json) 형식은 README.md 참고.
"""
import json, math, os, subprocess, sys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
SAFE_TOP, SAFE_BOTTOM, SAFE_X = 200, 1540, 90   # 인스타 UI에 가리지 않는 영역
XF = 0.25                                       # 장면 전환(크로스페이드) 초
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-{}.ttc'
_fc = {}
def F(w, s):
    k = (w, s)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FONT.format(w), s, index=1)
    return _fc[k]

# 확인된 매장 정보 (출처: tworldfriends.co.kr/D237650051/about, 대표 지시 2026-12-20)
STORE = {
    'name': 'SK텔레콤 한백대리점 부산대점',
    'short': '한백 부산대점',
    'address': '부산 금정구 금정로 70',
    'directions': '부산대 부산은행 사거리 · 부산은행 대각선 맞은편',
    'hours': '매일 10:00–20:00',
    'phone': '010-9861-8289',
    'account': '@100_1812',
}

# 템플릿 10종: 색·서체·연출 방식
TEMPLATES = {
    'premium':   dict(label='프리미엄 제품 광고',      bg=(8, 8, 10),    bg2=(28, 28, 34),  acc=(214, 190, 140), fg=(245, 245, 245), mute=(150, 150, 158), head='Black', motion='slow'),
    'unpacked':  dict(label='신제품 공개·언팩',        bg=(6, 10, 30),   bg2=(30, 40, 90),  acc=(120, 170, 255), fg=(255, 255, 255), mute=(150, 165, 200), head='Black', motion='reveal'),
    'camera':    dict(label='카메라 기능 소개',        bg=(12, 12, 12),  bg2=(40, 40, 40),  acc=(255, 214, 10),  fg=(255, 255, 255), mute=(170, 170, 170), head='Black', motion='zoom'),
    'compare':   dict(label='아이폰 vs 갤럭시 비교',   bg=(245, 246, 248), bg2=(226, 230, 236), acc=(30, 90, 255), fg=(20, 24, 32), mute=(100, 108, 120), head='Black', motion='slide', acc2=(255, 90, 60)),
    'design':    dict(label='색상·디자인 소개',        bg=(242, 238, 232), bg2=(225, 218, 208), acc=(150, 110, 70), fg=(30, 28, 26), mute=(120, 112, 104), head='Bold', motion='slow'),
    'checklist': dict(label='구매 전 체크리스트',      bg=(14, 26, 43),  bg2=(22, 40, 64),  acc=(255, 107, 44),  fg=(255, 255, 255), mute=(160, 178, 200), head='Black', motion='pop'),
    'bill':      dict(label='통신비·가족결합 안내',    bg=(236, 247, 241), bg2=(210, 236, 222), acc=(0, 150, 90), fg=(18, 40, 30), mute=(90, 120, 105), head='Black', motion='pop'),
    'review':    dict(label='실제 고객 리뷰',          bg=(250, 244, 236), bg2=(240, 228, 212), acc=(230, 110, 40), fg=(40, 30, 22), mute=(130, 115, 100), head='Bold', motion='slow'),
    'store':     dict(label='매장 소개·방문 유도',     bg=(232, 0, 40),  bg2=(190, 0, 32),  acc=(255, 255, 255), fg=(255, 255, 255), mute=(255, 205, 210), head='Black', motion='pop', ink=(232, 0, 40)),
    'home':      dict(label='인터넷·TV 결합 안내',     bg=(10, 30, 70),  bg2=(20, 55, 120), acc=(80, 220, 255),  fg=(255, 255, 255), mute=(160, 190, 230), head='Black', motion='slide'),
}

def ease(x):
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3

def appear(t, start, d=0.45):
    a = ease((t - start) / d); return a, (1 - a) * 60

def rgba(c, a): return tuple(c[:3]) + (int(255 * max(0, min(1, a))),)

def wrap(d, s, font, maxw):
    out = []
    for para in s.split('\n'):
        line = ''
        for word in para.split(' '):
            trial = (line + ' ' + word).strip()
            if d.textlength(trial, font=font) <= maxw or not line:
                line = trial
            else:
                out.append(line); line = word
        out.append(line)
    return out

def text(d, y, s, font, fill, a=1.0, dy=0, maxw=W - 2 * SAFE_X, align='c', x=None, lh=1.32):
    if a <= 0 or not s: return y
    lines = wrap(d, s, font, maxw)
    step = font.size * lh
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font)
        xx = (W - w) / 2 if align == 'c' else (x if x is not None else SAFE_X)
        d.text((xx, y + i * step + dy), ln, font=font, fill=rgba(fill, a))
    return y + len(lines) * step

def chip(d, cx, y, s, font, bg, fg, a, pad=34):
    if a <= 0: return
    w = d.textlength(s, font=font); h = font.size + 36
    d.rounded_rectangle((cx - w / 2 - pad, y, cx + w / 2 + pad, y + h), radius=h / 2, fill=rgba(bg, a))
    d.text((cx - w / 2, y + 14), s, font=font, fill=rgba(fg, a))

def tag(d, th, a):
    chip(d, W / 2, SAFE_TOP + 10, STORE['short'] + ' · ' + STORE['account'], F('Bold', 36), th['bg2'], th['mute'], a)

# ---------- 이미지(실제 제품·매장 사진) ----------
_imgc = {}
def load_img(path):
    if path not in _imgc:
        im = cv2.imread(path, cv2.IMREAD_COLOR)
        if im is None: raise FileNotFoundError(path)
        _imgc[path] = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
    return _imgc[path]

def kenburns(path, box, prog, zoom=(1.0, 1.08), pan=(0, 0)):
    """box 영역을 사진으로 꽉 채우고 천천히 확대·이동 (사진 내용은 변형하지 않음)"""
    src = load_img(path)
    bw, bh = int(box[2] - box[0]), int(box[3] - box[1])
    sh, sw = src.shape[:2]
    z = zoom[0] + (zoom[1] - zoom[0]) * prog
    scale = max(bw / sw, bh / sh) * z
    nw, nh = int(sw * scale) + 1, int(sh * scale) + 1
    big = cv2.resize(src, (nw, nh), interpolation=cv2.INTER_AREA)
    ox = int((nw - bw) / 2 + pan[0] * prog * (nw - bw) / 2)
    oy = int((nh - bh) / 2 + pan[1] * prog * (nh - bh) / 2)
    ox = max(0, min(nw - bw, ox)); oy = max(0, min(nh - bh, oy))
    return Image.fromarray(big[oy:oy + bh, ox:ox + bw])

# ---------- 장면 종류 ----------
def sc_hook(L, d, t, s, th):
    tag(d, th, ease(t / 0.3))
    a, dy = appear(t, 0.0, 0.35)
    y = text(d, 420, s.get('line1', ''), F(th['head'], s.get('size', 104)), th['fg'], a, dy)
    y = text(d, y + 10, s.get('line2', ''), F(th['head'], s.get('size', 104)), th['acc'], a, dy)
    if s.get('image'):
        a2, _ = appear(t, 0.2)
        box = (SAFE_X, int(y + 60), W - SAFE_X, int(y + 60 + 520))
        L.paste(kenburns(s['image'], box, t / s['dur']), box[:2])
    if s.get('icon') == 'pin' and not s.get('image'):
        ai, dyi = appear(t, 0.3, 0.5)
        cx, cy = W / 2, 1010 + dyi
        d.ellipse((cx - 130, cy - 230, cx + 130, cy + 30), fill=rgba(th['fg'], ai))
        d.polygon([(cx - 112, cy - 40), (cx + 112, cy - 40), (cx, cy + 150)], fill=rgba(th['fg'], ai))
        d.ellipse((cx - 55, cy - 155, cx + 55, cy - 45), fill=rgba(th.get('ink', th['bg']), ai))
        d.ellipse((cx - 150, cy + 165, cx + 150, cy + 205), fill=rgba(th['bg2'], ai))
    if s.get('icon') == 'battery' and not s.get('image'):
        ai, _ = appear(t, 0.2, 0.4)
        lvl = s.get('level', 80) * ease(t / 1.1)
        blink = 1.0 if t < 1.1 else (0.55 + 0.45 * math.cos((t - 1.1) * 7))
        cx, cy, bw, bh = W / 2 - 16, 960, 520, 250
        x0, y0 = cx - bw / 2, cy - bh / 2
        d.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=40, outline=rgba(th['fg'], ai), width=14)
        d.rounded_rectangle((x0 + bw + 8, cy - 50, x0 + bw + 40, cy + 50), radius=12, fill=rgba(th['fg'], ai))
        fw = (bw - 52) * lvl / 100
        if fw > 4:
            d.rounded_rectangle((x0 + 26, y0 + 26, x0 + 26 + fw, y0 + bh - 26), radius=20, fill=rgba((64, 214, 120), ai * blink))
        f = F('Black', 110); lab = f'{int(round(lvl))}%'; w = d.textlength(lab, font=f)
        d.text((cx - w / 2, cy - 82), lab, font=f, fill=rgba(th['fg'], ai), stroke_width=6, stroke_fill=rgba(th['bg'], ai))
    a2, dy2 = appear(t, 1.0)
    text(d, 1260, s.get('sub', s.get('caption', '')), F('Bold', 60), th['fg'], a2, dy2)

def sc_steps(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    chip(d, W / 2, 320 + dy, s.get('badge', ''), F('Black', 46), th['acc'], th.get('ink', th['bg']), a)
    y = text(d, 440, s.get('title', ''), F(th['head'], 86 if len(s.get('title', '')) > 8 else 96), th['fg'], a, dy)
    a2, dy2 = appear(t, 0.3)
    y = text(d, y + 40, s.get('body', ''), F('Bold', 58), th['fg'], a2, dy2)
    if s.get('path'):
        a3, dy3 = appear(t, 0.9)
        chip(d, W / 2, y + 70 + dy3, s['path'], F('Bold', 50), th['bg2'], th['fg'], a3)
    a4, dy4 = appear(t, 1.4)
    text(d, 1330, s.get('point', ''), F('Black', 58), th['acc'], a4, dy4)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a4)

def sc_checklist(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    y = text(d, 330, s.get('title', ''), F(th['head'], 88), th['fg'], a, dy)
    y += 50
    for i, item in enumerate(s.get('items', [])):
        ai, dyi = appear(t, 0.4 + i * 0.45)
        if ai <= 0: continue
        box = (SAFE_X, y + dyi, W - SAFE_X, y + 170 + dyi)
        d.rounded_rectangle(box, radius=36, fill=rgba(th['bg2'], ai))
        cx, cy = SAFE_X + 80, y + 85 + dyi
        d.ellipse((cx - 40, cy - 40, cx + 40, cy + 40), fill=rgba(th['acc'], ai))
        d.line([(cx - 18, cy), (cx - 4, cy + 15), (cx + 20, cy - 14)], fill=rgba(th.get('ink', th['bg']), ai), width=9)
        text(d, y + 32 + dyi, item, F('Bold', 50), th['fg'], ai, maxw=W - 2 * SAFE_X - 190, align='l', x=SAFE_X + 160)
        y += 200
    a2, _ = appear(t, 0.6 + len(s.get('items', [])) * 0.45)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a2)

def sc_compare(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    text(d, 320, s.get('title', ''), F(th['head'], 80), th['fg'], a, dy)
    cols = [(s.get('left', ''), th['acc']), (s.get('right', ''), th.get('acc2', th['acc']))]
    cw = (W - 2 * SAFE_X - 30) / 2
    for i, (name, col) in enumerate(cols):
        x0 = SAFE_X + i * (cw + 30)
        ai, _ = appear(t, 0.2 + 0.15 * i)
        d.rounded_rectangle((x0, 470, x0 + cw, 590), radius=30, fill=rgba(col, ai))
        f = F('Black', 52); w = d.textlength(name, font=f)
        d.text((x0 + (cw - w) / 2, 498), name, font=f, fill=rgba((255, 255, 255), ai))
    y = 630
    for r, row in enumerate(s.get('rows', [])):
        ar, dyr = appear(t, 0.6 + r * 0.4)
        text(d, y + dyr, row[0], F('Bold', 38), th['mute'], ar)
        for i in range(2):
            x0 = SAFE_X + i * (cw + 30)
            d.rounded_rectangle((x0, y + 60 + dyr, x0 + cw, y + 190 + dyr), radius=26, fill=rgba(th['bg2'], ar))
            text(d, y + 85 + dyr, row[1 + i], F('Bold', 44), th['fg'], ar, maxw=cw - 40, align='l', x=x0 + 30, lh=1.2)
        y += 230
    a2, _ = appear(t, 0.8 + len(s.get('rows', [])) * 0.4)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a2)

def sc_quote(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.4)
    d.text((SAFE_X, 330 + dy), '“', font=F('Black', 220), fill=rgba(th['acc'], a))
    y = text(d, 560, s.get('quote', ''), F(th['head'], 78), th['fg'], a, dy)
    if s.get('image'):
        a2, _ = appear(t, 0.5)
        box = (SAFE_X + 60, int(y + 50), W - SAFE_X - 60, int(y + 50 + 480))
        im = kenburns(s['image'], box, t / s['dur'], zoom=(1.0, 1.04))
        L.paste(im, box[:2])
    a3, dy3 = appear(t, 1.0)
    text(d, 1400, s.get('source', ''), F('Regular', 36), th['mute'], a3, dy3)

def sc_product(L, d, t, s, th):
    tag(d, th, ease(t / 0.4))
    prog = t / s['dur']
    if s.get('image'):
        box = (0, 330, W, 1250)
        im = kenburns(s['image'], box, prog, zoom=s.get('zoom', (1.0, 1.12)), pan=s.get('pan', (0, 0)))
        a, _ = appear(t, 0.0, 0.6)
        if a < 1: im = Image.blend(Image.new('RGB', im.size, th['bg']), im, a)
        L.paste(im, box[:2])
    else:  # 사진 없을 때: 빛 번짐 배경 위 타이포그래피
        r = 380 + 60 * math.sin(t * 1.5)
        d.ellipse((W / 2 - r, 790 - r, W / 2 + r, 790 + r), fill=rgba(th['bg2'], 0.9))
    a, dy = appear(t, 0.3, 0.6)
    text(d, 1290, s.get('name', ''), F(th['head'], 92), th['fg'], a, dy)
    a2, dy2 = appear(t, 0.9, 0.6)
    text(d, 1420, s.get('line', ''), F('Bold', 50), th['acc'], a2, dy2)

def sc_stat(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    text(d, 380, s.get('title', ''), F('Bold', 60), th['mute'], a, dy)
    k = ease((t - 0.2) / 1.0)
    val = s.get('value', '')
    try:
        num = float(val); shown = f"{num * k:.{s.get('decimals', 0)}f}"
    except ValueError:
        shown = val
    text(d, 560, shown + s.get('unit', ''), F('Black', 230), th['acc'], ease(t / 0.3))
    a2, dy2 = appear(t, 1.0)
    text(d, 940, s.get('body', ''), F('Bold', 58), th['fg'], a2, dy2)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a2)

def sc_swatches(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    text(d, 330, s.get('title', ''), F(th['head'], 86), th['fg'], a, dy)
    cols = s.get('colors', [])
    n = max(1, len(cols)); gap = 40
    cw = (W - 2 * SAFE_X - gap * (n - 1)) / n
    for i, c in enumerate(cols):
        ai, dyi = appear(t, 0.3 + 0.25 * i)
        x0 = SAFE_X + i * (cw + gap)
        rgb = tuple(int(c['hex'].lstrip('#')[j:j + 2], 16) for j in (0, 2, 4))
        d.rounded_rectangle((x0, 560 + dyi, x0 + cw, 1060 + dyi), radius=40, fill=rgba(rgb, ai), outline=rgba(th['mute'], ai * 0.5), width=3)
        text(d, 1100 + dyi, c['name'], F('Bold', 42), th['fg'], ai, maxw=cw, align='l', x=x0)
    a2, _ = appear(t, 0.5 + 0.25 * n)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a2)

def sc_reveal(L, d, t, s, th):
    tag(d, th, 1)
    n = s.get('count', 3)
    seg = 0.6
    if t < n * seg:
        k = int(t / seg); f = (t % seg) / seg
        num = str(n - k)
        size = int(380 * (1.2 - 0.2 * ease(f)))
        text(d, 960 - size * 0.66, num, F('Black', size), th['acc'], 1 - f * 0.6)
    else:
        tt = t - n * seg
        a, dy = appear(tt, 0.0, 0.5)
        text(d, 700, s.get('title', ''), F('Black', 110), th['fg'], a, dy)
        a2, dy2 = appear(tt, 0.4)
        text(d, 900, s.get('body', ''), F('Bold', 56), th['acc'], a2, dy2)

def sc_location(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    text(d, 320, s.get('title', '찾아오는 길'), F(th['head'], 92), th['fg'], a, dy)
    # 단순화한 경로 표시 (실제 지도 아님)
    pts = [(220, 1100), (220, 760), (620, 760), (860, 600)]
    k = ease((t - 0.4) / 1.6)
    total = sum(math.dist(pts[i], pts[i + 1]) for i in range(3)); run = total * k
    for i in range(3):
        seg = math.dist(pts[i], pts[i + 1])
        if run <= 0: break
        f = min(1, run / seg)
        p2 = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
        d.line([pts[i], p2], fill=rgba(th['acc'], a), width=16)
        run -= seg
    for j, lab in enumerate(s.get('stops', [])):
        aj, _ = appear(t, 0.4 + j * 0.5)
        last = j == len(s['stops']) - 1
        p = pts[3] if last else (pts[0] if j == 0 else pts[2])
        r = 40 if last else 26
        d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=rgba(th['acc'] if last else th['fg'], aj), outline=rgba(th['bg'], aj), width=6)
        f = F('Bold', 44)
        w = d.textlength(lab, font=f)
        tx = min(W - SAFE_X - w - 20, max(SAFE_X, p[0] - w / 2)); ty = p[1] + (50 if j == 0 else -110)
        d.rounded_rectangle((tx - 20, ty - 10, tx + w + 20, ty + 64), radius=20, fill=rgba(th['bg2'], aj))
        d.text((tx, ty), lab, font=f, fill=rgba(th['fg'], aj))
    a2, dy2 = appear(t, 1.8)
    text(d, 1300, s.get('body', ''), F('Bold', 50), th['fg'], a2, dy2)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a2)

def sc_cta(L, d, t, s, th):
    tag(d, th, 1)
    a, dy = appear(t, 0.0, 0.35)
    y = text(d, 360, s.get('line1', ''), F(th['head'], 92), th['fg'], a, dy)
    text(d, y + 10, s.get('line2', ''), F(th['head'], 104), th['acc'], a, dy)
    a2, dy2 = appear(t, 0.6)
    text(d, 720, s.get('body', ''), F('Bold', 52), th['fg'], a2, dy2)
    a3, dy3 = appear(t, 1.0)
    x0, y0, x1, y1 = SAFE_X, 930 + dy3, W - SAFE_X, 1380 + dy3
    d.rounded_rectangle((x0, y0, x1, y1), radius=40, fill=rgba(th['bg2'], a3), outline=rgba(th['acc'], a3), width=4)
    text(d, y0 + 45, STORE['name'], F('Black', 50), th['fg'], a3)
    text(d, y0 + 130, STORE['directions'], F('Bold', 40), th['mute'], a3)
    text(d, y0 + 195, STORE['address'] + ' · ' + STORE['hours'], F('Bold', 40), th['mute'], a3)
    text(d, y0 + 280, '상담 ' + STORE['phone'], F('Black', 66), th['acc'], a3)
    text(d, 1480, s.get('note', ''), F('Regular', 34), th['mute'], a3)

SCENES = dict(hook=sc_hook, steps=sc_steps, checklist=sc_checklist, compare=sc_compare, quote=sc_quote,
              product=sc_product, stat=sc_stat, swatches=sc_swatches, reveal=sc_reveal, location=sc_location, cta=sc_cta)

# ---------- 렌더링 ----------
def make_base(th):
    g = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    b1, b2 = np.array(th['bg'], np.float32), np.array(th['bg2'], np.float32)
    col = b1 + (b2 - b1) * (g * 0.35)
    arr = np.repeat(col[:, None, :], W, axis=1).astype(np.uint8)
    im = Image.fromarray(arr, 'RGB')
    ImageDraw.Draw(im).ellipse((W - 420, -260, W + 260, 420), fill=th['bg2'])
    return im.convert('RGBA')

def timeline(spec):
    t, out = 0.0, []
    for s in spec['scenes']:
        out.append((t, t + s['dur'], s)); t += s['dur']
    return out, t

def frame(spec, base, th, tl, t):
    img = base.copy()
    for i, (s0, s1, sc) in enumerate(tl):
        if s0 <= t < s1:
            lay = Image.new('RGBA', (W, H), (0, 0, 0, 0))
            SCENES[sc['type']](lay, ImageDraw.Draw(lay), t - s0, sc, th)
            if i + 1 < len(tl) and t > s1 - XF:
                k = (s1 - t) / XF
                lay.putalpha(lay.getchannel('A').point(lambda v: int(v * k)))
            img.alpha_composite(lay)
    return img.convert('RGB')

def srt_time(x):
    ms = int(round(x * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def write_side_files(spec, tl, out):
    stem = os.path.splitext(out)[0]
    with open(stem + '.srt', 'w', encoding='utf-8') as f:
        n = 0
        for s0, s1, sc in tl:
            if sc.get('say'):
                n += 1; f.write(f"{n}\n{srt_time(s0 + 0.1)} --> {srt_time(s1 - 0.1)}\n{sc['say']}\n\n")
    with open(stem + '_script.txt', 'w', encoding='utf-8') as f:
        f.write(f"[나레이션 대본] {spec.get('title', '')}\n\n")
        for s0, s1, sc in tl:
            if sc.get('say'):
                f.write(f"{s0:4.1f}~{s1:4.1f}초  {sc['say']}\n")

def render(spec, out, audio=None):
    th = TEMPLATES[spec['template']]
    tl, dur = timeline(spec)
    base = make_base(th)
    tmp = out[:-4] + '.part.mp4'
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-']
    cmd += (['-i', audio] if audio else ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=stereo'])
    cmd += ['-t', f'{dur:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', tmp]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(round(dur * FPS))):
        p.stdin.write(frame(spec, base, th, tl, i / FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0: raise RuntimeError('ffmpeg 실패')
    os.replace(tmp, out)
    write_side_files(spec, tl, out)
    return check(out, dur)

def check(path, expect):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height,r_frame_rate:format=duration',
                        '-of', 'json', path], capture_output=True, text=True)
    info = json.loads(r.stdout)
    v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
    a = [s for s in info['streams'] if s['codec_type'] == 'audio']
    ok = (v['codec_name'] == 'h264' and v['width'] == W and v['height'] == H and abs(float(info['format']['duration']) - expect) < 0.3 and a)
    return {'ok': bool(ok), 'video': f"{v['codec_name']} {v['width']}x{v['height']} {v['r_frame_rate']}",
            'audio': a[0]['codec_name'] if a else None, 'duration': round(float(info['format']['duration']), 2)}

def stills(spec, outdir, times):
    th = TEMPLATES[spec['template']]; tl, _ = timeline(spec); base = make_base(th)
    os.makedirs(outdir, exist_ok=True); paths = []
    for t in times:
        p = os.path.join(outdir, f"{spec['template']}_{t:05.2f}.png"); frame(spec, base, th, tl, t).save(p); paths.append(p)
    return paths

if __name__ == '__main__':
    mode, sp = sys.argv[1], json.load(open(sys.argv[2], encoding='utf-8'))
    if mode == 'render':
        print(json.dumps(render(sp, sys.argv[3], sp.get('audio')), ensure_ascii=False))
    else:
        print(stills(sp, sys.argv[3], [float(x) for x in sys.argv[4:]]))
