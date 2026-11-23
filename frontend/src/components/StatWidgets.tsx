import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { downloadPeriodCsv, getPeriodComparison, getStatsSummary, listGoalProgress, type GoalProgress, type PeriodComparison } from '@/api/client'
import { failureMessage } from '@/api/messages'
import { queryKeys, type StatsSummaryFilters } from '@/api/queryKeys'
import { ErrorBanner } from '@/components/StatusMessage'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { dayEndIso, dayStartIso } from '@/sessions/display'

const inputClassName =
  'h-8 rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50'

type PeriodChoice = '8-weeks' | 'week' | 'month'

function calendarDay(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

function startOfIsoWeek(date: Date): Date {
  const copy = new Date(date)
  const weekday = copy.getDay()
  const daysFromMonday = weekday === 0 ? 6 : weekday - 1
  copy.setDate(copy.getDate() - daysFromMonday)
  return copy
}

function filtersFor(period: PeriodChoice): StatsSummaryFilters {
  const today = new Date()
  const start = new Date(today)
  if (period === 'week') {
    const monday = startOfIsoWeek(today)
    start.setTime(monday.getTime())
  } else if (period === 'month') {
    start.setDate(1)
  } else {
    start.setDate(today.getDate() - 56)
  }
  return {
    from: dayStartIso(calendarDay(start)),
    to: dayEndIso(calendarDay(today)),
  }
}

function formatDuration(value: string): string {
  const minutes = Number(value)
  if (!Number.isFinite(minutes)) {
    return '—'
  }
  const whole = Math.floor(minutes)
  const hours = Math.floor(whole / 60)
  const rest = whole % 60
  if (hours === 0) {
    return `${rest} min`
  }
  if (rest === 0) {
    return `${hours}h`
  }
  return `${hours}h ${rest}m`
}

function formatDistance(value: string): string {
  const km = Number(value)
  if (!Number.isFinite(km)) {
    return '—'
  }
  const text = Number.isInteger(km) ? String(km) : km.toFixed(1)
  return `${text} km`
}

function formatIntensity(value: string | null): string {
  if (value === null) {
    return '—'
  }
  const intensity = Number(value)
  if (!Number.isFinite(intensity)) {
    return '—'
  }
  return Number.isInteger(intensity) ? String(intensity) : intensity.toFixed(1)
}

export default function StatWidgets() {
  const [period, setPeriod] = useState<PeriodChoice>('8-weeks')
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)
  const filters = filtersFor(period)
  const summaryQuery = useQuery({
    queryKey: queryKeys.statsSummary(filters),
    queryFn: () => getStatsSummary(filters),
  })
  const goalsQuery = useQuery({
    queryKey: queryKeys.goalProgress(filters),
    queryFn: () => listGoalProgress(filters),
  })
  const compareQuery = useQuery({
    queryKey: queryKeys.periodCompare(filters),
    queryFn: () => getPeriodComparison(filters),
    enabled: filters.from !== null && filters.to !== null,
  })
  const summary = summaryQuery.data
  const error = summaryQuery.isError
    ? failureMessage(summaryQuery.error, 'Could not load this period.', 'You cannot view this period.')
    : null

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-base font-medium">This period</h2>
          <p className="text-sm text-muted-foreground">
            Dated sessions only. These numbers are the summary for the period you pick.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            Period
            <select
              className={inputClassName}
              value={period}
              onChange={(event) => {
                const next = event.target.value
                setPeriod(next === 'week' || next === 'month' ? next : '8-weeks')
              }}
            >
              <option value="8-weeks">Last 8 weeks</option>
              <option value="week">This week</option>
              <option value="month">This month</option>
            </select>
          </label>
          <Button
            type="button"
            variant="outline"
            disabled={exporting}
            onClick={() => {
              setExporting(true)
              setExportError(null)
              void downloadPeriodCsv(filters)
                .catch((caught: unknown) => {
                  setExportError(
                    failureMessage(caught, 'Could not download this period.', 'You cannot download this period.'),
                  )
                })
                .finally(() => {
                  setExporting(false)
                })
            }}
          >
            {exporting ? 'Downloading…' : 'Download CSV'}
          </Button>
        </div>
      </div>
      {summaryQuery.isPending ? (
        <p className="text-sm text-muted-foreground">Loading this period…</p>
      ) : null}
      {error ? <ErrorBanner>{error}</ErrorBanner> : null}
      {exportError ? <ErrorBanner>{exportError}</ErrorBanner> : null}
      {summary ? (
        <ul className="grid gap-3 sm:grid-cols-2">
          <li>
            <Card>
              <CardHeader>
                <CardDescription>Sessions</CardDescription>
                <CardTitle>{summary.session_count}</CardTitle>
              </CardHeader>
            </Card>
          </li>
          <li>
            <Card>
              <CardHeader>
                <CardDescription>Duration</CardDescription>
                <CardTitle>{formatDuration(summary.total_duration_min)}</CardTitle>
              </CardHeader>
            </Card>
          </li>
          <li>
            <Card>
              <CardHeader>
                <CardDescription>Distance</CardDescription>
                <CardTitle>{formatDistance(summary.total_distance_km)}</CardTitle>
              </CardHeader>
            </Card>
          </li>
          <li>
            <Card>
              <CardHeader>
                <CardDescription>Average intensity</CardDescription>
                <CardTitle>{formatIntensity(summary.average_intensity)}</CardTitle>
              </CardHeader>
            </Card>
          </li>
        </ul>
      ) : null}
      {compareQuery.isPending ? (
        <p className="text-sm text-muted-foreground">Loading the previous window…</p>
      ) : null}
      {compareQuery.isError ? (
        <ErrorBanner>
          {failureMessage(compareQuery.error, 'Could not compare this period.', 'You cannot view this comparison.')}
        </ErrorBanner>
      ) : null}
      {compareQuery.data ? <p className="text-sm text-muted-foreground">{comparisonText(compareQuery.data)}</p> : null}
      {goalsQuery.isPending ? (
        <p className="text-sm text-muted-foreground">Loading period goals…</p>
      ) : null}
      {goalsQuery.isError ? (
        <ErrorBanner>
          {failureMessage(goalsQuery.error, 'Could not load period goals.', 'You cannot view these period goals.')}
        </ErrorBanner>
      ) : null}
      {goalsQuery.isSuccess && goalsQuery.data.length === 0 ? (
        <p className="text-sm text-muted-foreground">No active period goals.</p>
      ) : null}
      {goalsQuery.isSuccess && goalsQuery.data.length > 0 ? (
        <ul className="flex flex-col gap-2">
          {goalsQuery.data.map((goal) => (
            <li key={goal.goal_id} className="text-sm text-muted-foreground">
              {goalLabel(goal)}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  )
}

function goalLabel(goal: GoalProgress): string {
  const name = goal.activity_name ? `${goal.activity_name} · ` : ''
  const percent =
    goal.completion_percent === null ? '—' : `${Number(goal.completion_percent).toFixed(0)}%`
  return `${name}${goal.unit_slug}: ${percent} of the target`
}

function signedNumber(value: number): string {
  if (!Number.isFinite(value)) {
    return '—'
  }
  const text = Number.isInteger(value) ? String(value) : value.toFixed(1)
  return value > 0 ? `+${text}` : text
}

function comparisonText(comparison: PeriodComparison): string {
  const previous = comparison.previous
  const intensity =
    comparison.delta_average_intensity === null
      ? '—'
      : signedNumber(Number(comparison.delta_average_intensity))
  return (
    `Previous window: ${previous.session_count} sessions, ` +
    `${formatDuration(previous.total_duration_min)}, ${formatDistance(previous.total_distance_km)}. ` +
    `Change: ${signedNumber(comparison.delta_session_count)} sessions, ` +
    `${signedNumber(Number(comparison.delta_duration_min))} min, ` +
    `${signedNumber(Number(comparison.delta_distance_km))} km, intensity ${intensity}.`
  )
}
