<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button
          v-if="isSpecimen"
          class="btn"
          data-testid="open-label-lookup"
          type="button"
          @click="openLabelLookup"
        >
          旧标签查询
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div v-if="isSpecimen && selectedIds.length" class="batch-bar" data-testid="batch-bar">
      <span>已选 {{ selectedIds.length }} 份标本</span>
      <button class="btn primary" data-testid="open-relabel" type="button" @click="openRelabel">
        批量更签
      </button>
      <button class="btn ghost" type="button" @click="clearSelection">取消选择</button>
    </div>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-if="isSpecimen" class="select-cell">
            <input
              type="checkbox"
              data-testid="select-all"
              :checked="allSelected"
              @change="toggleAll"
            />
          </th>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-if="isSpecimen" class="select-cell">
            <input
              type="checkbox"
              :data-testid="`select-${row.id}`"
              :checked="selectedIds.includes(Number(row.id))"
              @change="toggleRow(Number(row.id))"
            />
          </td>
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="isSample"
              class="link"
              type="button"
              :data-testid="`sample-register-${row.id}`"
              @click="openSampleRegister(row)"
            >
              更签登记
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2 + (isSpecimen ? 1 : 0)" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="showRelabel" class="modal-backdrop" data-testid="relabel-modal">
      <form class="modal" @submit.prevent="submitRelabel">
        <h3>批量更签</h3>
        <p class="page-desc">
          为选中的 {{ selectedRows.length }} 份标本建立一张更签单，签发时按标本实际的来源样本出签。
        </p>
        <label class="create-field">
          <span>来源样本</span>
          <input v-model="relabelSource" data-testid="relabel-source" required />
        </label>
        <label
          v-for="row in selectedRows"
          :key="String(row.id)"
          class="create-field"
        >
          <span>{{ row['标本编号'] }}（{{ row['来源样本'] }}）原标签号</span>
          <input
            v-model="relabelOldLabels[Number(row.id)]"
            :data-testid="`relabel-old-${row.id}`"
            placeholder="填写原标签号，用于换签后溯源"
          />
        </label>
        <label class="create-field">
          <span>附注</span>
          <input v-model="relabelRemark" data-testid="relabel-remark" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showRelabel = false">取消</button>
          <button class="btn" data-testid="submit-relabel" type="submit" :disabled="busy">
            {{ busy ? '提交中…' : '建立更签单' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="order" class="modal-backdrop" data-testid="receipt-modal">
      <div class="modal receipt">
        <h3>更签回执 {{ order['更签单号'] }}</h3>
        <dl class="receipt-summary">
          <dt>来源样本</dt><dd data-testid="receipt-source">{{ order['来源样本'] }}</dd>
          <dt>更签状态</dt><dd data-testid="receipt-status">{{ order['状态'] }}</dd>
          <dt>已发标签号</dt>
          <dd data-testid="receipt-issued">{{ order['已发标签号'].join('、') || '—' }}</dd>
          <dt>签发 / 冲突</dt><dd>{{ order['签发数'] }} / {{ order['冲突数'] }}</dd>
        </dl>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr><th>标本编号</th><th>旧标签号</th><th>新标签号</th><th>签发状态</th><th>说明</th></tr>
          </thead>
          <tbody>
            <tr
              v-for="item in order.items"
              :key="String(item['标本id'])"
              :data-testid="`receipt-item-${item['标本id']}`"
            >
              <td>{{ item['标本编号'] }}</td>
              <td>{{ item['旧标签号'] }}</td>
              <td>{{ item['新标签号'] || '—' }}</td>
              <td>{{ item['签发状态'] }}</td>
              <td>{{ item['签发说明'] }}</td>
            </tr>
          </tbody>
        </table></div>
        <p v-if="receiptMessage" class="page-desc" data-testid="receipt-message">{{ receiptMessage }}</p>
        <div class="page-actions">
          <button
            class="btn primary"
            data-testid="issue-relabel"
            type="button"
            :disabled="busy || !pendingItems.length"
            @click="issuePending"
          >
            {{ busy ? '签发中…' : `签发未签（${pendingItems.length}）` }}
          </button>
          <button
            class="btn"
            data-testid="resume-relabel"
            type="button"
            :disabled="busy || !pendingItems.length"
            @click="resumeOrder"
          >
            继续原更签单
          </button>
          <button class="btn" data-testid="close-receipt" type="button" @click="closeReceipt">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="showLabelLookup" class="modal-backdrop" data-testid="label-modal">
      <form class="modal" @submit.prevent="submitLabelLookup">
        <h3>旧标签查询</h3>
        <label class="create-field">
          <span>标签号</span>
          <input v-model="labelQuery" data-testid="label-query" required placeholder="扫描或输入旧标签号" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showLabelLookup = false">关闭</button>
          <button class="btn primary" data-testid="submit-label-query" type="submit" :disabled="busy">
            查询
          </button>
        </div>
        <div v-if="labelResult" class="label-result" data-testid="label-result">
          <dl class="receipt-summary">
            <dt>标签号</dt><dd>{{ labelResult['标签号'] }}（{{ labelResult['类型'] }}）</dd>
            <dt>原标本</dt><dd data-testid="label-specimen">{{ labelResult['原标本']['标本编号'] }}</dd>
            <dt>原样本</dt><dd>{{ labelResult['原样本'] }}</dd>
            <dt>实际结论</dt><dd data-testid="label-conclusion">{{ labelResult['结论'] }}</dd>
            <dt>新签引用</dt>
            <dd data-testid="label-new-ref">
              {{ labelResult['新签引用'] ? `${labelResult['新签引用']['标签号']}（${labelResult['新签引用']['来源样本']}）` : '—' }}
            </dd>
            <dt>更签单</dt><dd>{{ labelResult['更签单'] ? labelResult['更签单']['更签单号'] : '—' }}</dd>
          </dl>
        </div>
      </form>
    </div>

    <div v-if="sampleRegister" class="modal-backdrop" data-testid="sample-register-modal">
      <div class="modal receipt">
        <h3>样本 {{ sampleRegister['样本编号'] }} 更签登记</h3>
        <p class="page-desc">
          只显示本次更签已实际发出新签的标本；未签发和来源变更的标本单独列出。
        </p>
        <div v-if="sampleRegister['更签单']" class="receipt-summary-line">
          <span>更签单 {{ sampleRegister['更签单']['更签单号'] }}</span>
          <span>状态 {{ sampleRegister['更签单']['状态'] }}</span>
          <span data-testid="sample-issued-labels">
            已发标签 {{ sampleRegister['更签单']['已发标签号'].join('、') || '—' }}
          </span>
        </div>
        <div class="table-scroll"><table class="data-table">
          <thead>
            <tr><th>已有新签标本</th><th>旧标签号</th><th>新标签号</th><th>签发说明</th></tr>
          </thead>
          <tbody>
            <tr
              v-for="item in sampleRegister['已有新签']"
              :key="String(item['标本id'])"
              :data-testid="`sample-new-${item['标本id']}`"
            >
              <td>{{ item['标本编号'] }}</td>
              <td>{{ item['旧标签号'] }}</td>
              <td>{{ item['新标签号'] }}</td>
              <td>{{ item['签发说明'] }}</td>
            </tr>
            <tr v-if="!sampleRegister['已有新签'].length">
              <td colspan="4" class="empty-state">本次更签尚无已发出的新签</td>
            </tr>
          </tbody>
        </table></div>
        <div v-if="sampleRegister['未签发'].length" class="conflict-list" data-testid="sample-pending">
          <span>本次未签发：</span>
          <span v-for="item in sampleRegister['未签发']" :key="String(item['标本id'])">
            {{ item['标本编号'] }}（{{ item['签发状态'] }}）
          </span>
        </div>
        <div v-if="sampleRegister['来源变更'].length" class="conflict-list" data-testid="sample-conflicts">
          <span>来源变更未签发：</span>
          <span v-for="item in sampleRegister['来源变更']" :key="String(item['标本id'])">
            {{ item['标本编号'] }}（{{ item['签发说明'] }}）
          </span>
        </div>
        <div v-if="sampleRegister['已移出'].length" class="conflict-list" data-testid="sample-moved-out">
          <span>签发后已改归属：</span>
          <span v-for="item in sampleRegister['已移出']" :key="String(item['标本id'])">
            {{ item['标本编号'] }}（{{ item['签发说明'] }}）
          </span>
        </div>
        <p class="page-desc">样本交接清单共 {{ sampleRegister['样本交接清单'].length }} 条，签发结果按实际核收标本同步。</p>
        <div class="page-actions">
          <button class="btn" data-testid="close-sample-register" type="button" @click="sampleRegister = null">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="receiptMessage && !order" class="batch-bar" data-testid="receipt-flash">
      <span>{{ receiptMessage }}</span>
    </div>
    <div v-if="latestOrders.length && isSpecimen" class="order-strip" data-testid="relabel-orders">
      <span>更签单：</span>
      <button
        v-for="item in latestOrders"
        :key="item.id"
        class="link"
        type="button"
        :data-testid="`open-order-${item.id}`"
        @click="openOrder(item.id)"
      >
        {{ item['更签单号'] }}（{{ item['状态'] }}，{{ item['签发数'] }}/{{ item['items'].length }}）
      </button>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  createRelabelOrder,
  downloadEntries,
  getRelabelOrder,
  issueRelabelOrder,
  listEntries,
  listRelabelOrders,
  lookupLabel,
  moduleMeta,
  resumeRelabelOrder,
  runAction as applyAction,
  sampleSpecimenRegister,
} from '@/api/backend-service'
import type { EntryRow, LabelLookup, RelabelOrder, SampleSpecimenRegister } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

const isSpecimen = computed(() => meta.key === 'specimen')
const isSample = computed(() => meta.key === 'sample')

// ---- 多选与更签回执 ----
const selectedIds = ref<number[]>([])
const selectedRows = computed(() =>
  rows.value.filter((row) => selectedIds.value.includes(Number(row.id))),
)
const allSelected = computed(
  () => rows.value.length > 0 && selectedIds.value.length === rows.value.length,
)
const showRelabel = ref(false)
const relabelSource = ref('')
const relabelOldLabels = ref<Record<number, string>>({})
const relabelRemark = ref('')
const order = ref<RelabelOrder | null>(null)
const latestOrders = ref<RelabelOrder[]>([])
const receiptMessage = ref('')
const busy = ref(false)
const pendingItems = computed(() =>
  (order.value?.items ?? []).filter(
    (item) => item['签发状态'] === '待签发' || item['签发状态'] === '签发中',
  ),
)

function toggleRow(id: number) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter((value) => value !== id)
    : [...selectedIds.value, id]
}
function toggleAll(event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  selectedIds.value = checked ? rows.value.map((row) => Number(row.id)) : []
}
function clearSelection() {
  selectedIds.value = []
}

function openRelabel() {
  if (!selectedRows.value.length) return
  relabelSource.value = String(selectedRows.value[0]['来源样本'] ?? '')
  relabelOldLabels.value = Object.fromEntries(
    selectedRows.value.map((row) => [
      Number(row.id),
      String(row['当前标签号'] ?? row['新签标签'] ?? ''),
    ]),
  )
  relabelRemark.value = ''
  errorMessage.value = ''
  showRelabel.value = true
}

async function submitRelabel() {
  busy.value = true
  errorMessage.value = ''
  try {
    const result = await createRelabelOrder(
      relabelSource.value,
      selectedRows.value.map((row) => ({
        id: Number(row.id),
        oldLabel: relabelOldLabels.value[Number(row.id)] || '',
      })),
      relabelRemark.value,
    )
    if (!result.ok || !result.entry) throw new Error(result.message)
    order.value = result.entry
    receiptMessage.value = result.message
    showRelabel.value = false
    clearSelection()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '建立更签单失败'
  } finally {
    busy.value = false
  }
}

async function issuePending() {
  if (!order.value) return
  busy.value = true
  try {
    const result = await issueRelabelOrder(order.value.id, [])
    receiptMessage.value = result.message
    if (result.entry) order.value = result.entry
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '签发失败'
  } finally {
    busy.value = false
  }
}

async function resumeOrder() {
  if (!order.value) return
  busy.value = true
  try {
    const result = await resumeRelabelOrder(order.value.id)
    receiptMessage.value = result.message
    if (result.entry) order.value = result.entry
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '继续签发失败'
  } finally {
    busy.value = false
  }
}

function closeReceipt() {
  order.value = null
  receiptMessage.value = ''
}

async function openOrder(orderId: number) {
  try {
    order.value = await getRelabelOrder(orderId)
    receiptMessage.value = ''
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '更签单读取失败'
  }
}

// ---- 旧标签查询 ----
const showLabelLookup = ref(false)
const labelQuery = ref('')
const labelResult = ref<LabelLookup | null>(null)

function openLabelLookup() {
  labelQuery.value = ''
  labelResult.value = null
  errorMessage.value = ''
  showLabelLookup.value = true
}

async function submitLabelLookup() {
  busy.value = true
  errorMessage.value = ''
  try {
    labelResult.value = await lookupLabel(labelQuery.value.trim())
  } catch (error) {
    labelResult.value = null
    errorMessage.value = error instanceof Error ? error.message : '标签查询失败'
  } finally {
    busy.value = false
  }
}

// ---- 样本页更签登记 ----
const sampleRegister = ref<SampleSpecimenRegister | null>(null)

async function openSampleRegister(row: EntryRow) {
  errorMessage.value = ''
  try {
    sampleRegister.value = await sampleSpecimenRegister(String(row['样本编号'] ?? ''))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '更签登记读取失败'
  }
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
    selectedIds.value = selectedIds.value.filter((id) =>
      rows.value.some((row) => Number(row.id) === id),
    )
    if (isSpecimen.value) {
      latestOrders.value = (await listRelabelOrders()).slice(-5).reverse()
    }
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
