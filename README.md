![文献检索与证据整理 · DeepSeek Harness 插件。规划检索，提取表格，回查每条引文。](dsh/showcase.svg)

[**下载最新正式版**](https://github.com/Jimmy-ui456/dsh-literature-search/releases/latest)　·　[安装与环境配置](docs/DEEPSEEK_HARNESS.md)　·　[更新记录](https://github.com/Jimmy-ui456/dsh-literature-search/releases)　·　[反馈问题](https://github.com/Jimmy-ui456/dsh-literature-search/issues)

在 DeepSeek Harness 会话里，把研究问题整理成检索计划，把论文表格导出为 Excel，并对照原文核查综述和 Word 引文。初次试用只需要一个课题。

**运行环境**　DeepSeek Harness 0.3 系列（最低 0.3.0-rc.3）　·　Python 3.10+　·　[MIT](LICENSE)

## 第一次使用

1. **准备环境**　按[安装指南](docs/DEEPSEEK_HARNESS.md#python-与可选功能)配置 Python 依赖。插件启用时不会自动安装依赖。
2. **安装插件**　在[最新正式版](https://github.com/Jimmy-ui456/dsh-literature-search/releases/latest)的 **Assets** 中下载 `dsh-literature-search-版本号.tgz`，用同版 `SHA256SUMS.txt` 核对文件。保留压缩包，不用解压。
3. **立即启用**　打开 DSH 的 **插件 → 添加插件 → 安装第三方插件**。把安装包的完整本机路径粘贴到“包名或地址”，点击 **安装 → 立即启用**。

在会话中发送下面的示例，或在插件配置面板点 **复制示例**，把课题换成自己的研究方向。

```text
/literature-research 为光子晶体光纤生成离线检索计划，列出英文关键词和计划文件位置。
```

成功后会得到 `discovery.json`，状态为 `offline_plan`。此步骤只规划怎么查，不访问文献数据库。需要查看全部入口时，输入 `/literature`。

## 三种工作方式

| 想完成的事 | 需要提供 | 可以得到 |
| --- | --- | --- |
| **检索与综述** · `/literature-research` | 研究问题，或已筛选的文献和工作稿 | 检索词、章节提纲、证据原句和待核验项 |
| **论文表格** · `/paper-data-extraction` | 论文附件及目标页码 | 带页码、单位和脚注的表格核对稿，可导出为 Excel |
| **Word 引文** · `/word-zotero-citations` | 含方括号 DOI 引文的 Word 文件 | 引文扫描结果、待核对项和后续匹配步骤 |

<details>
<summary><strong>复制表格、引文和综述示例</strong></summary>

附上论文，再发送

```text
/paper-data-extraction 提取附件第 3 页的表格，保留单位、脚注和页码，导出 Excel 核对表。
```

附上含有 `[DOI: 10.1000/example]` 这类引文的 Word 文件，再发送

```text
/word-zotero-citations 离线扫描附件中的方括号 DOI 引文，列出待核对项，保留 Word 原稿。
```

提供已筛选的材料，再发送

```text
/literature-research 只使用已有材料规划综述。按章节列出证据原句、相反结果和仍需补查的问题。
```

</details>

识别扫描件需要 Tesseract 和相应语言包。写入动态引文需要 Windows、Word 和 Zotero 插件。提取结果和稿件中的研究结论仍需对照原文复核。

## 更新与数据

- **检查更新**　启用时自动检查，此后每 12 小时检查一次。也可在插件面板手动检查。点击 **立即更新** 才会安装，需要 Git 和 GitHub 网络连接。
- **早期测试版**　独立包或固定提交安装的 1.0.1 可在面板直接升级。1.0.0 使用旧更新地址，请先[手动迁移一次](docs/DEEPSEEK_HARNESS.md#早期版本迁移)。
- **数据边界**　版本检查只读取公开发布信息，不上传论文、会话或设置。在线检索会访问选定的服务。DSH 会话按所选模型的配置处理输入内容。
- **停用与卸载**　停用会撤下三项技能、命令和更新提醒。卸载保留工作区原始资料、研究输出及独立 Python 环境。

---

本仓库由[上游项目](https://github.com/Jimmy-ui456/literature-review-pipeline)生成。请在[插件问题页](https://github.com/Jimmy-ui456/dsh-literature-search/issues)提供版本号和脱敏后的复现步骤。软件采用 [MIT 许可证](LICENSE)，论文与第三方数据遵循各自的使用条件。
