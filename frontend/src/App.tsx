export default function App() {
  return (
    <div className="flex min-h-full items-center justify-center bg-ink-950 p-6">
      <div className="w-full max-w-md rounded-2xl border border-line bg-ink-800/70 p-8 shadow-2xl backdrop-blur">
        <p className="text-xs font-semibold uppercase tracking-[0.25em] text-cyan-accent">
          Operation Shadow
        </p>
        <h1 className="mt-3 text-2xl font-semibold text-fg">Design system check</h1>
        <p className="mt-2 text-sm text-fg-muted">
          If this card is dark navy with a cyan label, Tailwind is working.
        </p>
        <button className="mt-6 rounded-lg bg-indigo-accent px-4 py-2 text-sm font-medium text-white transition hover:brightness-110">
          Primary button
        </button>
      </div>
    </div>
  )
}