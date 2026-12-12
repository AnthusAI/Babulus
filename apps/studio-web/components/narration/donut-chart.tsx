export interface DonutSegment {
  label: string;
  value: number;
  /** Any CSS color; the Studio's theme variables work, e.g. `hsl(var(--primary))`. */
  color: string;
  testId?: string;
}

/** The old console's donut: a ring split into segments, with the segment counts beside it. */
export function DonutChart({
  segments,
  size = 110,
  strokeWidth = 16,
  centerLabel,
  centerSublabel,
}: {
  segments: DonutSegment[];
  size?: number;
  strokeWidth?: number;
  centerLabel?: string;
  centerSublabel?: string;
}) {
  const total = segments.reduce((sum, segment) => sum + segment.value, 0);
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const center = size / 2;
  let cumulative = 0;

  return (
    <div className="flex flex-wrap items-center gap-5">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={segments.map((s) => `${s.label} ${s.value}`).join(", ")}>
          {total === 0 ? (
            <circle cx={center} cy={center} r={radius} fill="none" stroke="hsl(var(--border))" strokeWidth={strokeWidth} />
          ) : (
            segments.map((segment) => {
              const fraction = segment.value / total;
              const dash = fraction * circumference;
              const offset = -cumulative * circumference;
              cumulative += fraction;
              return (
                <circle
                  key={segment.label}
                  cx={center}
                  cy={center}
                  r={radius}
                  fill="none"
                  stroke={segment.color}
                  strokeWidth={strokeWidth}
                  strokeDasharray={`${dash} ${circumference - dash}`}
                  strokeDashoffset={offset}
                  transform={`rotate(-90 ${center} ${center})`}
                />
              );
            })
          )}
        </svg>
        {centerLabel || centerSublabel ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            {centerLabel ? <div className="text-lg font-semibold">{centerLabel}</div> : null}
            {centerSublabel ? <div className="text-[0.7rem] text-muted-foreground">{centerSublabel}</div> : null}
          </div>
        ) : null}
      </div>
      <div className="flex flex-col gap-1.5">
        {segments.map((segment) => (
          <div key={segment.label} className="flex items-center gap-2 text-sm">
            <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: segment.color }} />
            <span className="text-muted-foreground">{segment.label}:</span>
            <strong data-testid={segment.testId}>{segment.value}</strong>
          </div>
        ))}
      </div>
    </div>
  );
}
