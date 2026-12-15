import { useQuery } from '@tanstack/react-query'

/**
 * PaySplit — app shell scaffold.
 * Full UI (landing, auth, dashboard, split rules…) is built to match the Figma;
 * this verifies the stack end to end: React 19 + Tailwind 4 + TanStack Query → FastAPI.
 */
export default function App() {
  const health = useQuery({
    queryKey: ['health'],
    queryFn: async () => {
      const res = await fetch('/api/health')
      if (!res.ok) throw new Error('API unreachable')
      return (await res.json()) as { status: string; service: string }
    },
    retry: 1,
  })

  return (
    <div className="min-h-screen bg-neutral-950 text-white">
      <header className="flex items-center justify-between px-8 py-5 border-b border-white/10">
        <span className="font-semibold tracking-tight">PaySplit</span>
        <span
          data-testid="api-status"
          className={`text-sm px-3 py-1 rounded-full ${
            health.isSuccess
              ? 'bg-emerald-500/15 text-emerald-400'
              : health.isError
                ? 'bg-red-500/15 text-red-400'
                : 'bg-white/10 text-white/60'
          }`}
        >
          API {health.isPending ? 'checking…' : health.isSuccess ? 'connected' : 'offline'}
        </span>
      </header>
      <main className="px-8 py-16 max-w-3xl">
        <h1 className="text-4xl font-bold tracking-tight">
          We automate salary partitions that ignite financial clarity.
        </h1>
        <p className="mt-4 text-white/60">
          Scaffold ready — building the full product (auth, KYC, wallets, split rules,
          ledger) against the Figma designs.
        </p>
      </main>
    </div>
  )
}
