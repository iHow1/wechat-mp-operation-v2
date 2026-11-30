# appso-v2 排版与输入

正文用 15px，行高 27px，浅色文字 #222222。字体依次用 'PingFangSC-Light'、'PingFang SC'、-apple-system、BlinkMacSystemFont、sans-serif。根容器左右留 14px，段落上下各留 26px。

图块上下留 30px。截图与正文同宽，情绪插图可缩到 80% 居中。图片圆角 14px，图注用 12px 浅灰，左对齐。信息卡、对比卡、提示和代码都用 14px 圆角与 rgba(127,127,127,0.08) 底色；选用项多一圈 #E86A24 描边，并有文字标记。根容器留透明背景，让微信按阅读模式处理文字。长网址在单独的左对齐段落里折行。

## Markdown 怎么写

第一行的 `# 标题` 留给标题栏，正文用 `## 小标题`、空行分段、`**重点**`、行内代码、三反引号代码块、单层项目或编号列表、`> 提示`。普通链接写成 `[出处名称](完整网址)`，渲染后保留名称，文末自动汇总可复制地址。链接目标若含括号请先做 URL 编码。单独一行的图片用 `![替代文字](图片网址 "图注")`，省略图注时沿用替代文字。公网图片填已获授权的 HTTP(S) 地址。本地截图可写 `![出处对比](./assets/shot.png "第二行保留完整路径")`。相对路径从稿件所在目录算起，支持 PNG、JPEG、WebP、GIF，每张最多 10 MiB。预览页嵌入图片，正文片段只留文件名和图注。

还没截图时，单写一行 `[配图位：这里放对比截图｜图注：看第二行]`，图注可省略。JSON 对应 `{"type":"image_slot","text":"这里放对比截图","caption":"看第二行"}`。Gate 提醒发布前换图或删去。

这套 Markdown 只处理上述常用写法。表格可改为卡片，嵌套列表先摊平，原始 HTML 作为文字转义。比较方案、情绪插图用 JSON。

## JSON 怎么写

```json
{
  "blocks": [
    {"type": "paragraph", "text": "打开正文，先找到文末出处。"},
    {"type": "card", "text": "出处有两行，长按第二行可以选中网址。"},
    {"type": "compare", "other": "只留下来源名，还得自己搜索。", "chosen": "在来源名下单列网址。"},
    {"type": "tip", "text": "网址长，允许它自己换行。"},
    {"type": "code", "text": "print('检查正文')"},
    {"type": "reference", "name": "IANA · Example Domains", "url": "https://www.iana.org/help/example-domains"}
  ]
}
```

可选的顶层 `brand_name`、`author_name` 默认留空，填写后作为署名。图片块填写 `type: image`、`url`、`alt`、`caption`，可加布尔值 `illustration: true`。段落、小标题、强调的类型分别为 `paragraph`、`heading`、`emphasis`。单层列表用 `list` 或 `ordered`，内容放进字符串数组 `items`。也支持旧结构的 `opening / sections / closing / references`。

## 粘进微信

生成时加上 `--preview-out preview.html`。双击 `preview.html`，全选并复制**渲染后的正文**，粘贴到公众号编辑器。标题、摘要单独填。如果微信清洗后丢图，就从素材库重新插入原图。封面先看 2.35∶1 横幅能否放全主体，再看中央 1∶1 小图保不保得住关键字。用手机切换深浅色，重点看卡片底色、图注和选用项的辨识度。

## 看懂 Gate

报告的 `source` 和 `line` 指向 HTML 或标题摘要文件。结构、样式、正文裸网址、待补和隐私命中记为 error。代码示例允许展示网址，出处段保留纯文本完整网址。套话、可疑亲历记为 warning；连续 300 字内两次否定转折、两次带引号的概念词或三处破折号，也提示回看。它们只提醒作者读对应句子。报告保留行号与修改建议，敏感值不回显。图片像素里的文字需要人看。
