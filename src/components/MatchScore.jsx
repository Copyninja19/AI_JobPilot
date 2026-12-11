import { useEffect, useState } from 'react';
import { getScoreStyle } from '../utils/format.js';

const RADIUS = 70;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export default function MatchScore({ score }) {
  // Start empty, then fill on mount so the ring animates once.
  const [displayedScore, setDisplayedScore] = useState(0);

  useEffect(() => {
    const frame = requestAnimationFrame(() => setDisplayedScore(score));
    return () => cancelAnimationFrame(frame);
  }, [score]);

  return (
    <div className="relative h-44 w-44 shrink-0" role="img" aria-label={`Overall match: ${score} out of 100`}>
      <svg viewBox="0 0 160 160" className="h-full w-full -rotate-90" aria-hidden="true">
        <circle cx="80" cy="80" r={RADIUS} fill="none" strokeWidth="10" className="stroke-line" />
        <circle
          cx="80"
          cy="80"
          r={RADIUS}
          fill="none"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={CIRCUMFERENCE * (1 - displayedScore / 100)}
          className={`${getScoreStyle(score).stroke} transition-[stroke-dashoffset] duration-1000 ease-out`}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-4xl font-bold tabular-nums">{score}</span>
        <span className="text-xs text-muted">out of 100</span>
      </div>
    </div>
  );
}
