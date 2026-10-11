<script setup lang="ts">
// 交易搭子（trader's copilot）— 导航栏顶层独立模块（advisory，不下单）
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useMessage } from 'naive-ui'
import { ChatbubblesOutline, RefreshOutline, PlayOutline } from '@vicons/ionicons5'
import { useCopilotStore } from '@/stores/copilot'
import { wsClient } from '@/api/websocket'
import { runCopilotAnalysis, getCopilotRecord } from '@/api/client'

const { t } = useI18n()
const copilot = useCopilotStore()
const message = useMessage()

const analyzing = ref(false)
const recordDetail = ref<Record<string, any> | null>(null)
const showRecord = ref(false)

const dirColor: Record<string, string> = {
  long: '#22c55e', short: '#f6465d', neutral: '#8b8f97',
}

function dirLabel(d?: string | null) {
  if (!d) return '—'
  const map: Record<string, string> = { long: 'copilot.dir_long', short: 'copilot.dir_short', neutral: 'copilot.dir_neutral' }
  return map[d] ? t(map[d]) : d
}
function regimeLabel(r?: string | null) {
  return r || '—'
}

const activeTab = ref('stream')
const streamText = computed(() => copilot.events)

async function analyze() {
  analyzing.value = true
  try {
    const res = await runCopilotAnalysis('M15')
    if (res.status === 'not_ready') {
      message.info(res.detail || t('copilot.not_ready'))
    } else {
      message.success(t('copilot.analyze_started'))
    }
  } catch {
    message.error(t('copilot.analyze_fail'))
  }
  analyzing.value = false
}

async function refresh() {
  copilot.fetchState()
  copilot.fetchRecords()
}

async function openRecord(name: string) {
  try {
    recordDetail.value = await getCopilotRecord(name)
    showRecord.value = true
  } catch {
    message.error(t('copilot.record_load_fail'))
  }
}

function fmtTime(ts?: number) {
  if (!ts) return ''
  const d = new Date(ts)
  return d.toLocaleTimeString()
}

let unsub: (() => void) | null = null
onMounted(() => {
  copilot.fetchState()
  copilot.fetchRecords()
  unsub = wsClient.on('copilot', (msg) => copilot.applyWsEvent(msg.data))
})
onUnmounted(() => {
  unsub?.()
})
</script>

<template>
  <div>
    <n-page-header :subtitle="$t('copilot.subtitle')">
      <template #title>
        <n-space align="center" size="small">
          <n-icon :color="'#f0b90b'" size="28"><ChatbubblesOutline /></n-icon>
          <span>{{ $t('copilot.title') }}</span>
          <n-tag size="small" :bordered="false" type="info">{{ $t('copilot.advisory_tag') }}</n-tag>
        </n-space>
      </template>
      <template #extra>
        <n-space>
          <n-button size="small" :loading="analyzing" @click="analyze">
            <template #icon><n-icon><PlayOutline /></n-icon></template>
            {{ $t('copilot.analyze') }}
          </n-button>
          <n-button size="small" @click="refresh">
            <template #icon><n-icon><RefreshOutline /></n-icon></template>
            {{ $t('copilot.refresh') }}
          </n-button>
        </n-space>
      </template>
    </n-page-header>

    <n-alert v-if="copilot.stateStatus !== 'ok'" type="default" :show-icon="false" style="margin-top: 12px;">
      {{ $t('copilot.empty_state_hint') }}
    </n-alert>

    <n-tabs v-model:value="activeTab" type="line" style="margin-top: 12px;">
      <!-- 实时流 -->
      <n-tab-pane name="stream" :tab="$t('copilot.tab_stream')">
        <n-space justify="end" style="margin-bottom: 8px;">
          <n-button v-if="copilot.events.length" size="tiny" quaternary @click="copilot.clearStream()">
            {{ $t('copilot.clear_stream') }}
          </n-button>
        </n-space>
        <n-empty v-if="!copilot.events.length" :description="$t('copilot.empty_stream')" style="margin-top: 40px;">
          <template #icon>
            <n-icon :color="'#f0b90b'" size="48"><ChatbubblesOutline /></n-icon>
          </template>
        </n-empty>
        <div v-else class="stream-box">
          <div v-for="(ev, i) in streamText" :key="i" class="stream-item">
            <span class="stream-time">{{ fmtTime(ev.ts) }}</span>
            <n-tag size="tiny" :bordered="false"
                   :type="ev.type === 'failed' ? 'error' : ev.type === 'finished' ? 'success' : ev.type === 'retry' ? 'warning' : 'info'">
              {{ ev.type }}
            </n-tag>
            <span v-if="ev.stage" class="stream-stage">{{ ev.stage }}</span>
            <pre v-if="ev.text" class="stream-text">{{ ev.text }}</pre>
          </div>
        </div>
      </n-tab-pane>

      <!-- 决策卡 -->
      <n-tab-pane name="decision" :tab="$t('copilot.tab_decision')">
        <n-empty v-if="copilot.stateStatus !== 'ok' || !copilot.state" :description="$t('copilot.empty_state')" style="margin-top: 40px;" />
        <n-card v-else embedded style="max-width: 640px;">
          <n-descriptions :column="2" size="small" bordered>
            <n-descriptions-item :label="$t('copilot.direction')">
              <n-tag size="small" :bordered="false" :color="{ color: dirColor[copilot.state?.direction || 'neutral'], textColor: '#fff' }">
                {{ dirLabel(copilot.state?.direction) }}
              </n-tag>
            </n-descriptions-item>
            <n-descriptions-item :label="$t('copilot.regime')">{{ regimeLabel(copilot.state?.regime) }}</n-descriptions-item>
            <n-descriptions-item :label="$t('copilot.confidence')">
              {{ copilot.state?.confidence != null ? (copilot.state.confidence * 100).toFixed(0) + '%' : '—' }}
            </n-descriptions-item>
            <n-descriptions-item :label="$t('copilot.updated_at')">{{ copilot.state?.updated_at || '—' }}</n-descriptions-item>
            <n-descriptions-item :label="$t('copilot.reason')" :span="2">{{ copilot.state?.reason || '—' }}</n-descriptions-item>
          </n-descriptions>
        </n-card>
      </n-tab-pane>

      <!-- 原始记录 -->
      <n-tab-pane name="records" :tab="$t('copilot.tab_records')">
        <n-empty v-if="copilot.recordsStatus !== 'ok' || !copilot.records.length" :description="$t('copilot.empty_records')" style="margin-top: 40px;" />
        <n-table v-else size="small" :single-line="false" striped>
          <thead>
            <tr>
              <th>{{ $t('copilot.col_time') }}</th>
              <th>{{ $t('copilot.col_tf') }}</th>
              <th>{{ $t('copilot.direction') }}</th>
              <th>{{ $t('copilot.regime') }}</th>
              <th>{{ $t('copilot.col_outcome') }}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in copilot.records" :key="r.name">
              <td class="mono">{{ r.ts || r.name }}</td>
              <td>{{ r.tf || '—' }}</td>
              <td>{{ dirLabel(r.direction) }}</td>
              <td>{{ regimeLabel(r.regime) }}</td>
              <td>{{ r.outcome || '—' }}</td>
              <td>
                <n-button size="tiny" quaternary type="primary" @click="openRecord(r.name)">
                  {{ $t('copilot.record_view') }}
                </n-button>
              </td>
            </tr>
          </tbody>
        </n-table>
      </n-tab-pane>
    </n-tabs>

    <!-- 记录详情 -->
    <n-modal v-model:show="showRecord" preset="card" :title="$t('copilot.record_detail')" style="width: 70vw;">
      <pre class="record-json">{{ JSON.stringify(recordDetail, null, 2) }}</pre>
    </n-modal>
  </div>
</template>

<style scoped>
.stream-box {
  max-height: 60vh;
  overflow-y: auto;
  border: 1px solid var(--n-border-color, #2d3139);
  border-radius: 6px;
  padding: 8px;
}
.stream-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding: 2px 0;
  flex-wrap: wrap;
}
.stream-time {
  font-family: var(--font-mono);
  font-size: 11px;
  color: #8b8f97;
  min-width: 64px;
}
.stream-stage {
  font-size: 12px;
  color: #f0b90b;
}
.stream-text {
  flex-basis: 100%;
  margin: 0 0 4px 72px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-secondary, #aaa);
  font-family: var(--font-mono);
}
.mono {
  font-family: var(--font-mono);
  font-size: 11px;
}
.record-json {
  max-height: 65vh;
  overflow: auto;
  font-size: 12px;
  line-height: 1.5;
  font-family: var(--font-mono);
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
