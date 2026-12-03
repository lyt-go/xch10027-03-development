import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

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

/** 海洋数据总览看板 */
export async function loadDashboard(): Promise<any> {
  const response = await request('/api/analysis/dashboard')
  if (!response.ok) throw new Error('数据看板读取失败')
  return await response.json()
}

/** 站点地图数据 */
export async function loadStationMap(): Promise<any> {
  const response = await request('/api/analysis/station-map')
  if (!response.ok) throw new Error('站点地图读取失败')
  return await response.json()
}

/** 赤潮预警面板 */
export async function loadRedTidePanel(): Promise<any> {
  const response = await request('/api/analysis/red-tide-panel')
  if (!response.ok) throw new Error('赤潮预警数据读取失败')
  return await response.json()
}

/** 跨模块数据链路查询 */
export async function loadCrossChain(endpoint: string, param: string): Promise<any> {
  const response = await request(`/api/analysis/chain/${endpoint}?${param}`)
  if (!response.ok) throw new Error('数据链路查询失败')
  return await response.json()
}

/** 设备与校准状态 */
export async function loadEquipmentStatus(): Promise<any> {
  const response = await request('/api/analysis/equipment-status')
  if (!response.ok) throw new Error('设备状态读取失败')
  return await response.json()
}

/** 栖息地总览 */
export async function loadHabitatOverview(): Promise<any> {
  const response = await request('/api/analysis/habitat-overview')
  if (!response.ok) throw new Error('栖息地数据读取失败')
  return await response.json()
}

// ── 图层覆盖核验（底栖调查深度段验收） ──

/** 图层深度段覆盖报告：连续覆盖、真实缺口、邻站材料、范围冲突 */
export async function loadCoverageReport(layerId: number): Promise<any> {
  const response = await request(`/api/coverage/layers/${layerId}/report`)
  if (!response.ok) throw new Error('覆盖核验报告读取失败')
  return await response.json()
}

/** 发布前核对：原完整边界可否发布、现有签条、下一笔复测的站和深度 */
export async function loadPublicationReadiness(layerId: number): Promise<any> {
  const response = await request(`/api/coverage/layers/${layerId}/readiness`)
  if (!response.ok) throw new Error('发布核对读取失败')
  return await response.json()
}

/** 未解除的深度段范围冲突（待核定的邻层边界更正） */
export async function loadBoundaryConflicts(layerId: number): Promise<any> {
  const response = await request(`/api/coverage/layers/${layerId}/conflicts`)
  if (!response.ok) throw new Error('范围冲突读取失败')
  return await response.json()
}

/** 审核员凭本站底栖调查深度段签收图层覆盖凭据 */
export async function signCoverageCredential(
  payload: { layer_id: number; benthos_id: number; depth: string; reviewer: string; remark?: string },
): Promise<ActionResult> {
  const response = await request('/api/coverage/credentials', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

/** 复原已签收凭据当时的深度区间与勘验记录快照 */
export async function restoreCoverageCredential(credentialId: number): Promise<any> {
  const response = await request(`/api/coverage/credentials/${credentialId}/restore`)
  if (!response.ok) throw new Error('凭据快照复原失败')
  return await response.json()
}

/** 按真实缺口下发本站现场复测任务 */
export async function issueResurveys(layerId: number): Promise<any> {
  const response = await request(`/api/coverage/layers/${layerId}/resurveys`, { method: 'POST' })
  return await response.json()
}

/** 底栖调查人员凭图层验收凭据领取复测任务 */
export async function claimResurvey(
  taskId: number,
  surveyor: string,
): Promise<ActionResult> {
  const response = await request(`/api/coverage/resurveys/${taskId}/claim`, {
    method: 'POST',
    body: JSON.stringify({ surveyor }),
  })
  return await response.json()
}

/** 回填复测产生的本站底栖记录，关联原样详情页 */
export async function completeResurvey(
  taskId: number,
  benthosId: number,
): Promise<ActionResult> {
  const response = await request(`/api/coverage/resurveys/${taskId}/complete`, {
    method: 'POST',
    body: JSON.stringify({ benthos_id: benthosId }),
  })
  return await response.json()
}

/** 邻层提交边界更正申请（核定前不生效） */
export async function applyBoundaryCorrection(
  payload: {
    applicant_layer_id: number
    affected_layer_id: number
    disputed_depth: string
    applicant: string
    reason?: string
  },
): Promise<ActionResult> {
  const response = await request('/api/coverage/boundary-corrections', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

/** 复核员核定边界更正：通过才改划边界，驳回则维持原边界 */
export async function reviewBoundaryCorrection(
  correctionId: number,
  payload: { approve: boolean; reviewer: string; opinion?: string },
): Promise<ActionResult> {
  const response = await request(`/api/coverage/boundary-corrections/${correctionId}/review`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

/** 覆盖凭据 / 复测任务 / 边界更正清单 */
export async function loadCoverageLedger(kind: 'credentials' | 'resurveys' | 'boundary-corrections'): Promise<any> {
  const response = await request(`/api/coverage/${kind}`)
  if (!response.ok) throw new Error('覆盖核验清单读取失败')
  return await response.json()
}