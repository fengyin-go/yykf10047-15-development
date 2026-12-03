import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  OverviewResult,
  PageResult,
  RelabelOrder,
  LabelLookup,
  SampleSpecimenRegister,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ---- 标本多选更签 ----

export type RelabelSelection = {
  id: number
  oldLabel?: string
}

export async function createRelabelOrder(
  sourceSample: string,
  selections: RelabelSelection[],
  remark = '',
): Promise<ActionResult & { entry?: RelabelOrder }> {
  const values: Record<string, unknown> = {
    来源样本: sourceSample,
    items: selections.map((item) => ({
      标本id: item.id,
      旧标签号: item.oldLabel || '',
    })),
    附注: remark,
  }
  const response = await request('/api/specimen/relabel-orders', {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function issueRelabelOrder(
  orderId: number,
  specimenIds: number[] = [],
): Promise<ActionResult & { entry?: RelabelOrder }> {
  const response = await request(`/api/specimen/relabel-orders/${orderId}/issue`, {
    method: 'POST',
    body: JSON.stringify({ specimen_ids: specimenIds }),
  })
  return await response.json()
}

export async function resumeRelabelOrder(
  orderId: number,
): Promise<ActionResult & { entry?: RelabelOrder }> {
  const response = await request(`/api/specimen/relabel-orders/${orderId}/resume`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
  return await response.json()
}

export async function getRelabelOrder(orderId: number): Promise<RelabelOrder> {
  const response = await request(`/api/specimen/relabel-orders/${orderId}`)
  if (!response.ok) throw new Error('更签单读取失败')
  return await response.json()
}

export async function listRelabelOrders(
  sourceSample = '',
): Promise<RelabelOrder[]> {
  const query = new URLSearchParams()
  if (sourceSample) query.set('source_sample', sourceSample)
  const response = await request(`/api/specimen/relabel-orders?${query}`)
  if (!response.ok) throw new Error('更签单读取失败')
  const payload: PageResult = await response.json()
  return payload.items as unknown as RelabelOrder[]
}

export async function lookupLabel(labelNo: string): Promise<LabelLookup> {
  const response = await request(
    `/api/specimen/labels/${encodeURIComponent(labelNo)}`,
  )
  if (response.status === 404) {
    throw new Error(`未找到标签 ${labelNo}`)
  }
  if (!response.ok) throw new Error('旧标签查询失败')
  return await response.json()
}

export async function sampleSpecimenRegister(
  sampleNo: string,
): Promise<SampleSpecimenRegister> {
  const response = await request(
    `/api/sample/${encodeURIComponent(sampleNo)}/specimen-register`,
  )
  if (!response.ok) throw new Error('样本标本更签登记读取失败')
  return await response.json()
}
