const BULLETS = [
  'Reservas y agenda en tiempo real',
  'Clientes, equipo y permisos',
  'Cobros y facturación claros',
];

export function LoginBrandPanel() {
  return (
    <aside className="login-brand-panel relative hidden overflow-hidden p-12 lg:flex lg:flex-col lg:justify-between">
      <div>
        <p className="text-[10px] font-bold uppercase tracking-[0.28em] text-white/70">AGENDA</p>
        <h2 className="mt-6 max-w-md text-4xl font-extrabold leading-tight tracking-tight text-white">
          Tu agenda, en orden.
        </h2>
        <p className="mt-4 max-w-sm text-sm leading-relaxed text-white/70">
          Reservas, clientes, equipo y cobros en un solo lugar.
        </p>
        <ul className="mt-8 space-y-3">
          {BULLETS.map((item) => (
            <li key={item} className="flex items-center gap-3 text-sm text-white/85">
              <svg
                viewBox="0 0 20 20"
                aria-hidden="true"
                className="h-4 w-4 shrink-0 fill-none stroke-current"
              >
                <path
                  d="M4 10.5 8 14l8-8"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              {item}
            </li>
          ))}
        </ul>
      </div>
      <div
        aria-hidden="true"
        className="mt-12 max-w-sm rounded-card border border-white/10 bg-white/5 p-4 backdrop-blur"
      >
        <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-white/50">Hoy</p>
        <div className="mt-2 flex items-center justify-between gap-3">
          <div>
            <p className="text-sm font-bold text-white">10:30 · Ana Pérez</p>
            <p className="text-xs text-white/60">Corte de pelo · Confirmada</p>
          </div>
          <span className="rounded-full bg-emerald-400/15 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wide text-emerald-300">
            Lista
          </span>
        </div>
      </div>
      <p className="mt-8 text-[11px] font-medium text-white/50">Acceso seguro · Datos protegidos</p>
    </aside>
  );
}
