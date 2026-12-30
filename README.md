# 文献检索与证据整理 · DeepSeek Harness

在 DSH 中制定检索计划、整理文献表格、回查综述证据和核对 Word 引文。启用插件后输入 `/literature` 查看帮助。停用或卸载会撤下命令、三项技能和更新提醒，生成的研究文件保留在工作区。

## 安装

1. 准备 DeepSeek Harness 0.3 系列（最低 0.3.0-rc.3）和 Python 3.10 或以上版本。按[环境配置说明](docs/DEEPSEEK_HARNESS.md#python-与可选功能)安装所需依赖。插件不会在启用时自动安装 Python 库。
2. 在[正式版本](https://github.com/Jimmy-ui456/dsh-literature-search/releases)下载 `dsh-literature-search-版本号.tgz`，核对同版 `SHA256SUMS.txt` 后放在固定目录。不要解压。尚无正式版时，可用下方的源码试用方式。
3. 打开 DSH 的 **插件 → 添加插件 → 安装第三方插件**，将压缩包完整路径粘贴到“包名或地址”，点击 **安装 → 立即启用**。如果 DSH 提示重启，先保存工作。

源码试用需要 Git。将 `git+https://github.com/Jimmy-ui456/dsh-literature-search.git#` 和已核对的完整 40 位提交号拼成一个地址，粘贴到同一安装框。安装本地文件夹会创建目录链接，不适合通过插件页升级。

## 开始使用

| 技能 | 可以试试 |
| --- | --- |
| `/literature-research` | 为 photonic crystal fiber 生成离线检索计划，列出检索词和计划文件地址。 |
| `/paper-data-extraction` | 提取我提供的论文第 3 页表格，保留原单位、脚注和页码，导出 Excel 核对表。 |
| `/word-zotero-citations` | 离线扫描 Word 文档中形如 `[DOI: 10.1000/example]` 的引文，保留原件。 |

检索计划和已核验文献是两类结果。使用研究结论前，请对照原始来源。扫描件 OCR 另需 Tesseract。操作 Word 还需要 Windows、Word 和 Zotero 插件。

## 更新和反馈

插件启用时检查本仓库的正式版本，持续运行时每 12 小时再检查一次。发现新版可点 **查看更新 → 立即更新**。更新需要 Git 和 GitHub 网络连接。检查更新只读取公开发布信息，不上传研究文档。早期测试包 1.0.0 的迁移和可选依赖详见[安装指南](docs/DEEPSEEK_HARNESS.md)。

这是[上游项目](https://github.com/Jimmy-ui456/literature-review-pipeline)生成的独立插件仓库。请在[这里反馈问题](https://github.com/Jimmy-ui456/dsh-literature-search/issues)，提供插件版本、DSH 版本和脱敏后的复现步骤。源码改动在上游维护。软件采用 [MIT 许可证](LICENSE)，论文、附件和第三方数据各自的使用条件仍然适用。
