# 记录格式与事实口径

使用 UTF-8 JSONL：每行一个 JSON 对象，无数组外壳。未知数值用 `null`，未报告不写零；保持同类数值的单位一致。文件由 Agent 维护，用户无需填表。

## 所有 JSONL 记录共有字段

- `id`：唯一记录 ID，如日期+类型+序号；全文件不重复。
- `event_date`：实际发生或测量的日期，`YYYY-MM-DD`；不明为 `null`，不能用导入日期代替。
- `reported_on`：用户报告或来源对话日期；`recorded_on`：此次写入日期。
- `source`：本地日记/来源文件的相对路径及段落标识；可附对话消息 ID、截图文件名。
- `status`：`active` 或 `void`；`supersedes`：更正/作废时被替代记录的 ID，否则为 `null`。
- `notes`：必要说明；可增加明确命名的可选字段，不要填入推测。

有效记录：排除所有被后续记录 `supersedes` 指向的旧版本，再排除 status=void 的记录。更正用完整新记录追加，沿用事件的真实日期，注明原因；更正后的新来源链接到日记更正段落。统计和当前状态都使用最新有效版本，日记保留更正经过。

## 各文件内容

| 文件 | 核心字段 |
|---|---|
| `weight.jsonl` | `weight_kg`、`original_value`、`original_unit`、`kind`（measurement / baseline_report）、`measured_at`（带时区时间或 null）、`conditions` |
| `workouts.jsonl` | `session_id`、`activity`、`completion`（completed / partial / unknown / rest）、`duration_min`、`exercises`、`feedback` |
| `nutrition.jsonl` | `meal`、`foods`、`amount_description`、`estimate`（无估算为 null；有则含范围、单位及依据）、`feedback` |
| `recovery.jsonl` | `sleep_hours`、`sleep_start`、`sleep_end`、`steps`、`fatigue`、`stress`、`device_worn`、`feedback`（只填写有报告的字段） |

训练通常一场一条，`exercises` 为动作列表，必要时保存各组 kg、次数和单侧/双侧口径；只知道“练了胸背”就记录这句话，其他字段 null 或空数组。计划保留在日记/当前状态，不写入完成文件。明确休息才填 rest。

饮食按实际一餐或一次摄入记录；还没吃的菜单是建议。营养数字标明包装标签、用户测量或估算来源。一般习惯记个人档案，不编成当天三餐。

睡眠按醒来日期归档，保留跨夜起止时间；设备定义不同时保留原始口径。步数按截图的活动日期，不按截图上传日期。疼痛等身体事件另记 `health_notes.md`，包括来源、发生日期、描述、变化及处理；建议和已执行处理分开。独立事件用二级标题，同一事件的补充或更正留在该事件下（段落或三级标题）。不要把新事件挂到上一条无关事件下，已有事件 ID 保持不变。

## 查重与合并

写入前比对来源 ID、日期/时间、活动或餐次和原始数值；同一事件的文字与截图是补充证据，不重复计数。不同事件不要仅凭同一天判重。同日两次真实测量均保留；事件是否相同不明时先保留待确认描述，不擅自累计。

## 体重统计

- 1 斤按 0.5 kg 换算，保存原单位与原值。
- `baseline_report` 或 event_date=null 不进入按日趋势。只有带日期的实际称量进入按日趋势。
- 对同日多次称重，优先使用明确同条件的晨重；无可比条件时用该日有效测量中位数并注明，原始测量不删除。
- 7 日均重使用该自然日窗口内有记录的每日代表值，说明有效天数，例如 4/7；不补零、不凭空插值，不称为七天完整数据。
- 比较相同长度、不重叠窗口；两窗口各不足 4 个有记录日时，只列观察，不据此自动调整饮食或训练。这个阈值是本项目的保守数据规则，不是医学标准。


## 训练字段的明确口径

- `completion` 只说明实际完成状态：`completed`为报告已完成，`partial`为明确中途停止/未完成，`unknown`为已知发生运动但整场结束情况未明确，`rest`为明确未训练。动作名称、组次或负荷没报全，用null/空列表及notes保留缺口，不据此标partial。统计实际运动包含前三种，rest另列。
- `training_type` 可选值为 `strength`、`cardio`、`mixed`、`rest`、`unknown`；从用户报告的实际内容确定，不用activity中是否含“力量”自动分类。历史记录缺此字段时保留未分类，不批量猜填。
- `exercise_count_scope` 可为 `primary_only`（仅主项）、`all_reported`（已报告的主项和辅助项）、`unknown`。不同范围的数量不直接比较；没有字段的历史记录必须结合说明阅读，不能直接把动作列表长度当总动作数。
- 动作列表可用 `count` 表示未逐个命名的一组动作，例如“背部3个动作”；列表并不保证穷尽全场。只在范围明确且列表完整时核对总数。
- 计时动作有不等长组时，用 `hold_sec_by_set` 保存逐组实际秒数，未知组写null；`total_hold_sec`只有总时长已知时填写，并注明是直接报告或按已报各组相加。`target_hold_sec`为目标时长，不计入实际总时长。历史 `hold_sec` 配合自由文本不能直接按sets相乘；只读工具不解析文字猜例外。
- 更正或澄清沿用原session_id、event_date、reported_on；recorded_on为本次写入日期。source指向更正说明，original_source保留原用户报告位置。仅对实际歧义追加完整新版本，不为补齐格式批量制造版本。

## 日常只读检查

在健康档案目录运行 `python3 scripts/check_records.py` 检查当前记录。在源码仓库可用 `python3 scripts/check_records.py --root demo --as-of 2026-02-08` 检查虚构样例。脚本仅使用Python标准库，不改文件，不联网；由Agent运行，用户无需额外操作。

检查JSONL格式、共有字段、ID与更正链、日期/单位、有效session去重、逐组时长、来源文件/段落及当前状态的最新记录指针。未报告的体重、睡眠、负荷属于覆盖限制，不算格式错误，不补零；历史缺少新增可选字段也不报错。脚本输出计数与错误位置，不把建议当训练，也不把分类数量当训练质量评分。

当前状态中的“最新训练／最新称重／最新摄入”各只保留一个有效记录ID，方便检查同步。体重指针只选带日期measurement，饮食指针选实际摄入并排除daily_summary；补报按event_date归档，同日真实多次事件仍保留。

## 完成写入

日记、分类记录与当前状态关联一致即可。重新读受影响文件，解析 JSONL，检查重复 ID、日期、单位与更正引用。已有文件不要整批用旧版本覆盖；多对话写入前重读最新内容，遇到冲突先合并。
