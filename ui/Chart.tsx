export function Chart({ pts }: { pts: number[][] }) {
  return (
    <svg className="chart" viewBox="0 0 310 105">
      <polyline
        points={pts
          .map(([x, y]) => [5 + 300 * x, 100 - y * 95].join(","))
          .join(" ")}
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
      />
      {pts.map(([x, y], j) => (
        <circle
          key={j}
          cx={5 + 300 * x}
          cy={100 - y * 95}
          r="2"
          fill="currentColor"
        />
      ))}
    </svg>
  );
}
