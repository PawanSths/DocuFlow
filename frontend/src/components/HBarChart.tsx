// Single-series horizontal bar chart: one hue (no legend needed; the card title names the series),
// thin bars with a rounded data end, value labels at the tip in text colour, recessive grid, hover tooltip.
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const SERIES = '#2a78d6' // reference palette, categorical slot 1
const TEXT_SECONDARY = '#52514e'
const GRID = '#e7e5e4'

interface Props {
  data: { label: string; value: number; detail?: string }[]
  format: (v: number) => string
  max?: number
  labelWidth?: number
}

export default function HBarChart({ data, format, max, labelWidth = 150 }: Props) {
  return (
    <ResponsiveContainer width="100%" height={Math.max(120, data.length * 26 + 30)}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 56, bottom: 4, left: 4 }}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" domain={[0, max ?? 'auto']} tickFormatter={format} tick={{ fontSize: 11, fill: TEXT_SECONDARY }}
          axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey="label" width={labelWidth} tick={{ fontSize: 12, fill: TEXT_SECONDARY }}
          axisLine={false} tickLine={false} interval={0} />
        <Tooltip
          cursor={{ fill: 'rgba(15, 23, 42, 0.04)' }}
          content={({ active, payload }) => {
            const p = active && payload?.[0]?.payload as Props['data'][number] | undefined
            if (!p) return null
            return (
              <div className="rounded-md border border-slate-200 bg-white px-3 py-2 text-xs shadow-sm">
                <div className="font-medium text-slate-900">{p.label}</div>
                <div className="text-slate-600">{format(p.value)}{p.detail ? ` · ${p.detail}` : ''}</div>
              </div>
            )
          }}
        />
        <Bar dataKey="value" fill={SERIES} barSize={14} radius={[0, 4, 4, 0]} isAnimationActive={false}>
          <LabelList dataKey="value" position="right" formatter={(v) => format(Number(v))} style={{ fontSize: 11, fill: TEXT_SECONDARY }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}
