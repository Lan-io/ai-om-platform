/**
 * The AION mark as a live instrument: the routed-port glyph with counter-rotating
 * rings and packets running in on its four leads. Transform/opacity only, so the
 * compositor runs it at the display refresh rate.
 */
export function AionCore({ size = 132 }: { size?: number }) {
  return (
    <svg className="aion-core" viewBox="-60 -60 120 120" width={size} height={size} aria-hidden>
      <g className="ac-ring ac-ring-a">
        <circle r="54" fill="none" stroke="var(--line-2)" strokeWidth="0.8" strokeDasharray="1.5 4.2" />
        <path d="M0 -54 A54 54 0 0 1 38.2 -38.2" fill="none" stroke="var(--signal)" strokeWidth="1.6" />
      </g>
      <g className="ac-ring ac-ring-b">
        <circle r="44" fill="none" stroke="var(--line-2)" strokeWidth="0.8" />
        <path d="M0 44 A44 44 0 0 1 -31.1 31.1" fill="none" stroke="var(--ink)" strokeWidth="1.2" />
        <rect x="-1.6" y="-45.6" width="3.2" height="3.2" fill="var(--ink)" />
      </g>
      <path d="M0 -36V-15M0 15V36M-36 0H-15M15 0H36" stroke="var(--ink)" strokeWidth="1.6" />
      {[0, 90, 180, 270].map((deg, i) => (
        <g key={deg} transform={`rotate(${deg})`}>
          <rect className="ac-packet" style={{ animationDelay: `${i * 0.42}s` }} x="-2" y="-38" width="4" height="4" fill="var(--signal)" />
        </g>
      ))}
      <rect x="-15" y="-15" width="30" height="30" fill="var(--panel)" stroke="var(--ink)" strokeWidth="1.6" />
      <rect className="ac-core" x="-6" y="-6" width="12" height="12" fill="var(--signal)" />
      <rect className="ac-scan" x="-15" y="-15" width="30" height="2" fill="var(--signal)" opacity="0.5" />
    </svg>
  );
}
