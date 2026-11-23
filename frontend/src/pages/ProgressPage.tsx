import { useQuery } from '@tanstack/react-query'
import ActivityDistanceChart from '@/components/charts/ActivityDistanceChart'
import SessionsOverTimeChart from '@/components/charts/SessionsOverTimeChart'
import { EmptyState, ErrorBanner } from '@/components/StatusMessage'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { getStatsSummary, listProgress, type SeriesPoint } from '@/api/client'
import { failureMessage } from '@/api/messages'
import { queryKeys, type ProgressFilters, type StatsSummaryFilters } from '@/api/queryKeys'
import { dayEndIso, dayStartIso } from '@/sessions/display'

function calendarDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function recentRange(): { from: string; to: string } {
  const end = new Date()
  const start = new Date()
  start.setDate(end.getDate() - 56)
  return {
    from: dayStartIso(calendarDay(start)),
    to: dayEndIso(calendarDay(end)),
  }
}

function finitePoints(points: SeriesPoint[]): { period_label: string; value: number }[] {
  return points.flatMap((point) => {
    const value = Number(point.value)
    return Number.isFinite(value) ? [{ period_label: point.period_label, value }] : []
  })
}

export default function ProgressPage() {
  const range = recentRange()
  const sessionFilters: ProgressFilters = {
    metric: 'sessions',
    granularity: 'week',
    from: range.from,
    to: range.to,
    activityTypeId: null,
  }
  const summaryFilters: StatsSummaryFilters = {
    from: range.from,
    to: range.to,
  }
  const sessionsQuery = useQuery({
    queryKey: queryKeys.progress(sessionFilters),
    queryFn: () => listProgress(sessionFilters),
  })
  const summaryQuery = useQuery({
    queryKey: queryKeys.statsSummary(summaryFilters),
    queryFn: () => getStatsSummary(summaryFilters),
  })

  const sessionPoints = finitePoints(sessionsQuery.data ?? [])
  const distancePoints = (summaryQuery.data?.by_activity_type ?? []).flatMap((row) => {
    const distance = Number(row.distance_km)
    return Number.isFinite(distance)
      ? [{ activity_name: row.activity_name, distance_km: distance }]
      : []
  })
  const sessionsError = sessionsQuery.isError
    ? failureMessage(sessionsQuery.error, 'Could not load session progress.', 'You cannot view this progress.')
    : null
  const summaryError = summaryQuery.isError
    ? failureMessage(summaryQuery.error, 'Could not load distance by exercise.', 'You cannot view this progress.')
    : null

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">Progress</h1>
        <p className="text-sm text-muted-foreground">
          Dated sessions from the last 8 weeks. Unscheduled sessions are left out.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>How many dated sessions you logged each week.</CardDescription>
        </CardHeader>
        <CardContent>
          {sessionsQuery.isPending ? (
            <p className="text-sm text-muted-foreground">Loading sessions…</p>
          ) : null}
          {sessionsError ? <ErrorBanner>{sessionsError}</ErrorBanner> : null}
          {sessionsQuery.isSuccess && sessionPoints.length === 0 ? (
            <EmptyState actionTo="/sessions/new" actionLabel="New session">
              No dated sessions in this period.
            </EmptyState>
          ) : null}
          {sessionsQuery.isSuccess && sessionPoints.length > 0 ? (
            <SessionsOverTimeChart points={sessionPoints} />
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Distance by exercise</CardTitle>
          <CardDescription>Actual distance, in kilometres, for each exercise in this period.</CardDescription>
        </CardHeader>
        <CardContent>
          {summaryQuery.isPending ? (
            <p className="text-sm text-muted-foreground">Loading exercises…</p>
          ) : null}
          {summaryError ? <ErrorBanner>{summaryError}</ErrorBanner> : null}
          {summaryQuery.isSuccess && distancePoints.length === 0 ? (
            <EmptyState actionTo="/sessions/new" actionLabel="New session">
              No exercises in this period.
            </EmptyState>
          ) : null}
          {summaryQuery.isSuccess && distancePoints.length > 0 ? (
            <ActivityDistanceChart points={distancePoints} />
          ) : null}
        </CardContent>
      </Card>
    </main>
  )
}
