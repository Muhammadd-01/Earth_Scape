/** EarthScape mark: a deep-sea globe with sand continents and a sun-gold orbit. Colours follow the theme tokens. */
export function LogoMark({ className = 'h-8 w-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <radialGradient id="es-logo-ocean" cx="38%" cy="34%" r="70%">
          <stop offset="0%" stopColor="#1D6CA6" />
          <stop offset="100%" stopColor="#041A2E" />
        </radialGradient>
        <linearGradient id="es-logo-orbit" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="var(--es-primary-2)" />
          <stop offset="55%" stopColor="var(--es-primary)" />
          <stop offset="100%" stopColor="var(--es-sun-2)" />
        </linearGradient>
      </defs>
      <circle cx="32" cy="32" r="21" fill="url(#es-logo-ocean)" />
      <path d="M20 26c4-4 9-3 11 0s6 3 9 0M18 37c5-2 8 2 12 1s7-5 13-2" fill="none" stroke="#E3CFA4" strokeWidth="3" strokeLinecap="round" />
      <ellipse cx="32" cy="32" rx="9" ry="21" fill="none" stroke="rgba(245,239,227,.3)" strokeWidth="1.2" />
      <ellipse cx="32" cy="32" rx="29" ry="11" fill="none" stroke="url(#es-logo-orbit)" strokeWidth="2.6" transform="rotate(-24 32 32)" />
      <circle cx="56" cy="22" r="3.4" fill="var(--es-primary)"><animate attributeName="r" values="3;4;3" dur="2.4s" repeatCount="indefinite" /></circle>
    </svg>
  )
}

export function Logo({ collapsed = false, subtitle = 'Climate Agency' }: { collapsed?: boolean; subtitle?: string }) {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark className="h-9 w-9 shrink-0 transition-transform duration-500 group-hover:rotate-[20deg]" />
      {!collapsed && (
        <span className="min-w-0 leading-tight">
          <span className="block truncate text-[15px] font-semibold tracking-tight">Earth<span className="text-primary-2">Scape</span></span>
          <span className="block truncate text-[10px] uppercase tracking-[0.14em] text-fg-2">{subtitle}</span>
        </span>
      )}
    </span>
  )
}
