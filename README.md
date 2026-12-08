# study-resources-by-fazever

[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Issues](https://img.shields.io/github/issues/fazever/study-resources-by-fazever)](https://github.com/fazever/study-resources-by-fazever/issues)

各类学习资料的开源分享仓库。

这里用于持续收集、整理并免费分享各类高质量学习资料，涵盖大学课程复习资料、历年真题、分章练习、学科专题笔记、考证/竞赛经验以及常用学习工具指南等，方便查阅、复用与共同维护。

---

## 资料目录

| 专题 / 课程 | 分类 | 内容概览 | 状态 |
| :--- | :--- | :--- | :--- |
| [北京理工大学 · 复变函数与积分变换](BIT-complex-analysis/) | 大学课程 · 数学 | 历年试卷（校内版、统一排版版、原 PDF、早年汇编）、Markdown 题目转录、分章练习与复习提纲 | 已整理 |
| [北京理工大学 · 理论力学](BIT-theoretical-mechanics/) | 大学课程 · 力学 | 2017–2023 期末真题（重排空白答题版 / 参考答案版 PDF）、按教材 12 章归类的分章专题刷题卷与答案、Markdown+LaTeX 结构化题库及重排脚本 | 已整理 |
| [北京理工大学 · 大学物理 AⅡ](BIT-college-physics-II/) | 大学课程 · 物理 | 2007–2024 历年期末/期中真题归档、2013–2024 级 10 套期末真题章节分值分布分析、按大纲 8 章重排的空白答题练习题 PDF 及汇总参考答案与补充解析 | 已整理 |
| [北京理工大学 · 概率论与数理统计](BIT-probability-and-statistics/) | 大学课程 · 数学 | 2019–2026 共 13 学期期末真题与参考答案（统一高清 PDF）、按有效考纲 8 章归类的分章留白练习题与汇总参考答案、各章题目分布与分值占比统计 | 已整理 |
| [北京理工大学 · 电工和电子技术 AI](BIT-electrical-and-electronic-technology-AI/) | 大学课程 · 电工电子 | 2017–2026 历年期末/期中真题与答案归档、按 2025–2026 教学大纲统计的各章题量与分值占比分析、7 份分章节留白答题练习题 PDF 及 7 份一一对应的完整参考答案 PDF（88 题全覆盖） | 已整理 |

> 持续更新中。欢迎通过 [Issue](https://github.com/fazever/study-resources-by-fazever/issues/new/choose) 分享资料、反馈勘误或提出想看的专题。

---

## 目录组织约定

本仓库采用**扁平目录结构**：每个独立的课程或学习专题直接对应仓库根目录下的一个文件夹，查找直观、按需下载方便。

```text
study-resources-by-fazever/
├── BIT-complex-analysis/      # 专题示例：高校课程建议加校名缩写前缀
│   ├── README.md              # 专题索引、范围说明与使用指引
│   ├── exams/                 # 历年真题与参考解答（按需）
│   ├── practice/              # 分章练习与题集（按需）
│   └── notes/                 # 复习提纲与知识笔记（按需）
├── <topic-name>/              # 后续新增的课程、学科笔记或工具指南专题
├── CONTRIBUTING.md            # 投稿与整理规范
├── LICENSE                    # CC BY-NC-SA 4.0 协议
└── README.md                  # 仓库总目录（本页）
```

---

## 使用与下载

- **在线浏览**：直接点击上方目录进入对应专题文件夹，阅读 `README.md`、Markdown 笔记或在线预览 PDF。
- **克隆整个仓库**（浅克隆，速度更快）：
  ```bash
  git clone --depth 1 https://github.com/fazever/study-resources-by-fazever.git
  ```
- **仅下载单个专题目录**（以 `BIT-complex-analysis` 为例）：
  ```bash
  git clone --filter=blob:none --sparse https://github.com/fazever/study-resources-by-fazever.git
  cd study-resources-by-fazever
  git sparse-checkout set BIT-complex-analysis
  ```

---

## 参与贡献

非常欢迎同学与开源社区朋友一起完善这个学习资料库！你可以：

- 提交新的课程资料、专题笔记、习题解答或学习方法总结；
- 补充已有专题缺失的年份试卷、答案或更清晰的排版版本；
- 修正笔记、公式转录或链接中的错漏。

提交前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md) 了解目录命名与整理规范；不熟悉 Git 操作也可以直接在 [Issues](https://github.com/fazever/study-resources-by-fazever/issues/new/choose) 中投稿或反馈。

---

## 开源协议与免责声明

- 本仓库中由维护者与贡献者原创整理、排版及转录的内容采用 [CC BY-NC-SA 4.0](LICENSE)（署名-非商业性使用-相同方式共享 4.0 国际）协议开源分享。
- 仓库内所有资料**仅供个人学习、复习与交流使用，严禁用于任何商业用途或付费倒卖**。
- 部分历史试题与课程参考材料来源于日常学习与校园交流整理，版权归原出题单位或原作者所有。如您认为仓库内某项内容侵犯了您的合法权益，请通过 Issue 告知，我们将在核实后第一时间删除相关文件。
