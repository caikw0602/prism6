![Prism6 · Six Steps of Research，光束穿过六棱镜后分成六道光](assets/prism6.png)

# Prism6 · 六棱镜｜跨学科六步科研法

**把一个感兴趣的方向，变成一个值得研究、知道怎么验证、也知道何时该放弃的科学问题。**

A six-step research skill for Codex. Trace the evidence, compare competing explanations, and design a test that could change your mind.

[快速安装](#install) · [调用示例](#usage) · [自动运行](#auto) · [恢复与报告](#resume) · [六步合格标准](#steps) · [100 倍目标](#goal) · [完整案例](docs/example.md)

> 一群学生用 AI 提示练习，熟题平均高了 10 分。能说他们真正学会了吗？

听起来有用。可如果学生只是照着提示选对了公式，隔一周撤掉提示、换一道陌生题，他们还能独立解释为什么这样算吗？

Prism6 会把这两种解释并排列出来，追问什么观察能区分它们。你会得到一份具体的验证计划，也能看清现有资料最多支持哪一句话。[看看这个虚构课堂的六步推演 →](docs/example.md)

正式研究默认**一步一审**。也可以选**自动化模式**，由你先确认选文和对照，再由 Codex 连续完成第 2–6 步，逐步自审、修订，交付一份能回查证据的运行报告。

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
## 选一种方式开始

### 先试一个想法

```text
$prism6 请做一次六步桌面推演，不联网、不建档。学生用 AI 提示练习后熟题均分高了 10 分。
能说他们学会了迁移吗？给出两种竞争解释、一个反例和最便宜的区分办法。
```

推演只用已给材料。未知事实会标为待查，推演结果不能当成正式研究结论。

### 逐步审核，先做第一步

```text
$prism6 我想研究机器人在仓库布局改变后如何从导航失败中恢复。
请将课题目录命名为 nav_recovery。先做第 1 步，追溯问题起源，
纳入简单有效的对照、主流方案和前沿工作，专门查找失败案例。
把核验过的文献、全文缺口和对照选择交给我审核，先停在这里。
```

新项目保存在当前工作区的 `prism6_projects/<课题名>/`，各步报告、证据和审核记录随项目保留。逐步模式下，审核后可以指定下一步。

```text
$prism6 我已审核并同意 prism6_projects/nav_recovery/ 当前的第 1 步材料。
请继续第 2 步，完成后交我审核。
```

<a id="auto"></a>
### 自动运行，第 1 步确认后连续做到第 6 步

把研究问题和课题名换成自己的，发给 Codex。

```text
$prism6 请用自动化模式研究机器人在仓库布局改变后如何从导航失败中恢复。
课题名 nav_recovery。第 1 步请把关键文献、三档对照、最强反证和缺口交我确认。
我确认后，自动执行第 2–6 步。每步核验、自审，不合格就查因重做。
第 5 步按 100 倍优化目标比较主备方案，第 6 步独立复核后定案或否决。
请交付运行报告和各步材料链接。
```

**看到第 1 步报告后**，重点看选文有没有遗漏关键反例、比较对象是否公平。需要调整就直接指出。认可当前版本后，再发送下面这句。

```text
$prism6 我确认 prism6_projects/nav_recovery/ 当前版本的第 1 步选文、范围和对照。
请按自动化模式继续第 2–6 步。
```

启动自动化本身不算批准。已明确确认过同一版本的课题可直接承接。之后无需逐步回复“继续”。自动运行依赖当前 Codex 会话，关闭会话后不会在后台自行推进。

<a id="resume"></a>
## 中断后怎样恢复，报告在哪里看？

回到同一工作区，指定原课题目录。下面的指令适用于会话中断或暂停原因已经解除的情况。

```text
$prism6 请恢复 prism6_projects/nav_recovery/ 的自动化任务。
先核对已有材料和上次确认记录，从最早需要处理的一步继续。
复用仍然有效的成果，保留历次审核记录。完成或再次暂停时给我运行报告链接。
```

| 遇到的情况 | Prism6 如何处理 |
| --- | --- |
| 某步核验或自审未通过 | 查明原因，补查原文、修正推导或更换对照，重新核验和自审。可修复的问题在本步解决后再推进。 |
| 上游材料变化 | 从发生变化的步骤重新核验，重审后续结论。只有第 1 步批准失效时才重新请你确认选文和对照。 |
| 第 6 步发现方案只是拼凑 | 退回第 5 步重新推导，再由独立审查者复核。 |
| 缺少必要授权、必需材料或独立审查，且暂无可行替代 | 暂停并交付部分报告，写明已尝试的办法、具体缺口和恢复条件。未完成步骤保留未通过状态。 |

**运行报告随进度更新。** 完成或暂停时，Codex 会给出可打开的报告链接。也可以从课题目录打开 `auto_run_report.md`，本例路径为 `prism6_projects/nav_recovery/auto_run_report.md`。

- 先看总表，了解当前步骤、审核轮次和各步决定。
- 点进已完成步骤的主报告和核验回执，按标注的行号回查证据、最强反证和独立审查意见。
- 如果某步重做过，在末尾的逐轮记录里查失败原因和修订经过。[查看自动运行规程](skills/prism6/references/automation.md)

<a id="steps"></a>
## 六步分别怎样才算合格？

每步都要核对报告、引文和证据位置。自动模式还要逐条说明判断依据，不能只凭材料齐全就进入下一步。点击步骤可查看完整细则。

| 步骤 | 交付成果 | 合格标准 |
| --- | --- | --- |
| [01　追溯问题](skills/prism6/references/step1_2_landscape_baselines_and_review.md#step1) | 问题演化史、验真库、三档对照表 | 关键转折有原始出处，重点全文可查。简单而有竞争力的对照、主流方法和前沿方案比较公平，列清缺口并获你确认。 |
| [02　重建知识](skills/prism6/references/step1_2_landscape_baselines_and_review.md#step2) | [逐篇证据卡](skills/prism6/templates/lossless_paper_card_template.md)、中文综述 | 每篇重点全文有对应卡片，数据和限制能定位到原文。用统一定义还原至少两项代表工作，解释分歧，区分原作结论和新假设。 |
| [03　找准问题](skills/prism6/references/step3_4_deadlock_and_law_taxonomy.md#step3) | 已解边界、关键问题与反例 | 说明缺口为何重要。检验指标达标时真实目标是否仍会落空，列出最强竞争解释和撤回判断的条件。 |
| [04　比较解释](skills/prism6/references/step3_4_deadlock_and_law_taxonomy.md#step4) | 方法关系表、解释及适用边界 | 对照至少两条路线的机制、效果、代价和失效条件，指出不可比之处。用新情形下的预测或反例检验解释，回看第 3 步判断。 |
| [05　预选方案](skills/prism6/references/step5_6_dimensional_leap_and_veto.md#step5) | 主备方案比较、后续问题 | 一个核心机制能推出独有预测。将主案和 1–2 个不同备选逐一对照百倍目标，给出预选或否决依据，说明方法失效后还留下什么。 |
| [06　复核定案](skills/prism6/references/step5_6_dimensional_leap_and_veto.md#step6) | 独立审查、立项判断、最小验证计划 | 独立检查去掉核心环节的影响，跨术语查重，按学科复核证据和百倍目标。列出公平对照、反证、可靠性与推广边界，预设继续、修订和停止条件。 |

**材料核验下限。** 第 1 步按[文献范围](#evidence)核验。第 2 步每张证据卡至少 1,200 个中文字符。第 2–6 步主报告依次至少 18,000、2,500、3,500、3,000、4,000 个中文字符。每项研究判断仍须满足表中的证据要求。

最后分别判断**科学问题还值不值得追、核心解释有没有证据、当前方法是否值得继续投入**。即使方法失败，也可能留下有用的边界或反例。

<a id="goal"></a>
## 100 倍优化目标怎样影响选题？

**第 5 步预选。** 先选与真实目标直接相关的指标，守住质量、资源和风险约束。与最强可比基线相比，效益要达到至少 100 倍，或成本降至原来的 1/100 及以下。每个候选都要说明瓶颈、推导依据和验证代价。只预选有可信路径的方案，缺证据就补查或重构，明确做不到就否决。

**第 6 步定案。** 独立审查者沿用相同基线和约束复算，检查有没有漏算全程成本。只有复核后仍可信的目标才能立项。**报告合格、决定立项、实际达标是三项独立判断。** 目标或估算不能当成结果，声称达标需要同条件实测或严格证明。

例如，假设学生独立迁移的达标率已有 20%，即便人人达标也只有基线的 5 倍。可以否决百倍方案，保留“提示时机是否影响迁移”的问题。历史个案解释等缺少合理倍数尺度的研究，要说明原因，改用可区分解释的材料和反例，不硬凑数字。[查看课堂推演](docs/example.md)

### 换个学科，怎么选证据？

| 研究场景 | 容易过早下的结论 | 下一项有区分力的证据 |
| --- | --- | --- |
| 理论研究 | 几个例子都成立，所以命题普遍成立 | 写明前提，寻找边界反例或给出一般证明 |
| AI 与工程 | 新系统成功率高，所以核心机制有效 | 固定信息权限和计算预算，替换核心环节并测试陌生环境 |
| 教育与管理 | 参加培训的人表现更好，所以培训有效 | 核对起点和选择差异，检查延迟表现与竞争解释 |
| 质性与历史研究 | 多份材料提到同一原因，解释就成立 | 追查材料是否来自同一源头，寻找相反个案并复核语境 |

<a id="evidence"></a>
## 证据标准与使用边界

- **文献规模可按课题明确约定。** 正式流程默认核实最近三个自然年内至少 100 篇相关文献，精读 18–20 篇重点全文，其中近期文献占比至少 80%，至少 2 篇提供反例、失败证据或公平评测。早期经典另列。小领域或限定材料集可明确指定数量与理由，报告会披露调整和缺口。
- **题录、全文和结论分开核对。** 找得到论文，不代表已读到全文。读到全文后，关键论断仍需定位到页、节、图表或原始材料。缺件会保留为待核项。
- **研究者保留决定权。** 自动自审不会替你批准外部实验、付费、对外发送或发表。第 6 步的独立审查须由主笔以外的审查者完成。[查看分工与断点恢复](skills/prism6/references/orchestration_anti_degradation.md)
- **保护研究材料。** 联网检索会向外部服务发送检索词、题名或文献标识。敏感项目先脱敏，或仅使用有权处理的本地材料。请勿提交未公开数据、受限全文或个人信息。

## 工具与自检

| 工具 | 用途与依赖 |
| --- | --- |
| [search_and_verify.py](skills/prism6/scripts/search_and_verify.py) | 从 Crossref、arXiv、DBLP 获取线索并核对题录。其他学科可补充专业数据库、馆藏和档案记录。 |
| [fetch_fulltext.py](skills/prism6/scripts/fetch_fulltext.py) | 提取本地 PDF 或获取 arXiv 全文。解析 PDF 需要 Poppler 的 `pdftotext`，恢复 HTML 公式建议安装 `lxml`。 |
| [step_evidence_auditor.py](skills/prism6/scripts/step_evidence_auditor.py) | 按步骤核对材料与引文，输出带问题清单的 JSON 回执。 |
| [auto_run.py](skills/prism6/scripts/auto_run.py) | 由 Codex 调用，管理自动运行进度、核验和报告。单独运行脚本不会执行研究。 |

在仓库根目录运行离线测试。测试使用临时目录和合成数据，无需访问文献库。

```sh
python3 -B -m unittest discover -s tests -v
```

已有正式项目时，可手动复核某一步。将下面的路径换成实际课题目录，步号可选 1–6。

```sh
python3 skills/prism6/scripts/step_evidence_auditor.py \
  --work-dir ./prism6_projects/nav_recovery --step 1
```

打开课题目录里的 `audits/step1_audit_receipt.json` 查看材料核验结果和待修问题。自动化任务可直接在运行报告里查看相应链接。

---

[Skill 入口](skills/prism6/SKILL.md) · [MIT License](LICENSE) · [项目主图](assets/prism6.png) · [主图生成提示词](assets/cover-prompt.txt)
