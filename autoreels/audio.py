"""오디오: 한국어 TTS, 자체 생성 배경음악·효과음(저작권 문제 없음), 믹싱"""
import base64, json, os, wave
import numpy as np

SR = 44100

# ---------------- WAV 입출력 ----------------
def write_wav(path, x, sr=SR):
    x = np.clip(x, -1, 1)
    pcm = (x * 32767).astype('<i2')
    if pcm.ndim == 1:
        pcm = np.stack([pcm, pcm], 1)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())

def read_wav(path):
    with wave.open(path, 'rb') as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), '<i2').astype(np.float32) / 32768
    x = x.reshape(-1, ch).mean(1)
    if sr != SR:  # 단순 선형 리샘플
        t = np.linspace(0, len(x) / sr, int(len(x) * SR / sr), endpoint=False)
        x = np.interp(t, np.arange(len(x)) / sr, x).astype(np.float32)
    return x

# ---------------- TTS ----------------
def tts(text, out_wav, provider=None, voice=None, rate=None):
    """provider: google(기본, 환경변수 GOOGLE_TTS_API_KEY) / none(무음 자리표시)"""
    provider = provider or os.environ.get('TTS_PROVIDER', 'google' if os.environ.get('GOOGLE_TTS_API_KEY') else 'none')
    if provider == 'google':
        import requests
        voice = voice or os.environ.get('TTS_VOICE', 'ko-KR-Chirp3-HD-Aoede')
        body = {'input': {'text': text},
                'voice': {'languageCode': 'ko-KR', 'name': voice},
                'audioConfig': {'audioEncoding': 'LINEAR16', 'sampleRateHertz': 24000,
                                'speakingRate': float(rate or os.environ.get('TTS_RATE', '1.05'))}}
        r = requests.post('https://texttospeech.googleapis.com/v1/text:synthesize',
                          params={'key': os.environ['GOOGLE_TTS_API_KEY']}, json=body, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f'TTS 실패 {r.status_code}: {r.text[:300]}')
        raw = base64.b64decode(r.json()['audioContent'])
        with open(out_wav, 'wb') as f:
            f.write(raw)  # LINEAR16 응답은 WAV 헤더 포함
        x = read_wav(out_wav)
    else:
        # 키가 없을 때: 글자 수로 길이를 추정한 무음 (렌더·타이밍 테스트용)
        x = np.zeros(int(SR * max(1.0, len(text) * 0.13)), np.float32)
    x = trim_silence(x)
    write_wav(out_wav, x)
    return len(x) / SR

def trim_silence(x, thr=0.01):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    a, b = max(0, idx[0] - int(0.05 * SR)), min(len(x), idx[-1] + int(0.1 * SR))
    return x[a:b]

# ---------------- 배경음악 (절차적 생성) ----------------
MOODS = {
    # 코드 진행(반음 기준 루트), 템포, 밝기
    'bright':  dict(prog=[[0, 4, 7, 11], [9, 12, 16, 19], [5, 9, 12, 16], [7, 11, 14, 17]], bpm=112, root=57, beat=True),
    'premium': dict(prog=[[0, 3, 7, 10], [8, 12, 15, 19], [5, 8, 12, 15], [7, 10, 14, 17]], bpm=88, root=50, beat=True),
    'calm':    dict(prog=[[0, 4, 7, 14], [5, 9, 12, 16], [9, 12, 16, 19], [7, 11, 14, 17]], bpm=76, root=55, beat=False),
}

def _note(m): return 440.0 * 2 ** ((m - 69) / 12)

def _env(n, a, r):
    e = np.ones(n, np.float32)
    na, nr = int(a * SR), int(r * SR)
    if na: e[:na] = np.linspace(0, 1, na)
    if nr: e[-nr:] *= np.linspace(1, 0, nr)
    return e

def bgm(duration, mood='bright', seed=0):
    p = MOODS.get(mood, MOODS['bright'])
    rng = np.random.default_rng(seed)
    n = int(duration * SR); out = np.zeros(n, np.float32)
    bar = 4 * 60 / p['bpm']; nb = int(bar * SR)
    t = np.arange(nb) / SR
    for b in range(int(np.ceil(duration / bar))):
        chord = p['prog'][b % 4]
        seg = np.zeros(nb, np.float32)
        for k, iv in enumerate(chord):  # 부드러운 패드: 살짝 디튠된 사인 + 2배음
            f = _note(p['root'] + iv)
            for d in (-0.15, 0.15):
                ph = rng.uniform(0, 6.28)
                seg += 0.06 * np.sin(2 * np.pi * (f * (1 + d / 100)) * t + ph)
                seg += 0.015 * np.sin(2 * np.pi * 2 * f * t + ph)
        seg *= _env(nb, 0.25, 0.3)
        bass_f = _note(p['root'] - 12 + chord[0])  # 베이스 (8분 음표 펄스)
        step = nb // 8
        for s in range(8):
            tt = np.arange(step) / SR
            seg[s * step:(s + 1) * step] += 0.10 * np.sin(2 * np.pi * bass_f * tt) * np.exp(-tt * 6)
        if p['beat']:
            q = nb // 4
            for s in range(4):  # 킥 + 하이햇
                tt = np.arange(min(q, int(0.25 * SR))) / SR
                kick = 0.35 * np.sin(2 * np.pi * (50 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
                seg[s * q:s * q + len(kick)] += kick
                h0 = s * q + q // 2; hl = int(0.04 * SR)
                if h0 + hl < nb:
                    seg[h0:h0 + hl] += 0.04 * rng.standard_normal(hl) * np.exp(-np.arange(hl) / SR * 120)
        a = b * nb; e = min(n, a + nb)
        out[a:e] += seg[:e - a]
    out *= _env(n, 0.6, 1.2)
    return out / (np.abs(out).max() + 1e-9) * 0.5

# ---------------- 효과음 ----------------
def sfx(kind):
    if kind == 'whoosh':  # 장면 전환: 대역 이동 노이즈
        n = int(0.45 * SR); x = np.random.default_rng(1).standard_normal(n).astype(np.float32)
        y = np.zeros(n, np.float32); c = 0.0
        alpha = np.linspace(0.02, 0.35, n)
        for i in range(n):
            c += alpha[i] * (x[i] - c); y[i] = c
        return 0.6 * y * np.sin(np.linspace(0, np.pi, n)) / (np.abs(y).max() + 1e-9)
    if kind == 'pop':  # 체크 표시 등장
        n = int(0.12 * SR); t = np.arange(n) / SR
        return 0.4 * np.sin(2 * np.pi * (900 + 600 * np.exp(-t * 40)) * t) * np.exp(-t * 35)
    if kind == 'rise':  # 언팩·공개
        n = int(1.2 * SR); t = np.arange(n) / SR
        return 0.25 * np.sin(2 * np.pi * (200 + 500 * t ** 2) * t) * (t / t[-1]) ** 2
    raise ValueError(kind)

# ---------------- 믹싱 ----------------
def mix(duration, narration, events, mood='bright', out_wav='mix.wav', music_file=None):
    """narration: [(시작초, wav경로)], events: [(시작초, 'whoosh'|'pop'|'rise')]
    나레이션이 나오는 동안 배경음악을 자동으로 낮춘다(덕킹)."""
    n = int(duration * SR)
    voice = np.zeros(n, np.float32)
    for st, path in narration:
        v = read_wav(path); a = int(st * SR); e = min(n, a + len(v))
        voice[a:e] += v[:e - a]
    if music_file:  # 대표가 제공한 상업용 허용 음원 (WAV)
        m = read_wav(music_file); reps = int(np.ceil(n / len(m))); music = np.tile(m, reps)[:n]
        music = music / (np.abs(music).max() + 1e-9) * 0.5 * _env(n, 0.5, 1.5)
    else:
        music = bgm(duration, mood)
    # 덕킹: 음성 포락선 기반으로 음악 -12dB
    env = np.convolve(np.abs(voice), np.ones(int(0.05 * SR)) / int(0.05 * SR), 'same')
    duck = np.where(env > 0.01, 0.25, 1.0).astype(np.float32)
    duck = np.convolve(duck, np.ones(int(0.15 * SR)) / int(0.15 * SR), 'same')
    fx = np.zeros(n, np.float32)
    for st, kind in events:
        s = sfx(kind); a = int(st * SR); e = min(n, a + len(s))
        if a < n: fx[a:e] += s[:e - a]
    has_voice = np.abs(voice).max() > 0.01
    y = (voice * 1.0 if has_voice else 0) + music * (0.55 if has_voice else 0.8) * duck + fx * 0.5
    # 음량 정규화: RMS 목표 후 피크 -1dBFS 제한
    rms = np.sqrt(np.mean(y ** 2)) + 1e-9
    y = y * (0.12 / rms)
    peak = np.abs(y).max()
    if peak > 0.89:
        y = y * (0.89 / peak)
    write_wav(out_wav, y)
    return {'duration': duration, 'voice': bool(has_voice), 'peak_db': round(20 * np.log10(np.abs(y).max() + 1e-9), 1),
            'rms_db': round(20 * np.log10(np.sqrt(np.mean(y ** 2)) + 1e-9), 1)}
