import { getScoreStyle } from '../utils/format.js';

// `earned` and `maxPoints` are the points behind the percentage. Analyses saved before they existed do not have them.
export default function ScoreBar({ label, value, detail, earned, maxPoints }) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between">
        <span className="text-sm font-semibold">{label}</span>
        <span className={`text-sm font-bold tabular-nums ${getScoreStyle(value).text}`}>{value}%</span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-line"
        role="progressbar"
        aria-label={label}
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className={`h-full rounded-full ${getScoreStyle(value).bar}`} style={{ width: `${value}%` }} />
      </div>
      <p className="mt-1 text-xs text-muted">
        {earned !== undefined && maxPoints !== undefined && (
          <span className="font-medium tabular-nums text-ink">{Number(earned).toFixed(1)} of {maxPoints} points. </span>
        )}
        {detail}
      </p>
    </div>
  );
}
