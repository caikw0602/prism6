![Prism6 · Six Steps of Research，光束穿过六棱镜后分成六道光](assets/prism6.png)

# Prism6 · 六棱镜｜跨学科六步科研法

**把一个感兴趣的方向，变成一个值得研究、知道怎么验证、也知道何时该放弃的科学问题。**

A six-step research skill for Codex. Trace the evidence, compare competing explanations, and design a test that could change your mind.

[快速安装](#install) · [三种用法](#usage) · [六步详解](#steps) · [完整案例](docs/example.md) · [Skill 入口](skills/prism6/SKILL.md) · [MIT](LICENSE)

> 一群学生用 AI 提示练习，熟题平均高了 10 分。能说他们真正学会了吗？

听起来有用。可如果学生只是照着提示选对了公式，隔一周撤掉提示、换一道陌生题，他们还能独立解释为什么这样算吗？

Prism6 会把这两种解释并排列出来，追问什么观察能区分它们。你会得到一份具体的验证计划，也能看清现有资料最多支持哪一句话。[看看这个虚构课堂的六步推演 →](docs/example.md)

<a id="install"></a>
## 快速安装

先试用只需要能加载 Skill 的 Codex 环境。正式运行配套脚本需要 Python 3.10 或更高版本。

**方式一 · 在 Codex 里安装**

在可用的 Skill 安装器中发送下面这句话。完成后重新启动 Codex，在新会话里输入 `$prism6`。

```text
$skill-installer 请从 https://github.com/caikw0602/prism6/tree/main/skills/prism6 安装 prism6。
```

**方式二 · 手动安装**

在 macOS 或 Linux 终端运行以下命令。若已存在同名目录，命令会保留它。

```sh
git clone https://github.com/caikw0602/prism6.git
cd prism6
mkdir -p "$HOME/.agents/skills"
if [ ! -e "$HOME/.agents/skills/prism6" ] && [ ! -L "$HOME/.agents/skills/prism6" ]; then
  cp -R skills/prism6 "$HOME/.agents/skills/"
else
  echo "已保留本机的 prism6，请核对版本。"
fi
```

也可以[下载 ZIP](https://github.com/caikw0602/prism6/archive/refs/heads/main.zip)，解压后将内部的 `skills/prism6` 整个文件夹复制到用户主目录下的 `.agents/skills/`。Windows 用户可打开 `%USERPROFILE%\.agents\skills\`。确认最终路径为 `.agents/skills/prism6/SKILL.md`，重启 Codex。两种安装方式任选一种。

<a id="usage"></a>
## 三种用法

### 1　先花几分钟试一个想法

```text
$prism6 请做一次六步桌面推演，不联网、不建档。学生用 AI 提示练习后熟题均分高了 10 分。
能说他们学会了迁移吗？给出两种竞争解释、一个反例和最便宜的区分办法。
```

推演只用已给材料。未知事实会标为待查，推演结果不能当成正式研究结论。

### 2　正式开题，先完成第一步

```text
$prism6 我想研究机器人在仓库布局改变后如何从导航失败中恢复。
请将课题目录命名为 nav_recovery。先做第 1 步，追溯问题起源，
纳入简单有效的对照、主流方案和前沿工作，专门查找失败案例。
把核验过的文献、全文缺口和对照选择交给我审核，先停在这里。
```

默认一步一审。新项目保存在当前工作区的 `prism6_projects/<课题名>/`，各步报告、证据和审核记录随项目保留。

### 3　从已有材料继续

```text
$prism6 请接着 prism6_projects/nav_recovery/ 做。先读 state.json 和上次审核意见，
核实第 1 步是否已获批准。若已批准，继续第 2 步，跳过已核实且未变化的提取卡。
若证据缺失，先列出受影响的判断，不要重写已审材料。
```

<a id="steps"></a>
## 六步分别解决什么问题

| 步骤 | 研究者要回答的问题 | 可带走的成果 |
| --- | --- | --- |
| [01　追溯问题](skills/prism6/references/step1_2_landscape_baselines_and_review.md#step1) | 前人为什么这样提问？最值得比较的是谁？ | 问题演化史、验真文献库、三档对照表 |
| [02　重建知识](skills/prism6/references/step1_2_landscape_baselines_and_review.md#step2) | 看似相同的概念，原作者到底怎样定义和测量？ | [逐篇证据卡](skills/prism6/templates/lossless_paper_card_template.md)、原文定位、深度中文综述 |
| [03　找准问题](skills/prism6/references/step3_4_deadlock_and_law_taxonomy.md#step3) | 如果指标满分，真实目标仍可能落空吗？ | 已解边界、关键问题、能推翻当前判断的反例 |
| [04　比较解释](skills/prism6/references/step3_4_deadlock_and_law_taxonomy.md#step4) | 哪些做法依赖同一条规律？它们在哪里分歧？ | 方法关系表、共同解释和失效条件 |
| [05　推导方案](skills/prism6/references/step5_6_dimensional_leap_and_veto.md#step5) | 改变哪个前提，会产生与前人不同的预测？ | 一个主方案、一至两个备选、后续研究问题 |
| [06　决定投入](skills/prism6/references/step5_6_dimensional_leap_and_veto.md#step6) | 拿掉核心环节后，预测还成立吗？什么结果会让我们停下？ | 独立审查、立项方案、最小验证计划与继续或停止条件 |

最后分别判断**科学问题还值不值得追、核心解释有没有证据、当前方法是否值得继续投入**。即使方法失败，也可能留下有用的边界或反例。

### 换个学科，怎么选证据？

| 研究场景 | 容易过早下的结论 | 下一项有区分力的证据 |
| --- | --- | --- |
| 理论研究 | 几个例子都成立，所以命题普遍成立 | 写明前提，寻找边界反例或给出一般证明 |
| AI 与工程 | 新系统成功率高，所以核心机制有效 | 固定信息权限和计算预算，替换核心环节并测试陌生环境 |
| 教育与管理 | 参加培训的人表现更好，所以培训有效 | 核对起点和选择差异，检查延迟表现与竞争解释 |
| 质性与历史研究 | 多份材料提到同一原因，解释就成立 | 追查材料是否来自同一源头，寻找相反个案并复核语境 |

## 证据标准与使用边界

- **文献规模可按课题明确约定。** 正式流程默认核实最近三个自然年内至少 100 篇相关文献，精读 18–20 篇重点全文，其中至少 2 篇提供反例、失败证据或公平评测。早期经典另列。小领域或限定材料集可明确指定数量与理由，报告会披露调整和缺口。
- **题录、全文和结论分开核对。** 找得到论文，不代表已读到全文。读到全文后，关键论断仍需定位到页、节、图表或原始材料。缺件会保留为待核项。
- **研究者保留决定权。** 脚本检查材料、引文和部分一致性。学术判断由人审核。缺少独立审查时，第 6 步保持待审。[查看分工与断点恢复](skills/prism6/references/orchestration_anti_degradation.md)
- **保护研究材料。** 联网检索会向外部服务发送检索词、题名或文献标识。敏感项目先脱敏，或仅使用有权处理的本地材料。请勿提交未公开数据、受限全文或个人信息。

## 工具与自检

| 工具 | 用途与依赖 |
| --- | --- |
| [search_and_verify.py](skills/prism6/scripts/search_and_verify.py) | 从 Crossref、arXiv、DBLP 获取线索并核对题录。其他学科可补充专业数据库、馆藏和档案记录。 |
| [fetch_fulltext.py](skills/prism6/scripts/fetch_fulltext.py) | 提取本地 PDF 或获取 arXiv 全文。解析 PDF 需要 Poppler 的 `pdftotext`，恢复 HTML 公式建议安装 `lxml`。 |
| [step_evidence_auditor.py](skills/prism6/scripts/step_evidence_auditor.py) | 按步骤核对材料与引文，输出带问题清单的 JSON 回执。 |

在仓库根目录运行离线测试。测试使用临时目录和合成数据，无需访问文献库。

```sh
python3 -B -m unittest discover -s tests -v
```

已有正式项目时，可手动复核某一步。将下面的路径换成实际课题目录，步号可选 1–6。

```sh
python3 skills/prism6/scripts/step_evidence_auditor.py \
  --work-dir ./prism6_projects/nav_recovery --step 1
```

打开课题目录里的 `audits/step1_audit_receipt.json`。先看 `passed` 和 `issues`，再用 `method_sections` 回查报告位置，用 `evidence_targets` 核对本次采用的门槛。

---

[MIT License](LICENSE) · [项目主图](assets/prism6.png) · [主图生成提示词](assets/cover-prompt.txt)
