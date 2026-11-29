// Keep the last successful view through transient command/JSON errors.
export const initialState = { summary: null, warning: null };

export function updateState(event, previous = initialState) {
  if (event.error) return { ...previous, warning: '暂时无法刷新，将在下次自动刷新时重试' };
  if (typeof event.output !== 'string') return previous;
  try {
    const next = JSON.parse(event.output);
    if (next.schema_version !== 1 || next.ok !== true) {
      return { ...previous, warning: next.error || '训练数据暂时不可用' };
    }
    if (!Array.isArray(next.calendar) || next.calendar.length !== 7 || !Array.isArray(next.groups)) {
      return { ...previous, warning: '训练摘要格式异常' };
    }
    return { summary: next, warning: null };
  } catch (_) {
    return { ...previous, warning: '暂时无法读取训练摘要，将在下次自动刷新时重试' };
  }
}
