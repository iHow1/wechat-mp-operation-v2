# 公众号去 AI 味写稿与深浅色排版 · v2.0

把一段聊天、一张截图或半篇稿子交给助手，拿回标题、摘要和能粘进公众号草稿箱的正文。已有定稿，也可以只排版。

<p>
  <img src="assets/01-cover.png" width="46%" alt="微信浅色与深色阅读效果对照">
  <img src="assets/03-preview.png" width="46%" alt="把本地截图放进预览页，再复制到公众号草稿箱">
</p>

## 30 秒上手

### A · 把单文件贴进任意 AI 助手

打开[单文件版](single-file/wechat-mp-operation-v2-single.md)，点 **Raw**，复制全文到对话框，再贴自己的素材。可以从这一句开始：

> 我发现文章末尾虽然写了出处，复制出来却只有域名。我想把这件事写给自己排公众号的人。这是改前、改后的截图。

现场细节不够，助手先问一两句。有原话才用引号，耗时和次数找不到就留待补。单文件版可以在对话里写稿、给内联 HTML、逐项校读。想重复跑脚本或把本地截图嵌进预览页，用完整包。

### B · 克隆完整 Skill，离线跑一遍样例

需要 Git 和 Python 3.9 或更新版本。脚本只用标准库。

```sh
git clone https://github.com/iHow1/wechat-mp-operation-v2.git
cd wechat-mp-operation-v2
python3 -B scripts/html_generator.py examples/sample-article.md article.html --preview-out preview.html
python3 -B scripts/delivery_gate.py article.html --editorial examples/sample-editorial.txt -o gate.json
```

在 Claude Code、Codex、Cursor、OpenClaw 或 Antigravity 里使用时，把整个仓库文件夹放进该工具的 skills 目录；也可以在打开仓库的对话中直接说“按根目录的 SKILL.md 处理这份稿子”。保留 `scripts/`、`references/` 与 `SKILL.md` 的相对位置。

1. **换成你的稿子。** 把截图放在稿件旁边，在 Markdown 里单写一行 `![改后的出处](shot.png "第二行能选中完整网址")`。把命令里的样例文件换成你的稿件和标题摘要。只做正文自检时可省略 `--editorial`。
2. **复制进草稿箱。** 双击 `preview.html`，在浏览器里全选、复制渲染好的正文，再粘贴到公众号编辑器。截图已经嵌在预览页里，省掉图床和公众号接口白名单。标题、摘要单填。正文用透明底和半透明卡片，粘贴后用手机切换微信深浅色，顺手看一眼图片和图注。微信若过滤掉某张图，就在原位置从素材库补上。
3. **看自检结果。** 打开 `gate.json`，按文件和行号回看。Gate 在本地查正文和标题摘要里的联系方式、凭据、本机路径、未补材料和成串的套话。报告只给位置和改法。图里的人名、头像和后台信息要逐张看，亲历和引语要对回原材料。

样例应得到 `review`，0 个错误、1 条提醒，内容是核对粘贴后的本地图片。`pass` 表示自动项通过，`review` 表示有提醒，`fail` 表示有错误。前两种退出码为 0，硬错误为 1，文件或命令参数有误为 2。

## 继续用自己的素材

- 看一篇稿子怎么从现场记录写到成稿。[原始记录](examples/sample-notes.md) · [Markdown 稿](examples/sample-article.md) · [标题与摘要](examples/sample-editorial.txt)
- 查图片、卡片、代码块和文末出处的写法。[排版与输入格式](references/appso-v2.md)
- 在仓库根目录运行测试：`python3 -B -m unittest discover -s tests -v`。其中一项会用本机 Chrome 或 Chromium 打开预览页，确认嵌入图片能够解码。

## English TL;DR

Paste the single-file prompt into a chat assistant, or clone the skill to format a Markdown or JSON draft with Python. The local renderer embeds screenshots in a browser preview you can copy into the WeChat Official Accounts editor. The offline checker flags sensitive text and repetitive phrasing. Check the pasted images and both reading modes on your phone before publishing.

[MIT License](LICENSE)
