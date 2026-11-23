import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

export type ActivityDistancePoint = {
  activity_name: string
  distance_km: number
}

type ActivityDistanceChartProps = {
  points: ActivityDistancePoint[]
}

export default function ActivityDistanceChart({ points }: ActivityDistanceChartProps) {
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="var(--border)" strokeDasharray="3 3" />
          <XAxis
            dataKey="activity_name"
            stroke="var(--muted-foreground)"
            tick={{ fill: 'var(--muted-foreground)' }}
            interval={0}
          />
          <YAxis stroke="var(--muted-foreground)" tick={{ fill: 'var(--muted-foreground)' }} width={32} />
          <Tooltip
            contentStyle={{
              background: 'var(--popover)',
              border: '1px solid var(--border)',
              borderRadius: 'var(--radius)',
              color: 'var(--foreground)',
            }}
          />
          <Bar dataKey="distance_km" name="Distance (km)" fill="var(--accent)" radius={4} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
