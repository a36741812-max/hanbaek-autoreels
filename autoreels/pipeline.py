"""한백 자동 릴스 파이프라인
  python -m autoreels.pipeline build [기획서.json | --next]   제작(나레이션·음악·효과음·자막·썸네일) → docs/media
  python -m autoreels.pipeline publish <id> [--dry]           계정 대조 → 중복 확인 → 공개 주소 확인 → 릴스 게시
  python -m autoreels.pipeline engage [--dry]                 새 댓글·DM 분류, 답변 초안(+허용 범위 자동 답변)
  python -m autoreels.pipeline send-replies [--dry]           승인된 답변 대기열 발송
  python -m autoreels.pipeline check                          연결 진단 (계정·게시 한도)
"""
import glob, json, os, shutil, subprocess, sys, tempfile, datetime as dt
from . import engine as E, audio as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, 'docs', 'media')
POSTS = os.path.join(ROOT, 'data', 'posts')
QUEUE = os.path.join(ROOT, 'data', 'reply_queue.json')
KST = dt.timezone(dt.timedelta(hours=9))

def now(): return dt.datetime.now(KST).isoformat(timespec='seconds')
def jload(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except (FileNotFoundError, json.JSONDecodeError): return d
def jsave(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

def sfx_events(spec):
    ev, t = [], 0.0
    for i, s in enumerate(spec['scenes']):
        if i > 0: ev.append((max(0, t - 0.15), 'whoosh'))
        if s['type'] == 'checklist':
            ev += [(t + 0.4 + k * 0.45, 'pop') for k in range(len(s.get('items', [])))]
        if s['type'] == 'reveal':
            ev.append((t, 'rise'))
        t += s['dur']
    return ev

def build(spec_path):
    spec = jload(spec_path)
    sid = spec.get('id') or os.path.splitext(os.path.basename(spec_path))[0]
    os.makedirs(MEDIA, exist_ok=True)
    tmp = tempfile.mkdtemp()
    # 1) 나레이션: 장면별 TTS → 장면 길이를 음성에 맞춤
    narr, t = [], 0.0
    for i, s in enumerate(spec['scenes']):
        if s.get('say'):
            w = os.path.join(tmp, f'n{i}.wav')
            L = A.tts(s['say'], w)
            s['dur'] = round(max(s['dur'], L + 0.7), 2)
            narr.append((t + 0.25, w))
        t += s['dur']
    total = t
    # 2) 영상 렌더 (무음) → 3) 음악·효과음·나레이션 믹스 → 4) 합성
    silent = os.path.join(tmp, 'v.mp4')
    E.render(spec, silent)
    mixinfo = A.mix(total, narr, sfx_events(spec), spec.get('music_mood', 'bright'), os.path.join(tmp, 'a.wav'),
                    music_file=spec.get('music_file'))
    out = os.path.join(MEDIA, f'{sid}.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', silent, '-i', os.path.join(tmp, 'a.wav'),
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest',
                    '-movflags', '+faststart', out + '.part.mp4'], check=True)
    os.replace(out + '.part.mp4', out)
    # 자막·대본 (엔진이 만든 파일을 같은 이름으로 보관)
    for ext in ('.srt', '_script.txt'):
        src = silent[:-4] + ext
        if os.path.exists(src): shutil.copy(src, os.path.join(MEDIA, sid + ext))
    # 5) 썸네일 = 훅 장면 정지 화면
    thumb_t = min(1.6, spec['scenes'][0]['dur'] - 0.3)
    th, tl = E.TEMPLATES[spec['template']], E.timeline(spec)[0]
    E.frame(spec, E.make_base(th), th, tl, thumb_t).save(os.path.join(MEDIA, f'{sid}.jpg'), quality=90)
    chk = E.check(out, total)
    base = os.environ.get('PAGES_BASE', '').rstrip('/')
    man = {'id': sid, 'built': now(), 'template': spec['template'], 'title': spec.get('title'),
           'caption': spec.get('caption', ''), 'video': f'{base}/media/{sid}.mp4' if base else out,
           'thumb': f'{base}/media/{sid}.jpg' if base else None, 'thumb_offset_ms': int(thumb_t * 1000),
           'check': chk, 'audio': mixinfo, 'tts': os.environ.get('TTS_PROVIDER', 'google' if os.environ.get('GOOGLE_TTS_API_KEY') else 'none'),
           'status': '승인 대기' if chk['ok'] else '제작 실패', 'published': None}
    jsave(os.path.join(POSTS, f'{sid}.json'), man)
    if spec_path.startswith(os.path.join(ROOT, 'specs', 'queue')):
        jsave(os.path.join(ROOT, 'specs', 'done', os.path.basename(spec_path)), jload(spec_path))
        os.remove(spec_path)
    return man

def next_spec():
    q = sorted(glob.glob(os.path.join(ROOT, 'specs', 'queue', '*.json')))
    return q[0] if q else None

def publish(sid, dry=False):
    from . import ig
    man = jload(os.path.join(POSTS, f'{sid}.json'))
    if not man: raise SystemExit(f'제작 기록 없음: {sid}')
    if man.get('published'): raise SystemExit(f"이미 게시됨: {man['published'].get('permalink')}")
    if not man['check']['ok']: raise SystemExit('규격 검사 실패 영상은 게시하지 않음')
    if dry:
        return ig.publish_reel(man['video'], man['caption'], man['thumb_offset_ms'], dry=True)
    me = ig.guard_account()                                   # 계정 대조
    head = man['caption'].strip().split('\n')[0][:40]
    for m in ig.recent_captions(10):                          # 중복 게시 확인
        if head and head in (m.get('caption') or ''):
            raise SystemExit(f"같은 문구의 게시물이 이미 있음: {m.get('permalink')}")
    q = ig.publishing_quota().get('data', [{}])[0]
    if q.get('quota_usage', 0) >= q.get('config', {}).get('quota_total', 100):
        raise SystemExit('게시 한도 초과')
    ig.check_public_video(man['video'])                       # 공개 주소 응답 확인
    media = ig.publish_reel(man['video'], man['caption'], man['thumb_offset_ms'])
    man['published'] = {'at': now(), 'permalink': media.get('permalink'), 'media_id': media.get('id'), 'account': me.get('username')}
    man['status'] = '실제 게시 완료'
    jsave(os.path.join(POSTS, f'{sid}.json'), man)
    return man

def engage(dry=False):
    from . import ig, replies as R
    st = jload(QUEUE, {'last_check': None, 'items': []})
    items = ig.new_comments(st.get('last_check'))
    try:
        items += ig.new_dms()
    except ig.IGError as e:
        print('DM 조회 실패:', e)
    known = {i['id'] for i in st['items']}
    used = {i.get('reply') for i in st['items']}
    auto = os.environ.get('AUTO_REPLY', '0') == '1'
    for it in items:
        if it['id'] in known: continue
        d = R.draft(it, used)
        d['status'] = '직원 인계' if d['mode'] == 'staff' else ('무시(스팸)' if d['mode'] == 'skip' else '승인 대기')
        if auto and d['mode'] == 'auto' and d['reply'] and d['kind'] == 'comment':
            ig.reply_comment(d['id'], d['reply'], dry=dry); d['status'] = '자동 답변 완료'; d['sent'] = now()
        st['items'].append(d)
    st['last_check'] = now()
    jsave(QUEUE, st)
    pend = [i for i in st['items'] if i['status'] in ('승인 대기', '직원 인계')]
    return pend

def send_replies(dry=False):
    from . import ig
    st = jload(QUEUE, {'items': []}); sent = []
    for it in st['items']:
        if it['status'] != '승인 대기' or not it.get('reply'): continue
        if it['kind'] == 'comment': ig.reply_comment(it['id'], it['reply'], dry=dry)
        else: ig.reply_dm(it['user_id'], it['reply'], dry=dry)
        it['status'] = '답변 완료'; it['sent'] = now(); sent.append(it['id'])
    jsave(QUEUE, st); return sent

def md_pending(pend):
    if not pend: return '새 댓글·DM 없음'
    rows = ['| # | 종류 | 고객 | 내용 | 분류 | 답변 초안 / 처리 |', '|---|---|---|---|---|---|']
    for k, i in enumerate(pend, 1):
        rows.append(f"| {k} | {'댓글' if i['kind']=='comment' else 'DM'} | {i.get('user')} | {i['text'][:60]} | {i['category']} | "
                    f"{i['reply'] if i['status']=='승인 대기' else '⚠️ 직원 인계'} |")
    return '\n'.join(rows)

if __name__ == '__main__':
    cmd, args = sys.argv[1], sys.argv[2:]
    dry = '--dry' in args
    if cmd == 'build':
        p = next_spec() if (not args or args[0] == '--next') else os.path.abspath(args[0])
        if not p: print(json.dumps({'built': None, 'reason': '대기 중인 기획서 없음'})); sys.exit(0)
        print(json.dumps(build(p), ensure_ascii=False))
    elif cmd == 'publish':
        print(json.dumps(publish(args[0], dry), ensure_ascii=False, default=str))
    elif cmd == 'engage':
        print(md_pending(engage(dry)))
    elif cmd == 'send-replies':
        print(json.dumps(send_replies(dry), ensure_ascii=False))
    elif cmd == 'check':
        from . import ig
        print(json.dumps({'account': ig.guard_account(), 'quota': ig.publishing_quota()}, ensure_ascii=False))
