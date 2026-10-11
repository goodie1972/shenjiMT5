// 交易搭子（trader's copilot）store：结论状态 / 原始记录 / WS 实时流
import { defineStore } from 'pinia'
import { ref } from 'vue'
import { getCopilotState, getCopilotRecords } from '@/api/client'
import type { CopilotState, CopilotRecordSummary, CopilotStreamEvent } from '@/types'

export const useCopilotStore = defineStore('copilot', () => {
  const state = ref<CopilotState | null>(null)
  const stateStatus = ref<'empty' | 'ok' | 'unknown'>('unknown')
  const records = ref<CopilotRecordSummary[]>([])
  const recordsStatus = ref<'not_ready' | 'ok' | 'empty' | 'unknown'>('unknown')
  const events = ref<CopilotStreamEvent[]>([])
  const streaming = ref(false)

  async function fetchState() {
    try {
      const res = await getCopilotState()
      state.value = res.state
      stateStatus.value = res.status === 'ok' ? 'ok' : 'empty'
    } catch { /* 保留上次状态 */ }
  }

  async function fetchRecords() {
    try {
      const res = await getCopilotRecords(100)
      records.value = res.records || []
      recordsStatus.value = (res.status === 'not_ready' ? 'not_ready'
        : res.records?.length ? 'ok' : 'empty')
    } catch { /* ignore */ }
  }

  // WS channel "copilot" 事件：stage_started/reasoning_chunk/content_chunk/stage_done/retry/finished/failed
  function applyWsEvent(evt: CopilotStreamEvent) {
    const type = evt.type
    if (type === 'stage_started') {
      streaming.value = true
      events.value.push({ ...evt, ts: Date.now() })
    } else if (type === 'reasoning_chunk' || type === 'content_chunk') {
      streaming.value = true
      const last = events.value[events.value.length - 1]
      if (last && last.type === type && last.stage === evt.stage) {
        last.text = (last.text || '') + (evt.text || '')
      } else {
        events.value.push({ ...evt, ts: Date.now() })
      }
    } else if (type === 'stage_done' || type === 'retry') {
      events.value.push({ ...evt, ts: Date.now() })
    } else if (type === 'finished') {
      events.value.push({ ...evt, ts: Date.now() })
      streaming.value = false
      fetchState()
      fetchRecords()
    } else if (type === 'failed') {
      events.value.push({ ...evt, ts: Date.now() })
      streaming.value = false
    }
    // 防爆内存：只保留最近 500 条事件
    if (events.value.length > 500) events.value.splice(0, events.value.length - 500)
  }

  function clearStream() {
    events.value = []
  }

  return {
    state, stateStatus, records, recordsStatus, events, streaming,
    fetchState, fetchRecords, applyWsEvent, clearStream,
  }
})
