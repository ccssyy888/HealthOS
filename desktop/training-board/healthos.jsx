import { run } from 'uebersicht';
import { initialState, updateState } from './lib/state.js';

export { initialState, updateState };
export const refreshFrequency = false;

// Set these two paths before installing the widget in Übersicht.
const projectDirectory = '/absolute/path/to/HealthOS';
const pythonExecutable = '/absolute/path/to/python3';

// Use a fixed date to preview the synthetic week. Remove the flag for daily use.
const workoutsFile = projectDirectory + '/demo/data/workouts.jsonl';
const previewDate = '2026-02-08';
const shellQuote = value => "'" + value.replace(/'/g, "'\\''") + "'";
const readTrainingBoard = [
  shellQuote(pythonExecutable), '-B', shellQuote(projectDirectory + '/scripts/training_board.py'),
  '--workouts', shellQuote(workoutsFile),
  ...(previewDate ? ['--as-of', shellQuote(previewDate)] : []),
].join(' ');

const beijingOffsetMs = 8 * 60 * 60 * 1000;

export async function command() {
  const beijingTime = new Date(Date.now() + beijingOffsetMs);
  const nextMidnight = beijingTime.setUTCHours(24, 0, 0, 0) - beijingOffsetMs;

  try {
    return await run(readTrainingBoard);
  } finally {
    // Übersicht reads the next delay after the command settles.
    this.refreshFrequency = Math.max(1, nextMidnight - Date.now());
  }
}

export const className = `
  position: absolute;
  top: var(--widget-top, 24px);
  left: clamp(var(--widget-edge, 24px), var(--widget-left, 214px), calc(100% - var(--widget-width, 380px) - var(--widget-edge, 24px)));
  width: var(--widget-width, 380px);
  max-width: calc(100% - var(--widget-edge, 24px) * 2);
  pointer-events: none;
  opacity: 1;
  user-select: none;
`;

const stylesheet = '/healthos/base.css';

const partKeys = { '胸': 'chest', '背': 'back', '腿': 'legs', '肩': 'shoulders',
  '臂': 'arms', '腹': 'core', '臀': 'glutes', '肩颈': 'neck', '有氧': 'cardio' };
const partClass = label => 'part-' + (partKeys[label] || 'other');
const labels = values => values.map(label => <span className={'part-label ' + partClass(label)} key={label}>
  {label}
</span>);

export function render({ summary, warning }) {
  if (!summary) return <section className="board healthos-board" aria-label="HealthOS 训练周历">
    <link rel="stylesheet" href={stylesheet} />
    <p className="empty" role="status">{warning || '正在读取训练记录…'}</p>
  </section>;
  const recordedDays = summary.calendar.filter(day => day.state === 'trained');
  const lastDate = summary.latest_training_date;
  // ISO date keys already represent Asia/Shanghai calendar days, not precise elapsed hours.
  const daysAgo = summary.latest_training_days_ago !== undefined ? summary.latest_training_days_ago
    : (lastDate ? Math.round((Date.parse(summary.as_of + 'T00:00:00Z') - Date.parse(lastDate + 'T00:00:00Z')) / 86400000) : null);
  const hasLast = lastDate && Number.isFinite(daysAgo) && daysAgo >= 0;
  const lastParts = summary.latest_training_labels || (recordedDays.length ? recordedDays[recordedDays.length - 1].labels : []);
  const displayDate = lastDate ? (lastDate.slice(0, 4) === summary.as_of.slice(0, 4)
    ? Number(lastDate.slice(5, 7)) + '月' + Number(lastDate.slice(8, 10)) + '日'
    : lastDate.replace(/-/g, '/')) : '';
  return <section className="board healthos-board" data-read-at={summary.read_at}
    aria-label={'训练间隔与七天日历，读取于 ' + summary.read_at.slice(11, 19)}>
    <link rel="stylesheet" href={stylesheet} />
    <div className="recency" aria-label={hasLast ? '距上次记录的训练 ' + daysAgo + ' 天' : '暂无有日期的训练记录'}>
      {hasLast ? [
        <div key="elapsed" className="recency-figure">
          <div className="recency-value"><span data-digits={String(daysAgo).length} className={'recency-number' + (daysAgo >= 100 ? ' long' : '')}>{daysAgo}</span>
            <span className="recency-unit">天</span></div>
          <div className="recency-title">距上次训练记录</div>
        </div>,
        <div key="last" className="last-session">
          <div className="last-date"><span className="last-caption">上次</span><time dateTime={lastDate}>{displayDate}</time></div>
          <div className="last-parts">{labels(lastParts)}</div>
          <div className="recency-prompt">{daysAgo === 0 ? '今天已记录训练' : '今天留点时间，动起来'}</div>
        </div>
      ] : <div className="recency-empty">暂无有日期的训练记录</div>}
    </div>
    <div className="calendar" role="list" aria-label="最近七天实际训练，未报表示没有收到记录">
      {summary.calendar.map(day => <div
        className={'day ' + day.state + ' ' + partClass(day.labels[0]) + (day.today ? ' today' : '')}
        role="listitem" key={day.date}
        aria-label={day.date + '，' + day.labels.join('、') + (day.sessions ? '，' + day.sessions + '场' : '')}>
        <div className="weekday">{day.weekday}</div>
        <div className="day-body">
          <div className="date">{day.label}</div>
          <div className="labels">{day.state === 'trained' ? labels(day.labels)
            : <span className="quiet">{day.state === 'rest' ? '休息' : '未报'}</span>}</div>
          {day.sessions > 1 && <span className="multiple">{day.sessions}场</span>}
        </div>
      </div>)}
    </div>
    {warning && <div className="warning" role="status">刷新暂不可用，显示上次成功读取的记录。</div>}
  </section>;
}
