export const ROUTE_COLORS: Record<string, string> = { A: '#2563eb', B: '#9333ea', C: '#ea580c' }

export const RISK_LEVELS = ['Low', 'Moderate', 'High', 'Severe', 'No Travel'] as const
export type RiskLevel = (typeof RISK_LEVELS)[number]

export const RISK_COLORS: Record<RiskLevel, string> = {
  Low: '#16a34a',
  Moderate: '#eab308',
  High: '#f97316',
  Severe: '#dc2626',
  'No Travel': '#581c87',
}
