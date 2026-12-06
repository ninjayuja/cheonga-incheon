# 인천 애동무당 청아아씨당

`https://ninjayuja.github.io/cheonga-incheon/` 로 서비스되는 정적 사이트입니다.
인천 계양구 작전동(경인교대역 4번 출구 근방) 신당 '인천 애동무당 청아아씨당'의 소개와
2027 정미년 신년운세·띠별운세·신점·고민상담 글을 모아 둡니다.

- 호스팅: GitHub Pages (main 브랜치 루트)
- 빌드: `build.py` (파이썬 표준 라이브러리만 사용, 이미지 변환에 Pillow 선택)
- 문의: 010-2877-6821 (문자)

## 폴더

```
site.json              사이트 설정 · 상담 안내 · 주제(카테고리) · FAQ
build.py               생성기 (index.html, topic/*.html, posts/*.html, guide.html,
                       sitemap.xml, robots.txt, llms.txt, 404.html, favicon)
add_post.py            새 글 추가 (원고 txt + 대표 이미지 → JSON 저장 → 빌드 → 푸시)
assets/style.css       스타일
assets/images/         대표 이미지, og 이미지, hero 이미지
content/posts/*.json   글 원본 (제목·날짜·주제·태그·본문 평문)
posts/*.html           생성 결과 (직접 고치지 말 것)
topic/*.html           주제별 모음 (생성 결과)
```

## 새 글 넣기

```bash
python3 add_post.py --file draft.txt --image photo.jpg --category 신년운세
python3 add_post.py --file draft.txt --image photo.jpg --category 고민상담 --push
```

원고 txt는 첫 줄이 제목이고, 아래 형식을 그대로 쓰면 된다.

- 빈 줄로 문단 나누기
- 짧은 줄이나 이모지로 시작하는 줄은 소제목(h2)
- `- ` 로 시작하면 목록, `1. ` 로 시작하면 단계 목록
- `Q.` / `A.` 로 시작하면 질문·답변 (두 쌍 이상이면 FAQ 구조화 데이터가 붙는다)
- `> ` 로 시작하면 인용 상자
- 맨 아래 `상담 안내` 블록부터는 사이트 공통 안내 상자로 대체되므로 지워도 된다
- 마지막 줄 `#태그 #태그` 는 태그로 들어간다

주제(카테고리)는 `신년운세`, `띠별운세`, `신점·신내림·굿`, `고민상담`, `지역·안내` 다섯 가지다.

## 손으로 빌드만

```bash
python3 build.py
```
