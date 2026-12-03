import type { ReactNode, SVGProps } from "react";

/** PRO-cure mark: a shield with a 24-tick verification ring and a "P". */
export function Logo({ size = 44, className = "" }: { size?: number; className?: string }) {
  const ticks = Array.from({ length: 24 }, (_, i) => i * 15);
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="pc-shield" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2d5ee0" />
          <stop offset="1" stopColor="#0b1d4d" />
        </linearGradient>
      </defs>
      <path d="M24 2 43 9v14c0 11.5-8 19.6-19 23C13 42.6 5 34.5 5 23V9l19-7Z" fill="url(#pc-shield)" />
      <path d="M24 2 43 9v14c0 11.5-8 19.6-19 23C13 42.6 5 34.5 5 23V9l19-7Z" fill="none" stroke="#22d3ee" strokeOpacity=".55" strokeWidth="1" />
      <g transform="translate(24 24)" stroke="#67e8f9" strokeOpacity=".7" strokeWidth="1">
        {ticks.map((a) => (
          <line key={a} x1="0" y1="-13.5" x2="0" y2={a % 45 === 0 ? -11 : -12.2} transform={`rotate(${a})`} />
        ))}
      </g>
      <text x="24" y="29.5" textAnchor="middle" fontSize="16" fontWeight="800" fill="#fff" fontFamily="var(--font-grotesk), sans-serif">
        P
      </text>
      <path d="M17 38h14" stroke="#ff9933" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

type IconName =
  | "ban" | "id" | "receipt" | "factory" | "flag" | "rocket" | "users" | "doc"
  | "network" | "shield" | "search" | "bell" | "sun" | "moon" | "ticket" | "arrow" | "chain" | "spark" | "menu" | "globe" | "help";

const PATHS: Record<IconName, ReactNode> = {
  ban: <><circle cx="12" cy="12" r="9" /><path d="m5.6 5.6 12.8 12.8" /></>,
  id: <><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="9" cy="11" r="2" /><path d="M6 16c.7-1.5 1.8-2 3-2s2.3.5 3 2M14 10h4M14 13h3" /></>,
  receipt: <><path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z" /><path d="M9 8h6M9 12h6M9 16h3" /></>,
  factory: <><path d="M3 21V10l6 4V10l6 4V6h6v15H3Z" /><path d="M7 17h2M12 17h2M17 17h2" /></>,
  flag: <><path d="M5 21V4" /><path d="M5 4h12l-2 4 2 4H5" /></>,
  rocket: <><path d="M12 15c-2-2-3-5-2-9 3-2 6-3 9-3 0 3-1 6-3 9-1 1-3 2-4 3Z" /><path d="M10 14 6 13l3-4M10 14l1 4 4-3M6 18l-2 2" /><circle cx="15" cy="8" r="1.4" /></>,
  users: <><circle cx="9" cy="8" r="3" /><path d="M3 20c.8-3.5 3.2-5 6-5s5.2 1.5 6 5" /><circle cx="17" cy="9" r="2.4" /><path d="M16 15c2.5 0 4.3 1.3 5 4" /></>,
  doc: <><path d="M6 3h8l4 4v14H6V3Z" /><path d="M14 3v4h4" /><path d="m9 14 2 2 4-4" /></>,
  network: <><circle cx="5" cy="6" r="2" /><circle cx="19" cy="6" r="2" /><circle cx="12" cy="18" r="2" /><circle cx="12" cy="10" r="1.6" /><path d="m6.6 7.2 4 2M17.4 7.2l-4 2M12 11.6V16" /></>,
  shield: <><path d="M12 3 20 6v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3Z" /><path d="m8.5 12 2.5 2.5 4.5-5" /></>,
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4.5 4.5" /></>,
  bell: <><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15L6 16Z" /><path d="M10 20a2 2 0 0 0 4 0" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z" />,
  ticket: <><path d="M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3v4Z" transform="translate(0 2)" /><path d="M14 6v12" strokeDasharray="2 2" /></>,
  arrow: <path d="M5 12h14M13 6l6 6-6 6" />,
  chain: <><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" /><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" /></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9Z" /></>,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5V14M12 17h.01" /></>,
  spark: <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" />,
};

export function Icon({ name, size = 20, ...rest }: { name: IconName; size?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {PATHS[name]}
    </svg>
  );
}

export type { IconName };
