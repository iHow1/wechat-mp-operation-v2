import json
import shutil
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from appso import STYLES, VERSION, element
from html_generator import generate_html, markdown
from delivery_gate import inspect_html


def article(*blocks):
    return generate_html({"blocks": list(blocks)})


def issues(fragment, editorial=""):
    return {f["code"] for f in inspect_html(fragment, editorial)["findings"]}


def run(script, *args):
    return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / script), *args],
                          capture_output=True, text=True, check=False)


class Rendering(unittest.TestCase):
    def test_markdown_basics(self):
        text = "\n# 后台标题\n\n## 一段\n\n我写了 **粗体** 与 `<标签>`。\n\n- 甲\n- 乙\n\n1. 丙\n2. 丁\n\n> 提示"
        out = generate_html(markdown(text))
        for tag in ("h2", "strong", "code", "ul", "ol", "li"):
            self.assertIn("<" + tag, out)
        self.assertNotIn("后台标题", out)
        self.assertEqual(issues(out), set())

    def test_body_and_source(self):
        url = "https://example.org/read?a=3&b=6"
        html = generate_html(markdown(f"# 标题\n\n见[记录]({url})。也可再看[记录]({url})。"))
        self.assertEqual(html.count("https://"), 1)
        self.assertIn("a=3&amp;b=6", html)
        self.assertEqual(issues(html), set())

    def test_link_in_code_is_literal(self):
        out = generate_html(markdown("`[查看](https://example.org)`"))
        self.assertIn("<code>[查看](https://example.org)</code>", out)
        self.assertNotIn("<section", out)
        self.assertFalse(issues(out))

    def test_images(self):
        url = "https://example.org/photo.png"
        standard = generate_html(markdown(f'![折行位置]({url} "末尾路径")'))
        small = article(dict(type="image", illustration=True, alt="插图", caption="居中", url=url))
        for out, width in ((standard, "100%"), (small, "80%")):
            self.assertIn("width:" + width, out)
            self.assertIn("margin:30px 0", out)
            self.assertIn("font-size:12px", out)
            self.assertFalse(issues(out))

    def test_cards_and_code(self):
        out = article(dict(type="compare", chosen="完整地址", other="域名"),
                      dict(type="code", text="<head>\n  第二行"), dict(type="tip", text="留路径"))
        self.assertEqual(out.count("rgba(127,127,127,0.08)"), 4)
        self.assertIn("solid #E86A24", out)
        self.assertIn("&lt;head&gt;\n  第二行", out)
        self.assertFalse(issues(out))

    def test_legacy_structure_and_byline(self):
        out = generate_html(dict(author_name="栏目作者", opening="开头", sections=[
            {"heading": "小标题", "paragraphs": ["第一段"], "emphases": ["强调"]}],
            closing="尾段", references=[dict(source="资料站", title="说明", url="https://example.org/")]))
        for word in ("栏目作者", "开头", "小标题", "第一段", "强调", "尾段", "资料站 · 说明"):
            self.assertIn(word, out)
        self.assertFalse(issues(out))

    def test_empty_invalid_and_missing(self):
        for data in ({"blocks": []}, {"blocks": [{}]}, {"blocks": [{"type": "alien"}]},
                     {"blocks": [{"type": "image", "url": "file:"}]}, {"blocks": "text"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                generate_html(data)
        with self.assertRaises(ValueError):
            markdown("```\n未闭合")

    def test_untrusted_content_stays_text(self):
        out = article({"text": '<img alt="说明"> & 好'})
        self.assertIn("&lt;img", out)
        self.assertFalse(issues(out))
        userinfo_url = "https://name" + "@" + "example.org/"
        for url in ("data:text/plain,x", "//example.org/a", userinfo_url, "https:///a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                article(dict(type="image", alt="图", caption="图注", url=url))


class Gate(unittest.TestCase):
    def test_structure_and_skin(self):
        good = article({"text": "今天看正文"})
        for bad, code in ((good + "<html></html>", "html.nesting"),
                          (good.replace("</div>", ""), "html.root"),
                          (good.replace("</p>", "</div>"), "html.closing"),
                          (good.replace("26px", "27px"), "html.style"),
                          (good.replace(VERSION, ""), "html.version"),
                          (good.replace("<p ", '<p onclick="run()" '), "html.attributes"),
                          (good.replace("<p ", '<p style=""style="" '), "html.attributes")):
            with self.subTest(code=code):
                self.assertIn(code, issues(bad))

    def test_missing_caption_or_source_pair(self):
        for body, code in [(element("figure", element("photo", alt="a", src="https://example.org/p")), "image.caption"),
                           (element("source", element("address", "https://example.org")), "source.pair")]:
            self.assertIn(code, issues(VERSION + "\n" + element("root", body)))

    def test_bare_url_placeholder_and_editorial(self):
        out = article({"text": "材料见 https://example.org，发现[待补：图注]。"})
        self.assertTrue({"body.url", "draft.placeholder"} <= issues(out))
        report = inspect_html(article({"text": "具体动作。"}), "标题\n跑了大半年")
        finding = report["findings"][0]
        self.assertEqual((finding["source"], finding["line"], report["status"]), ("editorial", 2, "review"))

    def test_voice_clusters_not_isolated_turn_or_quote(self):
        out = article({"text": "不是时间，而是地点。不是这里，而是那里。「闲置税」「翻倍暗坑」。甲——乙——丙——丁。"})
        self.assertTrue({"voice.negation", "voice.concept", "voice.dash"} <= issues(out))
        self.assertFalse(issues(article({"text": "不是这里，而是那里。他说“留着这行”。"})))
        far = article({"text": "不是这里，而是那里。" + "路" * 310 + "不是这里，而是那里。"})
        self.assertFalse(issues(far))

    def test_cliches_and_experience(self):
        out = article({"text": "跑了大半年，稳得离谱。除了稿子还有底层逻辑。"})
        self.assertTrue({"voice.experience", "voice.cliche", "voice.marketing"} <= issues(out))
        self.assertFalse(issues(article({"type": "code", "text": "print('赋能')"})))

    def test_privacy_redacts_locations_and_values(self):
        items = [("/" + "Users/" + "demo/note", "local_path"),
                 ("author" + "@" + "example.org", "contact"),
                 ("1" + "38" + "0" * 8, "contact"),
                 ("wx" + "f" * 16, "identifier"),
                 ("api_" + "key=" + "x" * 12, "credential"),
                 ("sk-" + "x" * 24, "credential"),
                 ("https://" + "127." + "0.0.1", "private_url")]
        for value, code in items:
            with self.subTest(code=code):
                out = article({"text": value})
                report = inspect_html(out)
                self.assertIn("privacy." + code, issues(out))
                self.assertNotIn(value, json.dumps(report, ensure_ascii=False))

    def test_privacy_in_attributes_comments_and_split_text(self):
        value = "ghp_" + "x" * 30
        out = article(dict(type="image", url="https://example.org/a?token=" + value, alt="图", caption="截图"))
        for body in (out, out + "<!--" + value + "-->", article({"text": value[:10] + "**" + value[10:] + "**"})):
            self.assertIn("privacy.credential", issues(body))
            self.assertNotIn(value, json.dumps(inspect_html(body)))

    def test_unknown_declaration_reports_error(self):
        self.assertGreater(inspect_html("<![invalid]>")["errors"], 0)


class CommandLine(unittest.TestCase):
    def test_roundtrip_and_exit_codes(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample-article.html"
            report = Path(tmp) / "结果.json"
            source = ROOT / "examples" / "sample-article.md"
            self.assertEqual(run("html_generator.py", source, out).returncode, 0)
            check = run("delivery_gate.py", out, "--editorial", ROOT / "examples" / "sample-editorial.txt", "-o", report)
            self.assertEqual(check.returncode, 0, check.stderr)
            self.assertEqual(json.loads(report.read_text())["status"], "review")
            self.assertEqual(run("html_generator.py", out, "--validate-only").returncode, 0)
            out.write_text(article({"text": "未来可期"}))
            check = run("delivery_gate.py", out)
            self.assertEqual((check.returncode, json.loads(check.stdout)["status"]), (0, "review"))
            out.write_text(article({"text": "[待补：原文]"}))
            self.assertEqual(run("delivery_gate.py", out).returncode, 1)
            self.assertEqual(run("delivery_gate.py", Path(tmp) / "missing").returncode, 2)

    def test_preview_and_fragment(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "draft.md"
            source.write_text("示例正文", encoding="utf-8")
            out = Path(tmp) / "article.html"
            preview = Path(tmp) / "preview.html"
            result = run("html_generator.py", source, out, "--preview-out", preview)
            self.assertEqual(result.returncode, 0, result.stderr)
            fragment = out.read_text(encoding="utf-8")
            self.assertEqual(fragment, run("html_generator.py", source).stdout)
            page = preview.read_text(encoding="utf-8")
            self.assertTrue(page.startswith('<!doctype html><html lang="zh-CN">'))
            self.assertIn('<meta charset="utf-8">', page[:1024])
            self.assertIn('max-width:677px', page)
            self.assertIn(fragment, page)
            gate = run("delivery_gate.py", out)
            self.assertEqual(gate.returncode, 0, gate.stderr)
            report = json.loads(gate.stdout)
            self.assertEqual((report["status"], report["errors"], report["warnings"]), ("pass", 0, 0))

    def test_local_image_preview(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "private-assets"
            assets.mkdir()
            shutil.copyfile(ROOT / "examples" / "sample-compare.png", assets / "shot.png")
            source = root / "draft.json"
            source.write_text(json.dumps({"blocks": [dict(type="image", url="./private-assets/shot.png",
                                                         alt="对比图", caption="核对第二行")]}))
            out, preview = root / "article.html", root / "preview.html"
            result = run("html_generator.py", source, out, "--preview-out", preview)
            self.assertEqual(result.returncode, 0, result.stderr)
            fragment = out.read_text(encoding="utf-8")
            self.assertNotIn("private-assets", fragment)
            self.assertNotIn("<img", fragment)
            self.assertIn("shot.png", fragment)
            self.assertIn("核对第二行", fragment)
            report = inspect_html(fragment)
            self.assertEqual((report["errors"], report["warnings"]), (0, 1))
            self.assertEqual(report["findings"][0]["code"], "image.local_upload")
            page = preview.read_text(encoding="utf-8")
            self.assertIn("data:image/png;base64,", page)
            self.assertNotIn("private-assets", page)

    def test_sample_image_in_chrome(self):
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome:
            chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if not Path(chrome).is_file():
            self.skipTest("本机未安装 Chrome 或 Chromium")
        with TemporaryDirectory() as tmp:
            page = Path(tmp) / "preview.html"
            result = run("html_generator.py", ROOT / "examples" / "sample-article.md", "--preview-out", page)
            self.assertEqual(result.returncode, 0, result.stderr)
            # Instrument a temporary copy to capture decoded image state at load.
            probe = ("<script>onload=()=>{const i=document.images[0];"
                     "document.body.dataset.loaded=i.complete && i.naturalWidth>0}</script>")
            page.write_text(page.read_text(encoding="utf-8").replace("</body>", probe + "</body>"), encoding="utf-8")
            check = subprocess.run([chrome, "--headless", "--disable-gpu", "--no-first-run",
                                    "--disable-background-networking", "--user-data-dir=" + tmp + "/profile",
                                    "--dump-dom", page.as_uri()], capture_output=True, timeout=30)
            self.assertEqual(check.returncode, 0)
            self.assertTrue(b'data-loaded="true"' in check.stdout)

    def test_image_slots(self):
        for mark in ("[配图位：截图｜图注：第二行]", "[配图位:截图|图注:第二行]", "[配图位：截图]"):
            with self.subTest(mark=mark):
                out = generate_html(markdown(mark))
                block = dict(type="image_slot", text="截图")
                if "图注" in mark:
                    block["caption"] = "第二行"
                self.assertEqual(out, article(block))
                self.assertIn("dashed", out)
                self.assertEqual(issues(out), {"image.slot_pending"})
                self.assertEqual(inspect_html(out)["errors"], 0)

    def test_local_image_path_restrictions(self):
        for url in ("/shot.png", r"C:\shot.png", "../shot.png", "assets/../shot.png",
                    "file:" + "//shot.png", "~" + "/shot.png", "shot.svg", "%2e%2e/a.png"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                article(dict(type="image", url=url, alt="图", caption="说明"))

    def test_preview_rejects_unavailable_images(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "draft"
            root.mkdir()
            outside = Path(tmp) / "outside.png"
            outside.write_bytes((ROOT / "examples" / "sample-compare.png").read_bytes())
            (root / "linked.png").symlink_to(outside)
            with (root / "large.png").open("wb") as stream:
                stream.truncate(10 * 1024 * 1024 + 1)
            (root / "fake.png").write_bytes(b"not an image")
            for name in ("linked.png", "missing.png", "large.png", "fake.png"):
                with self.subTest(name=name):
                    source = root / "draft.md"
                    source.write_text(f"![图]({name})", encoding="utf-8")
                    preview = root / "preview.html"
                    result = run("html_generator.py", source, "--preview-out", preview)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn(tmp, result.stderr)
                    self.assertFalse(preview.exists())

    def test_preview_paths_must_be_distinct(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "draft.md"
            source.write_bytes("初稿".encode("utf-8"))
            out = Path(tmp) / "article.html"
            for preview in (source, out):
                result = run("html_generator.py", source, out, "--preview-out", preview)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out.exists())
                self.assertEqual(source.read_text(encoding="utf-8"), "初稿")

    def test_json_input_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "稿.json"
            src.write_text(json.dumps({"blocks": [{"text": "保留这一句"}]}))
            good = run("html_generator.py", src)
            self.assertEqual(good.returncode, 0)
            self.assertIn("保留这一句", good.stdout)
            before = src.read_bytes()
            self.assertNotEqual(run("html_generator.py", src, src).returncode, 0)
            self.assertEqual(src.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
