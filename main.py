# -*- coding: utf-8 -*-
"""
Крестики-нолики · неоновая дуэль
Python 3.10+ / Kivy 2.3.0 → Android APK (buildozer)
"""
import math
import os
import random
import struct
import wave

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.window import Window
from kivy.graphics import (Color, Ellipse, Line, PopMatrix, PushMatrix,
                           Rectangle, Rotate, RoundedRectangle, Scale,
                           Translate)
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.properties import (BooleanProperty, ListProperty, NumericProperty,
                             StringProperty)
from kivy.storage.jsonstore import JsonStore
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.utils import platform


# ---------------------------------------------------------------- палитра
def hx(code, a=1.0):
    code = code.lstrip('#')
    return (int(code[0:2], 16) / 255.0,
            int(code[2:4], 16) / 255.0,
            int(code[4:6], 16) / 255.0, a)


PAL = {
    'x':      hx('00E5FF'),   # электрический циан — крестики
    'o':      hx('FF3D8A'),   # неоновая маджента — нолики
    'amber':  hx('FFC24B'),   # ничьи / средний уровень
    'green':  hx('3DDC97'),   # лёгкий уровень
    'violet': hx('7C5CFF'),   # рамки, свечение
    'blue':   hx('4D9FFF'),
    'text':   hx('F4F1FF'),
    'muted':  hx('A79FD0'),
    'danger': hx('FF5252'),
    'tile':   hx('1B1444', 0.92),
    'panel':  hx('140F35', 0.90),
    'line':   hx('6C5CE7', 0.35),
}


def css(rgba):
    return '%02X%02X%02X' % tuple(int(c * 255) for c in rgba[:3])


def fit(lbl, halign='center'):
    lbl.halign = halign
    lbl.valign = 'middle'
    lbl.bind(size=lambda inst, val: setattr(inst, 'text_size', val))


def grad_tex(c0, c1, w=256):
    buf = bytearray()
    for i in range(w):
        t = i / (w - 1)
        buf += bytes(int((c0[j] + (c1[j] - c0[j]) * t) * 255)
                     for j in range(3)) + b'\xff'
    tex = Texture.create(size=(w, 1), colorfmt='rgba')
    tex.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
    return tex


# ---------------------------------------------------------------- логика
LINES = ((0, 1, 2), (3, 4, 5), (6, 7, 8),
         (0, 3, 6), (1, 4, 7), (2, 5, 8),
         (0, 4, 8), (2, 4, 6))


def outcome(b):
    for ln in LINES:
        a, c, d = ln
        if b[a] and b[a] == b[c] == b[d]:
            return b[a], ln
    if all(b):
        return 'D', None
    return None, None


def easy_move(board, me='O'):
    empty = [i for i in range(9) if not board[i]]
    if random.random() < 0.4:
        for i in empty:
            b = board[:]
            b[i] = me
            if outcome(b)[0] == me:
                return i
    return random.choice(empty)


def medium_move(board, me='O'):
    opp = 'X' if me == 'O' else 'O'
    empty = [i for i in range(9) if not board[i]]
    for target in (me, opp):                      # выиграть / заблокировать
        for i in empty:
            b = board[:]
            b[i] = target
            if outcome(b)[0] == target:
                return i
    if not board[4]:
        return 4
    corners = [i for i in (0, 2, 6, 8) if not board[i]]
    if corners:
        return random.choice(corners)
    return random.choice(empty)


def best_move(board, me='O'):
    """Minimax с альфа-бета отсечением — не проигрывает никогда."""
    opp = 'X' if me == 'O' else 'O'
    b = board[:]

    def search(turn, depth, alpha, beta):
        w, _ = outcome(b)
        if w == me:
            return 10 - depth
        if w == opp:
            return depth - 10
        if w == 'D':
            return 0
        if turn == me:
            best = -99
            for i in range(9):
                if b[i]:
                    continue
                b[i] = turn
                v = search(opp, depth + 1, alpha, beta)
                b[i] = ''
                if v > best:
                    best = v
                if best > alpha:
                    alpha = best
                if beta <= alpha:
                    break
            return best
        best = 99
        for i in range(9):
            if b[i]:
                continue
            b[i] = turn
            v = search(me, depth + 1, alpha, beta)
            b[i] = ''
            if v < best:
                best = v
            if best < beta:
                beta = best
            if beta <= alpha:
                break
        return best

    moves, best = [], -99
    for i in range(9):
        if b[i]:
            continue
        b[i] = me
        v = search(opp, 1, -99, 99)
        b[i] = ''
        if v > best:
            best, moves = v, [i]
        elif v == best:
            moves.append(i)
    return random.choice(moves) if moves else None


# ---------------------------------------------------------------- звук
SOUND_DEFS = {
    'click':   [(880, .04, .35)],
    'place_x': [(740, .07, .50), (988, .06, .38)],
    'place_o': [(523, .07, .50), (392, .07, .38)],
    'win':     [(523, .10, .50), (659, .10, .50), (784, .12, .55), (1046, .20, .50)],
    'lose':    [(392, .12, .50), (311, .12, .50), (233, .22, .50)],
    'draw':    [(494, .09, .42), (370, .18, .42)],
}


def synth(path, notes, sr=22050):
    frames = bytearray()
    for freq, dur, vol in notes:
        n = int(sr * dur)
        for i in range(n):
            t = i / sr
            env = min(1.0, t / 0.006) * math.exp(-3.2 * t / dur)
            s = math.sin(2 * math.pi * freq * t) + 0.35 * math.sin(4 * math.pi * freq * t)
            v = int(max(-1.0, min(1.0, s * env * vol)) * 26000)
            frames += struct.pack('<h', v)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


# ---------------------------------------------------------------- фон
class Backdrop(Widget):
    """Градиентное небо + дрейфующие цветные сферы."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self._tex = self._make_tex()
        self._specs = [
            (0.18, 0.86, 0.52, PAL['violet'], 0.10, 0.21, 0.0),
            (0.86, 0.62, 0.46, PAL['x'],      0.06, 0.16, 2.1),
            (0.55, 0.16, 0.55, PAL['o'],      0.06, 0.13, 4.2),
        ]
        self._orbs = []
        self._t = random.uniform(0, 100)
        self.bind(pos=self._rebuild, size=self._rebuild)
        Clock.schedule_interval(self._tick, 1 / 30.)

    def _make_tex(self):
        stops = [(0.0, '0A0722'), (0.55, '171040'), (1.0, '2B155E')]
        h = 256
        buf = bytearray()
        for i in range(h):
            t = i / (h - 1)
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t0 <= t <= t1:
                    k = (t - t0) / (t1 - t0) if t1 > t0 else 0
                    a, b = hx(c0), hx(c1)
                    buf += bytes(int((a[j] + (b[j] - a[j]) * k) * 255)
                                 for j in range(3)) + b'\xff'
                    break
        tex = Texture.create(size=(1, h), colorfmt='rgba')
        tex.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
        return tex

    def _rebuild(self, *a):
        c = self.canvas
        c.clear()
        self._orbs = []
        with c:
            Color(1, 1, 1, 1)
            Rectangle(texture=self._tex, pos=self.pos, size=self.size)
            for fx, fy, fr, col, alpha, spd, ph in self._specs:
                Color(col[0], col[1], col[2], alpha)
                r = self.width * fr
                e = Ellipse(pos=(self.x + self.width * fx - r,
                                 self.y + self.height * fy - r),
                            size=(r * 2, r * 2))
                self._orbs.append((e, fx, fy, fr, spd, ph))
        self._place_orbs()

    def _place_orbs(self):
        for e, fx, fy, fr, spd, ph in self._orbs:
            r = self.width * fr
            ox = math.sin(self._t * spd + ph) * self.width * 0.06
            oy = math.cos(self._t * spd * 0.8 + ph) * self.height * 0.04
            e.pos = (self.x + self.width * fx - r + ox,
                     self.y + self.height * fy - r + oy)
            e.size = (r * 2, r * 2)

    def _tick(self, dt):
        self._t += dt
        if self._orbs:
            self._place_orbs()


# ---------------------------------------------------------------- клетка
class CellView(Widget):
    mark = StringProperty('')
    appear = NumericProperty(0.0)
    flash = NumericProperty(0.0)
    glow = NumericProperty(0.0)
    glow_color = ListProperty(list(PAL['x']))

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._redraw, size=self._redraw, mark=self._redraw,
                  appear=self._redraw, flash=self._redraw, glow=self._redraw,
                  glow_color=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas
        c.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        if w <= 1:
            return
        r = dp(14)
        lw = max(dp(4.0), w * 0.085)
        with c:
            Color(*PAL['tile'])
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[r])
            if self.flash > 0.01:
                col = self.glow_color if self.mark else PAL['violet']
                Color(col[0], col[1], col[2], 0.22 * self.flash)
                RoundedRectangle(pos=(x, y), size=(w, h), radius=[r])
            if self.glow > 0.01:
                gc = self.glow_color
                Color(gc[0], gc[1], gc[2], 0.14 * self.glow)
                RoundedRectangle(pos=(x, y), size=(w, h), radius=[r])
                Color(gc[0], gc[1], gc[2], 0.65 * self.glow)
                Line(rounded_rectangle=(x + 1, y + 1, w - 2, h - 2, r),
                     width=dp(1.4))
            Color(*PAL['line'])
            Line(rounded_rectangle=(x + .5, y + .5, w - 1, h - 1, r), width=1.0)
            if self.mark:
                p = max(0.0, min(1.0, self.appear))
                sc = 0.72 + 0.28 * self.appear
                cx, cy = x + w / 2, y + h / 2
                col = PAL['x'] if self.mark == 'X' else PAL['o']
                PushMatrix()
                Translate(cx, cy, 0)
                Scale(sc, sc, 1)
                Translate(-cx, -cy, 0)
                if self.mark == 'X':
                    ins = w * 0.26
                    t1 = min(1.0, p * 2.0)
                    t2 = max(0.0, min(1.0, p * 2.0 - 1.0))
                    segs = (((x + ins, y + ins), (x + w - ins, y + h - ins), t1),
                            ((x + ins, y + h - ins), (x + w - ins, y + ins), t2))
                    for (ax, ay), (bx, by), t in segs:
                        if t <= 0.02:
                            continue
                        ex, ey = ax + (bx - ax) * t, ay + (by - ay) * t
                        Color(col[0], col[1], col[2], 0.22)
                        Line(points=[ax, ay, ex, ey], width=lw * 1.9, cap='round')
                        Color(*col)
                        Line(points=[ax, ay, ex, ey], width=lw, cap='round')
                else:
                    ang = 360.0 * p
                    if ang > 2:
                        rr = w * 0.27
                        Color(col[0], col[1], col[2], 0.22)
                        Line(circle=(cx, cy, rr, 90, 90 + ang),
                             width=lw * 1.9, cap='round')
                        Color(*col)
                        Line(circle=(cx, cy, rr, 90, 90 + ang),
                             width=lw, cap='round')
                PopMatrix()


# ---------------------------------------------------------------- поле
class Board(Widget):
    win_progress = NumericProperty(0.0)
    win_line = ListProperty([])
    win_color = ListProperty(list(PAL['x']))
    shake = NumericProperty(0.0)

    def __init__(self, on_tap=None, **kw):
        super().__init__(**kw)
        self.on_tap = on_tap
        self._gen = 0
        self._translate = None
        self.cells = [CellView() for _ in range(9)]
        for cv in self.cells:
            self.add_widget(cv)
        self.bind(pos=self._rebuild_all, size=self._rebuild_all,
                  win_progress=self._redraw_after, win_line=self._redraw_after,
                  win_color=self._redraw_after, shake=self._apply_shake)
        Clock.schedule_once(lambda dt: self._rebuild_all(), 0)

    def _rebuild_all(self, *a):
        gap = max(dp(7), self.width * 0.028)
        cw = (self.width - 2 * gap) / 3.0
        ch = (self.height - 2 * gap) / 3.0
        for i, cv in enumerate(self.cells):
            row, col = divmod(i, 3)
            cv.size = (cw, ch)
            cv.pos = (self.x + col * (cw + gap),
                      self.y + (2 - row) * (ch + gap))
        b = self.canvas.before
        b.clear()
        with b:
            PushMatrix()
            self._translate = Translate(0, 0, 0)
            pad = dp(10)
            Color(*PAL['panel'])
            RoundedRectangle(pos=(self.x - pad, self.y - pad),
                             size=(self.width + 2 * pad, self.height + 2 * pad),
                             radius=[dp(22)])
            Color(*hx('7C5CFF', 0.40))
            Line(rounded_rectangle=(self.x - pad, self.y - pad,
                                    self.width + 2 * pad,
                                    self.height + 2 * pad, dp(22)),
                 width=dp(1.2))
        self._apply_shake()
        self._redraw_after()

    def _apply_shake(self, *a):
        if self._translate is None:
            return
        s = self.shake
        self._translate.x = math.sin(s * math.pi * 5) * dp(9) * (1.0 - s)

    def _redraw_after(self, *a):
        af = self.canvas.after
        af.clear()
        with af:
            if self.win_line and self.win_progress > 0.01:
                c0 = self.cells[self.win_line[0]].center
                c2 = self.cells[self.win_line[2]].center
                dx, dy = c2[0] - c0[0], c2[1] - c0[1]
                ln = math.hypot(dx, dy) or 1.0
                ux, uy = dx / ln, dy / ln
                ext = self.width * 0.06
                sx, sy = c0[0] - ux * ext, c0[1] - uy * ext
                ex, ey = c2[0] + ux * ext, c2[1] + uy * ext
                p = self.win_progress
                tx, ty = sx + (ex - sx) * p, sy + (ey - sy) * p
                col = self.win_color
                base = max(dp(5), self.width * 0.018)
                for wmul, al in ((3.4, 0.10), (2.0, 0.22), (1.0, 1.0)):
                    Color(col[0], col[1], col[2], al)
                    Line(points=[sx, sy, tx, ty], width=base * wmul, cap='round')
            PopMatrix()

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if self.on_tap:
            self.on_tap(touch.pos)
        return True

    def place(self, i, mark):
        cv = self.cells[i]
        cv.glow_color = list(PAL['x'] if mark == 'X' else PAL['o'])
        cv.mark = mark
        cv.appear = 0
        Animation(appear=1.0, d=0.30, t='out_back').start(cv)
        cv.flash = 1
        Animation(flash=0, d=0.35, t='out_quad').start(cv)

    def show_win(self, line, color):
        self.win_line = list(line)
        self.win_color = list(color)
        self.win_progress = 0
        gen = self._gen

        def pulse(dt):
            if gen != self._gen:
                return
            for i in line:
                cv = self.cells[i]
                seq = (Animation(glow=1, d=0.28, t='out_quad') +
                       Animation(glow=0.45, d=0.5, t='in_out_sine'))
                seq.repeat = True
                seq.start(cv)

        def sweep(dt):
            if gen != self._gen:
                return
            Animation(win_progress=1, d=0.38, t='out_cubic').start(self)

        Clock.schedule_once(pulse, 0.12)
        Clock.schedule_once(sweep, 0.14)

    def reset(self):
        self._gen += 1
        Animation.cancel_all(self)
        self.win_progress = 0
        self.win_line = []
        self.shake = 0
        for cv in self.cells:
            Animation.cancel_all(cv)
            cv.mark = ''
            cv.appear = 0
            cv.flash = 0
            cv.glow = 0


# ---------------------------------------------------------------- частицы
class FX(Widget):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._ps = []
        self._ev = None

    def burst(self, x, y, colors, n=12, speed=None, up=0.5, ttl=0.6):
        speed = speed or dp(260)
        for _ in range(n):
            ang = random.uniform(0, 2 * math.pi)
            sp_ = speed * random.uniform(0.35, 1.0)
            self._ps.append(dict(
                x=x, y=y,
                vx=math.cos(ang) * sp_,
                vy=math.sin(ang) * sp_ * 0.7 + speed * up,
                g=dp(620), size=random.uniform(dp(3), dp(7)),
                col=random.choice(colors),
                ttl=random.uniform(ttl * 0.7, ttl * 1.25), life=0,
                rot=random.uniform(0, 360), vr=random.uniform(-320, 320),
                shape=random.choice(('rect', 'rect', 'dot'))))
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._tick, 1 / 60.)

    def _tick(self, dt):
        if not self._ps:
            self.canvas.clear()
            if self._ev:
                self._ev.cancel()
                self._ev = None
            return
        alive = []
        c = self.canvas
        c.clear()
        with c:
            for p in self._ps:
                p['life'] += dt
                if p['life'] >= p['ttl']:
                    continue
                p['vy'] -= p['g'] * dt
                p['x'] += p['vx'] * dt
                p['y'] += p['vy'] * dt
                p['rot'] += p['vr'] * dt
                a = max(0.0, 1.0 - p['life'] / p['ttl'])
                col = p['col']
                Color(col[0], col[1], col[2], a)
                s = p['size']
                if p['shape'] == 'rect':
                    PushMatrix()
                    Translate(p['x'], p['y'], 0)
                    Rotate(p['rot'], 0, 0, 1)
                    Rectangle(pos=(-s / 2, -s * 0.3), size=(s, s * 0.6))
                    PopMatrix()
                else:
                    Ellipse(pos=(p['x'] - s * .3, p['y'] - s * .3),
                            size=(s * .6, s * .6))
                alive.append(p)
        self._ps = alive


# ---------------------------------------------------------------- кнопки
class Chip(Button):
    active = BooleanProperty(False)
    tone = ListProperty(list(PAL['x']))

    def __init__(self, **kw):
        super().__init__(**kw)
        self.background_normal = ''
        self.background_down = ''
        self.background_color = (0, 0, 0, 0)
        self.font_size = sp(12.5)
        self.bold = True
        self.bind(pos=self._redraw, size=self._redraw, active=self._redraw,
                  state=self._redraw, tone=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas.before
        c.clear()
        t = self.tone
        with c:
            if self.active:
                Color(t[0], t[1], t[2], 0.20 if self.state == 'normal' else 0.34)
            else:
                Color(*hx('221A4E', 0.90 if self.state == 'normal' else 1.0))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
            Color(t[0], t[1], t[2], 0.95 if self.active else 0.28)
            Line(rounded_rectangle=(self.x + .5, self.y + .5,
                                    self.width - 1, self.height - 1, dp(12)),
                 width=dp(1.2))
        self.color = t if self.active else PAL['muted']


class PrimaryButton(Button):
    pulse = NumericProperty(0.0)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.background_normal = ''
        self.background_down = ''
        self.background_color = (0, 0, 0, 0)
        self.font_size = sp(14)
        self.bold = True
        self.color = hx('071018')
        self._tex = grad_tex(hx('00E5FF'), hx('4D9FFF'))
        self.bind(pos=self._redraw, size=self._redraw,
                  state=self._redraw, pulse=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas.before
        c.clear()
        g = dp(4) + dp(4) * self.pulse
        with c:
            Color(0, 0.90, 1.0, 0.14 + 0.22 * self.pulse)
            RoundedRectangle(pos=(self.x - g, self.y - g),
                             size=(self.width + 2 * g, self.height + 2 * g),
                             radius=[dp(18)])
            Color(1, 1, 1, 1)
            RoundedRectangle(texture=self._tex, pos=self.pos,
                             size=self.size, radius=[dp(14)])
            if self.state == 'down':
                Color(0, 0, 0, 0.18)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            Color(1, 1, 1, 0.35)
            Line(rounded_rectangle=(self.x + .5, self.y + .5,
                                    self.width - 1, self.height - 1, dp(14)),
                 width=1.0)

    def start_pulse(self):
        Animation.cancel_all(self, 'pulse')
        seq = (Animation(pulse=1, d=0.55, t='in_out_sine') +
               Animation(pulse=0, d=0.55, t='in_out_sine'))
        seq.repeat = True
        seq.start(self)

    def stop_pulse(self):
        Animation.cancel_all(self, 'pulse')
        self.pulse = 0


class GhostButton(Button):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.background_normal = ''
        self.background_down = ''
        self.background_color = (0, 0, 0, 0)
        self.font_size = sp(11.5)
        self.bold = True
        self.bind(pos=self._redraw, size=self._redraw, state=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas.before
        c.clear()
        with c:
            Color(*hx('221A4E', 0.92 if self.state == 'normal' else 1.0))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            Color(*hx('7C5CFF', 0.55))
            Line(rounded_rectangle=(self.x + .5, self.y + .5,
                                    self.width - 1, self.height - 1, dp(14)),
                 width=dp(1.2))
        self.color = PAL['text'] if self.state == 'down' else PAL['muted']


class SoundButton(ButtonBehavior, Widget):
    muted = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self._redraw, size=self._redraw,
                  muted=self._redraw, state=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas
        c.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        with c:
            Color(*hx('221A4E', 0.92 if self.state == 'normal' else 1.0))
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(12)])
            Color(*hx('7C5CFF', 0.40))
            Line(rounded_rectangle=(x + .5, y + .5, w - 1, h - 1, dp(12)),
                 width=dp(1.2))
            cx, cy = x + w * 0.38, y + h / 2
            u = h
            col = PAL['muted'] if self.muted else PAL['text']
            Color(*col)
            Line(rectangle=(cx - u * .17, cy - u * .10, u * .12, u * .20),
                 width=dp(1.6))
            Line(points=[cx - u * .05, cy - u * .10,
                         cx + u * .06, cy - u * .20,
                         cx + u * .06, cy + u * .20,
                         cx - u * .05, cy + u * .10],
                 close=True, width=dp(1.6))
            if not self.muted:
                Color(*PAL['x'])
                Line(circle=(cx + u * .06, cy, u * .16, -50, 50), width=dp(1.6))
                Line(circle=(cx + u * .06, cy, u * .26, -50, 50), width=dp(1.6))
            else:
                Color(*PAL['danger'])
                mx, my, s = cx + u * .22, cy, u * .09
                Line(points=[mx - s, my - s, mx + s, my + s],
                     width=dp(1.8), cap='round')
                Line(points=[mx - s, my + s, mx + s, my - s],
                     width=dp(1.8), cap='round')


# ---------------------------------------------------------------- счёт
class StatCard(BoxLayout):
    def __init__(self, caption, tone, **kw):
        super().__init__(orientation='vertical',
                         padding=(dp(6), dp(5)), spacing=dp(1), **kw)
        self.tone = tone
        self.num = Label(text='0', font_size=sp(23), bold=True,
                         color=tone, size_hint_y=0.60)
        self.cap = Label(text=caption, font_size=sp(9.5),
                         color=PAL['muted'], size_hint_y=0.40)
        fit(self.num)
        fit(self.cap)
        self.add_widget(self.num)
        self.add_widget(self.cap)
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_once(lambda dt: self._redraw(), 0)

    def _redraw(self, *a):
        c = self.canvas.before
        c.clear()
        t = self.tone
        with c:
            Color(*hx('1B1444', 0.85))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
            Color(t[0], t[1], t[2], 0.85)
            Line(points=[self.x + dp(12), self.top - dp(1.5),
                         self.right - dp(12), self.top - dp(1.5)],
                 width=dp(1.4), cap='round')

    def bump(self):
        Animation.cancel_all(self.num, 'font_size')
        (Animation(font_size=sp(28), d=0.12, t='out_quad') +
         Animation(font_size=sp(23), d=0.30, t='out_bounce')).start(self.num)


# ---------------------------------------------------------------- тост
class Toast(Label):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.size = (dp(250), dp(42))
        self.pos_hint = {'center_x': 0.5}
        self.y = dp(150)
        self.font_size = sp(12.5)
        self.color = PAL['text']
        self.opacity = 0
        self._hide_ev = None
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *a):
        c = self.canvas.before
        c.clear()
        with c:
            Color(*hx('221A4E', 0.96))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(21)])
            Color(*hx('7C5CFF', 0.60))
            Line(rounded_rectangle=(self.x, self.y, self.width,
                                    self.height, dp(21)), width=dp(1.2))

    def show(self, text):
        if self._hide_ev:
            self._hide_ev.cancel()
        Animation.cancel_all(self, 'opacity')
        self.text = text
        self.opacity = 0
        Animation(opacity=1, d=0.16, t='out_quad').start(self)
        self._hide_ev = Clock.schedule_once(self._hide, 1.6)

    def _hide(self, dt):
        Animation(opacity=0, d=0.3, t='out_quad').start(self)


# ---------------------------------------------------------------- приложение
class TicTacToeApp(App):
    title = 'Крестики-нолики'

    # ---- жизненный цикл
    def build(self):
        self.store = JsonStore(os.path.join(self.user_data_dir, 'state.json'))
        prefs = self._load('prefs', {})
        self.sound_on = bool(prefs.get('sound', True))
        self.mode = prefs.get('mode', 'bot')
        self.diff = prefs.get('diff', 'medium')
        sc = self._load('scores', {})
        self.scores = {'X': int(sc.get('X', 0)),
                       'O': int(sc.get('O', 0)),
                       'D': int(sc.get('D', 0))}
        self.board_state = [''] * 9
        self.state = 'playing'
        self.turn = 'X'
        self.starter = 'X'
        self.ai_token = 0
        self._dots_ev = None
        self._dot_i = 0
        self._init_sounds()

        if platform not in ('android', 'ios'):
            Window.size = (430, 820)
        Window.clearcolor = hx('0A0722')
        Window.bind(on_keyboard=self._on_key)

        root = FloatLayout()
        root.add_widget(Backdrop(size_hint=(1, 1)))
        col = BoxLayout(orientation='vertical', size_hint=(1, 1),
                        padding=(dp(16), dp(12), dp(16), dp(14)),
                        spacing=dp(9))
        root.add_widget(col)

        # верхняя панель
        top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        tbox = BoxLayout(orientation='vertical')
        t1 = Label(text='КРЕСТИКИ-НОЛИКИ', font_size=sp(18), bold=True,
                   color=PAL['text'], size_hint_y=0.60)
        t2 = Label(text='НЕОНОВАЯ ДУЭЛЬ · 3×3', font_size=sp(9.5),
                   color=PAL['muted'], size_hint_y=0.40)
        fit(t1, 'left')
        fit(t2, 'left')
        tbox.add_widget(t1)
        tbox.add_widget(t2)
        self.sound_btn = SoundButton(muted=not self.sound_on,
                                     size_hint=(None, None),
                                     size=(dp(48), dp(42)),
                                     pos_hint={'center_y': 0.5})
        self.sound_btn.bind(on_release=self._toggle_sound)
        top.add_widget(tbox)
        top.add_widget(self.sound_btn)
        col.add_widget(top)

        # режим
        mrow = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.chip_bot = Chip(text='С БОТОМ', tone=list(PAL['x']))
        self.chip_pvp = Chip(text='2 ИГРОКА', tone=list(PAL['o']))
        self.chip_bot.bind(on_release=lambda i: self._set_mode('bot'))
        self.chip_pvp.bind(on_release=lambda i: self._set_mode('pvp'))
        mrow.add_widget(self.chip_bot)
        mrow.add_widget(self.chip_pvp)
        col.add_widget(mrow)

        # сложность
        self.diff_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.chips_diff = {}
        for key, label, tone in (('easy', 'ЛЁГКИЙ', PAL['green']),
                                 ('medium', 'СРЕДНИЙ', PAL['amber']),
                                 ('hard', 'НЕВОЗМОЖНЫЙ', PAL['danger'])):
            ch = Chip(text=label, tone=list(tone))
            ch.bind(on_release=lambda inst, k=key: self._set_diff(k))
            self.chips_diff[key] = ch
            self.diff_row.add_widget(ch)
        col.add_widget(self.diff_row)

        # статус
        sbox = BoxLayout(orientation='vertical', size_hint_y=None, height=dp(50))
        self.status = Label(markup=True, font_size=sp(17), bold=True,
                            color=PAL['text'], size_hint_y=0.58)
        self.hint = Label(font_size=sp(11), color=PAL['muted'],
                          size_hint_y=0.42)
        fit(self.status)
        fit(self.hint)
        sbox.add_widget(self.status)
        sbox.add_widget(self.hint)
        col.add_widget(sbox)

        # поле
        anchor = FloatLayout(size_hint_y=1)
        self.board = Board(on_tap=self._board_tap, size_hint=(None, None))
        anchor.add_widget(self.board)

        def _fit_board(*a):
            s = max(dp(120), min(anchor.width, anchor.height) - dp(20))
            self.board.size = (s, s)
            self.board.center = anchor.center

        anchor.bind(pos=_fit_board, size=_fit_board)
        col.add_widget(anchor)

        # счёт
        srow = BoxLayout(size_hint_y=None, height=dp(62), spacing=dp(8))
        self.card_x = StatCard('X · ТЫ', PAL['x'])
        self.card_d = StatCard('НИЧЬИ', PAL['amber'])
        self.card_o = StatCard('O · БОТ', PAL['o'])
        srow.add_widget(self.card_x)
        srow.add_widget(self.card_d)
        srow.add_widget(self.card_o)
        col.add_widget(srow)

        # действия
        arow = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        self.btn_new = PrimaryButton(text='НОВАЯ ИГРА', size_hint_x=0.62)
        self.btn_reset = GhostButton(text='СБРОС СЧЁТА', size_hint_x=0.38)
        self.btn_new.bind(on_release=self._on_new)
        self.btn_reset.bind(on_release=self._on_reset_scores)
        arow.add_widget(self.btn_new)
        arow.add_widget(self.btn_reset)
        col.add_widget(arow)

        self.fx = FX(size_hint=(1, 1))
        root.add_widget(self.fx)
        self.toast = Toast()
        root.add_widget(self.toast)

        self._sync_chips()
        self._apply_diff_row(initial=True)
        self._update_scores_ui()
        self._update_status()
        return root

    def on_pause(self):
        return True

    def on_resume(self):
        pass

    # ---- хранилище
    def _load(self, key, default):
        try:
            if self.store.exists(key):
                return self.store.get(key)
        except Exception:
            pass
        return default

    def _save_prefs(self):
        self.store.put('prefs', sound=self.sound_on,
                       mode=self.mode, diff=self.diff)

    def _save_scores(self):
        self.store.put('scores', **self.scores)

    # ---- звук
    def _init_sounds(self):
        self.sounds = {}
        d = os.path.join(self.user_data_dir, 'snd')
        os.makedirs(d, exist_ok=True)
        for name, notes in SOUND_DEFS.items():
            path = os.path.join(d, name + '.wav')
            try:
                if not os.path.exists(path):
                    synth(path, notes)
                snd = SoundLoader.load(path)
                if snd:
                    snd.volume = 0.9
                    self.sounds[name] = snd
            except Exception:
                pass

    def _play(self, name):
        if not self.sound_on:
            return
        s = self.sounds.get(name)
        if s:
            try:
                s.stop()
                s.play()
            except Exception:
                pass

    def _toggle_sound(self, *a):
        self.sound_on = not self.sound_on
        self.sound_btn.muted = not self.sound_on
        self._save_prefs()
        if self.sound_on:
            self._play('click')
        self.toast.show('Звук включён' if self.sound_on else 'Звук выключен')

    # ---- настройки
    def _set_mode(self, m):
        if m == self.mode:
            return
        self.mode = m
        self._save_prefs()
        self._play('click')
        self._sync_chips()
        self._apply_diff_row()
        self._update_scores_ui()
        self._new_round(reset_starter=True)

    def _set_diff(self, d):
        if d == self.diff:
            return
        self.diff = d
        self._save_prefs()
        self._play('click')
        self._sync_chips()
        self._new_round(reset_starter=True)

    def _sync_chips(self):
        self.chip_bot.active = self.mode == 'bot'
        self.chip_pvp.active = self.mode == 'pvp'
        for k, ch in self.chips_diff.items():
            ch.active = k == self.diff

    def _apply_diff_row(self, initial=False):
        h = dp(40) if self.mode == 'bot' else 0
        o = 1 if self.mode == 'bot' else 0
        Animation.cancel_all(self.diff_row)
        if initial:
            self.diff_row.height = h
            self.diff_row.opacity = o
        else:
            Animation(height=h, opacity=o, d=0.22, t='out_quad').start(self.diff_row)
        self.diff_row.disabled = self.mode != 'bot'

    # ---- интерфейс
    def _update_scores_ui(self):
        self.card_x.num.text = str(self.scores['X'])
        self.card_d.num.text = str(self.scores['D'])
        self.card_o.num.text = str(self.scores['O'])
        if self.mode == 'bot':
            self.card_x.cap.text = 'X · ТЫ'
            self.card_o.cap.text = 'O · БОТ'
        else:
            self.card_x.cap.text = 'ИГРОК X'
            self.card_o.cap.text = 'ИГРОК O'

    def _update_status(self):
        if self.state != 'playing':
            return
        col = css(PAL[self.turn.lower()])
        if self.mode == 'bot':
            if self.turn == 'X':
                self.status.text = '[color=#%s]Твой ход — X[/color]' % col
            else:
                self.status.text = '[color=#%s]Бот думает[/color]' % col
            self.hint.text = 'Ты — X · бот — O'
        else:
            self.status.text = '[color=#%s]Ход %s[/color]' % (col, self.turn)
            self.hint.text = 'Ходите по очереди на одном экране'

    def _start_dots(self):
        self._stop_dots()
        self._dot_i = 0
        col = css(PAL['o'])

        def tick(dt):
            self._dot_i = (self._dot_i + 1) % 4
            self.status.text = ('[color=#%s]Бот думает%s[/color]'
                                % (col, '.' * self._dot_i))

        tick(0)
        self._dots_ev = Clock.schedule_interval(tick, 0.4)

    def _stop_dots(self):
        if self._dots_ev:
            self._dots_ev.cancel()
            self._dots_ev = None

    # ---- ход игры
    def _board_tap(self, pos):
        if self.state == 'over':
            self._play('click')
            self._new_round()
            return
        if self.mode == 'bot' and self.turn == 'O':
            return
        for i, cv in enumerate(self.board.cells):
            if cv.collide_point(*pos) and not self.board_state[i]:
                self._place(i)
                return

    def _place(self, i, by_ai=False):
        if self.state != 'playing' or self.board_state[i]:
            return
        if self.mode == 'bot' and self.turn == 'O' and not by_ai:
            return
        mark = self.turn
        self.board_state[i] = mark
        self.board.place(i, mark)
        cv = self.board.cells[i]
        self.fx.burst(cv.center[0], cv.center[1],
                      [PAL[mark.lower()], PAL['text']],
                      n=9, speed=dp(200), up=0.35, ttl=0.5)
        self._play('place_x' if mark == 'X' else 'place_o')
        w, line = outcome(self.board_state)
        if w:
            self._finish(w, line)
            return
        self.turn = 'O' if mark == 'X' else 'X'
        self._update_status()
        self._maybe_ai()

    def _maybe_ai(self):
        if (self.mode == 'bot' and self.state == 'playing'
                and self.turn == 'O'):
            self._start_dots()
            tok = self.ai_token
            Clock.schedule_once(lambda dt: self._ai_move(tok),
                                random.uniform(0.5, 0.9))

    def _ai_move(self, tok):
        if (tok != self.ai_token or self.state != 'playing'
                or self.turn != 'O' or self.mode != 'bot'):
            return
        self._stop_dots()
        b = self.board_state
        if self.diff == 'easy':
            i = easy_move(b)
        elif self.diff == 'medium':
            i = medium_move(b)
        else:
            i = best_move(b)
        if i is not None:
            self._place(i, by_ai=True)

    def _finish(self, w, line):
        self.state = 'over'
        self.ai_token += 1
        self._stop_dots()
        self.btn_new.text = 'ЕЩЁ РАЗ'
        self.btn_new.start_pulse()
        if w == 'D':
            self.scores['D'] += 1
            Animation(shake=1, d=0.45, t='linear').start(self.board)
            self._play('draw')
            self.status.text = '[color=#%s]Ничья![/color]' % css(PAL['amber'])
            self.hint.text = 'Коснись поля — сыграем ещё'
            self.card_d.bump()
        else:
            self.scores[w] += 1
            col = PAL[w.lower()]
            self.board.show_win(line, col)
            mid = self.board.cells[line[1]].center
            self.fx.burst(mid[0], mid[1],
                          [PAL['x'], PAL['o'], PAL['amber'],
                           PAL['green'], PAL['violet'], PAL['text']],
                          n=54, speed=dp(430), up=0.75, ttl=1.6)
            if self.mode == 'bot':
                if w == 'X':
                    self._play('win')
                    msg = 'Ты победил!'
                else:
                    self._play('lose')
                    msg = 'Бот победил'
            else:
                self._play('win')
                msg = 'Победа %s!' % w
            self.status.text = '[color=#%s]%s[/color]' % (css(col), msg)
            self.hint.text = 'Коснись поля или нажми «ЕЩЁ РАЗ»'
            (self.card_x if w == 'X' else self.card_o).bump()
        self._update_scores_ui()
        self._save_scores()

    def _new_round(self, reset_starter=False):
        self.ai_token += 1
        self._stop_dots()
        self.state = 'playing'
        self.board.reset()
        self.btn_new.text = 'НОВАЯ ИГРА'
        self.btn_new.stop_pulse()
        if reset_starter:
            self.starter = 'X'
        else:
            self.starter = 'O' if self.starter == 'X' else 'X'
        self.turn = self.starter
        self._update_status()
        self._maybe_ai()

    def _on_new(self, *a):
        self._play('click')
        self._new_round()

    def _on_reset_scores(self, *a):
        self.scores = {'X': 0, 'O': 0, 'D': 0}
        self._save_scores()
        self._update_scores_ui()
        self._play('click')
        self.toast.show('Счёт сброшен')

    # ---- клавиатура (для проверки на ПК)
    def _on_key(self, window, key, scancode, codepoint, modifier):
        if key in (27, 1001):
            return False
        if codepoint and codepoint in '123456789':
            idx = {7: 0, 8: 1, 9: 2, 4: 3, 5: 4,
                   6: 5, 1: 6, 2: 7, 3: 8}[int(codepoint)]
            if self.state == 'over':
                self._new_round()
            elif not (self.mode == 'bot' and self.turn == 'O') \
                    and not self.board_state[idx]:
                self._place(idx)
            return True
        if codepoint in ('n', 'т'):
            self._new_round()
            return True
        if codepoint in ('m', 'ь'):
            self._toggle_sound()
            return True
        return False


if __name__ == '__main__':
    TicTacToeApp().run()