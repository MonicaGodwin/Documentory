/** Formatting helpers — kobo (integer minor units) in, display out. */

export function naira(kobo: number, opts: { decimals?: boolean } = {}): string {
  const sign = kobo < 0 ? '-' : ''
  const abs = Math.abs(kobo)
  const whole = Math.floor(abs / 100)
  const frac = abs % 100
  const base = `${sign}₦${whole.toLocaleString('en-NG')}`
  return opts.decimals || frac > 0 ? `${base}.${String(frac).padStart(2, '0')}` : base
}

export function nairaPlain(kobo: number): string {
  return (kobo / 100).toLocaleString('en-NG', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

export function percent(bps: number): string {
  const v = bps / 100
  return `${Number.isInteger(v) ? v : v.toFixed(2)}%`
}

export function formatDate(iso: string | Date): string {
  const d = typeof iso === 'string' ? new Date(iso) : iso
  return d.toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string | Date): string {
  const d = typeof iso === 'string' ? new Date(iso) : iso
  return `${formatDate(d)} · ${d.toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
  })}`
}

export function greeting(): string {
  const h = new Date().getHours()
  if (h < 12) return 'Good Morning'
  if (h < 17) return 'Good Afternoon'
  return 'Good Evening'
}

export function longDate(): string {
  return new Date().toLocaleDateString('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

export function txDirectionColor(type: string, amount: number): string {
  if (type === 'salary_received' || amount > 0) return 'text-emerald-600'
  return 'text-red-600'
}
