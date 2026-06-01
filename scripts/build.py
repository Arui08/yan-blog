#!/usr/bin/env python3
"""
Arui's Atelier — 静态站点生成器
读取 content/posts/*.md → 输出 public/*.html
"""
import os, re, sys, json, html
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "posts"
PAGES = ROOT / "content" / "pages"
PUBLIC = ROOT / "public"
ASSETS_SRC = ROOT / "assets"
ADMIN_SRC = ROOT / "admin"
TEMPLATE = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")

STATUS_LABELS = {
    "draft":  ("DRAFT",  "草稿"),
    "final":  ("FINAL",  "正稿"),
    "reread": ("RE-READ","再读"),
}

# ---------- Markdown 解析 ----------
def parse_frontmatter(text):
    """解析 YAML frontmatter（简易版本，仅支持顶层 key:value 和 list）"""
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', text, re.DOTALL)
    if not m:
        return {}, text
    fm_text, body = m.group(1), m.group(2)
    fm = {}
    cur_key = None
    for line in fm_text.split("\n"):
        if not line.strip():
            continue
        if line.startswith("  - ") and cur_key:
            fm[cur_key].append(line[4:].strip().strip('"'))
            continue
        if ": " in line or line.endswith(":"):
            k, _, v = line.partition(":")
            k = k.strip()
            v = v.strip().strip('"')
            if v == "":
                fm[k] = []
                cur_key = k
            else:
                fm[k] = v
                cur_key = None
    return fm, body

def slugify(s):
    s = re.sub(r'[^\w一-鿿-]+', '-', s.lower())
    return s.strip('-')

def md_to_html(text, post_id_prefix=""):
    """极简 Markdown 转换器：满足博客需求即可"""
    out = []
    in_code = False
    code_lang = ""
    code_buf = []
    in_list = None  # 'ul' or 'ol'
    para_buf = []
    h2_idx = 0
    headings = []  # for TOC: list of (level, slug, text)

    def flush_para():
        if para_buf:
            txt = " ".join(para_buf).strip()
            if txt:
                out.append("<p>" + inline(txt) + "</p>")
            para_buf.clear()

    def flush_list():
        nonlocal in_list
        if in_list:
            out.append(f"</{in_list}>")
            in_list = None

    def inline(s):
        # 转义HTML敏感字符（保留已存在的标签）
        # 先处理 code (`...`)
        s = re.sub(r'`([^`]+)`', lambda m: f'<code>{html.escape(m.group(1))}</code>', s)
        # 链接 [text](url)
        s = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', s)
        # 图片 ![alt](url)
        s = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', r'<img src="\2" alt="\1">', s)
        # 加粗 **text**
        s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
        # 斜体 *text* 或 _text_
        s = re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)', r'<em>\1</em>', s)
        s = re.sub(r'(?<![a-zA-Z0-9_])_([^_]+)_(?![a-zA-Z0-9_])', r'<em>\1</em>', s)
        return s

    for line in text.split("\n"):
        # code block ```
        if line.startswith("```"):
            if in_code:
                out.append(f'<pre><code>{html.escape(chr(10).join(code_buf))}</code></pre>')
                in_code = False
                code_buf = []
                code_lang = ""
            else:
                flush_para(); flush_list()
                in_code = True
                code_lang = line[3:].strip()
            continue
        if in_code:
            code_buf.append(line)
            continue

        stripped = line.strip()

        if not stripped:
            flush_para(); flush_list()
            continue

        # 标题
        if stripped.startswith("## "):
            flush_para(); flush_list()
            h2_idx += 1
            text_h = stripped[3:].strip()
            slug = f"sec-{h2_idx}"
            headings.append((2, slug, text_h))
            num = f'<span class="num">{h2_idx:02d}</span>'
            out.append(f'<h2 id="{slug}">{num}{inline(text_h)}</h2>')
            continue
        if stripped.startswith("### "):
            flush_para(); flush_list()
            text_h = stripped[4:].strip()
            slug = slugify(text_h)
            out.append(f'<h3 id="{slug}">{inline(text_h)}</h3>')
            continue
        if stripped.startswith("# "):
            flush_para(); flush_list()
            continue  # 标题在 frontmatter 中

        # blockquote
        if stripped.startswith("> "):
            flush_para(); flush_list()
            out.append(f'<blockquote>{inline(stripped[2:])}</blockquote>')
            continue

        # hr
        if stripped in ("---", "***", "___"):
            flush_para(); flush_list()
            out.append("<hr>")
            continue

        # ul
        if re.match(r'^[-*+] ', stripped):
            flush_para()
            if in_list != "ul":
                flush_list()
                out.append("<ul>")
                in_list = "ul"
            out.append(f"<li>{inline(stripped[2:])}</li>")
            continue

        # ol
        if re.match(r'^\d+\. ', stripped):
            flush_para()
            if in_list != "ol":
                flush_list()
                out.append("<ol>")
                in_list = "ol"
            out.append(f"<li>{inline(re.sub(r'^\d+\. ', '', stripped))}</li>")
            continue

        # 普通段落
        flush_list()
        para_buf.append(stripped)

    flush_para(); flush_list()
    if in_code:
        out.append(f'<pre><code>{html.escape(chr(10).join(code_buf))}</code></pre>')

    return "\n".join(out), headings

# ---------- 模板渲染 ----------
def render_base(title, description, content, og_type="website",
                url="https://blog.335222.xyz/", active="", progress=False, head_extra=""):
    nav_items = [
        ("/", "Home", "首页"),
        ("/archive.html", "Writing", "文录"),
        ("/about.html", "About", "关于"),
    ]
    nav_html = "".join(
        f'<a href="{p}" class="{"active" if active==l else ""}">{l}<span style="display:none">{cn}</span></a>'
        for p, l, cn in nav_items
    )
    progress_html = '<div class="progress" aria-hidden="true"></div>' if progress else ""
    return (TEMPLATE
        .replace("{{TITLE}}", html.escape(title))
        .replace("{{DESCRIPTION}}", html.escape(description))
        .replace("{{OG_TYPE}}", og_type)
        .replace("{{URL}}", url)
        .replace("{{SITE_NAME}}", "Arui's Atelier")
        .replace("{{NAV}}", nav_html)
        .replace("{{PROGRESS}}", progress_html)
        .replace("{{HEAD_EXTRA}}", head_extra)
        .replace("{{CONTENT}}", content)
    )

# ---------- 加载所有文章 ----------
def load_posts():
    posts = []
    if not CONTENT.exists():
        return posts
    for f in sorted(CONTENT.glob("*.md")):
        text = f.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(text)
        if not fm.get("title"):
            print(f"[skip] {f.name}: no title")
            continue
        slug = fm.get("slug") or f.stem
        date = fm.get("date") or "1970-01-01"
        posts.append({
            "file": f,
            "slug": slug,
            "title": fm["title"],
            "date": date,
            "deck": fm.get("deck", ""),
            "tag": fm.get("tag", "札记"),
            "status": fm.get("status", "final"),
            "minutes": fm.get("minutes", "8"),
            "body": body,
            "fm": fm,
        })
    posts.sort(key=lambda p: p["date"], reverse=True)
    for i, p in enumerate(posts):
        p["number"] = len(posts) - i
    return posts

def stamp_html(status):
    en, cn = STATUS_LABELS.get(status, ("FINAL", "正稿"))
    return f'<span class="stamp {status}">{en} · {cn}</span>'

def fmt_date(s):
    """2026-05-28 → 2026·05·28"""
    return s.replace("-", "·")

def fmt_date_en(s):
    try:
        d = datetime.strptime(s, "%Y-%m-%d")
        return d.strftime("%b %d, %Y")
    except:
        return s

# ---------- 渲染单篇文章 ----------
def render_post(p, prev_p, next_p):
    body_html, headings = md_to_html(p["body"])

    toc_items = "\n".join(
        f'<li><a href="#{slug}">{html.escape(text)}</a></li>'
        for level, slug, text in headings if level == 2
    )
    toc = f'''
    <nav class="toc">
      <h6>Contents</h6>
      <ol>{toc_items}</ol>
    </nav>''' if toc_items else '<div></div>'

    word_count = len(re.findall(r'\w|[一-鿿]', p["body"]))

    nav_pager = '<div></div><div></div>'
    parts = []
    if prev_p:
        parts.append(f'<a href="/posts/{prev_p["slug"]}.html" class="prev"><div class="nav-label">← Previous</div><div class="nav-title">{html.escape(prev_p["title"])}</div></a>')
    else:
        parts.append('<div></div>')
    if next_p:
        parts.append(f'<a href="/posts/{next_p["slug"]}.html" class="next"><div class="nav-label">Next →</div><div class="nav-title">{html.escape(next_p["title"])}</div></a>')
    else:
        parts.append('<div></div>')
    nav_pager = "\n".join(parts)

    content = f'''
  <div class="wrap">
    <header class="article-head">
      <div class="crumb rise rise-1">
        No.{p["number"]:02d}
        {stamp_html(p["status"])}
        <span>{html.escape(p["tag"])}</span>
      </div>
      <h1 class="rise rise-2">{html.escape(p["title"])}</h1>
      {f'<p class="deck rise rise-3">{html.escape(p["deck"])}</p>' if p["deck"] else ''}
      <div class="meta-row rise rise-4">
        <span><strong>Arui</strong></span>
        <span>{fmt_date(p["date"])}</span>
        <span>{p["minutes"]} MIN READ</span>
        <span>{word_count} 字</span>
      </div>
    </header>

    <div class="article-body-wrap">
      {toc}

      <article class="article-body">
        {body_html}
      </article>

      <aside class="article-aside">
        <div class="box">
          <h6>Status</h6>
          <ul>
            <li>本文当前状态：{stamp_html(p["status"])}</li>
            <li>"草稿"代表写完未润；"正稿"代表已发表；"再读"代表后期重新整理过。</li>
          </ul>
        </div>
        <div class="box">
          <h6>License</h6>
          <p>本文采用 CC BY-NC 4.0 协议，欢迎非商业转载，请注明作者与原文链接。</p>
        </div>
      </aside>
    </div>

    <footer class="article-foot">
      <p class="signature">— with care, Arui · {fmt_date_en(p["date"])} —</p>
      <div class="nav-pager">
        {nav_pager}
      </div>
    </footer>
  </div>
'''
    return render_base(
        title=f'{p["title"]} · Arui\'s Atelier',
        description=p.get("deck", "") or p["title"],
        content=content,
        og_type="article",
        url=f'https://blog.335222.xyz/posts/{p["slug"]}.html',
        progress=True,
    )

# ---------- 渲染首页 ----------
def render_home(posts):
    if not posts:
        feature_html = '<p style="font-family:var(--hand-en);font-size:24px;color:var(--rust);text-align:center;padding:80px 0;">还没有文章，快通过 /admin 写第一篇吧 ✷</p>'
        recent_html = ""
    else:
        # 头条最多 3 篇
        feature_blocks = []
        notes_en = [
            "First, take it slow.",
            "Be patient with old code.",
            "Write what you'd want to re-read.",
        ]
        notes_zh = [
            "慢下来，是把笔放回桌上的勇气。",
            "面对一段旧代码，先听它的故事。",
            "写下你三个月后还愿意翻的东西。",
        ]
        for i, p in enumerate(posts[:3]):
            feature_blocks.append(f'''
    <article class="feature">
      <div>
        <div class="meta-row">
          <span class="num">No.{p["number"]:02d} · {html.escape(p["tag"])}</span>
          {stamp_html(p["status"])}
        </div>
        <h3><a href="/posts/{p["slug"]}.html">{html.escape(p["title"])}</a></h3>
        <p class="lede">{html.escape(p.get("deck", ""))}</p>
        <div class="byline">
          <span>Arui</span>
          <span>{fmt_date_en(p["date"])}</span>
          <span>{p["minutes"]} min</span>
        </div>
      </div>
      <aside class="feature-side">
        <p class="hand-note">{notes_en[i % len(notes_en)]}</p>
        <p class="note-zh">{notes_zh[i % len(notes_zh)]}</p>
      </aside>
    </article>''')
        feature_html = "\n".join(feature_blocks)

        # 近期列表
        if len(posts) > 3:
            entries = []
            for p in posts[3:9]:
                entries.append(f'''
      <a href="/posts/{p["slug"]}.html" class="entry">
        <div class="e-head">
          <div class="e-num">No.{p["number"]:02d}</div>
          {stamp_html(p["status"])}
        </div>
        <h4>{html.escape(p["title"])}</h4>
        <div class="e-meta"><span>{html.escape(p["tag"])}</span><span class="dot">·</span><span>{fmt_date(p["date"])}</span><span class="dot">·</span><span>{p["minutes"]} min</span></div>
        <p class="e-excerpt">{html.escape(p.get("deck", ""))}</p>
      </a>''')
            recent_html = f'''
    <div class="section-head">
      <h2><em>Recent</em><span class="cn">近作</span></h2>
      <span class="meta">latest entries</span>
    </div>
    <div class="article-list" data-stagger>
      {"".join(entries)}
    </div>'''
        else:
            recent_html = ""

    content = f'''
  <section class="hero">
    <div class="wrap">
      <div class="hero-grid">
        <div class="hero-left">
          <div class="hero-tag rise rise-1">A handcrafted notebook · est. 2026</div>
          <h1 class="rise rise-2">
            <em>Arui's</em><br>
            <span class="accent">Atelier</span>
            <span class="cn">— 写慢字，读旧书，做新事</span>
          </h1>
          <p class="hero-lead rise rise-3">
            这里收纳一些写下来三个月之后<em>我自己还愿意再读一遍</em>的东西。<br>
            没有热点，不追流量，只关心那些值得用八千字慢慢讲清楚的事。
          </p>
        </div>
        <aside class="hero-right rise rise-4">
          <div class="heading">A note from the desk —</div>
          <blockquote>"工坊"是动手做东西的地方。在键盘按下去之前，文字应该有过迟疑、修改与挑选。</blockquote>
          <cite>Arui · Studio Notes</cite>
        </aside>
      </div>
    </div>
  </section>

  <div class="wrap">
    <div class="section-head">
      <h2><em>Featured</em><span class="cn">本期精选</span></h2>
      <span class="meta">{min(3, len(posts))} pieces</span>
    </div>

    {feature_html}

    {recent_html}
  </div>
'''
    return render_base(
        title="Arui's Atelier — A handcrafted reader's notebook",
        description="Arui 的个人博客 — 写慢字，读旧书，做新事。",
        content=content,
        active="Home",
        url="https://blog.335222.xyz/",
    )

# ---------- 渲染 archive ----------
def render_archive(posts):
    rows = []
    for p in posts:
        rows.append(f'''
      <a href="/posts/{p["slug"]}.html" class="archive-row">
        <div class="r-num">No.{p["number"]:02d}</div>
        <div class="r-title">{html.escape(p["title"])}</div>
        <div class="r-stamp">{stamp_html(p["status"])}</div>
        <div class="r-tag">{html.escape(p["tag"])}</div>
        <div class="r-date">{fmt_date(p["date"])}</div>
      </a>''')

    n = len(posts)
    tags = sorted(set(p["tag"] for p in posts))
    content = f'''
  <div class="wrap">
    <section class="archive-head">
      <div class="pre rise rise-1">complete archive · 全部文章</div>
      <h1 class="rise rise-2"><em>Writing</em><span class="cn">文录</span></h1>
      <div class="archive-stats rise rise-3">
        <div><strong>{n:02d}</strong><span class="label">total entries</span></div>
        <div><strong>{len(tags):02d}</strong><span class="label">categories</span></div>
        <div><strong>2026</strong><span class="label">since</span></div>
      </div>
    </section>

    <section class="archive-list" data-stagger>
      {"".join(rows) if rows else '<p style="padding:60px 0;text-align:center;font-family:var(--hand-en);font-size:24px;color:var(--rust);">No entries yet — visit /admin to write the first one.</p>'}
    </section>
  </div>
'''
    return render_base(
        title="Writing · Arui's Atelier",
        description="Arui's Atelier 全部文章索引",
        content=content,
        active="Writing",
        url="https://blog.335222.xyz/archive.html",
    )

# ---------- 渲染 about ----------
def render_about():
    about_md = (PAGES / "about.md")
    if about_md.exists():
        fm, body = parse_frontmatter(about_md.read_text(encoding="utf-8"))
        body_html, _ = md_to_html(body)
    else:
        body_html = ""

    content = f'''
  <div class="wrap">
    <section class="about-hero">
      <div class="about-portrait rise rise-1"></div>
      <div class="about-text">
        <div class="pre rise rise-1">Hello, I'm —</div>
        <h1 class="rise rise-2"><em>Arui.</em><span class="cn">在工坊里写字的人</span></h1>
        <p class="rise rise-3">做软件的，业余写写字。常驻上海。<em>Arui's Atelier</em> 是我的私房工坊——在被推送和短视频淹没的当下，留一片可以慢慢翻的版面。</p>
        <p class="rise rise-4">这里的文字不会追热点，也不会做评测；只写那些写下来三个月之后，我自己还愿意再读一遍的东西。每一篇都标有"草稿/正稿/再读"三种状态，记录文字的成熟过程。</p>
      </div>
    </section>

    <section class="principles">
      <div class="section-head">
        <h2><em>How I work</em><span class="cn">编辑信条</span></h2>
        <span class="meta">six principles</span>
      </div>
      <div class="principles-grid" data-stagger>
        <div>
          <div class="num">PRINCIPLE 01</div>
          <h4>慢于热点<span class="en">Slow on news</span></h4>
          <p>不报新闻。一件事如果三个月后没人记得，那它在工坊里也不会出现。</p>
        </div>
        <div>
          <div class="num">PRINCIPLE 02</div>
          <h4>长于简短<span class="en">Long over quick</span></h4>
          <p>不追求"五分钟读懂"。复杂的东西值得用八千字慢慢讲清楚。</p>
        </div>
        <div>
          <div class="num">PRINCIPLE 03</div>
          <h4>重于版面<span class="en">Typography matters</span></h4>
          <p>排版是阅读的礼貌。每篇文章在发布前会被反复调整字号与留白。</p>
        </div>
        <div>
          <div class="num">PRINCIPLE 04</div>
          <h4>诚于态度<span class="en">Honest takes</span></h4>
          <p>不写没用过的工具，不评没读完的书。所有判断都来自亲历。</p>
        </div>
        <div>
          <div class="num">PRINCIPLE 05</div>
          <h4>清于商业<span class="en">No ads, no walls</span></h4>
          <p>没有广告、付费墙、affiliate 链接。读者无需为信噪比付费。</p>
        </div>
        <div>
          <div class="num">PRINCIPLE 06</div>
          <h4>稳于节奏<span class="en">Steady rhythm</span></h4>
          <p>每周更新一次，每季度集结成卷。不卷月更，不刷日更。</p>
        </div>
      </div>
    </section>

    <section class="contact-block">
      <h3><em>Say hi.</em><span class="cn">愿意联系，请随意</span></h3>
      <div class="channels">
        <a href="mailto:arui90287@gmail.com">
          <div class="label">Email</div>
          <div class="val">arui90287@gmail.com</div>
        </a>
        <a href="/feed.xml">
          <div class="label">RSS</div>
          <div class="val">/feed.xml</div>
        </a>
        <a href="https://github.com/Arui08">
          <div class="label">GitHub</div>
          <div class="val">@Arui08</div>
        </a>
        <a href="/admin/">
          <div class="label">Studio</div>
          <div class="val">/admin · 编辑后台</div>
        </a>
      </div>
    </section>
  </div>
'''
    return render_base(
        title="About · Arui's Atelier",
        description="关于 Arui 与这间工坊",
        content=content,
        active="About",
        url="https://blog.335222.xyz/about.html",
    )

# ---------- 404 ----------
def render_404():
    content = '''
  <div class="wrap" style="min-height:70vh;display:grid;place-items:center;padding:60px 0;">
    <div style="text-align:center;max-width:540px;">
      <div style="font-family:var(--serif-en);font-style:italic;font-weight:300;font-size:clamp(120px,20vw,240px);line-height:1;color:var(--rust);letter-spacing:-0.04em;margin-bottom:16px;">404</div>
      <h1 style="font-family:var(--serif-cn);font-weight:700;font-size:32px;margin-bottom:14px;">此页空白 / Empty Page</h1>
      <p style="font-family:var(--hand-en);font-size:24px;color:var(--ink-soft);line-height:1.5;margin-bottom:28px;">"Some pages are still being written…"</p>
      <p style="font-family:var(--serif-cn);color:var(--ink-soft);font-size:15px;margin-bottom:36px;">您寻找的页面尚未写就，或是早已归入草稿箱。<br>不妨回到首页，看看有什么别的。</p>
      <a href="/" style="display:inline-block;padding:14px 28px;border:2px solid var(--ink);background:var(--paper);font-family:var(--serif-en);font-style:italic;font-size:15px;box-shadow:3px 3px 0 var(--ink);transition:all 0.3s;">← Back to Atelier</a>
    </div>
  </div>'''
    return render_base("404 · Arui's Atelier", "页面未找到", content, url="https://blog.335222.xyz/404.html")

# ---------- RSS ----------
def render_feed(posts):
    items = []
    for p in posts[:20]:
        try:
            d = datetime.strptime(p["date"], "%Y-%m-%d")
            pub = d.strftime("%a, %d %b %Y 08:00:00 +0800")
        except:
            pub = ""
        items.append(f'''  <item>
    <title>{html.escape(p["title"])}</title>
    <link>https://blog.335222.xyz/posts/{p["slug"]}.html</link>
    <description>{html.escape(p.get("deck", ""))}</description>
    <pubDate>{pub}</pubDate>
    <guid>https://blog.335222.xyz/posts/{p["slug"]}.html</guid>
  </item>''')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>Arui's Atelier</title>
  <link>https://blog.335222.xyz/</link>
  <description>一本手做的读者笔记 · A handcrafted notebook by Arui</description>
  <language>zh-CN</language>
  <atom:link href="https://blog.335222.xyz/feed.xml" rel="self" type="application/rss+xml"/>
{chr(10).join(items)}
</channel>
</rss>'''

# ---------- sitemap ----------
def render_sitemap(posts):
    urls = ["", "archive.html", "about.html"] + [f"posts/{p['slug']}.html" for p in posts]
    items = "\n".join(f'  <url><loc>https://blog.335222.xyz/{u}</loc></url>' for u in urls)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{items}
</urlset>'''

# ---------- 主函数 ----------
def main():
    print(f"[build] root = {ROOT}")

    # 清空 public 但保留 .git 等
    if PUBLIC.exists():
        import shutil
        for child in PUBLIC.iterdir():
            if child.name.startswith("."):
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
    PUBLIC.mkdir(exist_ok=True)
    (PUBLIC / "posts").mkdir(exist_ok=True)

    # 复制 assets
    if ASSETS_SRC.exists():
        import shutil
        if (PUBLIC / "assets").exists():
            shutil.rmtree(PUBLIC / "assets")
        shutil.copytree(ASSETS_SRC, PUBLIC / "assets")
        print(f"[copy] assets/")

    # 复制 admin
    if ADMIN_SRC.exists():
        import shutil
        if (PUBLIC / "admin").exists():
            shutil.rmtree(PUBLIC / "admin")
        shutil.copytree(ADMIN_SRC, PUBLIC / "admin")
        print(f"[copy] admin/")

    # 复制 robots.txt
    robots = ROOT / "robots.txt"
    if robots.exists():
        (PUBLIC / "robots.txt").write_text(robots.read_text(), encoding="utf-8")

    # 加载文章
    posts = load_posts()
    print(f"[posts] loaded {len(posts)} entries")

    # 渲染文章
    for i, p in enumerate(posts):
        prev_p = posts[i + 1] if i + 1 < len(posts) else None  # 更早
        next_p = posts[i - 1] if i > 0 else None              # 更新
        out_html = render_post(p, prev_p, next_p)
        (PUBLIC / "posts" / f"{p['slug']}.html").write_text(out_html, encoding="utf-8")
        print(f"  → posts/{p['slug']}.html")

    # 首页 / archive / about / 404
    (PUBLIC / "index.html").write_text(render_home(posts), encoding="utf-8")
    print("  → index.html")
    (PUBLIC / "archive.html").write_text(render_archive(posts), encoding="utf-8")
    print("  → archive.html")
    (PUBLIC / "about.html").write_text(render_about(), encoding="utf-8")
    print("  → about.html")
    (PUBLIC / "404.html").write_text(render_404(), encoding="utf-8")
    print("  → 404.html")
    (PUBLIC / "feed.xml").write_text(render_feed(posts), encoding="utf-8")
    print("  → feed.xml")
    (PUBLIC / "sitemap.xml").write_text(render_sitemap(posts), encoding="utf-8")
    print("  → sitemap.xml")

    print(f"[done] {len(posts)} posts + 4 pages built into {PUBLIC}")

if __name__ == "__main__":
    main()
