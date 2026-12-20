"""댓글·DM 분류와 답변 초안 (확인된 매장 정보만 사용, 가격·지원금은 금액을 말하지 않음)"""
import hashlib, re

STORE = dict(addr='부산 금정구 금정로 70', way='부산대 부산은행 사거리, 부산은행 대각선 맞은편 20m(두끼 아래층)',
             hours='매일 오전 10시~오후 8시', phone='010-9861-8289')

RULES = [  # (분류, 키워드, 처리)  처리: auto=자동 답변 가능 범위, draft=승인 후 발송, staff=직원 인계
    ('개인정보·법적', r'개인정보|주민|신분증|고소|신고|소송|변호사', 'staff'),
    ('환불·철회·분쟁', r'환불|철회|취소|위약|사기|속았|돈\s*돌려|분쟁|민원', 'staff'),
    ('불만', r'불친절|별로|최악|화나|짜증|실망|불만', 'staff'),
    ('가격·지원금', r'얼마|가격|가겨|금액|지원금|할인|공시|싸게|최저|현금|할부|시세', 'draft'),
    ('요금제', r'요금제|데이터|무제한|5G|LTE|가족결합|결합|인터넷|tv|TV|티비', 'draft'),
    ('영업시간', r'영업|몇\s*시까지|문\s*열|휴무|쉬는|연중무휴', 'auto'),
    ('방문예약', r'예약|방문|가도\s*돼|갈게|오늘|내일', 'draft'),
    ('위치', r'어디|위치|주소|가는\s*길|찾아가|역|주차', 'auto'),
    ('제품 문의', r'아이폰|갤럭시|폴드|플립|재고|색상|컬러|기종|모델', 'draft'),
    ('스팸', r'http|팔로워\s*구매|부업|수익|DM\s*주세요.*협찬|코인', 'skip'),
    ('일반 반응', r'.*', 'auto'),
]

TEMPLATES = {
    '위치': ['{way}에 있어요. 주소는 {addr}입니다 😊', '찾아오실 땐 {way}로 오시면 돼요! ({addr})'],
    '영업시간': ['{hours} 운영해요. 방문 전 {phone}로 연락 주시면 더 편하게 상담받으실 수 있어요.',
               '저희는 {hours} 열려 있어요 🙂'],
    '가격·지원금': ['가격과 지원금은 기종·가입 유형·요금제에 따라 달라서 정확히 확인해 드리는 게 좋아요. 원하시는 기종과 현재 통신사를 DM으로 알려주시면 확인해 드릴게요!',
                '조건마다 금액이 달라져서 댓글로는 정확히 안내드리기 어려워요. 희망 기종·가입 유형을 DM 주시면 바로 확인해 드릴게요.'],
    '요금제': ['사용 패턴에 따라 맞는 요금제가 달라요. 한 달 데이터 사용량과 가족 회선 수를 알려주시면 상담 도와드릴게요!'],
    '방문예약': ['방문 상담 가능해요! 희망 날짜·시간과 원하시는 상담 내용을 DM이나 {phone}로 알려주시면 가능 여부 확인 후 안내드릴게요.'],
    '제품 문의': ['문의 감사해요! 원하시는 기종·색상을 DM으로 알려주시면 매장에서 확인 후 안내해 드릴게요.'],
    '일반 반응': ['감사합니다 😊 도움이 되셨다면 저장해 두고 필요할 때 꺼내 보세요!', '반응 감사해요! 다음 폰 체크노트도 기대해 주세요 🙌',
               '좋게 봐주셔서 감사합니다 🙂'],
    '불만': ['불편을 드려 죄송합니다. 담당자가 직접 확인해 연락드릴 수 있도록 DM으로 연락처를 남겨주시겠어요?'],
}

def classify(text):
    for name, pat, mode in RULES:
        if re.search(pat, text or '', re.I):
            return name, mode
    return '일반 반응', 'auto'

def draft(item, used=None):
    cat, mode = classify(item['text'])
    opts = TEMPLATES.get(cat)
    if mode == 'skip' or not opts:
        return {**item, 'category': cat, 'mode': mode, 'reply': None}
    used = used if used is not None else set()
    # 같은 문장 반복을 피하도록 댓글 ID 기준으로 돌려 쓰고, 이미 쓴 문장은 건너뜀
    k = int(hashlib.md5(item['id'].encode()).hexdigest(), 16)
    for i in range(len(opts)):
        t = opts[(k + i) % len(opts)].format(**STORE)
        if t not in used:
            break
    used.add(t)
    if item['kind'] == 'comment' and item.get('user'):
        t = f"@{item['user']} " + t
    return {**item, 'category': cat, 'mode': mode, 'reply': t}
