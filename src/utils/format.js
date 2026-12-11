export function formatDate(isoDate) {
  return new Date(isoDate).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function formatFileSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

// Tailwind only keeps class names it can see as full strings, so each tone is spelled out.
const SCORE_STYLES = {
  high: { text: 'text-success', bar: 'bg-success', stroke: 'stroke-success', soft: 'bg-success/10' },
  medium: { text: 'text-warning', bar: 'bg-warning', stroke: 'stroke-warning', soft: 'bg-warning/10' },
  low: { text: 'text-danger', bar: 'bg-danger', stroke: 'stroke-danger', soft: 'bg-danger/10' },
};

export function getScoreStyle(score) {
  if (score >= 80) return SCORE_STYLES.high;
  if (score >= 65) return SCORE_STYLES.medium;
  return SCORE_STYLES.low;
}
