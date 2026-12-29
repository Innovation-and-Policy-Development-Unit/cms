import { useNavigate } from '@tanstack/react-router'
import { useQuery } from '@tanstack/react-query'
import { casesAPI } from '@/api/ccms'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from '@/components/ui/table'

import { familyLabel } from '@/lib/case-labels'
import { formatVatu, sumVatu } from '@/lib/currency'
import { TableEmptyState } from '@/components/ui/empty-state'
import { Gavel } from 'lucide-react'

export default function LitigationCostsPage() {
  const navigate = useNavigate()

  const { data, isLoading } = useQuery({
    queryKey: ['cases-litigation'],
    queryFn: () => casesAPI.list({ status: 'closed', page_size: 500 }).then((r) => r.data),
  })

  const cases: Record<string, unknown>[] = data?.results ?? data ?? []

  type Litigation = { count?: number; estimated_cost?: string | null; actual_cost?: string | null }
  const lit = (c: Record<string, unknown>): Litigation => (c.litigation as Litigation) ?? {}

  const withLitigation = cases.filter((c) => (lit(c).count ?? 0) > 0)
  const totalEstimated = sumVatu(cases.map((c) => lit(c).estimated_cost))
  const totalActual    = sumVatu(cases.map((c) => lit(c).actual_cost))
  // The two totals cover different cases whenever a cost is missing, so each
  // figure says how many it is drawn from. Side by side without that, VT
  // 630,000 estimated against VT 612,500 actual reads as an underspend when
  // one of the two matters has simply never had its actual cost entered.
  const withEstimate = cases.filter((c) => lit(c).estimated_cost != null).length
  const withActual   = cases.filter((c) => lit(c).actual_cost != null).length
  const withBoth     = cases.filter((c) => lit(c).estimated_cost != null && lit(c).actual_cost != null).length
  // Only meaningful where both are known, so cases missing either are left out
  // rather than silently counted as nil overspend.
  const variance = cases.reduce<number | null>((acc, c) => {
    const { estimated_cost: est, actual_cost: act } = lit(c)
    if (est == null || act == null) return acc
    return (acc ?? 0) + (Number(act) - Number(est))
  }, null)

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Litigation & Costs</h1>
        <p className="text-sm text-muted-foreground">Closed cases with associated legal proceedings and cost tracking</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: 'Closed Cases',
            value: cases.length,
            caption: `${withLitigation.length} with legal proceedings`,
          },
          {
            label: 'Estimated Cost',
            value: formatVatu(totalEstimated),
            caption: `Estimated for ${withEstimate} of ${withLitigation.length} with proceedings`,
          },
          {
            label: 'Actual Cost',
            value: formatVatu(totalActual),
            caption: `Recorded for ${withActual} of ${withLitigation.length} with proceedings`,
          },
          {
            label: 'Variance',
            value: variance === null
              ? '—'
              : `${variance > 0 ? '+' : variance < 0 ? '−' : ''}${formatVatu(Math.abs(variance))}`,
            caption: variance === null
              ? 'No case records both figures'
              : `${variance > 0 ? 'Over' : variance < 0 ? 'Under' : 'On'} estimate · ${withBoth} `
                + `${withBoth === 1 ? 'case records' : 'cases record'} both`,
          },
        ].map(({ label, value, caption }) => (
          <Card key={label}>
            <CardHeader className="pb-1">
              <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wide">{label}</CardTitle>
            </CardHeader>
            <CardContent>
              {isLoading ? <Skeleton className="h-8 w-24" /> : (
                <>
                  <p className="text-3xl font-bold tabular-nums">{value}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{caption}</p>
                </>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-semibold">Closed Cases</CardTitle>
        </CardHeader>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Reference</TableHead>
                <TableHead>Subject</TableHead>
                <TableHead>Ministry</TableHead>
                <TableHead>Case Type</TableHead>
                <TableHead>Decision</TableHead>
                <TableHead>Litigation</TableHead>
                <TableHead className="text-right">Estimated</TableHead>
                <TableHead className="text-right">Actual</TableHead>
                <TableHead>Date Received</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    {Array.from({ length: 9 }).map((_, j) => (
                      <TableCell key={j}><Skeleton className="h-4 w-full" /></TableCell>
                    ))}
                  </TableRow>
                ))
              ) : cases.length === 0 ? (
                <TableEmptyState
                  colSpan={9}
                  icon={Gavel}
                  title="No closed cases yet"
                  description="Litigation cost tracking appears once cases are closed."
                >
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => navigate({ to: '/cases', search: { status: 'closed' } })}
                  >
                    View closed cases
                  </Button>
                </TableEmptyState>
              ) : (
                cases.map((c) => {
                  const { count = 0, estimated_cost: est, actual_cost: act } = lit(c)
                  const hasLitigation = count > 0
                  return (
                    <TableRow
                      key={c.id as number}
                      className="cursor-pointer"
                      onClick={() => navigate({ to: '/cases/$id', params: { id: String(c.id) } })}
                    >
                      <TableCell className="font-mono text-sm font-medium text-primary">
                        {c.reference_number as string}
                      </TableCell>
                      <TableCell className="font-medium">{c.subject_name as string}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">{(c.subject_ministry as string) || '—'}</TableCell>
                      <TableCell>
                        <Badge variant="outline" className="text-xs">
                          {familyLabel(c.case_family as string, 'short')}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {(c.decision_outcome as string) || '—'}
                      </TableCell>
                      <TableCell>
                        <Badge variant={hasLitigation ? 'destructive' : 'secondary'}>
                          {hasLitigation ? (count === 1 ? '1 matter' : `${count} matters`) : 'None'}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right text-xs tabular-nums">{formatVatu(est)}</TableCell>
                      <TableCell
                        className={`text-right text-xs tabular-nums ${
                          est != null && act != null && Number(act) > Number(est) ? 'font-semibold text-destructive' : ''
                        }`}
                      >
                        {formatVatu(act)}
                      </TableCell>
                      <TableCell className="text-xs">{c.date_received as string}</TableCell>
                    </TableRow>
                  )
                })
              )}
            </TableBody>
            {!isLoading && cases.length > 0 && (
              <TableFooter>
                <TableRow>
                  <TableCell colSpan={5} className="text-xs font-medium">
                    Total across {cases.length} closed {cases.length === 1 ? 'case' : 'cases'}
                  </TableCell>
                  <TableCell className="text-right text-xs font-semibold tabular-nums">
                    {formatVatu(totalEstimated)}
                  </TableCell>
                  <TableCell className="text-right text-xs font-semibold tabular-nums">
                    {formatVatu(totalActual)}
                  </TableCell>
                  <TableCell />
                </TableRow>
              </TableFooter>
            )}
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}
