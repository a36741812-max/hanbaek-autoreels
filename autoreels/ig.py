"""공식 Instagram API (Instagram 로그인 방식) 연동
필요 권한: instagram_business_basic, instagram_business_content_publish,
          instagram_business_manage_comments, instagram_business_manage_messages
환경변수: IG_ACCESS_TOKEN, IG_USER_ID, IG_EXPECTED_USERNAME(기본 100_1812), IG_API_VERSION(기본 v23.0)
"""
import os, time
import requests

HOST = 'https://graph.instagram.com'

class IGError(RuntimeError):
    pass

def _ver(): return os.environ.get('IG_API_VERSION', 'v23.0')
def _tok(): return os.environ['IG_ACCESS_TOKEN']

def call(method, path, dry=False, **params):
    url = f'{HOST}/{_ver()}/{path.lstrip("/")}'
    if dry:
        return {'dry_run': True, 'method': method, 'url': url, 'params': {k: v for k, v in params.items()}}
    params['access_token'] = _tok()
    for attempt in range(3):  # 일시 오류만 재시도 (최대 3회)
        r = requests.request(method, url, params=params if method == 'GET' else None,
                             data=params if method != 'GET' else None, timeout=60)
        if r.status_code < 500:
            break
        time.sleep(5 * (attempt + 1))
    j = r.json() if r.headers.get('content-type', '').startswith('application/json') else {'raw': r.text}
    if r.status_code >= 400 or 'error' in j:
        err = j.get('error', j)
        # 활동 제한·권한 문제는 재시도하지 않고 즉시 보고
        raise IGError(f"{r.status_code} {err.get('code', '')}/{err.get('error_subcode', '')} {err.get('message', err)}")
    return j

def whoami():
    return call('GET', 'me', fields='user_id,username,account_type')

def guard_account():
    """다른 계정 게시 방지: 토큰의 계정이 기대한 사용자 이름·ID와 같은지 대조"""
    me = whoami()
    exp_user = os.environ.get('IG_EXPECTED_USERNAME', '100_1812')
    exp_id = os.environ.get('IG_USER_ID')
    if me.get('username') != exp_user or (exp_id and str(me.get('user_id')) != str(exp_id)):
        raise IGError(f"계정 불일치: 토큰={me.get('username')}({me.get('user_id')}), 기대={exp_user}({exp_id})")
    return me

def check_public_video(url, tries=30, wait=20):
    """인스타 서버가 가져갈 수 있도록 공개 주소가 video/mp4로 응답하는지 확인 (Pages 배포 대기)"""
    for _ in range(tries):
        try:
            r = requests.head(url, allow_redirects=False, timeout=20)
            if r.status_code == 200 and 'video/mp4' in r.headers.get('content-type', ''):
                return True
        except requests.RequestException:
            pass
        time.sleep(wait)
    raise IGError(f'공개 영상 주소 확인 실패: {url}')

def recent_captions(limit=10):
    j = call('GET', 'me/media', fields='id,caption,permalink,timestamp,media_product_type', limit=limit)
    return j.get('data', [])

def publish_reel(video_url, caption, thumb_offset_ms=1500, cover_url=None, dry=False):
    """2단계 게시: 컨테이너 생성 → 처리 완료 대기 → 게시 → 링크 확인"""
    uid = os.environ['IG_USER_ID']
    params = dict(media_type='REELS', video_url=video_url, caption=caption, share_to_feed='true')
    if cover_url:
        params['cover_url'] = cover_url
    else:
        params['thumb_offset'] = str(thumb_offset_ms)
    if dry:
        return [call('POST', f'{uid}/media', dry=True, **params), call('POST', f'{uid}/media_publish', dry=True, creation_id='<container>')]
    c = call('POST', f'{uid}/media', **params)
    cid = c['id']
    for _ in range(60):  # 최대 약 10분
        st = call('GET', cid, fields='status_code,status')
        if st.get('status_code') == 'FINISHED':
            break
        if st.get('status_code') in ('ERROR', 'EXPIRED'):
            raise IGError(f"영상 처리 실패: {st}")
        time.sleep(10)
    else:
        raise IGError('영상 처리 시간 초과')
    p = call('POST', f'{uid}/media_publish', creation_id=cid)
    media = call('GET', p['id'], fields='id,permalink,timestamp,media_product_type')
    return media

def publishing_quota():
    uid = os.environ['IG_USER_ID']
    return call('GET', f'{uid}/content_publishing_limit', fields='quota_usage,config')

# ---------------- 댓글 ----------------
def new_comments(since_ts=None, media_limit=15):
    me = os.environ.get('IG_EXPECTED_USERNAME', '100_1812')
    out = []
    for m in recent_captions(media_limit):
        j = call('GET', f"{m['id']}/comments", fields='id,text,username,timestamp,replies{username}', limit=50)
        for c in j.get('data', []):
            if c.get('username') == me:
                continue
            replied = any(r.get('username') == me for r in c.get('replies', {}).get('data', []))
            if replied or (since_ts and c['timestamp'] <= since_ts):
                continue
            out.append({'kind': 'comment', 'id': c['id'], 'user': c.get('username'), 'text': c.get('text', ''),
                        'time': c['timestamp'], 'post': m.get('permalink')})
    return out

def reply_comment(comment_id, text, dry=False):
    return call('POST', f'{comment_id}/replies', dry=dry, message=text)

# ---------------- DM (24시간 응답 창 안에서만) ----------------
def new_dms(limit=20):
    uid = os.environ['IG_USER_ID']; me = os.environ.get('IG_EXPECTED_USERNAME', '100_1812')
    j = call('GET', f'{uid}/conversations', platform='instagram', limit=limit,
             fields='id,updated_time,messages.limit(3){id,message,from,created_time}')
    out = []
    for conv in j.get('data', []):
        msgs = conv.get('messages', {}).get('data', [])
        if not msgs:
            continue
        last = msgs[0]
        if last.get('from', {}).get('username') == me:
            continue  # 마지막 메시지가 우리 답장이면 처리 완료
        out.append({'kind': 'dm', 'id': conv['id'], 'user': last['from'].get('username'), 'user_id': last['from'].get('id'),
                    'text': last.get('message', ''), 'time': last.get('created_time')})
    return out

def reply_dm(recipient_id, text, dry=False):
    uid = os.environ['IG_USER_ID']
    import json
    return call('POST', f'{uid}/messages', dry=dry, recipient=json.dumps({'id': recipient_id}),
                message=json.dumps({'text': text}))

# ---------------- 토큰 ----------------
def refresh_token():
    r = requests.get(f'{HOST}/refresh_access_token', params={'grant_type': 'ig_refresh_token', 'access_token': _tok()}, timeout=30)
    j = r.json()
    if 'access_token' not in j:
        raise IGError(f'토큰 갱신 실패: {j}')
    return j
