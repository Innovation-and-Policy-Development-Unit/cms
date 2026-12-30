/**
 * Vatu amounts, written the way OPSC writes them: "VT 1,250,000".
 *
 * Vatu has no minor unit, so the two decimal places the database stores are
 * rounded away for display. Costs arrive from the API as strings to keep the
 * precision DecimalField gives them, so this accepts strings as well.
 */
export function formatVatu(value: string | number | null | undefined): string {
  // Nothing recorded is not the same as zero: an unknown cost reads as a dash,
  // a recorded cost of nothing reads as VT 0.
  if (value === null || value === undefined || value === '') return '—'
  const amount = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(amount)) return '—'
  return `VT ${Math.round(amount).toLocaleString('en-GB')}`
}

/** Sum of cost strings from several cases; null when none recorded a cost. */
export function sumVatu(values: (string | number | null | undefined)[]): number | null {
  const amounts = values
    .filter((v) => v !== null && v !== undefined && v !== '')
    .map((v) => (typeof v === 'number' ? v : Number(v)))
    .filter((n) => Number.isFinite(n))
  return amounts.length > 0 ? amounts.reduce((a, b) => a + b, 0) : null
}
