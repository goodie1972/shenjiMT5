<script setup lang="ts">
import { h, ref, computed, onMounted, onUnmounted, watch, reactive } from 'vue'
import { useI18n } from 'vue-i18n'
import { fmtRowTime } from '@/utils/timeFormat'
import { useTradeStore } from '@/stores/trades'
import { getTradeStats, getTradeAnalysis, getLlmStatus, getStrategyLogics } from '@/api/client'
import type { TradeStats, TradeAnalysis } from '@/types'
import { NTag, NButton, NDataTable, NEmpty, NSkeleton, NAlert, NSpace, NTabs, NTabPane, NGrid, NGi, NStatistic, NCard, NSelect, NDatePicker, NIcon, NSpin, NInput, NModal, NProgress, NPagination, NPopover } from 'naive-ui'
import { SearchOutline } from '@vicons/ionicons5'
import StrategyRadar from '@/components/dashboard/StrategyRadar.vue'
import { getSignals } from '@/api/client'

const { t, locale } = useI18n()
const store = useTradeStore()
const refreshLoading = ref(false)
const activeTab = ref('history')
const currentPage = ref(1)
const pageSize = ref(50)

// ── 搜索过滤 ──
const searchQuery = ref('')
const modeFilter = ref<string | null>(null)
const filteredData = computed(() => {
  let data = store.items
  // mode filter
  if (modeFilter.value === 'live') {
    data = data.filter((t: any) => t.mode !== 'paper')
  } else if (modeFilter.value === 'paper') {
    data = data.filter((t: any) => t.mode === 'paper')
  }
  // text search
  const q = searchQuery.value.trim().toLowerCase()
  if (q) {
    data = data.filter((t: any) =>
      (t.strategy && t.strategy.toLowerCase().includes(q)) ||
      (t.magic && t.magic.toString().includes(q)) ||
      (t.ticket && t.ticket.toString().includes(q))
    )
  }
  return data
})

// 全部成交的总盈亏
const totalPnl = computed(() => {
  return store.items.reduce((sum: number, t: any) => sum + (Number(t.pnl) || 0), 0)
})

// ── 成交明细标签页（原代码）────────────────────────────

onMounted(async () => {
  store.fetch(pageSize.value, 0, modeFilter.value || undefined)
  try {
    const status = await getLlmStatus()
    llmAvailable.value = status.available
  } catch {
    llmAvailable.value = false
  }
})

async function refresh() {
  refreshLoading.value = true
  currentPage.value = 1
  await store.fetch(pageSize.value, 0, modeFilter.value || undefined)
  if (activeTab.value === 'stats') await loadStats()
  refreshLoading.value = false
}

async function handlePageChange(page: number) {
  currentPage.value = page
  const offset = (page - 1) * pageSize.value
  refreshLoading.value = true
  await store.fetch(pageSize.value, offset, modeFilter.value || undefined)
  refreshLoading.value = false
}

// ── 展开行分析 ──
const expandedRowKeys = ref<(string | number)[]>([])
const analysisCache = reactive<Record<number, TradeAnalysis>>({})
const analysisLoading = reactive<Record<number, boolean>>({})
const llmAvailable = ref(false)
const aiButtonLoading = reactive<Record<number, boolean>>({})

async function onExpand(ticket: number) {
  if (analysisCache[ticket]) return
  analysisLoading[ticket] = true
  try {
    const result = await getTradeAnalysis(ticket, false)
    analysisCache[ticket] = result
  } catch (e: any) {
    analysisCache[ticket] = { error: e?.message || t('trades.analysis_fail') }
  } finally {
    analysisLoading[ticket] = false
  }
}

async function triggerAiAnalysis(ticket: number) {
  if (aiButtonLoading[ticket]) return
  aiButtonLoading[ticket] = true
  try {
    const result = await getTradeAnalysis(ticket, true)
    analysisCache[ticket] = { ...analysisCache[ticket], ...result }
  } catch (e: any) {
    analysisCache[ticket] = { ...analysisCache[ticket], error: e?.message || t('trades.analysis_fail') }
  } finally {
    aiButtonLoading[ticket] = false
  }
}

function renderAnalysis(row: any) {
  const ticket = row.ticket
  if (analysisLoading[ticket]) {
    return h(NSpin, {}, { default: () => h('div', { style: 'font-size: 13px; color: var(--text-secondary)' }, [t('trades.analysis_loading')]) })
  }
  const data = analysisCache[ticket]
  if (!data) return h('span', t('trades.analysis_click'))
  if (data.error) return h('span', { style: { color: '#f6465d' } }, t('trades.analysis_error', { error: data.error }))

  const children: any[] = []

  const entryAvailable = data.entry_analysis?.available !== false
  const exitAvailable = data.exit_analysis?.available !== false

  // ── 降级数据（始终显示；缺失时如实标注「历史数据无记录」，不伪造）──
  children.push(
    h('div', { style: 'display: grid; grid-template-columns: 1fr 1fr; gap: 16px;' }, [
      // 左列：开仓分析
      h('div', {}, [
        h('div', { style: 'font-weight: 700; margin-bottom: 8px; color: #0ecb81;' }, t('trades.entry_logic')),
        entryAvailable
          ? h('div', {}, `系统: ${data.entry_analysis?.system || t('trades.unknown')}`)
          : h('div', { style: 'color: var(--text-secondary); font-style: italic;' }, t('trades.no_history_data')),
        entryAvailable && data.entry_analysis?.likely_conditions?.length
          ? h('div', { style: 'margin-top: 4px;' }, [
              h('span', { style: 'color: var(--text-secondary);' }, t('trades.trigger_condition')),
              ...data.entry_analysis.likely_conditions.map((c: string, i: number) =>
                h('span', { style: 'background: #1a1a2e; padding: 1px 6px; border-radius: 3px; margin-right: 4px;' }, c)
              ),
            ])
          : null,
        entryAvailable && data.entry_analysis?.factors
          ? h('div', { style: 'margin-top: 8px;' }, [
              h('div', { style: 'color: var(--text-secondary); margin-bottom: 4px;' }, t('trades.score_factors')),
              ...data.entry_analysis.factors.map((f: any) =>
                h('div', { style: 'font-size: 12px; padding: 2px 0;' }, `• ${f.name}: ${f.desc}`)
              ),
            ])
          : null,
      ]),
      // 右列：平仓分析
      h('div', {}, [
        h('div', { style: 'font-weight: 700; margin-bottom: 8px; color: #f6465d;' }, t('trades.exit_logic')),
        h('div', {}, `方式: ${data.exit_analysis?.label || t('trades.unknown')}`),
        exitAvailable
          ? h('div', { style: 'margin-top: 4px;' }, `逻辑: ${data.exit_analysis?.logic || t('trades.exit_none')}`)
          : h('div', { style: 'margin-top: 4px; color: var(--text-secondary); font-style: italic;' }, t('trades.no_history_data')),
        data.exit_analysis?.is_loss
          ? h('div', { style: 'margin-top: 12px;' }, [
              h('div', { style: 'font-weight: 700; color: #f0a020; margin-bottom: 6px;' }, t('trades.loss_analysis')),
              ...(data.exit_analysis?.loss_analysis?.possible_reasons || []).map((r: string) =>
                h('div', { style: 'font-size: 12px; padding: 2px 0;' }, `• ${r}`)
              ),
              ...(data.exit_analysis?.loss_analysis?.suggestions || []).map((s: string) =>
                h('div', { style: 'font-size: 12px; padding: 2px 0; color: #7cb8ff;' }, `→ ${s.replace(/\\n/g, ' ')}`)
              ),
            ])
          : exitAvailable
            ? h('div', { style: 'margin-top: 8px; color: #0ecb81;' }, t('trades.profit_trade'))
            : null,
      ]),
    ])
  )

  // ── AI 分析区域（按钮 + 结果）──
  const hasAiAnalysis = data.ai_analysis && data.analysis_source === 'llm'
  const isAiLoading = aiButtonLoading[ticket]

  // AI 按钮
  const aiButton = h('div', { style: 'margin-top: 16px; padding-top: 12px; border-top: 1px dashed #333;' }, [
    llmAvailable.value
      ? h(NButton, {
          type: 'primary',
          size: 'small',
          loading: isAiLoading,
          disabled: hasAiAnalysis || isAiLoading,
          onClick: () => triggerAiAnalysis(ticket),
        }, { default: () => isAiLoading ? t('trades.ai_button_loading') : t('trades.ai_button') })
      : h(NButton, {
          size: 'small',
          disabled: true,
        }, { default: () => t('trades.ai_button') }),
    !llmAvailable.value
      ? h('span', { style: 'margin-left: 8px; font-size: 12px; color: var(--text-secondary);' }, t('trades.ai_unavailable_tooltip'))
      : null,
    hasAiAnalysis
      ? h('span', { style: 'margin-left: 8px; font-size: 12px; color: #0ecb81;' }, '✓')
      : null,
  ])
  children.push(aiButton)

  // AI 分析结果（如果已有）
  if (hasAiAnalysis) {
    const ai = data.ai_analysis!
    const meta = data.strategy_meta
    const metaText = meta
      ? [meta.display, meta.timeframe, meta.version].filter(Boolean).join(' · ')
      : ''
    const aiSection = (label: string, color: string, text?: string) =>
      text
        ? h('div', { style: 'margin-top: 10px;' }, [
            h('div', { style: `font-weight: 700; margin-bottom: 4px; color: ${color};` }, label),
            h('div', { style: 'font-size: 13px; white-space: pre-wrap;' }, text),
          ])
        : null
    children.push(
      h('div', { style: 'margin-top: 16px; padding: 12px; background: #0d1117; border-radius: 6px;' }, [
        h('div', { style: 'display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px; margin-bottom: 8px;' }, [
          h('div', { style: 'font-weight: 700; font-size: 14px;' }, '✨ ' + t('trades.ai_analysis_title')),
          metaText
            ? h('div', { style: 'font-size: 12px; color: var(--text-secondary); background: var(--bg-surface); padding: 2px 8px; border-radius: 4px;' }, metaText)
            : null,
        ]),
        aiSection(t('trades.ai_entry_logic'), '#0ecb81', ai.entry_logic),
        aiSection(t('trades.ai_exit_reason'), '#f6465d', ai.exit_reason),
        aiSection(t('trades.ai_pnl_note'), '#f0a020', ai.pnl_note),
        ai.model
          ? h('div', { style: 'margin-top: 10px; font-size: 11px; color: var(--text-muted)' }, `${t('trades.ai_model')}: ${ai.model}`)
          : null,
      ])
    )
  }

  return h('div', { style: 'padding: 12px 24px; font-size: 13px; line-height: 1.6;' }, children)
}

const exitReasonLabels: Record<string, string> = {
  'strategy_exit': t('trades.exit_strategy'),
  'mt4_history': t('trades.exit_mt4'),
  'stop_loss': t('trades.exit_stop'),
  'take_profit': t('trades.exit_tp'),
}

const columns = computed(() => [
  {
    type: 'expand' as const,
    width: 30,
    renderExpand: (row: any) => renderAnalysis(row),
  },
  // ticket 为 TEXT 列：普通成交是纯数字，部分平仓记录形如 "12345p1"（见引擎 _execute_partial_close）。
  // 用 numeric 感知的字符串比较，避免 `a.ticket - b.ticket` 对非纯数字票号得到 NaN 导致排序失效。
  { title: t('trades.ticket'), key: 'ticket', width: 100, sortable: true,
    sorter: (a: any, b: any) => String(a.ticket).localeCompare(String(b.ticket), undefined, { numeric: true }) },
  { title: t('trades.strategy'), key: 'strategy', width: 160, sortable: true,
    render(row: any) {
      return h(NTag, { size: 'small', type: row.strategy?.includes('stoch') ? 'info' : 'warning' },
        { default: () => row.strategy }
      )
    }
  },
  {
    title: t('trades.tf'), key: 'timeframe', width: 50, sortable: true,
    render(row: any) {
      const s = row.strategy?.toLowerCase() || ''
      if (s.includes('h4')) return 'H4'
      if (s.includes('h1')) return 'H1'
      if (s.includes('m30')) return 'M30'
      if (s.includes('m15')) return 'M15'
      if (s.includes('m5')) return 'M5'
      return row.timeframe || ''
    }
  },
  {
    title: t('trades.direction'), key: 'order_type', width: 70, sortable: true,
    render(row: any) {
      const isBuy = row.order_type?.includes('BUY')
      return h(NTag, { type: isBuy ? 'success' : 'error', size: 'tiny' },
        { default: () => isBuy ? t('trades.long') : t('trades.short') }
      )
    }
  },
  { title: t('trades.volume'), key: 'volume', width: 65, sortable: true },
  { title: t('trades.open_price'), key: 'entry_price', width: 90, sortable: true,
    render(row: any) { return row.entry_price?.toFixed(2) }
  },
  { title: t('trades.close_price'), key: 'exit_price', width: 90, sortable: true,
    render(row: any) { return row.exit_price?.toFixed(2) }
  },
  {
    title: t('trades.profit'), key: 'pnl', width: 90, sortable: true,
    render(row: any) {
      const val = row.pnl ?? 0
      return h('span', { style: { color: val >= 0 ? '#0ecb81' : '#f6465d', fontWeight: 700 } },
        `${val >= 0 ? '+' : ''}$${val.toFixed(2)}`
      )
    }
  },
  {
    title: t('trades.profit_commission'), key: 'net_pnl', width: 90,
    render(row: any) {
      // 净盈亏 = 盈亏 - 手续费 - 过夜费（用绝对值，兼容正负存储）
      const val = (row.pnl ?? 0) - Math.abs(row.swap ?? 0) - Math.abs(row.commission ?? 0)
      return h('span', { style: { color: val >= 0 ? '#0ecb81' : '#f6465d', fontWeight: 700 } },
        `${val >= 0 ? '+' : ''}$${val.toFixed(2)}`
      )
    }
  },
  { title: t('trades.duration'), key: 'hold_seconds', width: 90,
    render(row: any) {
      const sec = row.hold_seconds ?? 0
      if (sec < 60) return `${sec}s`
      if (sec < 3600) return `${Math.round(sec / 60)}m`
      return `${(sec / 3600).toFixed(1)}h`
    }
  },
  { title: t('trades.exit_reason'), key: 'exit_reason', width: 100,
    render(row: any) {
      const reason = row.exit_reason || ''
      const label = exitReasonLabels[reason] || reason || '-'
      const type = reason === 'stop_loss' ? 'error' : reason === 'take_profit' ? 'success' : 'default'
      return h(NTag, { size: 'small', type }, { default: () => label })
    }
  },
  { title: t('trades.open_time'), key: 'open_time', width: 120,
    render(row: any) {
      return fmtRowTime(row, 'open_time_ts', 'open_time', 'MM-dd HH:mm:ss')
    }
  },
  { title: t('trades.close_time'), key: 'close_time', width: 120,
    render(row: any) {
      return fmtRowTime(row, 'close_time_ts', 'close_time', 'MM-dd HH:mm:ss')
    }
  },
])

// ── 策略统计标签页 ──────────────────────────────────────

const statsData = ref<TradeStats | null>(null)
const statsLoading = ref(false)
const statsError = ref<string | null>(null)
const selectedStrategy = ref('')
const selectedVersion = ref('')

// 筛选器
const selectedStrategies = ref<string[]>([])
const dateRange = ref<[number, number] | null>(null)

const modeFilterOptions = computed(() => [
  { label: t('trades.mode_filter_all'), value: '' },
  { label: t('trades.mode_filter_live'), value: 'live' },
  { label: t('trades.mode_filter_paper'), value: 'paper' },
])

const strategyOptions = computed(() => {
  const names = [...new Set(store.items.map((t: any) => t.strategy).filter(Boolean))]
  return names.map(n => ({ label: n, value: n }))
})

function fmtDate(ts: number): string {
  return new Date(ts).toISOString().slice(0, 10)
}

async function loadStats() {
  statsLoading.value = true
  statsError.value = null
  try {
    const params: Record<string, string> = {}
    if (selectedStrategies.value.length) params.strategies = selectedStrategies.value.join(',')
    if (dateRange.value) {
      params.from_date = fmtDate(dateRange.value[0])
      params.to_date = fmtDate(dateRange.value[1])
    }
    statsData.value = await getTradeStats(params)
    // 默认选中第一个策略
    if (!selectedStrategy.value) {
      const by = statsData.value?.by_strategy || {}
      const entries = Object.entries(by)
      if (entries.length) selectedStrategy.value = entries[0][0]
    }
  } catch (e: any) {
    statsError.value = e?.message || t('trades.stats_fail')
  } finally {
    statsLoading.value = false
  }
}

// 废票数据
const voidedSignals = ref<any[]>([])
const voidedLoading = ref(false)
const voidedExpandedKeys = ref<(string | number)[]>([])

const voidedColumns = computed(() => [
  { type: 'expand' as const, width: 35, renderExpand: (row: any) => {
    const fl = row.factors_long ? JSON.parse(row.factors_long) : []
    const fs = row.factors_short ? JSON.parse(row.factors_short) : []
    let iv: Record<string, any> = {}
    try { iv = row.indicator_values ? JSON.parse(row.indicator_values) : {} } catch {}
    const ivEntries = Object.entries(iv).filter(([k]) => !['recent_high','recent_low','price_position'].includes(k))
    const importantKeys = ['rsi','atr','close','ema9','ema21','adx','macd_val']
    return h('div', { style: 'padding: 8px 20px; font-size: 13px;' }, [
      h('div', { style: 'display: grid; grid-template-columns: 1fr 1.5fr; gap: 8px;' }, [
        h('div', {}, [
          h('div', { style: 'font-weight:700;color:#0ecb81;margin-bottom:2px;' }, t('trades.void_long_factors')),
          h('div', { style: 'font-size:13px;' }, fl.length ? fl.join(' → ') : t('trades.exit_none')),
          h('div', { style: 'font-weight:700;color:#f6465d;margin:6px 0 2px;' }, t('trades.void_short_factors')),
          h('div', { style: 'font-size:13px;' }, fs.length ? fs.join(' → ') : t('trades.exit_none')),
          h('div', { style: 'margin-top:6px;font-weight:700;' }, t('trades.void_score', { long: row.score_long, short: row.score_short })),
        ]),
        h('div', {}, [
          h('div', { style: 'font-weight:700;margin-bottom:2px;' }, t('trades.void_snapshot')),
          h('div', { style: 'display:grid; grid-template-columns:repeat(3,1fr); gap:3px;' },
            ivEntries.map(([k, v]) =>
              h('div', {
                style: `background:#1a1a2e;padding:2px 6px;border-radius:3px;font-size:12px;${importantKeys.includes(k) ? 'font-weight:700;color:#f0e68c;' : ''}`
              }, `${k}=${typeof v === 'number' ? v.toFixed(2) : v}`)
            )
          ),
        ]),
      ]),
    ])
  }},
  { title: t('trades.void_signal_id'), key: 'id', width: 70 },
  { title: t('trades.strategy'), key: 'strategy', width: 100 },
  { title: t('trades.tf'), key: 'timeframe', width: 50,
    render(row: any) {
      const s = row.strategy?.toLowerCase() || ''
      if (s.includes('h4')) return 'H4'
      if (s.includes('h1')) return 'H1'
      if (s.includes('m30')) return 'M30'
      if (s.includes('m15')) return 'M15'
      if (s.includes('m5')) return 'M5'
      // 策略名无时间后缀时的 fallback 映射
      const tfMap: Record<string, string> = { 'gold_auto_research': 'H1', 'h1_breakout': 'H1' }
      return tfMap[s] || row.timeframe || ''
    }
  },
  { title: t('trades.direction'), key: 'signal', width: 60,
    render(row: any) { return h('span', { style: { color: row.signal?.includes('BUY') ? '#0ecb81' : '#f6465d' } }, row.signal) }
  },
  { title: t('trades.void_time'), key: 'timestamp', width: 150 },
  { title: t('trades.void_reason'), key: 'void_reason', width: 120 },
])

async function loadVoided() {
  voidedLoading.value = true
  try {
    voidedSignals.value = await getSignals({ status: 'voided', limit: 200 })
  } catch { voidedSignals.value = [] }
  finally { voidedLoading.value = false }
}

watch(activeTab, (tab) => {
  if (tab === 'stats' && !statsData.value) loadStats()
  if (tab === 'voided') loadVoided()
})

watch(modeFilter, () => {
  if (activeTab.value === 'history') {
    currentPage.value = 1
    store.fetch(pageSize.value, 0, modeFilter.value || undefined)
  }
})

// 展开行时自动请求分析
watch(expandedRowKeys, (keys, oldKeys) => {
  if (!oldKeys) { keys.forEach(k => onExpand(k as number)); return }
  const oldSet = new Set(oldKeys)
  keys.forEach(k => { if (!oldSet.has(k)) onExpand(k as number) })
})

// 汇总指标卡片
const summaryCards = computed(() => {
  const s = statsData.value?.summary
  if (!s) return []
  return [
    { label: t('trades.total_pnl'), value: s.total_net_profit, fmt: (v: any) => `${v >= 0 ? '+' : ''}$${Number(v).toFixed(2)}`, color: s.total_net_profit >= 0 ? '#0ecb81' : '#f6465d' },
    { label: t('trades.profit_factor'), value: s.profit_factor, fmt: (v: any) => v, color: undefined },
    { label: t('trades.total_trades'), value: s.total_trades, fmt: (v: any) => String(v), color: undefined },
    { label: t('trades.win_rate'), value: s.win_rate, fmt: (v: any) => `${v}%`, color: s.win_rate >= 50 ? '#0ecb81' : '#f6465d' },
    { label: t('trades.expected_payoff'), value: s.expected_payoff, fmt: (v: any) => `${v >= 0 ? '+' : ''}$${Number(v).toFixed(2)}`, color: s.expected_payoff >= 0 ? '#0ecb81' : '#f6465d' },
    { label: t('trades.max_consec_loss'), value: s.max_consecutive_losses, fmt: (v: any) => `${v} ${t('trades.times')}`, color: undefined },
  ]
})

// 分策略透视表（按策略族分组，4位PPNN）
const statsExpandedRowKeys = ref<string[]>([])

function renderStatsExpand(row: any) {
  if (!row.versions?.length) return t('trades.no_version_detail')
  const cols = [
    { title: t('trades.magic'), key: 'magic' },
    { title: t('trades.version'), key: 'version' },
    { title: t('trades.total_pnl'), key: 'total_net_profit', render(r: any) {
      const v = r.total_net_profit ?? 0
      return h('span', { style: { color: v >= 0 ? '#0ecb81' : '#f6465d', fontWeight: 700 } },
        `${v >= 0 ? '+' : ''}$${v.toFixed(2)}`)
    }},
    { title: t('trades.trade_count'), key: 'total_trades' },
    { title: t('trades.win_rate'), key: 'win_rate', render(r: any) { return `${r.win_rate}%` }},
    { title: t('trades.pf'), key: 'profit_factor', render(r: any) { return r.profit_factor }},
    { title: t('trades.avg_profit_label'), key: 'avg_profit_trade', render(r: any) { return `$${r.avg_profit_trade?.toFixed(2)}` }},
    { title: t('trades.avg_loss_label'), key: 'avg_loss_trade', render(r: any) { return `$${r.avg_loss_trade?.toFixed(2)}` }},
  ]
  return h('div', { style: 'padding: 8px 24px;' }, [
    h(NDataTable, {
      columns: cols,
      data: row.versions,
      size: 'small',
      bordered: false,
      striped: true,
      'single-line': false,
      maxHeight: 400,
    })
  ])
}

const statsTableData = computed(() => {
  const by = statsData.value?.by_strategy || {}
  return Object.entries(by).map(([name, s]: [string, any]) => ({
    ...s,
    strategy: name,
    key: name,
  })) as any[]
})

// ── 策略说明悬停窗（鼠标停留 2s 弹出，点击外部 / ✕ 关闭）──
const strategyLogics = ref<Record<string, any>>({})
// 说明语言跟随界面语言，避免中英混杂
const logicLang = computed<'zh' | 'en'>(() => locale.value.startsWith('zh') ? 'zh' : 'en')
// 受控弹窗：一个策略名对应一个弹窗实例；hover 计时 2s 后显示，移出不关（需点外部/✕关）
const popoverVisible = reactive<Record<string, boolean>>({})
const popoverTimers = new Map<string, ReturnType<typeof setTimeout>>()
function openPopover(name: string) {
  if (popoverTimers.has(name)) clearTimeout(popoverTimers.get(name)!)
  popoverTimers.set(name, setTimeout(() => {
    popoverVisible[name] = true
    popoverTimers.delete(name)
  }, 2000))
}
function cancelPopoverTimer(name: string) {
  // 移出时若未到 2s 则撤销计时；已弹出的窗保持，等用户点外部或 ✕
  const timer = popoverTimers.get(name)
  if (timer) { clearTimeout(timer); popoverTimers.delete(name) }
}
function closePopover(name: string) {
  cancelPopoverTimer(name)
  popoverVisible[name] = false
}
// 点击弹窗外部关闭：受控模式下 NPopover 的 onUpdate:show 不保证触发，
// 用 document 捕获监听兜底；点策略标签/popover 内部不关。
function onDocClick(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (target.closest('.n-popover') || target.closest('[data-strategy-tag]')) return
  Object.keys(popoverVisible).forEach(k => { popoverVisible[k] = false })
}
onMounted(() => document.addEventListener('click', onDocClick, true))
onUnmounted(() => {
  document.removeEventListener('click', onDocClick, true)
  popoverTimers.forEach(t => clearTimeout(t))
  popoverTimers.clear()
})
watch(logicLang, async (lang) => {
  try { strategyLogics.value = await getStrategyLogics(lang) } catch { strategyLogics.value = {} }
}, { immediate: true })

function findLogic(name: string): any {
  if (!name) return null
  const clean = name.replace(/\(旧\)$/, '').trim()
  const L = strategyLogics.value
  if (L[clean]) return L[clean]
  // 前缀匹配：new_follow_wave_m15 → new_follow_wave 等
  const k = Object.keys(L).find(key => clean.startsWith(key) || key.startsWith(clean))
  return k ? L[k] : null
}

function logicRows(rows: any[], label: string) {
  if (!rows?.length) return null
  return h('div', { style: 'margin-top:8px' }, [
    h('div', { style: 'font-weight:600;font-size:12px;color:#8b94a7;margin-bottom:4px' }, label),
    h('table', { style: 'width:100%;border-collapse:collapse;font-size:12px' },
      rows.map(r => h('tr', {}, [
        h('td', { style: 'padding:3px 6px;color:#e0e0e0;vertical-align:top' }, `${r.name || r.method || '—'}`),
        h('td', { style: 'padding:3px 6px;color:#a0a8b8;vertical-align:top' },
          [r.score ? `【${r.score}】` : '', r.detail || r.normal || ''].join(' ')),
      ]))),
  ])
}

function renderStrategyTag(row: any) {
  const name = row.strategy || ''
  const logic = findLogic(name)
  const tag = h(NTag, {
    size: 'small', type: name.includes('旧') ? 'default' : (name.includes('stoch') ? 'info' : 'warning'),
    style: 'cursor:help',
    'data-strategy-tag': name,
    onMouseenter: () => openPopover(name),
    onMouseleave: () => cancelPopoverTimer(name),
  }, { default: () => name })
  // ✕ 按钮：受控关闭（不依赖 hover 移出）
  const closeBtn = () => h('button', {
    type: 'button',
    'aria-label': t('common.close'),
    title: t('common.close'),
    onClick: () => closePopover(name),
    style: 'float:right;border:none;background:transparent;color:#a0a8b8;cursor:pointer;font-size:16px;line-height:1;padding:0 2px',
  }, '×')
  const content = () => {
    if (!logic) {
      return h('div', { style: 'max-width:420px;font-size:12px;color:#a0a8b8' }, [
        closeBtn(),
        h('div', {}, `${t('trades.strategy')}: ${name}`),
        h('div', {}, `${t('trades.magic')}: ${row.magic ?? '—'}`),
        h('div', {}, t('trades.no_logic_doc')),
      ])
    }
    const children: any[] = [
      closeBtn(),
      h('div', { style: 'font-weight:700;font-size:13px;margin-bottom:4px' }, logic.desc || name),
    ]
    if (logic.exitNote) children.push(h('div', { style: 'font-size:11px;color:#8b94a7;margin-bottom:4px' }, logic.exitNote))
    const longEntry = logicRows(logic.long?.entry, t('trades.logic_long_entry'))
    const shortEntry = logicRows(logic.short?.entry, t('trades.logic_short_entry'))
    const exit = logicRows(logic.long?.exit, t('trades.logic_exit'))
    if (longEntry) children.push(longEntry)
    if (shortEntry) children.push(shortEntry)
    if (exit) children.push(exit)
    children.push(h('div', { style: 'margin-top:8px;font-size:11px;color:#6b7280' },
      `${t('trades.magic')}: ${row.magic ?? '—'}  ·  ${row.status || ''}`))
    return h('div', { style: 'max-width:460px;max-height:420px;overflow:auto' }, children)
  }
  return h(NPopover, {
    show: !!popoverVisible[name],
    trigger: 'manual',
    showArrow: true,
    placement: 'right-start',
    style: 'max-width:480px',
    'onUpdate:show': (v: boolean) => { if (!v) closePopover(name) },
  }, {
    trigger: () => tag,
    default: content,
  })
}

const statsColumns = computed(() => [
  {
    type: 'expand' as const,
    width: 40,
    renderExpand: renderStatsExpand,
  },
  { title: t('trades.magic'), key: 'magic', width: 70, sortable: true, sorter: (a: any, b: any) => { const x = a.magic, y = b.magic; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); }, fixed: 'left' as const },
  {
    title: t('trades.strategy'), key: 'strategy', width: 150, sortable: true, sorter: (a: any, b: any) => { const x = a.strategy, y = b.strategy; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render: (row: any) => renderStrategyTag(row),
  },
  { title: t('trades.total_pnl'), key: 'total_net_profit', width: 100, sortable: true, sorter: (a: any, b: any) => { const x = a.total_net_profit, y = b.total_net_profit; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) {
      const v = row.total_net_profit ?? 0
      return h('span', { style: { color: v >= 0 ? '#0ecb81' : '#f6465d', fontWeight: 700 } },
        `${v >= 0 ? '+' : ''}$${v.toFixed(2)}`
      )
    }
  },
  { title: t('trades.gross_profit'), key: 'gross_profit', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.gross_profit, y = b.gross_profit; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return h('span', { style: { color: '#0ecb81' } }, `$${row.gross_profit?.toFixed(2)}`) }
  },
  { title: t('trades.gross_loss'), key: 'gross_loss', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.gross_loss, y = b.gross_loss; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return h('span', { style: { color: '#f6465d' } }, `$${row.gross_loss?.toFixed(2)}`) }
  },
  { title: t('trades.pf'), key: 'profit_factor', width: 70, sortable: true,
    sorter: (a: any, b: any) => {
      const na = Number(a.profit_factor), nb = Number(b.profit_factor)
      return (Number.isFinite(na) ? na : -1) - (Number.isFinite(nb) ? nb : -1)
    },
    render(row: any) { return row.profit_factor }
  },
  { title: t('trades.total_trades'), key: 'total_trades', width: 70, sortable: true },
  {
    title: t('trades.long_win_rate'), key: 'long_won_pct', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.long_won_pct, y = b.long_won_pct; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `${row.long_trades} (${row.long_won_pct}%)` }
  },
  {
    title: t('trades.short_win_rate'), key: 'short_won_pct', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.short_won_pct, y = b.short_won_pct; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `${row.short_trades} (${row.short_won_pct}%)` }
  },
  { title: t('trades.total_win_rate'), key: 'win_rate', width: 70, sortable: true, sorter: (a: any, b: any) => { const x = a.win_rate, y = b.win_rate; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `${row.win_rate}%` }
  },
  {
    title: t('trades.avg_profit_label'), key: 'avg_profit_trade', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.avg_profit_trade, y = b.avg_profit_trade; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.avg_profit_trade?.toFixed(2)}` }
  },
  {
    title: t('trades.avg_loss_label'), key: 'avg_loss_trade', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.avg_loss_trade, y = b.avg_loss_trade; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.avg_loss_trade?.toFixed(2)}` }
  },
  { title: t('trades.profit_loss_ratio'), key: 'ratio_avg_profit_loss', width: 90, sortable: true,
    sorter: (a: any, b: any) => Number(a.ratio_avg_profit_loss || 0) - Number(b.ratio_avg_profit_loss || 0) },
  {
    title: t('trades.max_profit'), key: 'largest_profit_trade', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.largest_profit_trade, y = b.largest_profit_trade; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.largest_profit_trade?.toFixed(2)}` }
  },
  {
    title: t('trades.max_loss'), key: 'largest_loss_trade', width: 90, sortable: true, sorter: (a: any, b: any) => { const x = a.largest_loss_trade, y = b.largest_loss_trade; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.largest_loss_trade?.toFixed(2)}` }
  },
  { title: t('trades.avg_duration'), key: 'avg_hold_seconds', width: 80, sortable: true, sorter: (a: any, b: any) => { const x = a.avg_hold_seconds, y = b.avg_hold_seconds; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) {
      const sec = row.avg_hold_seconds ?? 0
      if (sec < 60) return `${sec}s`
      if (sec < 3600) return `${Math.round(sec / 60)}m`
      return `${(sec / 3600).toFixed(1)}h`
    }
  },
  { title: t('trades.consec_win'), key: 'max_consecutive_wins', width: 80, sortable: true },
  { title: t('trades.consec_loss'), key: 'max_consecutive_losses', width: 80, sortable: true },
  { title: t('trades.consec_win_money'), key: 'max_consecutive_wins_pnl', width: 80, sortable: true, sorter: (a: any, b: any) => { const x = a.max_consecutive_wins_pnl, y = b.max_consecutive_wins_pnl; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.max_consecutive_wins_pnl?.toFixed(2)}` }
  },
  { title: t('trades.consec_loss_money'), key: 'max_consecutive_losses_pnl', width: 80, sortable: true, sorter: (a: any, b: any) => { const x = a.max_consecutive_losses_pnl, y = b.max_consecutive_losses_pnl; return typeof x === 'number' && typeof y === 'number' ? x - y : String(x ?? '').localeCompare(String(y ?? ''), undefined, { numeric: true }); },
    render(row: any) { return `$${row.max_consecutive_losses_pnl?.toFixed(2)}` }
  },
])
</script>

<template>
  <n-space vertical size="large">
    <div class="history-header">
      <n-h2 class="history-title">{{ t('trades.title') }}</n-h2>
      <n-space size="small">
        <n-tag :bordered="false" type="info">{{ t('trades.total_count', { count: store.total }) }}</n-tag>
        <n-tag :bordered="false" :type="totalPnl >= 0 ? 'success' : 'error'">{{ t('trades.total_pnl') }}: {{ totalPnl >= 0 ? '+' : '-' }}${{ Math.abs(totalPnl).toFixed(2) }}</n-tag>
        <n-button size="small" secondary :loading="refreshLoading" @click="refresh">
          {{ t('trades.refresh') }}
        </n-button>
      </n-space>
    </div>

    <n-tabs v-model:value="activeTab" type="line" animated>
    <!-- ═══ 成交明细 ═══ -->
      <n-tab-pane name="history" :tab="t('trades.detail_tab')">
        <n-space class="history-search-bar">
          <n-input v-model:value="searchQuery" :placeholder="t('trades.search')"
                   clearable class="search-input">
            <template #prefix>
              <n-icon :component="SearchOutline" />
            </template>
          </n-input>
          <n-select v-model:value="modeFilter" :options="modeFilterOptions" class="mode-filter-select" />
          <n-tag :bordered="false" type="info">{{ t('trades.filtered_count', { count: filteredData.length }) }}</n-tag>
        </n-space>
        <n-data-table v-if="store.loading" :columns="columns" :data="[]" :loading="true" :bordered="true" :max-height="600" />
        <n-empty v-else-if="store.items.length === 0" :description="t('trades.empty')">
          <template #extra>
            <n-text depth="3">{{ t('trades.empty_hint') }}</n-text>
          </template>
        </n-empty>
        <n-alert v-else-if="store.error" type="error" :title="store.error" closable />
        <n-data-table v-else :columns="columns" :data="filteredData" :bordered="true"
                      :max-height="700" striped :single-line="false"
                      v-model:expanded-row-keys="expandedRowKeys"
                      :row-key="(row: any) => row.ticket" />
        <div v-if="!store.loading && store.items.length > 0" class="pagination-bar">
          <n-pagination
            v-model:page="currentPage"
            :page-count="Math.ceil(store.total / pageSize)"
            :page-size="pageSize"
            show-size-picker
            :page-sizes="[20, 50, 100, 200]"
            @update:page="handlePageChange"
            @update:page-size="(s: number) => { pageSize = s; currentPage = 1; handlePageChange(1) }" />
          <n-tag :bordered="false" size="small" type="info">
            {{ t('trades.total_count', { count: store.total }) }}
          </n-tag>
        </div>
      </n-tab-pane>

      <!-- ═══ 策略统计 ═══ -->
      <n-tab-pane name="stats" :tab="t('trades.stats_tab')">
        <!-- 筛选栏 -->
        <n-card size="small" :bordered="true" class="stats-card">
          <n-space align="center" size="medium">
            <n-select v-if="strategyOptions.length"
              v-model:value="selectedStrategies" :options="strategyOptions"
              multiple clearable :placeholder="t('trades.filter_strategy')" class="filter-select" />
            <n-date-picker v-model:value="dateRange" type="daterange" clearable
              :placeholder="t('trades.date_range')" class="filter-datepicker" />
            <n-button type="primary" size="small" @click="loadStats" :loading="statsLoading">
              {{ t('trades.query') }}
            </n-button>
          </n-space>
        </n-card>

        <!-- 加载态 -->
        <template v-if="statsLoading">
          <n-card size="small">
            <n-space vertical size="medium">
              <n-skeleton text :repeat="3" />
              <n-skeleton text class="skeleton-short" />
            </n-space>
          </n-card>
        </template>

        <!-- 空态 -->
        <n-empty v-else-if="!statsData || statsData.summary.total_trades === 0" :description="t('trades.stats_empty')">
          <template #extra>
            <n-text depth="3">{{ t('trades.stats_hint') }}</n-text>
          </template>
        </n-empty>

        <!-- 错误态 -->
        <n-alert v-else-if="statsError" type="error" :title="statsError" closable />

        <!-- 数据态 -->
        <template v-else>
          <!-- 策略雷达评估 -->
          <StrategyRadar :stats="statsData" :selected-strategy="selectedStrategy"
            :selected-version="selectedVersion"
            @select="(v: string) => { selectedStrategy = v; selectedVersion = '' }"
            @select-version="(v: string) => selectedVersion = v" />

          <!-- 汇总指标卡片 -->
          <n-card size="small" :bordered="true" class="stats-card">
            <n-grid :cols="6" :x-gap="16" :y-gap="12">
              <n-gi v-for="card in summaryCards" :key="card.label">
                <n-statistic :label="card.label" tabular-nums>
                  <span v-if="card.color" :style="{ color: card.color, fontWeight: 700 }">
                    {{ card.fmt(card.value) }}
                  </span>
                  <span v-else>{{ card.fmt(card.value) }}</span>
                </n-statistic>
              </n-gi>
            </n-grid>
          </n-card>

          <!-- 分策略透视表 -->
          <n-card size="small" :bordered="true">
            <n-data-table :columns="statsColumns" :data="statsTableData" :bordered="true"
                          :max-height="600" striped :single-line="false" size="small"
                          :scroll-x="1600"
                          v-model:expanded-row-keys="statsExpandedRowKeys"
                          :row-key="(row: any) => row.key || row.strategy" />
          </n-card>
        </template>
      </n-tab-pane>

      <!-- 废票 -->
      <n-tab-pane name="voided" :tab="t('trades.voided_tab')">
        <n-space vertical size="small">
          <n-tag :bordered="false" type="warning">{{ t('trades.voided_count', { count: voidedSignals.length }) }}</n-tag>
          <n-data-table v-if="voidedLoading"
            :columns="voidedColumns" :data="[]" :loading="true" :bordered="true" :max-height="500" />
          <n-empty v-else-if="voidedSignals.length === 0" :description="t('trades.voided_empty')" />
          <n-data-table v-else :columns="voidedColumns" :data="voidedSignals" :bordered="true"
            :max-height="500" striped :single-line="false"
            v-model:expanded-row-keys="voidedExpandedKeys"
            :row-key="(row: any) => row.id" />
        </n-space>
      </n-tab-pane>
    </n-tabs>
  </n-space>
</template>

<style scoped>
.history-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.history-title {
  margin: 0;
}
.history-search-bar {
  margin-bottom: 12px;
}
.search-input {
  width: 360px;
}
.mode-filter-select {
  width: 120px;
}
.stats-card {
  margin-bottom: 12px;
}
.filter-select {
  min-width: 240px;
}
.filter-datepicker {
  min-width: 220px;
}
.skeleton-short {
  width: 60%;
}
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 12px;
}
/* 单行显示 + 全列居中（用户要求：任何单元格不换行，超出以省略号截断） */
:deep(.n-data-table-th) {
  text-align: center;
  white-space: nowrap;
}
:deep(.n-data-table-td) {
  text-align: center;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>