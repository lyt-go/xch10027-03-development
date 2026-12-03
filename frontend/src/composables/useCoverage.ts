import { ref } from 'vue'

import {
  applyBoundaryCorrection,
  claimResurvey,
  completeResurvey,
  issueResurveys,
  loadBoundaryConflicts,
  loadCoverageLedger,
  loadCoverageReport,
  loadPublicationReadiness,
  restoreCoverageCredential,
  reviewBoundaryCorrection,
  signCoverageCredential,
} from '@/api/backend-service'

/**
 * 图层覆盖核验工作台状态：覆盖报告、凭据签收/复原、复测任务、边界更正与发布核对。
 * 所有写操作完成后重新拉取报告，保证深度区间合并与缺口结论始终来自后端。
 */
export function useCoverage() {
  const selectedLayerId = ref<number | null>(null)
  const report = ref<any>(null)
  const readiness = ref<any>(null)
  const conflicts = ref<any[]>([])
  const credentials = ref<any[]>([])
  const resurveys = ref<any[]>([])
  const corrections = ref<any[]>([])
  const restored = ref<any>(null)
  const loading = ref(false)
  const message = ref('')
  const errorMessage = ref('')

  // 凭据签收表单
  const signForm = ref({ benthos_id: '', depth: '', reviewer: '', remark: '' })
  // 复测回填表单
  const completeForm = ref<Record<number, string>>({})
  // 更正申请表单
  const correctionForm = ref({
    applicant_layer_id: '',
    affected_layer_id: '',
    disputed_depth: '',
    applicant: '',
    reason: '',
  })
  const reviewForm = ref({ reviewer: '', opinion: '' })

  function notify(text: string) {
    message.value = text
    errorMessage.value = ''
  }

  function fail(text: string) {
    errorMessage.value = text
    message.value = ''
  }

  async function refresh() {
    if (selectedLayerId.value === null) return
    loading.value = true
    errorMessage.value = ''
    try {
      const layerId = selectedLayerId.value
      const [reportData, readinessData, conflictData, credentialData, resurveyData, correctionData] =
        await Promise.all([
          loadCoverageReport(layerId),
          loadPublicationReadiness(layerId),
          loadBoundaryConflicts(layerId),
          loadCoverageLedger('credentials'),
          loadCoverageLedger('resurveys'),
          loadCoverageLedger('boundary-corrections'),
        ])
      report.value = reportData
      readiness.value = readinessData
      conflicts.value = conflictData.conflicts || []
      credentials.value = (credentialData.items || []).filter(
        (item: any) => Number(item.图层ID) === layerId,
      )
      resurveys.value = (resurveyData.items || []).filter(
        (item: any) => Number(item.图层ID) === layerId,
      )
      corrections.value = correctionData.items || []
    } catch (error) {
      fail(error instanceof Error ? error.message : '覆盖核验数据读取失败')
    } finally {
      loading.value = false
    }
  }

  async function selectLayer(layerId: number) {
    selectedLayerId.value = layerId
    restored.value = null
    await refresh()
  }

  async function submitCredential() {
    if (selectedLayerId.value === null) return
    const result = await signCoverageCredential({
      layer_id: selectedLayerId.value,
      benthos_id: Number(signForm.value.benthos_id),
      depth: signForm.value.depth.trim(),
      reviewer: signForm.value.reviewer.trim(),
      remark: signForm.value.remark,
    })
    if (!result.ok) {
      fail(result.message)
      return
    }
    notify(result.message)
    signForm.value = { benthos_id: '', depth: '', reviewer: '', remark: '' }
    await refresh()
  }

  async function restoreSnapshot(credentialId: number) {
    try {
      restored.value = await restoreCoverageCredential(credentialId)
    } catch (error) {
      fail(error instanceof Error ? error.message : '凭据复原失败')
    }
  }

  async function createResurveys() {
    if (selectedLayerId.value === null) return
    const result = await issueResurveys(selectedLayerId.value)
    notify(result.message)
    await refresh()
  }

  async function claim(taskId: number, surveyor: string) {
    const result = await claimResurvey(taskId, surveyor)
    if (!result.ok) {
      fail(result.message)
      return
    }
    notify(result.message)
    await refresh()
  }

  async function complete(taskId: number) {
    const benthosId = Number(completeForm.value[taskId])
    if (!benthosId) {
      fail('请填写复测产生的本站底栖记录ID')
      return
    }
    const result = await completeResurvey(taskId, benthosId)
    if (!result.ok) {
      fail(result.message)
      return
    }
    notify(result.message)
    completeForm.value[taskId] = ''
    await refresh()
  }

  async function submitCorrection() {
    const result = await applyBoundaryCorrection({
      applicant_layer_id: Number(correctionForm.value.applicant_layer_id),
      affected_layer_id: Number(correctionForm.value.affected_layer_id),
      disputed_depth: correctionForm.value.disputed_depth.trim(),
      applicant: correctionForm.value.applicant.trim(),
      reason: correctionForm.value.reason,
    })
    if (!result.ok) {
      fail(result.message)
      return
    }
    notify(result.message)
    correctionForm.value = {
      applicant_layer_id: '',
      affected_layer_id: '',
      disputed_depth: '',
      applicant: '',
      reason: '',
    }
    await refresh()
  }

  async function reviewCorrection(correctionId: number, approve: boolean) {
    const result = await reviewBoundaryCorrection(correctionId, {
      approve,
      reviewer: reviewForm.value.reviewer.trim() || '复核员',
      opinion: reviewForm.value.opinion,
    })
    if (!result.ok) {
      fail(result.message)
      return
    }
    notify(result.message)
    reviewForm.value = { reviewer: '', opinion: '' }
    await refresh()
  }

  return {
    selectedLayerId,
    report,
    readiness,
    conflicts,
    credentials,
    resurveys,
    corrections,
    restored,
    loading,
    message,
    errorMessage,
    signForm,
    completeForm,
    correctionForm,
    reviewForm,
    selectLayer,
    refresh,
    submitCredential,
    restoreSnapshot,
    createResurveys,
    claim,
    complete,
    submitCorrection,
    reviewCorrection,
  }
}
