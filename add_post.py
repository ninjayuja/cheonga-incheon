#!/usr/bin/env python3
"""인천 애동무당 청아아씨당에 새 글을 넣는다.

원고는 네이버 붙여넣기용 평문(.txt) 그대로 쓰면 된다.
첫 줄이 제목, 빈 줄로 문단을 나누고, 맨 아래 '상담 안내' 블록과 해시태그 줄은
자동으로 걸러내 사이트 공통 상담 안내 상자로 대체한다.

    python3 add_post.py --file draft.txt --image photo.jpg --category 신년운세
    python3 add_post.py --file draft.txt --image photo.jpg --category 고민상담 --push

카테고리: 신년운세 · 띠별운세 · 신점·신내림·굿 · 고민상담 · 지역·안내
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import build

ROOT = Path(__file__).resolve().parent
POSTS_DIR = build.POSTS_DIR
IMAGES_DIR = ROOT / "assets" / "images"
KST = timezone(timedelta(hours=9))
MAX_W = 1400

DEFAULT_TAGS = ["인천애동무당", "청아아씨당", "인천점집", "계양구점집", "작전동점집",
                "경인교대역", "신점", "신년운세", "전화점사", "인천신점"]


def parse(text: str) -> tuple[str, str, list[str]]:
    text = text.replace("\r\n", "\n").replace("\ufeff", "").strip()
    lines = [ln.rstrip() for ln in text.split("\n")]

    title, start = "", 0
    for i, ln in enumerate(lines):
        if ln.strip():
            title = re.sub(r"^제목\s*[:：]\s*", "", ln.strip())
            start = i
            break
    if not title:
        raise SystemExit("원고 첫 줄에 제목이 없습니다.")

    rest = lines[start + 1:]

    tags: list[str] = []
    for i in range(len(rest) - 1, -1, -1):
        s = rest[i].strip()
        if not s:
            continue
        if s.startswith("#"):
            tags = [t.lstrip("#") for t in s.split() if t.startswith("#")]
            rest = rest[:i]
        break

    cut = len(rest)
    for i, ln in enumerate(rest):
        if ln.strip().replace(" ", "") in ("상담안내", "상담안내입니다"):
            cut = i
            break
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(rest[:cut])).strip()
    if not body:
        raise SystemExit("본문이 비어 있습니다.")

    seen: set[str] = set()
    tags = [t for t in tags if not (t in seen or seen.add(t))]
    return title, body, tags


def make_image(src: Path, dest: Path) -> tuple[int | None, int | None]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image
    except ImportError:
        shutil.copyfile(src, dest)
        return None, None
    with Image.open(src) as im:
        im = im.convert("RGB")
        if im.width > MAX_W:
            im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
        im.save(dest, "JPEG", quality=85, optimize=True, progressive=True)
        return im.width, im.height


def free_slug(base: str) -> str:
    slug, n = base, 2
    while (POSTS_DIR / f"{slug}.json").exists() or (IMAGES_DIR / f"{slug}.jpg").exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def git(*args: str) -> None:
    subprocess.run(["git", *args], cwd=ROOT, check=True)


def publish(msg: str) -> None:
    git("add", "-A")
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        print("커밋할 변경이 없습니다.")
    else:
        git("commit", "-m", msg)
    git("push", "origin", "HEAD:main")
    print("푸시 완료 →", build.BASE)


def main() -> None:
    ap = argparse.ArgumentParser(description="청아아씨당(인천 애동무당) 글 추가")
    ap.add_argument("--file", required=True, help="원고 txt 경로 (첫 줄이 제목)")
    ap.add_argument("--image", required=True, help="대표 이미지 경로")
    ap.add_argument("--category", default="고민상담")
    ap.add_argument("--slug")
    ap.add_argument("--title")
    ap.add_argument("--date", default=datetime.now(KST).date().isoformat())
    ap.add_argument("--description")
    ap.add_argument("--tags")
    ap.add_argument("--order", type=int, default=0)
    ap.add_argument("--image-alt")
    ap.add_argument("--push", action="store_true")
    a = ap.parse_args()

    if a.category not in build.CAT_BY_NAME:
        raise SystemExit(f"카테고리를 확인하세요: {', '.join(build.CAT_NAMES)}")

    src = Path(a.file)
    src = src if src.is_absolute() else (Path.cwd() / src).resolve()
    img = Path(a.image)
    img = img if img.is_absolute() else (Path.cwd() / img).resolve()
    for p in (src, img):
        if not p.exists():
            raise SystemExit(f"파일이 없습니다: {p}")

    title, body, tags = parse(src.read_text(encoding="utf-8"))
    title = a.title or title
    if a.tags:
        tags = [t.strip().lstrip("#") for t in a.tags.split(",") if t.strip()]
    if not tags:
        tags = list(DEFAULT_TAGS)

    slug = free_slug(a.slug or build.slugify(title))
    rel = f"assets/images/{slug}.jpg"
    w, h = make_image(img, ROOT / rel)

    post = {
        "slug": slug,
        "title": title,
        "date": a.date,
        "category": a.category,
        "description": a.description or build.summary({"title": title, "body": body}, 150),
        "image": rel,
        "image_alt": a.image_alt or f"{title} — 인천 애동무당 청아아씨당",
        "tags": tags,
        "order": a.order,
        "body": body,
    }
    if w and h:
        post["image_width"], post["image_height"] = w, h

    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    (POSTS_DIR / f"{slug}.json").write_text(
        json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"저장: content/posts/{slug}.json")
    print(f"이미지: {rel} ({w}×{h})")
    print(f"  제목: {title}")
    print(f"  분류: {a.category} / 태그 {len(tags)}개")

    build.build()
    print("빌드 완료")

    if a.push:
        publish(f"새 글: {title}")


if __name__ == "__main__":
    main()
