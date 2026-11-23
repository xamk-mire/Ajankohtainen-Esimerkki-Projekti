import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import ActivityDistanceChart from '@/components/charts/ActivityDistanceChart'
import SessionsOverTimeChart from '@/components/charts/SessionsOverTimeChart'
import { EmptyState, ErrorBanner } from '@/components/StatusMessage'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { getStatsSummary, listProgress, type SeriesPoint } from '@/api/client'
import { failureMessage } from '@/api/messages'
import {
  queryKeys,
  type ProgressFilters,
  type ProgressGranularity,
  type StatsSummaryFilters,
} from '@/api/queryKeys'
import { dayEndIso, dayStartIso } from '@/sessions/display'

const inputClassName =
  'h-8 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50'

function calendarDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function defaultDates(): { from: string; to: string } {
  const end = new Date()
  const start = new Date()
  start.setDate(end.getDate() - 56)
  return { from: calendarDay(start), to: calendarDay(end) }
}

function bound(day: string, end: boolean): string | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) {
    return null
  }
  return end ? dayEndIso(day) : dayStartIso(day)
}

function finitePoints(points: SeriesPoint[]): { period_label: string; value: number }[] {
  return points.flatMap((point) => {
    const value = Number(point.value)
    return Number.isFinite(value) ? [{ period_label: point.period_label, value }] : []
  })
}

export default function ProgressPage() {
  const initialDates = defaultDates()
  const [from, setFrom] = useState(initialDates.from)
  const [to, setTo] = useState(initialDates.to)
  const [granularity, setGranularity] = useState<ProgressGranularity>('week')
  const rangeInvalid = Boolean(from && to && from > to)
  const sessionFilters: ProgressFilters = {
    metric: 'sessions',
    granularity,
    from: bound(from, false),
    to: bound(to, true),
    activityTypeId: null,
  }
  const summaryFilters: StatsSummaryFilters = {
    from: sessionFilters.from,
    to: sessionFilters.to,
  }
  const sessionsQuery = useQuery({
    queryKey: queryKeys.progress(sessionFilters),
    queryFn: () => listProgress(sessionFilters),
    enabled: !rangeInvalid,
  })
  const summaryQuery = useQuery({
    queryKey: queryKeys.statsSummary(summaryFilters),
    queryFn: () => getStatsSummary(summaryFilters),
    enabled: !rangeInvalid,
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
  const periodLabel = granularity === 'week' ? 'week' : 'month'

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">Progress</h1>
        <p className="text-sm text-muted-foreground">
          Dated sessions in the range you choose. Unscheduled sessions are left out. Weeks start on Monday.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Period</CardTitle>
          <CardDescription>Defaults to the last 8 weeks. Dates cover the whole local day.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-3">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            From
            <input
              className={inputClassName}
              type="date"
              value={from}
              onChange={(event) => setFrom(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            To
            <input
              className={inputClassName}
              type="date"
              value={to}
              onChange={(event) => setTo(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            Group by
            <select
              className={inputClassName}
              value={granularity}
              onChange={(event) =>
                setGranularity(event.target.value === 'month' ? 'month' : 'week')
              }
            >
              <option value="week">Week</option>
              <option value="month">Month</option>
            </select>
          </label>
          {rangeInvalid ? (
            <ErrorBanner className="sm:col-span-3">From must not be after to.</ErrorBanner>
          ) : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>How many dated sessions you logged each {periodLabel}.</CardDescription>
        </CardHeader>
        <CardContent>
          {rangeInvalid ? null : sessionsQuery.isPending ? (
            <p className="text-sm text-muted-foreground">Loading sessions…</p>
          ) : null}
          {!rangeInvalid && sessionsError ? <ErrorBanner>{sessionsError}</ErrorBanner> : null}
          {!rangeInvalid && sessionsQuery.isSuccess && sessionPoints.length === 0 ? (
            <EmptyState actionTo="/sessions/new" actionLabel="New session">
              No dated sessions in this period.
            </EmptyState>
          ) : null}
          {!rangeInvalid && sessionsQuery.isSuccess && sessionPoints.length > 0 ? (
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
          {rangeInvalid ? null : summaryQuery.isPending ? (
            <p className="text-sm text-muted-foreground">Loading exercises…</p>
          ) : null}
          {!rangeInvalid && summaryError ? <ErrorBanner>{summaryError}</ErrorBanner> : null}
          {!rangeInvalid && summaryQuery.isSuccess && distancePoints.length === 0 ? (
            <EmptyState actionTo="/sessions/new" actionLabel="New session">
              No exercises in this period.
            </EmptyState>
          ) : null}
          {!rangeInvalid && summaryQuery.isSuccess && distancePoints.length > 0 ? (
            <ActivityDistanceChart points={distancePoints} />
          ) : null}
        </CardContent>
      </Card>
    </main>
  )
}
