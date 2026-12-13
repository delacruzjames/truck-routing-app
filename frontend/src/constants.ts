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

export type HeatmapMetric = 'risk' | 'wind' | 'off'

interface MetricStyle {
  label: string
  /** Heat intensity 0..1 for a raw value; 0 means the point is not drawn. */
  intensity: (value: number) => number
  gradient: Record<number, string>
  legend: Array<[string, string]>
}

// Risk: Low is left transparent so the map only lights up where conditions are a concern.
export const HEATMAP_METRICS: Record<Exclude<HeatmapMetric, 'off'>, MetricStyle> = {
  risk: {
    label: 'Risk',
    intensity: (level) => level / 4,
    gradient: { 0.25: RISK_COLORS.Moderate, 0.5: RISK_COLORS.High, 0.75: RISK_COLORS.Severe, 1: RISK_COLORS['No Travel'] },
    legend: RISK_LEVELS.slice(1).map((level) => [level, RISK_COLORS[level]]),
  },
  wind: {
    label: 'Wind',
    intensity: (mph) => (mph < 10 ? 0 : Math.min(mph / 55, 1)),
    gradient: { 0.2: '#22d3ee', 0.45: '#16a34a', 0.64: '#eab308', 0.82: '#f97316', 1: '#dc2626' },
    legend: [
      ['10', '#22d3ee'],
      ['25', '#16a34a'],
      ['35', '#eab308'],
      ['45', '#f97316'],
      ['55+ mph', '#dc2626'],
    ],
  },
}
