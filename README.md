# Arui's Atelier · 工坊

> 一本手做的读者笔记 · A handcrafted notebook by Arui

[blog.335222.xyz](https://blog.335222.xyz)

## 写文章

最简单的方式：访问 [blog.335222.xyz/admin](https://blog.335222.xyz/admin)，用 GitHub 账号登录，可视化撰写。

或者本地写：

1. 在 `content/posts/` 新建 `YYYY-MM-DD-slug.md`
2. 文件头加 frontmatter（参考已有文章）
3. `python3 scripts/build.py` 本地预览
4. `git push` 自动部署

## frontmatter 字段

```yaml
---
title: 标题
slug: url-slug
date: 2026-06-01
deck: 一句话副标题
tag: 札记 / 长文 / 短札 / 工程 / 译介 / 思辨
status: draft / final / reread
minutes: 8
---
```

## 状态印章

- `draft` → 📝 DRAFT 草稿（写完未润）
- `final` → ✓ FINAL 正稿（已发表）
- `reread` → ↻ RE-READ 再读（重新整理过）

## 本地预览

```bash
python3 scripts/build.py
cd public && python3 -m http.server 8000
```

## 架构

```
content/posts/*.md         ← 你写的内容
content/pages/*.md         ← 关于等独立页面
templates/base.html        ← HTML 骨架
assets/css|js              ← 样式与脚本
admin/                     ← Decap CMS 后台
scripts/build.py           ← 把 md 编译成 public/
.github/workflows/         ← Push → Build → rsync 到 VPS → CF 刷缓存
```

## 协议

文字采用 CC BY-NC 4.0，代码采用 MIT。
