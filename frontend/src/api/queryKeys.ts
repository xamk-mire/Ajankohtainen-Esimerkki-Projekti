/** Cache keys for TanStack Query. Later pages should import these helpers. */

export type SessionListFilters = {
  from?: string | null
  to?: string | null
  status?: string | null
  activityTypeId?: string | null
  unscheduled?: boolean | null
  planId?: string | null
  page?: number | null
  limit?: number | null
}

export type ProgressMetric = 'sessions' | 'duration_min' | 'distance_km'
export type ProgressGranularity = 'week' | 'month'

export type ProgressFilters = {
  metric: ProgressMetric
  granularity: ProgressGranularity
  from: string | null
  to: string | null
  activityTypeId: string | null
}

export type StatsSummaryFilters = {
  from: string | null
  to: string | null
}

export const queryKeys = {
  health: ['health'] as const,
  sessions: (filters: SessionListFilters = {}) => ['sessions', filters] as const,
  plans: ['plans'] as const,
  plan: (id: string) => ['plans', id] as const,
  calendar: (from: string | null, to: string | null, planId: string | null) =>
    ['calendar', from, to, planId] as const,
  activityTypes: ['activity-types'] as const,
  goals: (active: boolean | null = null) => ['goals', active] as const,
  session: (id: string) => ['sessions', 'detail', id] as const,
  progress: (filters: ProgressFilters) => ['stats', 'progress', filters] as const,
  statsSummary: (filters: StatsSummaryFilters) => ['stats', 'summary', filters] as const,
  goalProgress: (filters: StatsSummaryFilters) => ['stats', 'goal-progress', filters] as const,
  periodCompare: (filters: StatsSummaryFilters) => ['stats', 'compare', filters] as const,
}
