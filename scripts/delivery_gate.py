"""Offline editorial checks. Findings identify a line without quoting its contents."""
import argparse
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from ipaddress import ip_address
import json
from pathlib import Path
import re
from urllib.parse import unquote

from appso import STYLES, VERSION, web_url


def declarations(style):
    return dict(pair.split(":", 1) for pair in (s.strip() for s in style.split(";")) if ":" in pair)


def normalized(style):
    return tuple(sorted((k.strip().lower(), v.strip()) for k, v in declarations(style).items()))


ROLES = {(tag, normalized(style)): role for role, (tag, style) in STYLES.items()}
BODY = {"paragraph", "heading", "card", "tip", "choice", "list", "ordered", "figure",
        "source", "byline", "codeblock", "image_slot"}
PROSE = {"paragraph", "heading", "card", "tip", "choice", "item", "strong"}
CHILDREN = {
    "document": {"root"}, "root": BODY, "figure": {"photo", "illustration", "caption"},
    "image_slot": {"strong", "name", "caption"},
    "source": {"name", "address"}, "codeblock": {"code"}, "list": {"item"}, "ordered": {"item"},
    **{role: {"code", "strong"} for role in PROSE},
}
TAG_SYNTAX = re.compile(r"""<[A-Za-z][\w-]*(?:\s+[\w:-]+\s*=\s*(?:"[^"]*"|'[^']*'))*\s*/?>""", re.S)
RAW_URL = re.compile(r"(?:https?://|www\.)", re.I)
PLACEHOLDER = re.compile(r"\[(?:待补|待核|待确认|TODO)[^\]]*\]|(?:\{\{[^{}]+\}\}|\bTODO\b)", re.I)
PRIVACY = {
    "local_path": r"(?i)(?:file:/+|/(?:Users|home|Volumes|private/(?:var|tmp)|tmp|mnt)/[^\s<>]+|[a-z]:[\\/](?:users|documents and settings)[\\/]|~/[^\s<>]+)",
    "contact": r"(?<![\w])[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\d)(?:\+?86[- ]?)?1[3-9]\d(?:[ -]?\d){8}(?!\d)",
    "private_url": r"(?i)\bhttps?://(?:localhost|[\w.-]+\.(?:local|internal))(?=[:/?#\s<\"']|$)",
    "personal_handle": r"(?:微信号|手机号|联系邮箱)\s*[:：=]\s*[a-zA-Z0-9_@.+-]{4,}",
    "identifier": r"(?i)\bwx[0-9a-f]{16}\b|(?<!\d)\d{6}(?:19|20)\d{9}[\dxX](?!\w)",
    "credential": r"(?i)(?:-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|\b(?:sk-(?:proj-)?[\w-]{15,}|gh[pousr]_[\w]{16,}|AKIA[A-Z0-9]{16}|xox[baprs]-[\w-]{12,})|\bbearer\s+[\w./+=-]{8,}|(?:api[_ -]?key|access[_ -]?key|app[_ -]?(?:id|secret)|client[_ -]?secret|password|secret|(?:access[_ -]?)?token|cookie|authorization)[\"']?\s*[:=]\s*[\"']?[^\s\"'<>;&]{4,})",
}
PRIVACY = {name: re.compile(pattern) for name, pattern in PRIVACY.items()}

MANUAL = [
    "数字、引语和亲历逐项对回原始材料。",
    "确认图片及转载授权，处理截图里的姓名、头像和账号。",
    "作者在手机草稿预览核对深浅色、图片、出处和两种封面裁切，再决定发布。",
]


@dataclass
class Node:
    role: str
    tag: str
    line: int
    parts: list = field(default_factory=list)

    def text(self, skip_code=False):
        pieces = []
        pending = list(reversed(self.parts))
        while pending:
            part = pending.pop()
            if isinstance(part, str):
                pieces.append(part)
            elif skip_code and part.role == "code":
                pieces.append(" ")
            else:
                pending.extend(reversed(part.parts))
        return "".join(pieces)

    def children(self):
        return [p for p in self.parts if isinstance(p, Node)]


class Fragment(HTMLParser):
    def __init__(self, issue):
        super().__init__(convert_charrefs=True)
        self.issue = issue
        self.root = Node("document", "", 1)
        self.stack = [self.root]
        self.nodes = []
        self.markers = 0

    def error(self, message):
        # Older HTMLParser versions call this hook on malformed declarations.
        raise ValueError("Malformed HTML declaration")

    def flag(self, code, fix):
        self.issue("error", code, self.getpos()[0], fix)

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        allowed = {"style", "src", "alt"} if tag == "img" else {"style"}
        if (len(attrs) != len(pairs) or set(attrs) - allowed or
                not TAG_SYNTAX.fullmatch(self.get_starttag_text())):
            self.flag("html.attributes", "去掉多余属性，补引号和属性间空格。")
        style = attrs.get("style") or ""
        role = ROLES.get((tag, normalized(style)), "unknown")
        props = [s.strip() for s in style.split(";") if s.strip()]
        if role == "unknown" or len(normalized(style)) != len(props):
            self.flag("html.style", "按 appso-v2 重新渲染该块。")
        parent = self.stack[-1]
        if role not in CHILDREN.get(parent.role, set()):
            self.flag("html.nesting", "检查标签层级和根容器。")
        node = Node(role, tag, self.getpos()[0])
        parent.parts.append(node)
        self.nodes.append(node)
        if tag == "img":
            try:
                web_url(attrs.get("src"))
                if not (attrs.get("alt") or "").strip():
                    raise ValueError
            except ValueError:
                self.flag("image.fields", "填写完整的图片网址和替代文字。")
        else:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if len(self.stack) == 1 or self.stack[-1].tag != tag:
            self.flag("html.closing", "检查多余或错位的闭合标签。")
        else:
            self.stack.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag != "img":
            self.flag("html.closing", "非图片标签请写完整结束标签。")
            self.handle_endtag(tag)

    def handle_data(self, text):
        if text.strip() and self.stack[-1].role in {"document", "root", "list", "ordered", "source", "figure"}:
            self.flag("html.text", "把游离文字放回对应内容块。")
        self.stack[-1].parts.append(text)

    def handle_comment(self, text):
        if text.strip() == "TEMPLATE_VERSION: appso-v2":
            self.markers += 1
        else:
            self.flag("html.comment", "移除隐藏注释，把出处写成可见文字。")

    def handle_decl(self, text):
        self.flag("html.document", "只保留正文片段。")

    handle_pi = handle_decl
    unknown_decl = handle_decl


def voice(rows, issue, source):
    """Check prose, never code examples or source addresses."""
    if not rows:
        return
    groups = {
        "cliche": (r"赋能|抓手|底层逻辑|未来可期|全方位|一站式闭环|综上所述", "删掉套话，写清谁做了什么。"),
        "experience": (r"稳得离谱|跑了大半年|从未翻车|百分之百成功|从来没出过错", "对照原始记录核实时长或绝对化判断。"),
        "marketing": (r"除了[^。！？\n]{1,48}还(?:有|能)", "直接写多出来的那件事。"),
    }
    dense = {
        "negation": (r"不是[^。！？\n]{1,42}而是", 2, "保留有必要的转折，把连续的否定句改直。"),
        "concept": (r'「[^「」\n]{1,18}(?:税|暗坑|革命|陷阱|定律)」|“[^“”\n]{1,18}(?:税|暗坑|革命|陷阱|定律)”', 2, "把密集的自造词还原成动作或代价。"),
        "dash": (r"——|—", 3, "这段转折太密，试着断句。"),
    }
    combined = "\n".join(text for _, text in rows)
    offsets = []
    for line, text in rows:
        offsets.extend([line] * (len(text) + 1))
    for code, (pattern, fix) in groups.items():
        for match in re.finditer(pattern, combined):
            issue("warning", "voice." + code, offsets[match.start()], fix, source)
    for code, (pattern, minimum, fix) in dense.items():
        positions = [m.start() for m in re.finditer(pattern, combined)]
        for start, end in zip(positions, positions[minimum - 1:]):
            if end - start < 300:
                issue("warning", "voice." + code, offsets[start], fix, source)


def inspect_html(fragment, editorial=""):
    findings = []
    seen = set()

    def issue(level, code, line, fix, source="html"):
        key = (source, line, code)
        if key not in seen:
            seen.add(key)
            findings.append(dict(level=level, code=code, source=source, line=line, fix=fix))

    def scan(text, line, source):
        decoded = unquote(unescape(text))
        if PLACEHOLDER.search(decoded):
            issue("error", "draft.placeholder", line, "补上材料或删去缺证据的句子。", source)
        for host in re.findall(r"(?i)\bhttps?://(\[[0-9a-f:]+\]|(?:\d{1,3}\.){3}\d{1,3})(?=[:/?#\s<\"']|$)", decoded):
            try:
                if not ip_address(host.strip("[]")).is_global:
                    issue("error", "privacy.private_url", line, "换用公开的素材或出处地址。", source)
            except ValueError:
                pass
        for code, pattern in PRIVACY.items():
            if pattern.search(decoded):
                issue("error", "privacy." + code, line, "回到原稿移除或脱敏该项。", source)

    for source, value in (("html", fragment), ("editorial", editorial)):
        for line, text in enumerate(value.splitlines(), 1):
            scan(text, line, source)
    tree = Fragment(issue)
    try:
        tree.feed(fragment)
        tree.close()
    except (ValueError, AssertionError, RecursionError):
        issue("error", "html.syntax", tree.getpos()[0], "重新生成可解析的 HTML 片段。")
    if tree.markers != 1 or not fragment.lstrip().startswith(VERSION):
        issue("error", "html.version", 1, "使用 appso-v2 版本头。")
    if len(tree.root.children()) != 1 or len(tree.stack) != 1:
        issue("error", "html.root", 1, "检查根容器数量、闭合顺序和末尾。")
    rows = []
    for node in tree.nodes:
        role, line = node.role, node.line
        children = node.children()
        if role == "figure" and ([c.role for c in children] not in
                                 (["photo", "caption"], ["illustration", "caption"])):
            issue("error", "image.caption", line, "把图和图注放在同一图块。")
        if role == "image_slot":
            if children and children[0].text() == "本地图片待插入":
                issue("warning", "image.local_upload", line, "从预览页复制后核对图片，缺图时从微信素材库插入。")
            else:
                issue("warning", "image.slot_pending", line, "发布前请将配图位替换为真实图片或删去。")
        if role == "source" and [c.role for c in children] != ["name", "address"]:
            issue("error", "source.pair", line, "出处名和完整网址各占一段。")
        if role == "address":
            try:
                web_url(node.text().strip())
            except ValueError:
                issue("error", "source.url", line, "填写可复制的完整出处网址。")
        if role in BODY | {"caption", "name", "item"} and role not in {"figure", "source"}:
            if not node.text().strip():
                issue("error", "draft.empty", line, "补上该块内容或删除空块。")
        if role in (PROSE - {"strong"}) | {"byline", "caption", "name", "codeblock"}:
            # Detect privacy across inline markup without including markup in reports.
            scan(node.text(), line, "html")
            if role != "codeblock":
                prose = node.text(skip_code=True)
                if RAW_URL.search(prose):
                    issue("error", "body.url", line, "正文保留出处名，把完整网址移到出处段。")
                if role != "name":
                    rows.append((line, prose))
    if not any(n.role in {"paragraph", "card", "tip", "choice", "item", "codeblock", "figure", "image_slot"} for n in tree.nodes):
        issue("error", "draft.body", 1, "补上正文。")
    voice(rows, issue, "html")
    voice(list(enumerate(editorial.splitlines(), 1)), issue, "editorial")
    errors = sum(f["level"] == "error" for f in findings)
    warnings = len(findings) - errors
    return {"protocol": "appso-v2", "status": "fail" if errors else "review" if warnings else "pass",
            "errors": errors, "warnings": warnings, "findings": findings, "manual": MANUAL}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--editorial", type=Path, help="单独检查标题和摘要的纯文本")
    parser.add_argument("-o", "--output", type=Path, help="将 JSON 报告写入文件")
    args = parser.parse_args()
    try:
        if args.output and args.output.resolve() in {p.resolve() for p in (args.html, args.editorial) if p}:
            parser.error("报告需要使用另一个文件。")
        fragment = args.html.read_text(encoding="utf-8-sig")
        editorial = args.editorial.read_text(encoding="utf-8-sig") if args.editorial else ""
        report = inspect_html(fragment, editorial)
        result = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(result, encoding="utf-8")
        else:
            print(result, end="")
        return int(bool(report["errors"]))
    except (OSError, UnicodeError):
        parser.exit(2, "无法读取输入或写入报告，请检查文件和编码。\n")


if __name__ == "__main__":
    raise SystemExit(main())
