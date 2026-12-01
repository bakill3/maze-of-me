"""Synthesize the game's sound effects and ambient loops into godot/assets/sfx/.

Everything is generated from scratch (no samples, no licences to worry about).
Run:  uv run tools/make_sfx.py
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
OUT = Path(__file__).resolve().parent.parent / "godot" / "assets" / "sfx"
rng = np.random.default_rng(7)


def t(seconds: float) -> np.ndarray:
    return np.arange(int(SR * seconds)) / SR


def env(n: int, attack: float, release: float) -> np.ndarray:
    """Attack/decay envelope over n samples (times in seconds)."""
    a = max(1, int(SR * attack))
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    r = np.exp(-np.arange(n - a) / max(1.0, SR * release))
    e[a:] = r
    return e


def lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """One-pole low-pass filter."""
    alpha = 1 - np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc += alpha * (v - acc)
        y[i] = acc
    return y


def reverb(x: np.ndarray, decay: float = 0.35, taps: tuple = (0.031, 0.047, 0.071, 0.113)) -> np.ndarray:
    y = np.concatenate([x, np.zeros(int(SR * 0.6))])
    for i, d in enumerate(taps):
        k = int(SR * d)
        y[k:k + len(x)] += x * (decay ** (i + 1))
    return y


def save(name: str, x: np.ndarray, gain: float = 0.8) -> None:
    x = x / (np.max(np.abs(x)) + 1e-9) * gain
    data = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    print(f"  {name}.wav  {len(x) / SR:.2f}s")


def footstep(seed: int) -> np.ndarray:
    r = np.random.default_rng(seed)
    n = int(SR * 0.16)
    noise = lowpass(r.standard_normal(n), 900 + r.uniform(-150, 150))
    thump = np.sin(2 * np.pi * (70 + r.uniform(-8, 8)) * t(0.16)) * 0.6
    return (noise + thump) * env(n, 0.002, 0.035)


def chime(freqs, length=1.6) -> np.ndarray:
    total = np.zeros(int(SR * (length + 0.5)))
    for i, f in enumerate(freqs):
        start = int(SR * 0.09 * i)
        n = int(SR * length)
        tone = np.sin(2 * np.pi * f * t(length)) + 0.3 * np.sin(2 * np.pi * f * 2.01 * t(length))
        total[start:start + n] += tone * env(n, 0.005, 0.45) / (1 + i * 0.2)
    return reverb(total, 0.4)


def unlock() -> np.ndarray:
    n = int(SR * 0.5)
    clunk = lowpass(rng.standard_normal(n), 400) * env(n, 0.001, 0.05) * 1.5
    clunk += np.sin(2 * np.pi * 55 * t(0.5)) * env(n, 0.001, 0.12)
    shimmer = chime([523.25, 659.25, 783.99, 1046.5], 1.4) * 0.5
    out = np.zeros(len(shimmer) + int(SR * 0.15))
    out[:n] += clunk
    out[int(SR * 0.15):int(SR * 0.15) + len(shimmer)] += shimmer
    return out


def heartbeat() -> np.ndarray:
    beat = np.zeros(int(SR * 1.0))
    for start, amp in ((0.0, 1.0), (0.22, 0.7)):
        n = int(SR * 0.18)
        s = int(SR * start)
        beat[s:s + n] += np.sin(2 * np.pi * 48 * t(0.18)) * env(n, 0.004, 0.05) * amp
    return lowpass(beat, 200)


def whisper() -> np.ndarray:
    n = int(SR * 2.2)
    noise = rng.standard_normal(n)
    band = lowpass(noise, 3200) - lowpass(noise, 900)  # breathy band
    swell = np.sin(np.linspace(0, np.pi, n)) ** 2
    flutter = 0.6 + 0.4 * np.sin(2 * np.pi * 6.5 * t(2.2))
    return reverb(band * swell * flutter, 0.45)


def blip(f: float) -> np.ndarray:
    n = int(SR * 0.05)
    return np.sin(2 * np.pi * f * t(0.05)) * env(n, 0.002, 0.012)


def whoosh() -> np.ndarray:
    n = int(SR * 0.7)
    noise = rng.standard_normal(n)
    sweep = np.concatenate([lowpass(noise[: n // 2], 600), lowpass(noise[n // 2:], 1800)])
    return sweep * np.sin(np.linspace(0, np.pi, n)) ** 1.5


def drone(base: float, minor: bool, length: float = 24.0, brightness: float = 1.0) -> np.ndarray:
    """A seamless ambient loop: detuned low tones + slow filtered noise wind."""
    x = t(length)
    third = base * (6 / 5 if minor else 5 / 4)
    out = np.zeros_like(x)
    for f, a in ((base, 1.0), (base * 1.5, 0.45), (third * 2, 0.25 * brightness), (base * 2, 0.3)):
        # whole number of LFO cycles over the loop so it wraps seamlessly
        lfo = 0.75 + 0.25 * np.sin(2 * np.pi * x * (3 / length) + f)
        out += a * lfo * (np.sin(2 * np.pi * f * x) + 0.5 * np.sin(2 * np.pi * (f * 1.003) * x))
    wind = lowpass(rng.standard_normal(len(x)), 350 * brightness)
    wind *= 0.5 + 0.5 * np.sin(2 * np.pi * x * (2 / length)) ** 2
    out = out * 0.6 + wind * 1.4
    fade = int(SR * 0.05)  # tiny crossfade so the loop point never clicks
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def seamless(x: np.ndarray, fade_s: float = 0.25) -> np.ndarray:
    """Make a loop wrap without a click: crossfade the tail into the head."""
    f = int(SR * fade_s)
    head, tail = x[:f].copy(), x[-f:].copy()
    ramp = np.linspace(0, 1, f)
    out = x[:-f].copy()
    out[:f] = head * ramp + tail * (1 - ramp)
    return out


def pulse_stem(length: float = 8.0) -> np.ndarray:
    """Adaptive layer 2: a slow, low pulse with ticking noise, for when the light is failing."""
    x = np.zeros(int(SR * (length + 0.25)))
    beat = 60 / 64  # 64 bpm
    k = 0
    while k * beat < length + 0.25:
        s = int(SR * k * beat)
        n = int(SR * 0.4)
        thump = np.sin(2 * np.pi * 41 * t(0.4)) * env(n, 0.003, 0.12)
        x[s:s + n] += thump[: len(x) - s]
        tick_s = s + int(SR * beat / 2)
        m = int(SR * 0.03)
        if tick_s + m < len(x):
            x[tick_s:tick_s + m] += (lowpass(rng.standard_normal(m), 4000) - lowpass(rng.standard_normal(m), 1500)
                                     ) * env(m, 0.001, 0.008) * 0.25
        k += 1
    return seamless(lowpass(x, 1800), 0.25)


def tension_stem(length: float = 12.0) -> np.ndarray:
    """Adaptive layer 3: a high, trembling dissonance that rises as the Shadow comes close."""
    x = t(length + 0.25)
    out = np.zeros_like(x)
    for f, a in ((880.0, 0.5), (932.33, 0.45), (1318.5, 0.25), (1396.9, 0.2)):
        trem = 0.6 + 0.4 * np.sin(2 * np.pi * 7.0 * x + f)
        out += a * trem * np.sin(2 * np.pi * f * x + 0.3 * np.sin(2 * np.pi * 0.25 * x))
    air = lowpass(rng.standard_normal(len(x)), 6000) - lowpass(rng.standard_normal(len(x)), 2500)
    swell = 0.7 + 0.3 * np.sin(2 * np.pi * x * (2 / length))
    return seamless((out * 0.5 + air * 0.25) * swell, 0.25)


def crackle(length: float = 4.0) -> np.ndarray:
    """A small flame: soft rumble and random crackles. Looped on candles and wisps."""
    n = int(SR * (length + 0.2))
    out = lowpass(rng.standard_normal(n), 180) * 0.6
    for _ in range(int(length * 9)):
        s = rng.integers(0, n - 2000)
        m = int(rng.integers(80, 400))
        pop = (lowpass(rng.standard_normal(m), 5000) - lowpass(rng.standard_normal(m), 1200)) * env(m, 0.0005, 0.003)
        out[s:s + m] += pop * rng.uniform(0.3, 1.0)
    return seamless(out, 0.2)


def hum(f: float, breath: float, length: float = 6.0) -> np.ndarray:
    """A character's presence: a soft, wavering tone in their own register."""
    x = t(length + 0.25)
    vib = 0.004 * np.sin(2 * np.pi * 5.0 * x)
    tone = np.sin(2 * np.pi * f * x * (1 + vib)) + 0.35 * np.sin(2 * np.pi * f * 2.0 * x) + 0.2 * np.sin(
        2 * np.pi * f * 1.5 * x)
    swell = 0.6 + 0.4 * np.sin(2 * np.pi * x * (2 / length)) ** 2
    air = lowpass(rng.standard_normal(len(x)), 1200) * breath
    return seamless(lowpass(tone, f * 3) * swell * 0.6 + air, 0.25)


def breath(length: float = 5.0) -> np.ndarray:
    """The Shadow breathing: slow, low, close."""
    x = t(length + 0.25)
    noise = rng.standard_normal(len(x))
    band = lowpass(noise, 700) - lowpass(noise, 120)
    cycle = np.maximum(0.0, np.sin(2 * np.pi * x * (2 / length))) ** 1.5  # two breaths per loop
    growl = np.sin(2 * np.pi * 55 * x) * 0.15 * cycle
    return seamless(band * cycle + growl, 0.25)


def footstep_soft(seed: int) -> np.ndarray:
    """Light-and-silhouette floors: a muffled, almost cloth-like step."""
    r = np.random.default_rng(100 + seed)
    n = int(SR * 0.14)
    noise = lowpass(r.standard_normal(n), 450 + r.uniform(-80, 80))
    return noise * env(n, 0.004, 0.03)


def footstep_wood(seed: int) -> np.ndarray:
    """Interior floors: a hollow knock on boards."""
    r = np.random.default_rng(200 + seed)
    n = int(SR * 0.22)
    knock = np.sin(2 * np.pi * (180 + r.uniform(-20, 20)) * t(0.22)) * env(n, 0.001, 0.04)
    knock += 0.5 * np.sin(2 * np.pi * (410 + r.uniform(-30, 30)) * t(0.22)) * env(n, 0.001, 0.02)
    noise = lowpass(r.standard_normal(n), 2200) * env(n, 0.001, 0.01) * 0.5
    return knock + noise


def ui_tick() -> np.ndarray:
    n = int(SR * 0.03)
    return np.sin(2 * np.pi * 1760 * t(0.03)) * env(n, 0.001, 0.006)


def ui_two(f1: float, f2: float) -> np.ndarray:
    a, b = blip(f1), blip(f2)
    gap = np.zeros(int(SR * 0.04))
    return reverb(np.concatenate([a, gap, b]), 0.25)


def main() -> None:
    print(f"Writing sounds to {OUT}")
    for i in range(4):
        save(f"step_{i}", footstep(i), 0.5)
    save("pickup", chime([659.25, 783.99, 987.77, 1318.5]), 0.7)
    save("unlock", unlock(), 0.8)
    save("wrong", chime([311.13, 293.66, 261.63], 1.2), 0.6)
    save("heartbeat", heartbeat(), 0.9)
    save("whisper", whisper(), 0.6)
    save("blip", blip(880), 0.35)
    save("blip_low", blip(330), 0.35)
    save("door", whoosh(), 0.5)
    save("caught", reverb(whoosh() * 0.6 + heartbeat()[: int(SR * 0.7)], 0.5), 0.9)
    save("ambient_happy", drone(110.0, False, brightness=1.4), 0.5)
    save("ambient_sad", drone(87.31, True, brightness=0.8), 0.5)
    save("ambient_angry", drone(73.42, True, brightness=1.2), 0.55)
    save("ambient_neutral", drone(98.0, False, brightness=0.9), 0.5)
    save("ambient_heart", drone(65.41, False, brightness=1.6), 0.5)
    # Phase 6: adaptive layers, positional loops, surfaces, interface
    save("stem_pulse", pulse_stem(), 0.6)
    save("stem_tension", tension_stem(), 0.45)
    save("crackle", crackle(), 0.5)
    save("hum_child", hum(523.25, 0.15), 0.4)
    save("hum_archivist", hum(220.0, 0.25), 0.4)
    save("hum_shadow", hum(98.0, 0.6), 0.45)
    save("shadow_breath", breath(), 0.6)
    for i in range(4):
        save(f"step_soft_{i}", footstep_soft(i), 0.45)
        save(f"step_wood_{i}", footstep_wood(i), 0.5)
    save("ui_move", ui_tick(), 0.25)
    save("ui_select", ui_two(660, 990), 0.3)
    save("ui_back", ui_two(660, 440), 0.3)


if __name__ == "__main__":
    main()
