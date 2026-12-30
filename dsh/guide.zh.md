## 从一个检索问题开始

启用后，在会话中输入 `/literature` 查看用法。也可以在插件面板复制示例，替换课题或附上文件后发送。

**初次试用无需论文。** 在会话中发送下面这条消息，检查返回的检索词和计划文件位置。

```text
/literature-research 为光子晶体光纤生成离线检索计划，列出英文关键词和计划文件位置。
```

## 你能得到什么

- **检索与综述** · 用 `/literature-research` 对照材料整理章节、证据原句和待核验的问题。离线计划不会查询文献库。
- **表格与页码** · 用 `/paper-data-extraction` 把论文表格导出为 Excel 核对表。扫描件识别需要 Tesseract。
- **引文与原稿** · 用 `/word-zotero-citations` 扫描 Word 中的方括号 DOI 引文。写入动态引文另需 Windows、Word 和 Zotero 插件。

运行工具需要 Python 3.10+ 和相应依赖。请先完成[环境配置](https://github.com/Jimmy-ui456/dsh-literature-search/blob/main/docs/DEEPSEEK_HARNESS.md#python-与可选功能)。启用插件不会自动下载依赖。

## 更新与卸载

插件自动检查新版，由你点击安装。更新需要 Git 和 GitHub 网络连接。停用会撤下技能、命令和更新提醒。卸载保留工作区资料、研究输出及独立 Python 环境。
