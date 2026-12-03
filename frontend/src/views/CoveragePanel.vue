<template>
  <section class="coverage-panel" data-testid="coverage-panel">
    <h3 class="dash-title">图层覆盖核验（底栖调查深度段验收）</h3>
    <p class="coverage-rule">
      底栖材料必须属于图层划定站位，邻站同深度不计覆盖；重叠深度只算一次；
      缺口深度段须关联底栖调查原样详情页；审核员凭验收凭据发布已证实连续覆盖的图层。
    </p>

    <div class="layer-picker">
      <label>
        <span>选择图层</span>
        <select
          :value="selectedLayerId ?? ''"
          data-testid="coverage-layer-select"
          @change="onLayerChange(($event.target as HTMLSelectElement).value)"
        >
          <option value="" disabled>请选择待核验图层</option>
          <option v-for="row in layers" :key="String(row.id)" :value="String(row.id)">
            {{ row['图层名称'] }}（{{ row['覆盖海域'] }}｜边界 {{ row['边界深度区间'] || '未设置' }}）
          </option>
        </select>
      </label>
      <button class="btn ghost" type="button" data-testid="coverage-refresh" @click="refresh">刷新核验</button>
    </div>

    <p v-if="loading" class="coverage-hint">正在读取覆盖核验数据…</p>
    <p v-if="errorMessage" class="error-text" data-testid="coverage-error">{{ errorMessage }}</p>
    <p v-if="message" class="ok-text" data-testid="coverage-message">{{ message }}</p>

    <template v-if="report">
      <!-- 覆盖结论 -->
      <div class="coverage-summary">
        <article class="summary-card">
          <span class="summary-label">划定站位 / 边界</span>
          <strong>{{ report.划定站位 }} ｜ {{ report.边界深度区间 }}</strong>
        </article>
        <article class="summary-card" :class="report.连续覆盖 ? 'ok' : 'warn'">
          <span class="summary-label">覆盖结论</span>
          <strong>{{ report.连续覆盖 ? '连续覆盖已证实' : '存在深度缺口' }}</strong>
        </article>
        <article class="summary-card">
          <span class="summary-label">凭据覆盖区间（重叠只计一次）</span>
          <strong>{{ report.凭据覆盖区间.length ? report.凭据覆盖区间.join('、') : '暂无' }}</strong>
        </article>
        <article class="summary-card" :class="report.缺口深度区间.length ? 'warn' : 'ok'">
          <span class="summary-label">真实缺口</span>
          <strong>{{ report.缺口深度区间.length ? report.缺口深度区间.join('、') : '无缺口' }}</strong>
        </article>
      </div>

      <!-- 发布前核对 -->
      <div v-if="readiness" class="readiness-box" :class="readiness.可按原完整边界发布 ? 'ok' : 'warn'">
        <strong>
          发布核对：{{ readiness.可按原完整边界发布 ? '可沿原完整边界发布' : '暂不可发布' }}
        </strong>
        <span v-if="readiness.阻断原因.length" class="block-reasons">
          阻断：{{ readiness.阻断原因.join('；') }}
        </span>
        <span v-if="readiness.下一笔复测" class="next-resurvey">
          下一笔复测：{{ readiness.下一笔复测.站位 }} {{ readiness.下一笔复测.深度区间 }}
          （{{ readiness.下一笔复测.状态 }}{{ readiness.下一笔复测.领取人 ? '／' + readiness.下一笔复测.领取人 : '' }}）
        </span>
        <span v-else class="next-resurvey">无开放复测任务</span>
      </div>

      <!-- 范围冲突 -->
      <div v-if="conflicts.length" class="conflict-box" data-testid="coverage-conflicts">
        <h4>深度段范围冲突（更正未生效，两图层都要求使用）</h4>
        <article v-for="conflict in conflicts" :key="conflict.申请编号" class="conflict-item">
          <span>{{ conflict.申请编号 }} ｜ 争议段 {{ conflict.争议深度区间 }}</span>
          <span>{{ conflict.申请图层 }} → {{ conflict.涉及图层 }} ｜ 状态：{{ conflict.申请状态 }}</span>
          <span class="conflict-desc">{{ conflict.冲突说明 }}</span>
        </article>
      </div>

      <!-- 已签收凭据 -->
      <div class="ledger-block">
        <h4>图层验收凭据（已签收 {{ credentials.length }} 张）</h4>
        <table class="data-table inner-table">
          <thead>
            <tr>
              <th>凭据编号</th><th>深度区间</th><th>划定站位</th><th>底栖详情页</th>
              <th>勘验记录</th><th>签收</th><th>快照复原</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in credentials" :key="String(item.id)">
              <td>{{ item.凭据编号 }}</td>
              <td>{{ item.深度区间 }}</td>
              <td>{{ item.划定站位 }}</td>
              <td><a :href="item.底栖详情页" target="_blank" rel="noreferrer">原样详情页 #{{ item.底栖记录ID }}</a></td>
              <td class="inspection-cell">{{ item.勘验记录 }}</td>
              <td>{{ item.签收人 }}<br />{{ item.签收时间 }}</td>
              <td>
                <button class="link" type="button" @click="restoreSnapshot(Number(item.id))">复原当时记录</button>
              </td>
            </tr>
            <tr v-if="!credentials.length">
              <td colspan="7" class="empty-state">暂无已签收凭据</td>
            </tr>
          </tbody>
        </table>
        <div v-if="restored" class="snapshot-box" data-testid="credential-snapshot">
          <strong>{{ restored.凭据编号 }} 快照复原</strong>
          <span>当时深度区间：{{ restored.快照深度区间 }}（当前：{{ restored.当前深度区间 }}）</span>
          <span>当时勘验记录：{{ restored.快照勘验记录 }}</span>
          <span>签收时边界：{{ restored.快照边界深度区间 }} ｜ 原样详情页：{{ restored.原样详情页 }}</span>
          <span>可复原：{{ restored.可复原 ? '是' : '否' }}</span>
        </div>
      </div>

      <!-- 签收新凭据 -->
      <form class="action-form" @submit.prevent="submitCredential">
        <h4>签收覆盖凭据（仅限本站底栖记录）</h4>
        <div class="form-grid">
          <label><span>底栖记录ID</span>
            <input v-model="signForm.benthos_id" data-testid="sign-benthos-id" placeholder="如 9" required />
          </label>
          <label><span>签收深度区间</span>
            <input v-model="signForm.depth" data-testid="sign-depth" placeholder="如 16-18米" required />
          </label>
          <label><span>签收人</span>
            <input v-model="signForm.reviewer" data-testid="sign-reviewer" placeholder="审核员姓名" required />
          </label>
          <label><span>备注</span>
            <input v-model="signForm.remark" data-testid="sign-remark" placeholder="可选" />
          </label>
        </div>
        <button class="btn primary" type="button" data-testid="sign-submit" @click="submitCredential">
          签收凭据
        </button>
      </form>

      <!-- 缺口与邻站材料 -->
      <div class="ledger-block">
        <h4>缺口深度段与原样详情页关联</h4>
        <table v-if="report.缺口明细.length" class="data-table inner-table">
          <thead><tr><th>缺口区间</th><th>底栖原样详情页</th><th>待办</th><th>开放复测</th></tr></thead>
          <tbody>
            <tr v-for="gap in report.缺口明细" :key="gap.深度区间">
              <td>{{ gap.深度区间 }}</td>
              <td><a :href="gap.关联详情页" target="_blank" rel="noreferrer">{{ gap.关联详情页 }}</a></td>
              <td>{{ gap.待办 }}</td>
              <td>{{ gap.开放复测任务.length ? gap.开放复测任务.join('、') : '未下发' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="coverage-hint">边界深度区间已连续覆盖，无缺口。</p>

        <h4>邻站同深度材料（不能作为本图层覆盖）</h4>
        <table v-if="report.邻站同深度材料.length" class="data-table inner-table">
          <thead><tr><th>底栖记录</th><th>邻站</th><th>深度段</th><th>判定</th></tr></thead>
          <tbody>
            <tr v-for="item in report.邻站同深度材料" :key="String(item.底栖记录ID)">
              <td>#{{ item.底栖记录ID }}</td>
              <td>{{ item.调查站点 }}</td>
              <td>{{ item.采样深度段 }}</td>
              <td class="warn-text">{{ item.说明 }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="coverage-hint">无邻站同深度材料。</p>
      </div>

      <!-- 现场复测任务 -->
      <div class="ledger-block">
        <h4>现场复测任务（底栖调查人员凭验收凭据领取）</h4>
        <button class="btn" type="button" data-testid="issue-resurvey" @click="createResurveys">
          按真实缺口下发复测
        </button>
        <table v-if="resurveys.length" class="data-table inner-table">
          <thead>
            <tr><th>任务编号</th><th>站位</th><th>缺口区间</th><th>关联凭据</th><th>状态</th><th>领取</th><th>回填本站底栖记录</th></tr>
          </thead>
          <tbody>
            <tr v-for="task in resurveys" :key="String(task.id)">
              <td>{{ task.任务编号 }}</td>
              <td>{{ task.划定站位 }}</td>
              <td>{{ task.缺口深度区间 }}</td>
              <td>{{ task.关联凭据编号 }}</td>
              <td>{{ task.status }}</td>
              <td>
                <button
                  v-if="task.status === '待领取'"
                  class="link"
                  type="button"
                  :data-testid="`claim-${task.id}`"
                  @click="claim(Number(task.id), '杨底栖')"
                >领取</button>
                <span v-else>{{ task.领取人 }} ｜ {{ task.领取时间 }}</span>
              </td>
              <td>
                <template v-if="task.status === '已领取'">
                  <input
                    v-model="completeForm[Number(task.id)]"
                    :data-testid="`complete-${task.id}`"
                    placeholder="复测底栖记录ID"
                    class="small-input"
                  />
                  <button class="link" type="button" @click="complete(Number(task.id))">回填完成</button>
                </template>
                <a v-else-if="task.复测底栖记录ID" :href="task.底栖详情页" target="_blank" rel="noreferrer">
                  #{{ task.复测底栖记录ID }}
                </a>
                <span v-else>—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <!-- 边界更正申请与核定 -->
      <div class="ledger-block">
        <h4>邻层边界更正（核定前不生效，原边界保持不变）</h4>
        <table v-if="corrections.length" class="data-table inner-table">
          <thead>
            <tr><th>申请编号</th><th>申请图层</th><th>涉及图层</th><th>争议深度段</th><th>状态</th><th>核定</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in corrections" :key="String(item.id)">
              <td>{{ item.申请编号 }}</td>
              <td>{{ item.申请图层名称 }}</td>
              <td>{{ item.涉及图层名称 }}</td>
              <td>{{ item.争议深度区间 }}</td>
              <td>{{ item.status }}</td>
              <td>
                <template v-if="item.status === '待核定'">
                  <input v-model="reviewForm.reviewer" placeholder="核定人" class="small-input" />
                  <input v-model="reviewForm.opinion" placeholder="核定意见" class="small-input wide" />
                  <button class="link ok-text" type="button" @click="reviewCorrection(Number(item.id), true)">通过</button>
                  <button class="link warn-text" type="button" @click="reviewCorrection(Number(item.id), false)">驳回</button>
                </template>
                <span v-else>{{ item.核定人 }}：{{ item.核定意见 }}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <form class="action-form" @submit.prevent="submitCorrection">
          <h4>提交边界更正申请</h4>
          <div class="form-grid">
            <label><span>申请图层ID</span>
              <input v-model="correctionForm.applicant_layer_id" data-testid="corr-applicant" placeholder="如 6" required />
            </label>
            <label><span>涉及图层ID</span>
              <input v-model="correctionForm.affected_layer_id" data-testid="corr-affected" placeholder="如 5" required />
            </label>
            <label><span>争议深度区间</span>
              <input v-model="correctionForm.disputed_depth" data-testid="corr-depth" placeholder="如 14-16米" required />
            </label>
            <label><span>申请人</span>
              <input v-model="correctionForm.applicant" data-testid="corr-applicant-person" placeholder="申请人" required />
            </label>
            <label class="full-width"><span>申请说明</span>
              <input v-model="correctionForm.reason" data-testid="corr-reason" placeholder="拟改划说明" />
            </label>
          </div>
          <button class="btn primary" type="button" data-testid="corr-submit" @click="submitCorrection">
            提交更正申请
          </button>
        </form>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { useCoverage } from '@/composables/useCoverage'

type EntryRowLike = { id: number | string; [key: string]: unknown }

const props = defineProps<{ layers: EntryRowLike[] }>()

const {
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
} = useCoverage()

function onLayerChange(value: string) {
  if (value) void selectLayer(Number(value))
}

// 仅列出设置了边界深度区间的图层，避免无边界图层进入深度段核验。
const layers = props.layers.filter((row) => Boolean(row['边界深度区间']))
</script>

<style scoped>
.coverage-panel {
  background: linear-gradient(135deg, #eef7f1 0%, #f4faf6 100%);
  border: 1px solid #b7e0c8;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
}
.coverage-rule {
  font-size: 12px;
  color: #4a6b57;
  margin: 6px 0 12px;
  line-height: 1.6;
}
.layer-picker {
  display: flex;
  gap: 12px;
  align-items: flex-end;
  margin-bottom: 12px;
}
.layer-picker label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #555;
}
.layer-picker select {
  min-width: 320px;
  padding: 6px 8px;
  border: 1px solid #9fc7ad;
  border-radius: 4px;
}
.coverage-summary {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}
.summary-card {
  background: #fff;
  border-radius: 6px;
  padding: 10px 12px;
  border-left: 3px solid #7f8c8d;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.summary-card.ok { border-left-color: #27ae60; }
.summary-card.warn { border-left-color: #e67e22; }
.summary-label { font-size: 12px; color: #777; }
.readiness-box {
  border-radius: 6px;
  padding: 10px 12px;
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}
.readiness-box.ok { background: #e8f8f0; border: 1px solid #2ecc71; }
.readiness-box.warn { background: #fef5e7; border: 1px solid #f39c12; }
.block-reasons, .next-resurvey { font-size: 12px; color: #555; }
.conflict-box {
  background: #fdecea;
  border: 1px solid #e74c3c;
  border-radius: 6px;
  padding: 10px 12px;
  margin-bottom: 12px;
}
.conflict-box h4 { margin: 0 0 8px; color: #c0392b; font-size: 13px; }
.conflict-item { display: flex; flex-direction: column; gap: 2px; font-size: 12px; }
.conflict-desc { color: #922b21; }
.ledger-block {
  background: #fff;
  border-radius: 6px;
  padding: 12px;
  margin-bottom: 12px;
}
.ledger-block h4 { margin: 0 0 8px; font-size: 13px; color: #1a5276; }
.inner-table { font-size: 12px; }
.inspection-cell { max-width: 260px; }
.action-form {
  background: #f8fbf9;
  border: 1px dashed #9fc7ad;
  border-radius: 6px;
  padding: 12px;
  margin-top: 10px;
}
.action-form h4 { margin: 0 0 8px; font-size: 13px; color: #1a5276; }
.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px 12px;
  margin-bottom: 10px;
}
.form-grid label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #555; }
.form-grid .full-width { grid-column: 1 / -1; }
.form-grid input, .small-input {
  padding: 5px 8px;
  border: 1px solid #b7d3c1;
  border-radius: 4px;
  font-size: 12px;
}
.small-input { width: 110px; margin-right: 6px; }
.small-input.wide { width: 180px; }
.snapshot-box {
  margin-top: 8px;
  background: #eaf4fe;
  border: 1px solid #85c1e9;
  border-radius: 6px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
}
.coverage-hint { font-size: 12px; color: #7f8c8d; }
.ok-text { color: #1e8449; font-size: 12px; }
.warn-text { color: #c0392b; font-size: 12px; }
</style>
