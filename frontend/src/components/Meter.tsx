interface Props {
  label: string;
  value: number;
  /** Optional marker on the track, e.g. the persona's trust threshold. */
  threshold?: number;
  thresholdLabel?: string;
}

/** A 0-100 stat meter: label and value in text ink, one accent fill, optional threshold tick. */
export default function Meter({ label, value, threshold, thresholdLabel }: Props) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className="meter" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={clamped}>
      <span className="meter-label">{label}</span>
      <span className="meter-track">
        <span className="meter-fill" style={{ width: `${clamped}%` }} />
        {threshold !== undefined && (
          <span
            className="meter-threshold"
            style={{ left: `${threshold}%` }}
            title={thresholdLabel ?? `Threshold ${threshold}`}
          />
        )}
      </span>
      <span className="meter-value">{clamped}</span>
    </div>
  );
}
