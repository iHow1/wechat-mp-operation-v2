"""Render a Markdown draft or a JSON article into a WeChat body fragment."""
import argparse
import base64
from html import escape
import json
from pathlib import Path
import re
import sys

from appso import VERSION, element, web_url

IMAGE = re.compile(r'!\[([^\]]+)\]\((\S+?)(?:\s+"([^"]+)")?\)')
SLOT = re.compile(r"\[配图位[:：]\s*(.+?)(?:[|｜]\s*图注[:：]\s*(.+?))?\]")
IMAGE_TYPES = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp", ".gif": "gif"}
IMAGE_LIMIT = 10 * 1024 * 1024
LINK = re.compile(r'\[([^\]\n]+)\]\((https?://[^\s()]+)\)')
LIST = re.compile(r"^([-*+]|\d+\.)\s+(.+)$")
INLINE = re.compile(r"(\*\*[^*]+?\*\*|`[^`\n]+`)")


def inline(text):
    pieces = []
    for i, part in enumerate(INLINE.split(text)):
        if i % 2 == 0:
            pieces.append(escape(part))
        elif part.startswith("**"):
            pieces.append(element("strong", escape(part[2:-2])))
        else:
            pieces.append(element("code", escape(part[1:-1])))
    return "".join(pieces)


def markdown(text):
    lines = text.splitlines()
    blocks, references, paragraph = [], [], []

    def prose(value):
        def collect(match):
            name, url = match.groups()
            ref = {"type": "reference", "name": name, "url": web_url(url)}
            if ref not in references:
                references.append(ref)
            return name
        # A link shown as a code sample stays code.
        return "`".join(piece if i % 2 else LINK.sub(collect, piece)
                        for i, piece in enumerate(value.split("`")))

    def flush():
        if paragraph:
            blocks.append({"type": "paragraph", "text": prose(" ".join(paragraph))})
            paragraph.clear()

    first_line = next((i for i, line in enumerate(lines) if line.strip()), -1)
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line:
            flush()
            continue
        if line.startswith("```"):
            flush()
            code = []
            while i < len(lines) and lines[i].strip() != "```":
                code.append(lines[i])
                i += 1
            if i == len(lines):
                raise ValueError("代码围栏缺少结束行。")
            i += 1
            blocks.append({"type": "code", "text": "\n".join(code)})
        elif line.startswith("# ") and i - 1 == first_line:
            continue  # Title goes in the editor's title field.
        elif re.match(r"^#{1,6} ", line):
            flush()
            blocks.append({"type": "heading", "text": prose(line.split(" ", 1)[1])})
        elif line.startswith("!["):
            flush()
            match = IMAGE.fullmatch(line)
            if not match:
                raise ValueError("图片请单独占一行，填写说明和完整网址。")
            alt, url, caption = match.groups()
            blocks.append({"type": "image", "alt": alt, "url": url, "caption": caption or alt})
        elif match := SLOT.fullmatch(line):
            flush()
            text, caption = match.groups()
            blocks.append({"type": "image_slot", "text": text.strip(), "caption": caption})
        elif LIST.match(line):
            flush()
            marker, value = LIST.match(line).groups()
            kind = "ordered" if marker[0].isdigit() else "list"
            items = [prose(value)]
            while i < len(lines):
                item = LIST.match(lines[i].strip())
                if not item or item[1][0].isdigit() != marker[0].isdigit():
                    break
                items.append(prose(item[2]))
                i += 1
            blocks.append({"type": kind, "items": items})
        elif line.startswith("> "):
            flush()
            blocks.append({"type": "tip", "text": prose(line[2:])})
        else:
            paragraph.append(line)
    flush()
    return {"blocks": blocks + references}


def series(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def structured(data):
    """Accept the earlier opening/sections/closing article shape as well."""
    if "blocks" in data:
        if not isinstance(data["blocks"], list):
            raise ValueError("blocks 需要是数组。")
        result = list(data["blocks"])
    else:
        result = [{"text": p} for p in series(data.get("opening"))]
        for section in series(data.get("sections")):
            if not isinstance(section, dict):
                raise ValueError("sections 的每项需要是对象。")
            if section.get("heading"):
                result.append({"type": "heading", "text": section["heading"]})
            if section.get("blocks"):
                result.extend(section["blocks"])
                continue
            result.extend({"text": p} for p in series(section.get("paragraphs")))
            result.extend(dict(img, type="image") for img in series(section.get("images")))
            for emphasis in series(section.get("emphases")):
                item = emphasis if isinstance(emphasis, dict) else {"text": emphasis}
                result.append(dict(item, type="emphasis"))
        result.extend({"text": p} for p in series(data.get("closing")))
    result.extend(dict(ref, type="reference") for ref in series(data.get("references")))
    return result


def required(block, key):
    value = block.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"内容块缺少文字字段 {key}。")
    return value


def local_image_path(value):
    parts = value.split("/")
    if (value.startswith(("/", "~")) or re.search(r'[\\:%?#<>"|*\x00-\x1f\x7f]', value)
            or ".." in parts or any(re.match(r"(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", p)
                                    for p in parts)
            or Path(value).suffix.lower() not in IMAGE_TYPES):
        raise ValueError("本地图请用稿件目录内的相对路径，支持 PNG、JPEG、WebP 和 GIF。")
    return Path(value)


def embed_image(directory, relative):
    root = directory.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("图片需要位于稿件目录内，请核对文件。")
    with path.open("rb") as stream:
        data = stream.read(IMAGE_LIMIT + 1)
    if len(data) > IMAGE_LIMIT:
        raise ValueError("本地图超过 10 MiB，请缩小后再生成预览。")
    kind = IMAGE_TYPES[relative.suffix.lower()]
    signatures = {
        "png": data.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpeg": data.startswith(b"\xff\xd8\xff"),
        "gif": data.startswith((b"GIF87a", b"GIF89a")),
        "webp": data.startswith(b"RIFF") and data[8:12] == b"WEBP",
    }
    if not signatures[kind]:
        raise ValueError("图片内容与扩展名不符，请重新导出。")
    return f"data:image/{kind};base64," + base64.b64encode(data).decode("ascii")


def image_slot(label, text, caption):
    content = element("strong", label) + element("name", escape(text))
    if caption:
        content += element("caption", escape(caption))
    return element("image_slot", content)


def render_block(block, preview_dir=None):
    if not isinstance(block, dict):
        raise ValueError("内容块需要是对象。")
    kind = block.get("type", "paragraph")
    if kind in {"paragraph", "heading", "card", "tip"}:
        return element(kind, inline(required(block, "text")))
    if kind == "emphasis":
        return element("paragraph", element("strong", inline(required(block, "text"))))
    if kind == "code":
        return element("codeblock", element("code", escape(required(block, "text"))))
    if kind == "image_slot":
        return image_slot("配图位", required(block, "text"), block.get("caption"))
    if kind == "image":
        role = "illustration" if block.get("illustration") is True else "photo"
        src = required(block, "url")
        alt = required(block, "alt")
        caption = required(block, "caption")
        if src.lower().startswith(("https:", "http:")):
            src = web_url(src)
        else:
            relative = local_image_path(src)
            if preview_dir is None:
                return image_slot("本地图片待插入", relative.name, caption)
            src = embed_image(preview_dir, relative)
        image = element(role, src=src, alt=alt)
        return element("figure", image + element("caption", escape(caption)))
    if kind == "reference":
        name = block.get("name") or " · ".join(filter(None, (block.get("source"), block.get("title"))))
        if not name or not name.strip():
            raise ValueError("出处缺少名称。")
        return element("source", element("name", escape(name)) +
                       element("address", escape(web_url(required(block, "url")))))
    if kind == "compare":
        other = element("card", inline(required(block, "other")))
        chosen = element("choice", element("strong", "选用　") + inline(required(block, "chosen")))
        return other + "\n" + chosen
    if kind in {"list", "ordered"}:
        items = block.get("items")
        if not isinstance(items, list) or not items or not all(isinstance(s, str) and s.strip() for s in items):
            raise ValueError("列表需要非空的文字项。")
        return element(kind, "".join(element("item", inline(s)) for s in items))
    raise ValueError("遇到未支持的内容块类型。")


def generate_html(data, preview_dir=None):
    if not isinstance(data, dict):
        raise ValueError("JSON 顶层需要是文章对象。")
    body = [render_block(block, preview_dir) for block in structured(data)]
    if not body:
        raise ValueError("正文为空。")
    byline = " · ".join(required(data, k).strip() for k in ("brand_name", "author_name") if data.get(k))
    if byline:
        body.insert(0, element("byline", escape(byline)))
    return VERSION + "\n" + element("root", "\n" + "\n".join(body) + "\n") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--preview-out", type=Path, help="同时生成可在浏览器打开的 UTF-8 预览页")
    args = parser.parse_args()
    if args.validate_only and args.preview_out:
        parser.error("--preview-out 仅用于生成正文。")
    try:
        text = args.input.read_text(encoding="utf-8-sig")
        if args.validate_only:
            from delivery_gate import inspect_html
            report = inspect_html(text)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return int(bool(report["errors"]))
        paths = [args.input]
        for path in (args.output, args.preview_out):
            if path is None:
                continue
            if any(path.resolve() == p.resolve() or
                   (path.exists() and p.exists() and path.samefile(p)) for p in paths):
                parser.error("输入、正文与预览页需要使用不同文件。")
            paths.append(path)
        data = json.loads(text) if args.input.suffix.lower() == ".json" else markdown(text)
        fragment = generate_html(data)
        if args.preview_out:
            preview = (
                '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                '<title>公众号正文预览</title></head>'
                '<body style="margin:0;padding:24px 0;background:#ffffff;">'
                '<div style="max-width:677px;margin:0 auto;">\n'
                + generate_html(data, args.input.parent) + '</div></body></html>\n'
            )
            args.preview_out.write_text(preview, encoding="utf-8")
        if args.output:
            args.output.write_text(fragment, encoding="utf-8")
        else:
            sys.stdout.write(fragment)
    except (ValueError, TypeError, OSError, AttributeError) as exc:
        # Avoid echoing paths, invalid URLs or raw article text.
        print("生成失败。请检查文件、输入格式与内容块字段。", file=sys.stderr)
        if type(exc) is ValueError and str(exc).endswith("。"):
            print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
