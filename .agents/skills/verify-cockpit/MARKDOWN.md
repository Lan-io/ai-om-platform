# verify-cockpit 文档写法

本目录 Markdown 须通过工作区 **markdownlint**（见根目录 `.markdownlint.json`）。

## 必守

- 正文（非代码块、非表格）每行不超过 **120** 字符；长句换行。
- `SKILL.md` 必须有 YAML frontmatter（`name` / `description`）；linter 用 `front-matter` 与
  `MD041.front_matter_title` 识别。
- URL 放在反引号或链接里，不要裸 URL（`MD034`）。
- 行内代码反引号内不要多余空格（`MD038`）。
- 列表前后留空行（`MD032`）。

## 校验

仓库根执行：

```powershell
powershell -NoProfile -File scripts/lint_markdown.ps1
```

改完本目录后折行：

```text
python scripts/wrap_markdown_lines.py .agents/skills/verify-cockpit/SKILL.md .agents/skills/verify-cockpit/features/*.md
```
