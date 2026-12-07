#!/usr/bin/env python3
"""인천 애동무당 청아아씨당 — 정적 사이트 빌더.

content/posts/*.json 을 읽어 다음을 만든다.

    index.html                     첫 화면
    topic/<slug>.html              주제별 모음 (신년운세·띠별운세·신점·고민상담·지역안내)
    posts/<slug>.html              글 한 편
    guide.html                     상담 안내 · 오시는 길 · 자주 묻는 질문
    404.html  sitemap.xml  robots.txt  llms.txt

새 글은 add_post.py 로 넣는다.

    python3 build.py
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import date, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
POSTS_DIR = CONTENT / "posts"

SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
BASE = SITE["base_url"].rstrip("/")
KST = timezone(timedelta(hours=9))
TODAY = date.today()

PHONE = SITE["phone"]
TEL = SITE["phone_tel"]
KAKAO_URL = SITE.get("kakao_url", "")
DANGGEUN_URL = SITE.get("danggeun_url", "")
CATS = SITE["categories"]
CAT_BY_NAME = {c["name"]: c for c in CATS}
CAT_BY_SLUG = {c["slug"]: c for c in CATS}
CAT_NAMES = [c["name"] for c in CATS]


# ------------------------------------------------------------------ 글자 도구

_CHO = ["g", "kk", "n", "d", "tt", "r", "m", "b", "pp", "s", "ss", "", "j", "jj",
        "ch", "k", "t", "p", "h"]
_JUNG = ["a", "ae", "ya", "yae", "eo", "e", "yeo", "ye", "o", "wa", "wae", "oe",
         "yo", "u", "wo", "we", "wi", "yu", "eu", "ui", "i"]
_JONG = ["", "k", "k", "ks", "n", "nj", "nh", "t", "l", "lk", "lm", "lb", "ls",
         "lt", "lp", "lh", "m", "p", "ps", "t", "t", "ng", "t", "t", "k", "t", "p", "h"]


def romanize(text: str) -> str:
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            i = code - 0xAC00
            out.append(_CHO[i // 588] + _JUNG[(i % 588) // 28] + _JONG[i % 28])
        elif ch.isascii() and (ch.isalnum() or ch in " -_"):
            out.append(ch)
        else:
            out.append(" ")
    return "".join(out)


def slugify(text: str, max_len: int = 46) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", romanize(text).lower()).strip("-")
    if len(s) > max_len:
        s = s[:max_len].rstrip("-")
        if "-" in s:
            s = s[: s.rfind("-")]
    return s or "post"


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def curly(text: str) -> str:
    return re.sub(r'"([^"\n]+)"', "\u201c\\1\u201d", text)


def kr_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}년 {d.month}월 {d.day}일"


def dot_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}.{d.month:02d}.{d.day:02d}"


def minutes(body: str) -> int:
    return max(1, round(len(re.sub(r"\s+", "", body)) / 480))


def iso(iso_day: str, hour: int = 8) -> str:
    return f"{iso_day}T{hour:02d}:00:00+09:00"


# ------------------------------------------------------------------ 본문 해석

E_HEAD = re.compile(r"^[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
BULLET = re.compile(r"^[-•]\s+")
NUMBERED = re.compile(r"^(\d+)[.)]\s+")
QA = re.compile(r"^(Q\d*\.|A\.)\s*(.+)$")
END_PUNCT = re.compile(r"[.?!…”\"']\s*$")
MD_HEAD = re.compile(r"^(#{2,3})\s+(.*)$")


def is_head(line: str) -> bool:
    s = line.strip()
    if not s or BULLET.match(s) or NUMBERED.match(s) or QA.match(s):
        return False
    if MD_HEAD.match(s) or E_HEAD.match(s):
        return True
    return len(s) <= 46 and not END_PUNCT.search(s)


def inline(text: str) -> str:
    return esc(curly(text))


def render_body(text: str) -> tuple[str, list[tuple[str, int]]]:
    """평문 원고 → (HTML, [(소제목, 번호)])."""
    text = text.replace("\r\n", "\n").strip()
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    out: list[str] = []
    heads: list[tuple[str, int]] = []

    for block in blocks:
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        i = 0
        while i < len(lines):
            line = lines[i]

            if BULLET.match(line):
                items = []
                while i < len(lines) and BULLET.match(lines[i]):
                    items.append(inline(BULLET.sub("", lines[i], count=1)))
                    i += 1
                out.append('<ul class="list">\n' + "\n".join(f"  <li>{it}</li>" for it in items) + "\n</ul>")
                continue

            if NUMBERED.match(line):
                items, nums = [], []
                while i < len(lines) and NUMBERED.match(lines[i]):
                    nums.append(NUMBERED.match(lines[i]).group(1))
                    items.append(inline(NUMBERED.sub("", lines[i], count=1)))
                    i += 1
                if len(items) >= 2:
                    out.append('<ol class="steps">\n' + "\n".join(
                        f'  <li><span class="n">{n}</span><span>{t}</span></li>'
                        for n, t in zip(nums, items)) + "\n</ol>")
                    continue
                desc = []
                while i < len(lines) and not (
                    BULLET.match(lines[i]) or NUMBERED.match(lines[i])
                    or QA.match(lines[i]) or is_head(lines[i])
                ):
                    desc.append(inline(lines[i]))
                    i += 1
                d = f'<p class="step-note">{" ".join(desc)}</p>' if desc else ""
                out.append('<div class="step-one"><p class="step-one-t">'
                           f'<span class="n">{esc(nums[0])}</span>{items[0]}</p>{d}</div>')
                continue

            m = QA.match(line)
            if m:
                mark, rest = m.group(1), m.group(2)
                cls = "q" if mark.startswith("Q") else "a"
                out.append(f'<p class="qa {cls}"><span class="qm">{esc(mark)}</span> {inline(rest)}</p>')
                i += 1
                continue

            if line.startswith("> "):
                buf = []
                while i < len(lines) and lines[i].startswith("> "):
                    buf.append(inline(lines[i][2:]))
                    i += 1
                out.append('<blockquote class="pull">' + "<br>".join(buf) + "</blockquote>")
                continue

            if line.startswith("※") or line.startswith("!"):
                out.append(f'<p class="notice">{inline(line.lstrip("!").strip())}</p>')
                i += 1
                continue

            if is_head(line):
                md = MD_HEAD.match(line)
                label = md.group(2) if md else line
                heads.append((label, len(heads) + 1))
                out.append(f'<h2 id="s{len(heads)}">{inline(label)}</h2>')
                i += 1
                continue

            buf = [line]
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if (BULLET.match(nxt) or NUMBERED.match(nxt) or QA.match(nxt)
                        or is_head(nxt) or nxt.startswith("> ") or nxt.startswith("※")):
                    break
                buf.append(nxt)
                i += 1
            out.append("<p>" + inline(" ".join(buf)) + "</p>")

    return "\n".join(out), heads


# ------------------------------------------------------------------ 글 읽기

def load_posts() -> list[dict]:
    posts = []
    for path in sorted(POSTS_DIR.glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        p.setdefault("tags", [])
        p.setdefault("category", CAT_NAMES[0])
        p.setdefault("image_alt", p["title"])
        p.setdefault("order", 0)
        posts.append(p)
    posts.sort(key=lambda p: (p["date"], p.get("order", 0), p["slug"]), reverse=True)
    return posts


def summary(post: dict, limit: int | None = None) -> str:
    text = (post.get("description") or "").strip()
    if not text:
        html_body, _ = render_body(post["body"])
        text = re.sub(r"<[^>]+>", "", html_body)
        text = re.sub(r"\s+", " ", text).strip()[:150]
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def cat_of(post: dict) -> dict:
    return CAT_BY_NAME.get(post["category"], CATS[0])


# ------------------------------------------------------------------ 공통 조각

def nav_html(root: str) -> str:
    items = "".join(
        f'<a href="{root}topic/{c["slug"]}.html">{esc(c["name"])}</a>' for c in CATS
    )
    return items + f'<a href="{root}guide.html">상담 안내</a>'


def topstrip(root: str) -> str:
    return f"""<div class="topstrip">
  <div class="shell strip-in">
    <p><span class="dot" aria-hidden="true"></span>{esc(SITE["year_label"])} 신년운세 상담 · <a href="tel:{TEL}">{esc(PHONE)}</a> <span class="sep">문자 환영</span></p>
    <p class="strip-links">
      <a href="{esc(KAKAO_URL)}" target="_blank" rel="noopener">카카오톡</a>
      <a href="{esc(DANGGEUN_URL)}" target="_blank" rel="noopener">당근마켓</a>
    </p>
  </div>
</div>"""


def header(root: str) -> str:
    return f"""{topstrip(root)}
<header class="masthead">
  <div class="shell masthead-in">
    <a class="brand" href="{root}index.html">
      <span class="brand-mark" aria-hidden="true">蓮</span>
      <span class="brand-copy">
        <strong>{esc(SITE["site_name"])}</strong>
        <small>{esc(SITE["tagline"])}</small>
      </span>
    </a>
    <nav class="gnav" aria-label="주제별 글">{nav_html(root)}</nav>
  </div>
</header>"""


def sticky(root: str) -> str:
    return f"""<div class="thumbbar" role="group" aria-label="상담 문의 바로가기">
  <a href="tel:{TEL}" class="tb tb-call"><span aria-hidden="true">☎</span>전화</a>
  <a href="sms:{TEL}" class="tb tb-sms"><span aria-hidden="true">✉</span>문자</a>
  <a href="{esc(KAKAO_URL)}" class="tb tb-kakao" target="_blank" rel="noopener"><span aria-hidden="true">💬</span>카카오</a>
  <a href="{esc(DANGGEUN_URL)}" class="tb tb-dang" target="_blank" rel="noopener"><span aria-hidden="true">🥕</span>당근</a>
</div>"""


def footer(root: str) -> str:
    return f"""<footer class="foot">
  <div class="shell foot-in">
    <div class="foot-brand">
      <p class="fb-name">{esc(SITE["site_name"])}</p>
      <p class="fb-line">{esc(SITE["address_locality"])} · {esc(SITE["near_station"])}</p>
      <p class="fb-line">1대1 대면점사 · 전화점사 · 상담 약 1시간</p>
    </div>
    <div class="foot-links">
      <a href="tel:{TEL}">{esc(PHONE)}</a>
      <a href="{esc(KAKAO_URL)}" target="_blank" rel="noopener">카카오톡 오픈채팅</a>
      <a href="{esc(DANGGEUN_URL)}" target="_blank" rel="noopener">당근마켓 비즈프로필</a>
      <a href="{esc(SITE.get("blog_url", ""))}" target="_blank" rel="noopener">네이버 블로그</a>
      <a href="{root}guide.html">상담 안내</a>
    </div>
  </div>
  <div class="shell foot-fine">
    <p>이 사이트의 글과 사진은 {esc(SITE["site_short"])}의 것입니다. 신점은 미래를 정해 두는 일이 아니라, 지금의 마음을 정리하는 자리입니다.</p>
    <p>© {TODAY.year} {esc(SITE["site_name"])}</p>
  </div>
</footer>
{sticky(root)}"""


def cta_block(root: str, *, title: str = "상담 문의", lead: str = "") -> str:
    lead = lead or "문자 한 통이면 충분합니다. 지금 마음에 걸리는 일 하나를 적어 보내 주세요."
    return f"""<aside class="cta-card">
  <div class="cta-copy">
    <p class="cta-kicker">{esc(SITE["year_label"])} · 1대1 신점</p>
    <h2>{esc(title)}</h2>
    <p>{esc(lead)}</p>
  </div>
  <div class="cta-acts">
    <a class="btn btn-solid" href="tel:{TEL}">전화 {esc(PHONE)}</a>
    <a class="btn btn-line" href="sms:{TEL}">문자로 예약</a>
    <a class="btn btn-line" href="{esc(KAKAO_URL)}" target="_blank" rel="noopener">카카오톡 오픈채팅</a>
    <a class="btn btn-line" href="{esc(DANGGEUN_URL)}" target="_blank" rel="noopener">당근마켓 예약</a>
  </div>
</aside>"""


def counsel_panel() -> str:
    c = SITE["counsel"]
    rows = "\n".join(
        f'      <div class="cr"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in c["rows"]
    )
    return f"""<section class="counsel" id="counsel" aria-labelledby="counsel-h">
  <p class="sec-kicker">문의 안내</p>
  <h2 id="counsel-h">{esc(c["title"])}</h2>
  <dl class="counsel-rows">
{rows}
  </dl>
  <div class="counsel-acts">
    <a class="btn btn-solid" href="tel:{TEL}">전화 {esc(PHONE)}</a>
    <a class="btn btn-line" href="sms:{TEL}">문자로 예약</a>
    <a class="btn btn-line" href="{esc(KAKAO_URL)}" target="_blank" rel="noopener">카카오톡 {esc(SITE["kakao"])}</a>
    <a class="btn btn-line" href="{esc(DANGGEUN_URL)}" target="_blank" rel="noopener">당근마켓 {esc(SITE["danggeun"])}</a>
  </div>
  <p class="counsel-note">상담 중에는 전화를 받기 어려울 수 있습니다. 문자를 남겨 주시면 확인 후 연락드립니다.</p>
</section>"""


def area_strip() -> str:
    a = SITE["areas"]
    inch = " · ".join(a["incheon"])
    near = " · ".join(a["nearby"])
    return f"""<section class="areas" aria-labelledby="areas-h">
  <p class="sec-kicker">오시는 길</p>
  <h2 id="areas-h">인천 전지역에서 오실 수 있습니다</h2>
  <div class="area-cols">
    <div>
      <h3>인천</h3>
      <p>{esc(inch)}</p>
    </div>
    <div>
      <h3>인근 경기·서울</h3>
      <p>{esc(near)}</p>
    </div>
  </div>
  <p class="area-note">지하철 인천1호선 <strong>경인교대역 4번 출구</strong>에서 도보 몇 분, 작전동과 계산동 경계에 있습니다.
  멀리서 오시는 분은 방문 전에 문자로 연락 주시면 가장 편한 길을 알려 드립니다.</p>
</section>"""


def faq_html(items: list, root: str = "") -> str:
    blocks = "\n".join(
        f"""    <details class="faq-item">
      <summary>{esc(q)}</summary>
      <div class="faq-a"><p>{esc(a)}</p></div>
    </details>""" for q, a in items
    )
    return f"""<section class="faq" aria-labelledby="faq-h">
  <p class="sec-kicker">자주 묻는 질문</p>
  <h2 id="faq-h">궁금한 것부터 편하게</h2>
{blocks}
</section>"""


def head_html(*, title: str, desc: str, canonical: str, root: str, og_image: str,
              og_type: str = "website", jsonld: str = "", extra: str = "",
              og_w: int = 1200, og_h: int = 630) -> str:
    ld = ('\n<script type="application/ld+json">\n' + jsonld + "\n</script>") if jsonld.strip() else ""
    verif = ""
    for key in ("google_site_verification", "naver_site_verification", "daum_site_verification"):
        val = (SITE.get(key) or "").strip()
        if val:
            name = key.replace("_", "-")
            verif += f'\n<meta name="{name}" content="{esc(val)}" />'

    return f"""<!DOCTYPE html>
<html lang="{SITE["lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta name="author" content="{esc(SITE["site_name"])}">
<meta name="theme-color" content="#28463b">{verif}
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{esc(SITE["site_name"])}">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="{og_w}">
<meta property="og:image:height" content="{og_h}">
<meta property="og:url" content="{esc(canonical)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(og_image)}">{extra}
<link rel="icon" href="{root}assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}assets/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=Gowun+Dodum&display=swap">
<link rel="stylesheet" href="{root}assets/style.css">{ld}
</head>"""


# ------------------------------------------------------------------ 구조화 데이터

def business_node() -> dict:
    return {
        "@context": "https://schema.org",
        "@type": ["LocalBusiness", "ProfessionalService"],
        "@id": f"{BASE}/#business",
        "name": SITE["site_name"],
        "alternateName": ["청아아씨당", "인천 애동무당 청아아씨당"],
        "description": SITE["description"],
        "url": f"{BASE}/",
        "image": f"{BASE}/{SITE['og_image']}",
        "logo": f"{BASE}/{SITE['og_image']}",
        "telephone": TEL,
        "address": {
            "@type": "PostalAddress",
            "streetAddress": "경인교대역 4번 출구 근방",
            "addressLocality": "인천광역시 계양구 작전동",
            "addressRegion": "인천광역시",
            "addressCountry": "KR",
        },
        "geo": {"@type": "GeoCoordinates", "latitude": 37.5421, "longitude": 126.7219},
        "areaServed": [
            {"@type": "City", "name": "인천광역시"},
            {"@type": "AdministrativeArea", "name": "인천광역시 계양구"},
            {"@type": "AdministrativeArea", "name": "인천광역시 부평구"},
            {"@type": "AdministrativeArea", "name": "인천광역시 서구"},
            {"@type": "AdministrativeArea", "name": "인천광역시 남동구"},
            {"@type": "AdministrativeArea", "name": "인천광역시 미추홀구"},
            {"@type": "AdministrativeArea", "name": "인천광역시 연수구"},
            {"@type": "Place", "name": "인천 계양구 작전동"},
            {"@type": "City", "name": "김포시"},
            {"@type": "City", "name": "부천시"},
            {"@type": "City", "name": "고양시"},
            {"@type": "AdministrativeArea", "name": "서울특별시 강서구"},
            {"@type": "AdministrativeArea", "name": "서울특별시 양천구"},
        ],
        "knowsLanguage": ["ko"],
        "priceRange": "상담 문의",
        "currenciesAccepted": "KRW",
        "paymentAccepted": "현금, 계좌이체",
        "sameAs": [u for u in (SITE.get("kakao_url"), SITE.get("danggeun_url"),
                               SITE.get("blog_url")) if u],
        "contactPoint": [{
            "@type": "ContactPoint",
            "telephone": TEL,
            "contactType": "예약·상담",
            "availableLanguage": ["ko"],
            "areaServed": "KR",
        }],
        "makesOffer": [
            {"@type": "Offer", "itemOffered": {"@type": "Service", "name": n}}
            for n in ("2027 정미년 신년운세", "띠별운세", "신점 상담", "전화점사",
                      "사업·재물·이직 상담", "연애·궁합 상담", "이사·택일 상담")
        ],
        "openingHoursSpecification": [{
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "description": "예약제로 운영하며, 문자로 시간을 정합니다.",
        }],
    }


def faq_node(items: list, page_id: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "@id": page_id,
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in items
        ],
    }


def extract_faq(body: str) -> list[tuple[str, str]]:
    lines = [ln.strip() for ln in body.split("\n")]
    pairs = []
    for i, ln in enumerate(lines):
        m = re.match(r"^Q\d*\.\s*(.+)$", ln)
        if not m:
            continue
        for nxt in lines[i + 1:i + 3]:
            a = re.match(r"^A\.\s*(.+)$", nxt)
            if a:
                pairs.append((m.group(1).strip(), a.group(1).strip()))
                break
    return pairs


def post_ld(post: dict, desc: str) -> str:
    url = f"{BASE}/posts/{post['slug']}.html"
    cat = cat_of(post)
    graph = [{
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "@id": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "headline": post["title"],
        "description": desc,
        "image": {"@type": "ImageObject", "url": f"{BASE}/{post['image']}",
                  "width": post.get("image_width", 1200), "height": post.get("image_height", 675)},
        "datePublished": iso(post["date"]),
        "dateModified": iso(post.get("updated", post["date"])),
        "author": {"@type": "Person", "name": "청아아씨", "url": f"{BASE}/guide.html"},
        "publisher": {"@type": "Organization", "@id": f"{BASE}/#business", "name": SITE["site_name"],
                      "logo": {"@type": "ImageObject", "url": f"{BASE}/{SITE['og_image']}"}},
        "articleSection": post["category"],
        "keywords": ", ".join(post["tags"]),
        "wordCount": len(re.sub(r"\s+", "", post["body"])),
        "inLanguage": "ko",
        "isPartOf": {"@type": "Blog", "name": SITE["site_name"], "url": f"{BASE}/"},
        "about": [{"@type": "Thing", "name": t} for t in post["tags"][:6]],
    }, {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "인천 애동무당 청아아씨당", "item": f"{BASE}/"},
            {"@type": "ListItem", "position": 2, "name": post["category"],
             "item": f"{BASE}/topic/{cat['slug']}.html"},
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": url},
        ],
    }, business_node()]
    faq = extract_faq(post["body"])
    if len(faq) >= 2:
        graph.insert(2, faq_node(faq, f"{url}#faq"))
    return json.dumps(graph, ensure_ascii=False, indent=2)


# ------------------------------------------------------------------ 첫 화면

def cheer_section(posts: list[dict]) -> str:
    picks = [p for p in posts if p["category"] == "신년운세"][:3]
    if not picks:
        return ""
    rows = "\n".join(
        f'      <li><a href="posts/{p["slug"]}.html"><span class="t">{esc(p["title"])}</span>'
        f'<span class="d">{dot_date(p["date"])}</span></a></li>' for p in picks
    )
    return f"""<section class="newyear" aria-labelledby="ny-h">
  <div class="shell ny-in">
    <div class="ny-head">
      <p class="sec-kicker light">2027 정미년 · 붉은 양의 해</p>
      <h2 id="ny-h">새해 운은 입춘에 열립니다</h2>
      <p>12월과 1월에 미리 펼쳐 보면, 무엇을 먼저 챙기고 무엇을 잠시 내려 둘지 정할 수 있습니다. 일·재물·관계·건강 네 갈래로 한 시간 동안 천천히 짚어 드립니다.</p>
      <a class="btn btn-warm" href="topic/sinnyeon-unse.html">신년운세 글 모아 보기</a>
    </div>
    <ul class="ny-list">
{rows}
    </ul>
  </div>
</section>"""


def render_home(posts: list[dict]) -> str:
    by_cat = {c["name"]: [p for p in posts if p["category"] == c["name"]] for c in CATS}
    worries = [
        ("일과 돈", "회사를 그만둘지, 사업을 넓힐지, 올해 돈이 어디서 새는지"),
        ("사람", "헤어진 사람, 만나는 사람, 가족과 부딪히는 말들"),
        ("집과 자리", "이사 날짜, 가게 자리, 계약서에 도장 찍는 시기"),
        ("몸과 마음", "설명이 안 되는 답답함, 자꾸 겹치는 꿈, 잠이 얕은 밤"),
    ]
    worry_html = "\n".join(
        f'      <li><span class="w-t">{esc(t)}</span><span class="w-d">{esc(d)}</span></li>'
        for t, d in worries
    )

    cat_blocks = []
    for n, c in enumerate(CATS, 1):
        items = by_cat.get(c["name"], [])[:4]
        rows = "\n".join(
            f"""        <li class="p-row">
          <a href="posts/{p["slug"]}.html">
            <span class="p-date">{dot_date(p["date"])}</span>
            <span class="p-title">{esc(p["title"])}</span>
            <span class="p-desc">{esc(summary(p, 76))}</span>
          </a>
        </li>""" for p in items
        ) or '        <li class="p-empty">이 주제의 글을 준비하고 있습니다.</li>'
        total = len(by_cat.get(c["name"], []))
        cat_blocks.append(f"""  <section class="cat-block" id="{c["slug"]}" aria-labelledby="ch-{c["slug"]}">
    <div class="cat-head">
      <span class="cat-no" aria-hidden="true">{n:02d}</span>
      <div>
        <p class="sec-kicker">{esc(c["kicker"])}</p>
        <h2 id="ch-{c["slug"]}">{esc(c["name"])}</h2>
        <p class="cat-sub">{esc(c["sub"])}</p>
      </div>
    </div>
    <ul class="p-list">
{rows}
    </ul>
    <a class="more" href="topic/{c["slug"]}.html">{esc(c["name"])} 글 {total}편 모두 보기 <span aria-hidden="true">→</span></a>
  </section>""")

    ld = json.dumps([
        business_node(),
        faq_node(SITE["faq"], f"{BASE}/#faq"),
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "@id": f"{BASE}/#site",
            "name": SITE["site_name"],
            "url": f"{BASE}/",
            "inLanguage": "ko",
            "publisher": {"@id": f"{BASE}/#business"},
        },
        {
            "@context": "https://schema.org",
            "@type": "Blog",
            "name": SITE["site_name"],
            "url": f"{BASE}/",
            "inLanguage": "ko",
            "blogPost": [
                {"@type": "BlogPosting", "headline": p["title"],
                 "url": f"{BASE}/posts/{p['slug']}.html",
                 "datePublished": iso(p["date"]),
                 "image": f"{BASE}/{p['image']}"}
                for p in posts[:12]
            ],
        },
    ], ensure_ascii=False, indent=2)

    return f"""{head_html(title=f'{SITE["site_name"]} — 인천 계양구 작전동 신점, 2027 정미년 신년운세',
                      desc=SITE["description"], canonical=f"{BASE}/", root="",
                      og_image=f"{BASE}/{SITE['og_image']}", jsonld=ld)}
<body class="home">
{header("")}
<main id="main">

  <section class="hero">
    <div class="shell hero-grid">
      <div class="hero-copy">
        <p class="hero-kicker">{esc(SITE["tagline"])}</p>
        <h1>말이 막힐 때,<br><em>먼저 들어 주는</em> 자리</h1>
        <p class="hero-lead">{esc(SITE["intro"])}</p>
        <div class="hero-acts">
          <a class="btn btn-solid" href="tel:{TEL}">전화 {esc(PHONE)}</a>
          <a class="btn btn-line" href="sms:{TEL}">문자로 예약</a>
        </div>
        <p class="hero-mini">카카오톡 오픈채팅 · 당근마켓 비즈프로필로도 문의하실 수 있습니다</p>
      </div>
      <figure class="hero-fig">
        <img src="{esc(SITE["hero_image"])}" alt="{esc(SITE["hero_alt"])}" width="1200" height="1500" loading="eager" decoding="async">
        <figcaption>{esc(SITE["address_locality"])} · {esc(SITE["near_station"])}</figcaption>
      </figure>
    </div>
    <div class="shell facts">
      <div class="fact"><strong>1대1</strong><span>대면점사 · 전화점사</span></div>
      <div class="fact"><strong>약 1시간</strong><span>한 분만 모시고</span></div>
      <div class="fact"><strong>생시 없이</strong><span>태어난 시간 몰라도</span></div>
      <div class="fact"><strong>양말 필수</strong><span>맨발 입장은 어렵습니다</span></div>
    </div>
  </section>

  <section class="worries">
    <div class="shell">
      <p class="sec-kicker">이런 이야기로 오십니다</p>
      <h2>거창한 고민이 아니어도 괜찮습니다</h2>
      <ul class="worry-grid">
{worry_html}
      </ul>
    </div>
  </section>

{cheer_section(posts)}

  <div class="shell cat-wrap">
{chr(10).join(cat_blocks)}
  </div>

  <div class="shell">
{counsel_panel()}
{area_strip()}
{faq_html(SITE["faq"])}
{cta_block("")}
  </div>
</main>
{footer("")}
</body>
</html>
"""


# ------------------------------------------------------------------ 주제 페이지

def render_topic(c: dict, posts: list[dict]) -> str:
    mine = [p for p in posts if p["category"] == c["name"]]
    url = f"{BASE}/topic/{c['slug']}.html"
    rows = "\n".join(
        f"""      <li class="t-row">
        <a href="../posts/{p["slug"]}.html">
          <img src="../{p["image"]}" alt="{esc(p["image_alt"])}" loading="lazy" decoding="async">
          <span class="t-body">
            <span class="t-date">{dot_date(p["date"])} · 약 {minutes(p["body"])}분</span>
            <span class="t-title">{esc(p["title"])}</span>
            <span class="t-desc">{esc(summary(p, 92))}</span>
          </span>
        </a>
      </li>""" for p in mine
    ) or '      <li class="p-empty">이 주제의 글을 준비하고 있습니다.</li>'
    points = "".join(f"<li>{esc(t)}</li>" for t in c.get("points", []))
    others = [x for x in CATS if x["slug"] != c["slug"]]
    other_links = "".join(
        f'<a href="{x["slug"]}.html">{esc(x["name"])}</a>' for x in others
    )
    ld = json.dumps([
        {"@context": "https://schema.org", "@type": "CollectionPage", "@id": url,
         "name": f'{c["name"]} — {SITE["site_name"]}', "url": url,
         "description": c["intro"][:150], "inLanguage": "ko",
         "isPartOf": {"@id": f"{BASE}/#site"}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList",
         "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": SITE["site_name"], "item": f"{BASE}/"},
             {"@type": "ListItem", "position": 2, "name": c["name"], "item": url}]},
        faq_node(c["faq"], f"{url}#faq"),
        business_node(),
    ], ensure_ascii=False, indent=2)

    return f"""{head_html(title=f'{c["name"]} — {SITE["site_name"]} · 인천 계양구 작전동',
                      desc=f'{c["name"]}: {c["sub"]}. {c["intro"][:90]}',
                      canonical=url, root="../", og_image=f"{BASE}/{SITE['og_image']}", jsonld=ld)}
<body class="topic">
{header("../")}
<main id="main" class="shell">
  <nav class="crumb" aria-label="현재 위치">
    <a href="../index.html">{esc(SITE["site_short"])}</a><span aria-hidden="true">›</span><b>{esc(c["name"])}</b>
  </nav>
  <header class="topic-head">
    <p class="sec-kicker">{esc(c["kicker"])}</p>
    <h1>{esc(c["name"])}</h1>
    <p class="topic-sub">{esc(c["sub"])}</p>
  </header>
  <div class="topic-grid">
    <div class="topic-intro">
      <p>{esc(c["intro"])}</p>
    </div>
    <aside class="topic-side">
      <p class="ts-t">이 주제에서 다루는 것</p>
      <ul class="point-list">{points}</ul>
      <a class="btn btn-solid btn-sm" href="tel:{TEL}">전화 {esc(PHONE)}</a>
      <a class="btn btn-line btn-sm" href="sms:{TEL}">문자로 예약</a>
    </aside>
  </div>
  <section class="topic-posts" aria-labelledby="tp-h">
    <h2 id="tp-h">{esc(c["name"])} 글 {len(mine)}편</h2>
    <ul class="t-list">
{rows}
    </ul>
  </section>
{faq_html(c["faq"])}
{cta_block("../")}
  <nav class="other-cats" aria-label="다른 주제">
    <p>다른 주제로 보기</p>
    {other_links}
  </nav>
</main>
{footer("../")}
</body>
</html>
"""


# ------------------------------------------------------------------ 글 페이지

def render_post(post: dict, prev: dict | None, nxt: dict | None, related: list[dict]) -> str:
    desc = summary(post)
    url = f"{BASE}/posts/{post['slug']}.html"
    c = cat_of(post)
    body_html, heads = render_body(post["body"])
    w, h = post.get("image_width"), post.get("image_height")
    dims = f' width="{w}" height="{h}"' if w and h else ""

    toc = ""
    if len(heads) >= 4:
        items = "".join(f'<li><a href="#s{i}">{esc(t)}</a></li>' for t, i in heads)
        toc = f"""    <nav class="toc" aria-labelledby="toc-h">
      <p id="toc-h">이 글에서 다루는 것</p>
      <ol>{items}</ol>
    </nav>"""

    tags = "".join(f'<li><a href="../topic/{c["slug"]}.html">#{esc(t)}</a></li>' for t in post["tags"])
    tag_meta = "\n".join(f'<meta property="article:tag" content="{esc(t)}">' for t in post["tags"])
    extra = f"""
<meta property="article:published_time" content="{iso(post["date"])}">
<meta property="article:modified_time" content="{iso(post.get("updated", post["date"]))}">
<meta property="article:section" content="{esc(post["category"])}">
{tag_meta}"""

    nav = []
    if prev:
        nav.append(f'<a class="pn prev" href="{prev["slug"]}.html"><span>이전 글</span><strong>{esc(prev["title"])}</strong></a>')
    if nxt:
        nav.append(f'<a class="pn next" href="{nxt["slug"]}.html"><span>다음 글</span><strong>{esc(nxt["title"])}</strong></a>')
    nav_html = f'  <nav class="post-nav" aria-label="글 이동">\n    {"".join(nav)}\n  </nav>' if nav else ""

    rel = "\n".join(
        f"""      <li><a href="{p["slug"]}.html"><span class="r-cat">{esc(p["category"])}</span>
        <span class="r-t">{esc(p["title"])}</span></a></li>""" for p in related
    )
    rel_html = f"""  <section class="related" aria-labelledby="rel-h">
    <p class="sec-kicker">함께 보면 좋은 글</p>
    <h2 id="rel-h">{esc(c["name"])}에서 더</h2>
    <ul>
{rel}
    </ul>
  </section>""" if related else ""

    return f"""{head_html(title=f'{post["title"]} — {SITE["site_short"]}', desc=desc, canonical=url,
                      root="../", og_image=f"{BASE}/{post['image']}", og_type="article",
                      jsonld=post_ld(post, desc), extra=extra,
                      og_w=post.get("image_width", 1200), og_h=post.get("image_height", 630))}
<body class="post">
{header("../")}
<main id="main" class="shell post-shell">
  <nav class="crumb" aria-label="현재 위치">
    <a href="../index.html">{esc(SITE["site_short"])}</a><span aria-hidden="true">›</span>
    <a href="../topic/{c["slug"]}.html">{esc(post["category"])}</a>
  </nav>
  <article class="entry">
    <header class="entry-head">
      <p class="entry-cat"><a href="../topic/{c["slug"]}.html">{esc(post["category"])}</a></p>
      <h1>{esc(post["title"])}</h1>
      <p class="entry-meta">
        <time datetime="{post["date"]}">{kr_date(post["date"])}</time>
        <span aria-hidden="true">·</span><span>약 {minutes(post["body"])}분</span>
        <span aria-hidden="true">·</span><span>{esc(SITE["site_short"])} 청아아씨</span>
      </p>
      <p class="entry-lead">{esc(desc)}</p>
    </header>
    <figure class="entry-fig">
      <img src="../{post["image"]}" alt="{esc(post["image_alt"])}"{dims} loading="eager" decoding="async">
    </figure>
{toc}
    <div class="entry-body">
{body_html}
    </div>
    <footer class="entry-foot">
      <ul class="tag-row">{tags}</ul>
    </footer>
  </article>
{counsel_panel()}
{cta_block("../")}
{rel_html}
{nav_html}
</main>
{footer("../")}
</body>
</html>
"""


# ------------------------------------------------------------------ 안내 페이지

def render_guide(posts: list[dict]) -> str:
    url = f"{BASE}/guide.html"
    steps = [
        ("문자로 시간 정하기", f"{PHONE}로 이름, 생년월일, 궁금한 일 한 가지를 적어 보내 주세요. 상담 중에는 전화를 받기 어려워 문자를 먼저 확인합니다."),
        ("오시는 길 확인하기", "인천1호선 경인교대역 4번 출구에서 도보 몇 분입니다. 차로 오시면 주변 공영주차장을 알려 드립니다."),
        ("양말 챙겨 오시기", "신당 안에서는 맨발로 들어가지 않습니다. 양말을 꼭 챙겨 주세요."),
        ("한 시간 이야기 나누기", "1대1로 한 분만 모십니다. 고민을 정리해 오시면 더 깊이 볼 수 있지만, 아무것도 준비하지 않으셔도 괜찮습니다."),
        ("돌아가신 뒤 정리", "상담에서 나온 이야기 중 지금 할 수 있는 일 한두 가지를 적어 드립니다. 결정은 천천히 하셔도 됩니다."),
    ]
    step_html = "\n".join(
        f"""      <li><span class="n">{i}</span><div><h3>{esc(t)}</h3><p>{esc(d)}</p></div></li>"""
        for i, (t, d) in enumerate(steps, 1)
    )
    ld = json.dumps([business_node(), faq_node(SITE["faq"], f"{url}#faq"),
                     {"@context": "https://schema.org", "@type": "WebPage", "@id": url,
                      "name": f'상담 안내 — {SITE["site_name"]}', "url": url, "inLanguage": "ko"}],
                    ensure_ascii=False, indent=2)
    return f"""{head_html(title=f'상담 안내 · 오시는 길 — {SITE["site_name"]}',
                      desc="인천 애동무당 청아아씨당 상담 안내. 예약 010-2877-6821 문자, 1대1 대면점사·전화점사 약 1시간, 생시를 몰라도 가능, 양말 착용 필수, 경인교대역 4번 출구 근방.",
                      canonical=url, root="", og_image=f"{BASE}/{SITE['og_image']}", jsonld=ld)}
<body class="guide">
{header("")}
<main id="main" class="shell">
  <nav class="crumb" aria-label="현재 위치">
    <a href="index.html">{esc(SITE["site_short"])}</a><span aria-hidden="true">›</span><b>상담 안내</b>
  </nav>
  <header class="topic-head">
    <p class="sec-kicker">처음 오시는 분께</p>
    <h1>상담 안내</h1>
    <p class="topic-sub">예약부터 상담이 끝난 뒤까지, 있는 그대로 적어 두었습니다.</p>
  </header>
{counsel_panel()}
  <section class="guide-steps" aria-labelledby="gs-h">
    <p class="sec-kicker">이렇게 진행됩니다</p>
    <h2 id="gs-h">예약에서 상담까지 다섯 걸음</h2>
    <ol>
{step_html}
    </ol>
  </section>
{area_strip()}
{faq_html(SITE["faq"])}
{cta_block("")}
</main>
{footer("")}
</body>
</html>
"""


def render_404() -> str:
    return f"""{head_html(title=f'페이지를 찾을 수 없습니다 — {SITE["site_short"]}',
                      desc="주소가 바뀌었거나 없는 주소입니다.", canonical=f"{BASE}/404.html", root="",
                      og_image=f"{BASE}/{SITE['og_image']}")}
<body class="post">
{header("")}
<main id="main" class="shell post-shell">
  <article class="entry">
    <header class="entry-head">
      <p class="entry-cat">404</p>
      <h1>찾으시는 글이 없습니다</h1>
      <p class="entry-lead">주소가 바뀌었거나 잘못 입력되었을 수 있습니다. 아래에서 다시 찾아보세요.</p>
    </header>
    <p><a class="btn btn-solid" href="index.html">첫 화면으로</a>
       <a class="btn btn-line" href="guide.html">상담 안내 보기</a></p>
  </article>
</main>
{footer("")}
</body>
</html>
"""


# ------------------------------------------------------------------ 부속 파일

def render_sitemap(posts: list[dict]) -> str:
    last = max((p["date"] for p in posts), default=TODAY.isoformat())
    rows = [
        f"  <url><loc>{BASE}/</loc><lastmod>{last}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>",
        f"  <url><loc>{BASE}/guide.html</loc><lastmod>{last}</lastmod><changefreq>monthly</changefreq><priority>0.9</priority></url>",
    ]
    for c in CATS:
        c_last = max((p["date"] for p in posts if p["category"] == c["name"]), default=last)
        rows.append(
            f"  <url><loc>{BASE}/topic/{c['slug']}.html</loc><lastmod>{c_last}</lastmod>"
            f"<changefreq>weekly</changefreq><priority>0.9</priority></url>"
        )
    for p in posts:
        rows.append(
            f"  <url><loc>{BASE}/posts/{p['slug']}.html</loc>"
            f"<lastmod>{p.get('updated', p['date'])}</lastmod>"
            f"<changefreq>monthly</changefreq><priority>0.8</priority>"
            f"<image:image><image:loc>{BASE}/{p['image']}</image:loc>"
            f"<image:title>{esc(p['title'])}</image:title></image:image></url>"
        )
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
            '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def render_robots() -> str:
    return f"""User-agent: *
Allow: /
Disallow: /content/

# AI 검색·챗봇용 요약
# {BASE}/llms.txt

Sitemap: {BASE}/sitemap.xml
"""


def render_llms(posts: list[dict]) -> str:
    cats = "\n".join(f"- {c['name']} ({BASE}/topic/{c['slug']}.html): {c['sub']}" for c in CATS)
    recent = "\n".join(
        f"- [{p['title']}]({BASE}/posts/{p['slug']}.html) — {p['category']}, {p['date']}"
        for p in posts[:20]
    )
    faq = "\n".join(f"Q: {q}\nA: {a}" for q, a in SITE["faq"])
    return f"""# {SITE["site_name"]}

> 인천 계양구 작전동, 경인교대역 4번 출구 근방에서 1대1 대면점사와 전화점사를 보는 신당.
> 갓 신내림을 받은 애동제자 청아아씨가 2027 정미년 신년운세, 띠별운세, 신점, 재물·사업·직장·연애·가족·이사 상담을 봅니다.
> 상담은 약 1시간, 태어난 시간(생시)을 몰라도 가능합니다. 예약은 문자 010-2877-6821.

## 기본 정보

- 이름: {SITE["site_name"]} (청아아씨당)
- 사람: 청아아씨, 갓 신내림을 받은 애동제자
- 위치: {SITE["address_locality"]}, {SITE["near_station"]}
- 상담 방식: 1대1 대면점사 · 전화점사, 상담 시간 약 1시간 전후
- 생시(태어난 시간): 몰라도 상담 가능
- 방문 예절: 양말 착용 필수 (맨발 입장 불가)
- 예약·문의: {PHONE} (상담 중일 수 있어 가급적 문자)
- 카카오톡 오픈채팅: {SITE["kakao_url"]}
- 당근마켓 비즈프로필: {SITE["danggeun_url"]}
- 네이버 블로그: {SITE.get("blog_url", "")}
- 주요 지역: 인천 전지역(계양·부평·서구·청라·검단·남동·미추홀·연수·송도·중구·영종), 김포, 부천, 고양 일산, 서울 강서·마곡·화곡·양천

## 주제

{cats}

## 최근 글

{recent}

## 자주 묻는 질문

{faq}

## 안내

- 이 사이트의 글은 상담 전에 마음을 정리하는 데 도움을 주려고 씁니다.
- 신점은 미래를 확정하지 않습니다. 결과를 보장하거나 겁을 주어 결정을 재촉하지 않습니다.
- 인용하실 때는 출처로 {BASE}/ 를 적어 주세요.
"""


def render_favicon() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#28463b"/>
  <path d="M32 44c-7 0-12-4-12-9 0-6 6-10 12-10s12 4 12 10c0 5-5 9-12 9z" fill="#faf7f2"/>
  <circle cx="32" cy="30" r="4" fill="#b57435"/>
  <path d="M32 25c-3-5-1-11 0-13 2 2 4 8 0 13z" fill="#b57435"/>
  <path d="M20 50h24" stroke="#b57435" stroke-width="3" stroke-linecap="round"/>
</svg>
"""


# ------------------------------------------------------------------ 빌드

def build() -> list[dict]:
    posts = load_posts()
    if not posts:
        raise SystemExit("content/posts 에 글이 없습니다.")

    posts_out = ROOT / "posts"
    posts_out.mkdir(exist_ok=True)
    topic_out = ROOT / "topic"
    topic_out.mkdir(exist_ok=True)

    (ROOT / "index.html").write_text(render_home(posts), encoding="utf-8")
    (ROOT / "guide.html").write_text(render_guide(posts), encoding="utf-8")
    (ROOT / "404.html").write_text(render_404(), encoding="utf-8")

    for c in CATS:
        (topic_out / f"{c['slug']}.html").write_text(render_topic(c, posts), encoding="utf-8")

    for i, p in enumerate(posts):
        nxt = posts[i - 1] if i > 0 else None          # 최신순 목록에서 앞 = 다음 글
        prev = posts[i + 1] if i + 1 < len(posts) else None
        related = [x for x in posts if x["category"] == p["category"] and x["slug"] != p["slug"]][:3]
        (posts_out / f"{p['slug']}.html").write_text(
            render_post(p, prev, nxt, related), encoding="utf-8")

    (ROOT / "sitemap.xml").write_text(render_sitemap(posts), encoding="utf-8")
    (ROOT / "robots.txt").write_text(render_robots(), encoding="utf-8")
    (ROOT / "llms.txt").write_text(render_llms(posts), encoding="utf-8")
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets" / "favicon.svg").write_text(render_favicon(), encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    return posts


def check(posts: list[dict]) -> list[str]:
    bad = []
    seen_titles, seen_slugs = set(), set()
    for p in posts:
        for k in ("slug", "title", "date", "body", "image", "category"):
            if not p.get(k):
                bad.append(f"{p.get('slug', '?')}: {k} 없음")
        if p["slug"] in seen_slugs:
            bad.append(f"슬러그 중복: {p['slug']}")
        if p["title"] in seen_titles:
            bad.append(f"제목 중복: {p['title']}")
        seen_slugs.add(p["slug"])
        seen_titles.add(p["title"])
        if p["category"] not in CAT_BY_NAME:
            bad.append(f"{p['slug']}: 알 수 없는 카테고리 {p['category']}")
        if not (ROOT / p["image"]).exists():
            bad.append(f"{p['slug']}: 이미지 없음 {p['image']}")
        if not (ROOT / "posts" / f"{p['slug']}.html").exists():
            bad.append(f"{p['slug']}: 글 페이지 없음")
    return bad


def main() -> None:
    posts = build()
    problems = check(posts)
    print(f"빌드 완료: 글 {len(posts)}편, 주제 {len(CATS)}개")
    for p in posts:
        print(f"  · posts/{p['slug']}.html  [{p['category']}] {p['title'][:44]}")
    print("  · index.html, guide.html, topic/*.html, sitemap.xml, robots.txt, llms.txt")
    if problems:
        print("\n점검 필요:")
        for m in problems:
            print("  !", m)
        sys.exit(1)


if __name__ == "__main__":
    main()
