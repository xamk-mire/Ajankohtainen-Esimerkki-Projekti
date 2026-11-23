import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

export type SessionsOverTimePoint = {
  period_label: string
  value: number
}

type SessionsOverTimeChartProps = {
  points: SessionsOverTimePoint[]
}

export default function SessionsOverTimeChart({ points }: SessionsOverTimeChartProps) {
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
          <XAxis dataKey="period_label" stroke="var(--muted-foreground)" tick={{ fill: 'var(--muted-foreground)' }} />
          <YAxis
            allowDecimals={false}
            stroke="var(--muted-foreground)"
            tick={{ fill: 'var(--muted-foreground)' }}
            width={32}
          />
          <Tooltip
            contentStyle={{
              background: 'var(--popover)',
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius)',
              color: 'var(--foreground)',
            }}
          />
          <Line
            type="monotone"
            dataKey="value"
            name="Sessions"
            stroke="var(--primary)"
            strokeWidth={2}
            dot={{ fill: 'var(--primary)', stroke: 'var(--primary)' }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
