/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type RelabelItem = {
  标本id: number
  标本编号: string
  旧标签号: string
  新标签号: string | null
  签发状态: string
  签发说明: string
  签发时间: string | null
  更签单号?: string
  当前来源样本?: string
}

export type RelabelOrder = {
  id: number
  更签单号: string
  来源样本: string
  申请人?: string
  附注?: string
  items: RelabelItem[]
  签发数: number
  冲突数: number
  已发标签号: string[]
  签发记录: {
    标本id: number
    标本编号: string
    旧标签号: string
    新标签号: string | null
    来源样本: string
    签发时间: string
    结论: string
  }[]
  签发结果?: Record<string, unknown> | null
  状态: string
  创建时间?: string
  更新时间?: string
}

export type RelabelLabel = {
  标签号: string
  类型: string
  状态: string
  结论: string
  标本id: number
  标本编号: string
  来源样本: string
  旧标签号?: string
  新标签号?: string | null
  更签单id: number
  更签单号: string
}

export type LabelLookup = {
  标签号: string
  类型: string
  状态: string
  结论: string
  原标本: { id: number; 标本编号: string; 来源样本: string }
  原标本id: number
  标本编号: string
  来源样本: string
  原样本: string
  旧标签号: string
  新标签号: string | null
  新签引用: { 标签号: string; 来源样本: string; 签发时间: string } | null
  当前来源样本: string | null
  签发状态: string | null
  更签单: {
    id: number
    更签单号: string
    来源样本: string
    状态: string
    结论: string
  } | null
}

export type SampleSpecimenRegister = {
  样本编号: string
  更签单: {
    id: number
    更签单号: string
    来源样本: string
    状态: string
    签发数: number
    冲突数: number
    已发标签号: string[]
  } | null
  更签单列表?: {
    id: number
    更签单号: string
    来源样本: string
    状态: string
    签发数: number
    冲突数: number
    已发标签号: string[]
  }[]
  已有新签: RelabelItem[]
  未签发: RelabelItem[]
  来源变更: RelabelItem[]
  已移出: RelabelItem[]
  全部标本: {
    标本id: number
    标本编号: string
    当前标签号: string | null
    新签标签: string | null
  }[]
  样本交接清单: {
    交接单号: string
    来源样本: string
    标本id: number
    标本编号: string
    标签号: string
    旧标签号: string
    更签单号: string
    状态: string
  }[]
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
