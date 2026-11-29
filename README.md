# HealthOS

**聊天记健康，打开桌面看训练。**

HealthOS 把 Codex 的日常对话、本地健康档案和 macOS 训练周历连起来。你可以零散汇报训练、体重、饮食、睡眠或身体反馈，下次对话直接从最新状态接着聊。

![HealthOS 周历位于 macOS 模拟桌面左上方，菜单栏和 Dock 展示桌面环境。](docs/images/desktop-context.jpg)

*桌面示意由真实周历组件与虚构记录渲染。Übersicht 将周历放在 macOS 桌面左上区域。*

## 聊天记录与跨对话接续

比如说一句「今天练背 38 分钟，午饭吃了番茄豆腐和米饭」。Agent 在当次对话保存日记，把训练和午餐写进各自的 JSONL 文件，再刷新最新记录。打开新对话时，Agent 先读用户档案和当前状态，再按问题回查对应日期的记录。完整样例见 [2 月 7 日日记](demo/journal/2026-02/2026-02-07.md) 和 [当前状态](demo/CURRENT_STATE.md)。

![当日日记保留用户汇报和计划，训练 JSONL 保存实际训练，下次对话从当前状态读取最新训练与午餐。](docs/images/archive-continuity.jpg)

日记保留计划、补报与更正的经过。统计只读取有效记录，更正后同一场训练仍算一次。只读校验器会检查日期、单位、来源段落、更正链和最新记录引用。[记录格式](data/README.md) · [工作流程图](docs/images/workflow.jpg)

## 桌面训练周历

周历作为 Übersicht 的只读组件留在桌面上，显示距上次训练记录的天数和最近七天的情况，支持深浅外观。样例中 2 月 5 日有腿部训练和快走两场，2 月 4 日明确休息，其余缺少汇报的日期显示「未报」。

<p>
  <img src="docs/images/training-board-light.jpg" width="408" alt="浅色训练周历。距上次训练记录 1 天，2 月 5 日有两场训练，2 月 4 日明确休息。" />
  <img src="docs/images/training-board-dark.jpg" width="408" alt="深色训练周历。距上次训练记录 1 天，七天记录按训练、休息和未报区分。" />
</p>

## 运行示例

仓库中的健康记录和图片使用虚构样例。两个脚本仅依赖 Python 3.9 或更新版本的标准库。在仓库根目录运行：

```sh
python3 -B scripts/check_records.py --root demo --as-of 2026-02-08
python3 -B scripts/training_board.py --workouts demo/data/workouts.jsonl --as-of 2026-02-08
```

第一条检查示例档案，第二条输出周历使用的 JSON。对话工作方式和日常指导规则见 [AGENTS.md](AGENTS.md) 与 [COACHING_RULES.md](COACHING_RULES.md)。

要在 macOS 体验组件，先修改 `desktop/training-board/healthos.jsx` 顶部的项目和 Python 路径，将整个 `desktop/training-board/` 作为 `healthos` 文件夹放入 `~/Library/Application Support/Übersicht/widgets/`。日常使用时可把数据路径指向自己的本地训练记录，并把 `previewDate` 设为 `null`，组件会按上海时区在每天零点更新。[Übersicht](https://tracesof.net/uebersicht/)

### 测试

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
node tests/test_training_board_state.mjs
```
