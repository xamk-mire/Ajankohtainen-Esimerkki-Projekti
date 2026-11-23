import SessionsOverTimeChart from '@/components/charts/SessionsOverTimeChart'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'

const sampleSessions = [
  { period_label: '2026-W08', value: 2 },
  { period_label: '2026-W09', value: 3 },
  { period_label: '2026-W10', value: 1 },
  { period_label: '2026-W11', value: 4 },
]

export default function ProgressPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold">Progress</h1>
        <p className="text-sm text-muted-foreground">
          Sample sessions over time. These points are not loaded from your account.
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <CardDescription>One point per week. Live stats replace this sample later.</CardDescription>
        </CardHeader>
        <CardContent>
          <SessionsOverTimeChart points={sampleSessions} />
        </CardContent>
      </Card>
    </main>
  )
}
