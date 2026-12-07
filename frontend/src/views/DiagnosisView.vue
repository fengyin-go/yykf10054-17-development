<template>
  <section class="page diagnosis-page" data-module="diagnosis">
    <header class="page-head">
      <div>
        <h2>在装部件诊断</h2>
        <p class="page-desc">
          按设备与安装位置检索<strong>实装记录</strong>上的部件，结果按真实故障得分排序并附测点判定依据；
          同型号但未装到本泵的部件不会成为处置对象。预测会保存附依据的疑似部件，并贯通离机检验委托的核对与办理。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="diag-refresh" type="button" :disabled="busy === 'load'" @click="bootstrap">
          {{ busy === 'load' ? '加载中…' : '刷新数据' }}
        </button>
      </div>
    </header>

    <p v-if="notice" class="notice" :class="notice.ok ? 'notice-ok' : 'notice-err'" role="status" data-testid="notice">
      {{ notice.text }}
      <button class="link" type="button" @click="notice = null">关闭</button>
    </p>

    <!-- 检索条件 -->
    <form class="filter-bar diag-filter" @submit.prevent="runQuery">
      <label class="filter-item">
        <span>设备（泵）</span>
        <select v-model="device" data-testid="diag-device" @change="onDeviceChange">
          <option v-for="d in devices" :key="d.设备编号" :value="d.设备编号">
            {{ d.设备编号 }} {{ d.设备名称 }}
          </option>
        </select>
      </label>
      <label class="filter-item">
        <span>安装位置</span>
        <select v-model="position" data-testid="diag-position">
          <option value="">全部安装位置</option>
          <option v-for="p in positionOptions" :key="p.安装位置" :value="p.安装位置">
            {{ p.安装位置 }}（在装 {{ p.在装数 }}）
          </option>
        </select>
      </label>
      <label class="filter-item diag-actor">
        <span>值班员</span>
        <input v-model="actor" data-testid="diag-actor" placeholder="受理/登记人" />
      </label>
      <button class="btn primary" data-testid="diag-query" type="submit" :disabled="loading">
        {{ loading ? '诊断中…' : '按在装部件诊断' }}
      </button>
      <button class="btn" data-testid="diag-save" type="button" :disabled="loading || saving" @click="saveCurrent">
        {{ saving ? '保存中…' : '保存为诊断预测' }}
      </button>
    </form>

    <!-- 原模型故障：任何情况下都可查询 -->
    <article class="model-fault-card" data-testid="model-fault">
      <div class="mf-head">
        <span class="mf-title">本地分类模型故障（原模型结论）</span>
        <span class="mf-version">{{ bundle?.模型故障?.模型版本 || 'MODEL-VIB-2026.11' }}</span>
      </div>
      <template v-if="bundle?.模型故障">
        <div class="mf-body">
          <strong class="mf-fault" :class="{ 'mf-none': bundle.模型故障.可用 === false }">
            {{ bundle.模型故障.故障类型 || '暂无新的模型结论' }}
          </strong>
          <span v-if="typeof bundle.模型故障.置信度 === 'number'" class="mf-conf">
            置信度 {{ (bundle.模型故障.置信度 as number).toFixed(2) }}
          </span>
          <span v-else-if="bundle.模型故障.说明" class="muted">{{ bundle.模型故障.说明 }}</span>
        </div>
        <p v-if="bundle.模型故障.现象" class="mf-phenomenon">{{ bundle.模型故障.现象 }}</p>
        <div v-if="modelPointChips.length" class="point-chips">
          <span class="chip-label">分类实际使用测点：</span>
          <span v-for="pid in modelPointChips" :key="pid" class="chip" data-testid="used-point">{{ pid }}</span>
        </div>
      </template>
      <div v-if="bundle?.原模型故障" class="mf-history" data-testid="original-model-fault">
        历史原模型故障：<strong>{{ bundle.原模型故障['故障类型'] || bundle.原模型故障['预测故障'] }}</strong>
        （{{ bundle.原模型故障['预测编号'] }}，{{ bundle.原模型故障['诊断时间'] }}）
      </div>
      <div v-if="bundle?.测点对应" class="corr-line" :class="bundle.测点对应.ok ? 'corr-ok' : 'corr-bad'">
        实装记录 ↔ 分类测点对应核对：{{ bundle.测点对应.ok ? `通过（${bundle.测点对应.对应条数} 条依据全部同设备同位置）` : '存在不一致' }}
      </div>
    </article>

    <!-- 候选结果 -->
    <section class="result-section">
      <div class="section-head">
        <h3>附判定依据的疑似部件</h3>
        <span class="muted">阈值 {{ bundle?.筛选阈值 ?? 0.6 }}，按真实故障得分降序；仅来自该设备的在装实装记录</span>
      </div>

      <p v-if="loading" class="muted">正在计算真实故障得分…</p>

      <template v-else-if="bundle">
        <div v-if="bundle.疑似部件 && bundle.疑似部件.length" class="candidate-list" data-testid="candidate-list">
          <CandidateCard
            v-for="(cand, idx) in bundle.疑似部件"
            :key="cand.安装记录编号"
            :cand="cand"
            :rank="idx + 1"
          >
            <template #actions>
              <button
                class="btn primary"
                :data-testid="`accept-${cand.安装记录编号}`"
                type="button"
                :disabled="busy === `accept-${cand.安装记录编号}`"
                @click="acceptFromCandidate(cand)"
              >
                {{ busy === `accept-${cand.安装记录编号}` ? '受理中…' : '凭该依据受理离机检验委托' }}
              </button>
            </template>
          </CandidateCard>
        </div>

        <div v-else class="empty-candidate" data-testid="no-candidate">
          <strong>未命中候选部件</strong>
          <p>{{ bundle.message }}</p>
          <p class="muted">原模型故障仍可在上方与预测详情中查询；本次不生成换件建议。</p>
        </div>

        <div class="suggest-box" data-testid="suggestions">
          <h4>换件建议</h4>
          <ul v-if="bundle.换件建议 && bundle.换件建议.length" class="suggest-list">
            <li v-for="sug in bundle.换件建议" :key="String(sug['建议编号'])" data-testid="suggestion-item">
              <strong>{{ sug['安装记录编号'] }}</strong>
              {{ sug['设备编号'] }} {{ sug['安装位置'] }} · {{ sug['部件名称'] }}（{{ sug['型号'] }}）
              得分 {{ Number(sug['故障得分']).toFixed(2) }} —— {{ sug['建议动作'] }}
            </li>
          </ul>
          <p v-else class="muted" data-testid="no-suggestion">未生成换件建议（无命中候选部件）</p>
        </div>

        <details v-if="bundle.部件排名 && bundle.部件排名.length" class="ranked-details">
          <summary>查看全部实装部件评分排名（含未命中）</summary>
          <CandidateCard v-for="cand in bundle.部件排名" :key="cand.安装记录编号" :cand="cand" />
        </details>
      </template>
    </section>

    <!-- 预测详情 + 委托办理 -->
    <section class="detail-section" data-testid="prediction-detail-section">
      <div class="section-head">
        <h3>预测详情与离机检验委托办理</h3>
        <select v-model="detailKey" class="detail-select" data-testid="prediction-select" @change="loadDetail">
          <option v-for="p in predictionOptions" :key="String(p.id)" :value="String(p.预测编号)">
            {{ p.预测编号 }}｜{{ p.设备编号 }}｜{{ p.预测故障 }}
          </option>
        </select>
      </div>

      <p v-if="detailLoading" class="muted">加载预测详情…</p>

      <template v-else-if="detail">
        <div class="detail-grid">
          <article class="detail-card">
            <h4>预测留存（附判定依据的疑似部件）</h4>
            <div class="detail-meta">
              <span>预测编号：<b>{{ detail.prediction['预测编号'] }}</b></span>
              <span>诊断时间：{{ detail.prediction['诊断时间'] }}</span>
              <span>类型：{{ detail.prediction['诊断类型'] || '在装部件筛选诊断' }}</span>
              <span>状态：{{ detail.prediction['status'] }}</span>
            </div>
            <div class="corr-line" :class="detail.correspondence_ok ? 'corr-ok' : 'corr-bad'" data-testid="detail-correspondence">
              实装记录 ↔ 分类测点对应：{{ detail.correspondence_ok ? '通过' : '不一致' }}
            </div>
            <details class="corr-details">
              <summary>测点对应明细（{{ detail.correspondence.checks.length }} 条）</summary>
              <table class="data-table">
                <thead><tr><th>实装记录</th><th>测点</th><th>实装设备/位置</th><th>测点设备/位置</th><th>匹配</th></tr></thead>
                <tbody>
                  <tr v-for="(c, i) in detail.correspondence.checks" :key="i">
                    <td>{{ c['安装记录编号'] }}</td><td>{{ c['测点编号'] }}</td>
                    <td>{{ c['实装设备'] }} / {{ c['实装位置'] }}</td>
                    <td>{{ c['测点设备'] }} / {{ c['测点位置'] }}</td>
                    <td><span class="tag" :class="c['匹配'] ? 'tag-hit' : 'tag-bad'">{{ c['匹配'] ? '一致' : '不一致' }}</span></td>
                  </tr>
                </tbody>
              </table>
            </details>

            <CandidateCard
              v-for="cand in (detail.prediction['疑似部件'] || [])"
              :key="cand.安装记录编号"
              :cand="cand"
            />
            <p v-if="!(detail.prediction['疑似部件'] || []).length" class="empty-candidate compact">
              该预测未保存命中的疑似部件；原模型故障：{{ detail.prediction['预测故障'] }}
            </p>
            <div v-if="(detail.prediction['换件建议'] || []).length" class="suggest-box">
              <h4>保存的换件建议</h4>
              <ul class="suggest-list">
                <li v-for="sug in detail.prediction['换件建议']" :key="String(sug['建议编号'])">
                  {{ sug['安装记录编号'] }}：{{ sug['建议说明'] }}
                </li>
              </ul>
            </div>
          </article>

          <article class="detail-card commission-card-col">
            <h4>关联委托（{{ detail.commissions.length }}）</h4>
            <p class="disposition-banner" data-testid="detail-disposition">{{ detail.disposition }}</p>

            <div v-for="c in detail.commissions" :key="String(c.id)" class="commission-card" :data-testid="`commission-card-${c.委托编号}`">
              <div class="comm-head">
                <strong>{{ c.委托编号 }}</strong>
                <span class="tag" :class="statusTagClass(c.status)">{{ c.status }}</span>
                <span class="muted">{{ c.委托类型 }}</span>
              </div>
              <dl class="cand-meta">
                <div><dt>设备/位置</dt><dd>{{ c.设备编号 }} {{ c.安装位置 }}</dd></div>
                <div><dt>实际检验对象</dt><dd><b>{{ c.期望检验对象编号 }}</b>（{{ objectDesc(c) }}）</dd></div>
                <div><dt>受理</dt><dd>{{ c.受理人 }} · {{ c.受理时间 }}</dd></div>
                <div><dt>处置去向</dt><dd>{{ c.处置去向 }}</dd></div>
              </dl>

              <div v-if="c.status === '已退回'" class="return-box" data-testid="return-box">
                <strong>退回原因：</strong>{{ c.退回原因 }}
                <p v-if="c.补诊安装记录编号">需按在装新件 <b>{{ c.补诊安装记录编号 }}</b> 补诊。</p>
                <button class="btn primary" :data-testid="`supplement-${c.委托编号}`" type="button"
                        :disabled="busy === `supp-${c.委托编号}`" @click="doSupplement(c)">
                  {{ busy === `supp-${c.委托编号}` ? '补诊中…' : '按在装新件发起补诊' }}
                </button>
              </div>

              <div v-if="c.status === '已完成' && c.检验结果" class="result-box" data-testid="commission-result">
                <h5>检验结果已办理（{{ (c.检验结果 as any)['结果编号'] }}）</h5>
                <p><b>检验对象：</b>{{ (c.检验结果 as any)['检验对象安装记录编号'] }}（对象一致）</p>
                <p><b>结论：</b>{{ (c.检验结果 as any)['结论'] }}</p>
                <p class="muted">{{ (c.检验结果 as any)['检验人'] }} · {{ (c.检验结果 as any)['检验时间'] }}</p>
              </div>

              <!-- 替换核对：仅当委托对象当前仍在装时可登记替换 -->
              <div v-if="isObjectInstalled(c)" class="action-box">
                <h5>登记部件替换（实际执行前核对）</h5>
                <div class="form-grid">
                  <label><span>新部件编号</span>
                    <input v-model="replaceForm(c).code" :data-testid="`replace-code-${c.委托编号}`" placeholder="COMP-BRG-6314-2ZC4" /></label>
                  <label><span>新型号</span>
                    <input v-model="replaceForm(c).model" :data-testid="`replace-model-${c.委托编号}`" placeholder="6314-2Z/C4" /></label>
                  <label><span>新部件名称</span>
                    <input v-model="replaceForm(c).name" :data-testid="`replace-name-${c.委托编号}`" /></label>
                  <label><span>新部件实例号</span>
                    <input v-model="replaceForm(c).serial" placeholder="留空自动生成" /></label>
                  <label><span>旧件拆后去向</span>
                    <select v-model="replaceForm(c).disposition" :data-testid="`replace-disposition-${c.委托编号}`">
                      <option value="留存待检">留存待检（按被拆件离机检验）</option>
                      <option value="报废">报废（委托退回、按新件补诊）</option>
                      <option value="移交检验">移交检验</option>
                    </select>
                  </label>
                  <label><span>操作人</span>
                    <input v-model="replaceForm(c).actor" /></label>
                </div>
                <button class="btn" :data-testid="`replace-${c.委托编号}`" type="button"
                        :disabled="busy === `replace-${c.委托编号}`" @click="doReplace(c)">
                  {{ busy === `replace-${c.委托编号}` ? '提交中…' : '确认替换并核对委托去向' }}
                </button>
              </div>

              <!-- 结果办理：活跃委托 -->
              <div v-if="c.可办理结果 && c.status !== '已完成'" class="action-box">
                <h5>提交离机检验结果（仅引用实际检验对象可办理）</h5>
                <label class="result-field">
                  <span>检验对象安装记录编号</span>
                  <input v-model="resultForm(c).objectCode" :data-testid="`result-object-${c.委托编号}`" />
                </label>
                <label class="result-field">
                  <span>检验结论</span>
                  <textarea v-model="resultForm(c).conclusion" rows="2" :data-testid="`result-conclusion-${c.委托编号}`"
                            placeholder="例如：被拆轴承外圈存在疲劳剥落，与异响诊断一致"></textarea>
                </label>
                <label class="result-field">
                  <span>检验意见 / 判定依据</span>
                  <input v-model="resultForm(c).opinion" :data-testid="`result-opinion-${c.委托编号}`" />
                </label>
                <label class="result-field inline">
                  <span>检验人</span>
                  <input v-model="resultForm(c).inspector" :data-testid="`result-inspector-${c.委托编号}`" />
                </label>
                <button class="btn primary" :data-testid="`submit-result-${c.委托编号}`" type="button"
                        :disabled="busy === `result-${c.委托编号}`" @click="submitResult(c)">
                  {{ busy === `result-${c.委托编号}` ? '办理中…' : '引用该对象办理委托' }}
                </button>
              </div>

              <!-- 主动退回 -->
              <div v-if="c.status === '已受理' || c.status === '待执行' || c.status === '检验中'" class="action-box return-action">
                <label class="result-field">
                  <span>退回原因（可选）</span>
                  <input v-model="returnReasons[c.委托编号]" :data-testid="`return-reason-${c.委托编号}`" placeholder="如：检验对象已不可检" />
                </label>
                <button class="btn ghost" :data-testid="`return-${c.委托编号}`" type="button"
                        :disabled="busy === `return-${c.委托编号}`" @click="doReturn(c)">退回委托</button>
              </div>

              <ol v-if="c.事件时间线 && c.事件时间线.length" class="timeline">
                <li v-for="(ev, i) in c.事件时间线" :key="i">
                  <time>{{ ev.时间 }}</time>
                  <span>{{ ev.事件 }}<em v-if="ev.操作人">（{{ ev.操作人 }}）</em></span>
                </li>
              </ol>
            </div>

            <p v-if="!detail.commissions.length" class="muted">该预测暂无关联委托，可在上方候选卡直接受理。</p>

            <div v-if="detail.supplements && detail.supplements.length" class="supplement-list" data-testid="supplement-list">
              <h4>补诊记录</h4>
              <div v-for="s in detail.supplements" :key="String(s['预测编号'])" class="supp-item">
                <b>{{ s['预测编号'] }}</b>（{{ s['诊断时间'] }}）：{{ s['诊断说明'] }}
                <span class="muted">疑似部件 {{ (s['疑似部件'] || []).length }} 个，换件建议 {{ (s['换件建议'] || []).length }} 条</span>
              </div>
            </div>
          </article>
        </div>
      </template>
    </section>

    <!-- 全部委托 -->
    <section class="comm-table-section">
      <div class="section-head"><h3>全部离机检验委托</h3></div>
      <div class="table-scroll">
        <table class="data-table" data-testid="commission-table">
          <thead>
            <tr><th>委托编号</th><th>类型</th><th>设备</th><th>位置</th><th>实际检验对象</th><th>状态</th><th>处置去向</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="c in commissions" :key="String(c.id)" :data-testid="`comm-row-${c.委托编号}`">
              <td>{{ c.委托编号 }}</td>
              <td>{{ c.委托类型 }}</td>
              <td>{{ c.设备编号 }}</td>
              <td>{{ c.安装位置 }}</td>
              <td>{{ c.期望检验对象编号 }}</td>
              <td><span class="tag" :class="statusTagClass(c.status)">{{ c.status }}</span></td>
              <td>{{ c.处置去向 }}</td>
              <td><button class="link" type="button" :data-testid="`open-detail-${c.委托编号}`" @click="openPrediction(c.预测编号)">查看预测详情</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import CandidateCard from '@/components/CandidateCard.vue'
import { diagnosisApi, type Candidate, type CommissionView, type DeviceNode } from '@/api/diagnosis'
import { listEntries } from '@/api/backend-service'

const devices = ref<DeviceNode[]>([])
const device = ref('PUMP-101')
const position = ref('驱动端轴承位')
const actor = ref('周敏（值班员）')

const bundle = ref<Awaited<ReturnType<typeof diagnosisApi.candidates>> | null>(null)
const loading = ref(false)
const saving = ref(false)
const busy = ref('')
const notice = ref<{ ok: boolean; text: string } | null>(null)

const predictionOptions = ref<Record<string, unknown>[]>([])
const detailKey = ref('PRED-20261206-01')
// 预测详情是跨模块聚合富对象（含快照候选、委托视图、补诊记录），按宽松结构使用。
const detail = ref<any>(null)
const detailLoading = ref(false)
const commissions = ref<CommissionView[]>([])

const resultForms = reactive<Record<string, { objectCode: string; conclusion: string; opinion: string; inspector: string }>>({})
const replaceForms = reactive<Record<string, { code: string; model: string; name: string; serial: string; disposition: string; actor: string }>>({})
const returnReasons = reactive<Record<string, string>>({})

const positionOptions = computed(() => devices.value.find((d) => d.设备编号 === device.value)?.positions ?? [])
const modelPointChips = computed<string[]>(() => {
  const mf = bundle.value?.模型故障 as { 使用测点?: string[] } | undefined
  if (mf?.使用测点?.length) return mf.使用测点
  return (bundle.value?.使用测点 ?? []).map((p) => String((p as Record<string, unknown>)['测点编号'] ?? ''))
})

function showNotice(ok: boolean, text: string) {
  notice.value = { ok, text }
}

function statusTagClass(status: string): string {
  if (status === '已完成') return 'tag-hit'
  if (status === '已退回' || status === '已取消') return 'tag-bad'
  if (status === '检验中') return 'tag-warn'
  return 'tag-warn'
}

function objectDesc(c: CommissionView): string {
  const obj = (c.检验对象 ?? {}) as Record<string, string>
  return `${obj['部件名称'] || ''} ${obj['型号'] || ''} / 实例 ${obj['部件实例号'] || '—'}`
}

function isObjectInstalled(c: CommissionView): boolean {
  const inst = c['实际检验对象实装记录'] as Record<string, unknown> | undefined
  return Boolean(inst && inst['status'] === '在装')
}

function resultForm(c: CommissionView) {
  const key = c.委托编号
  if (!resultForms[key]) {
    resultForms[key] = {
      objectCode: String(c.期望检验对象编号 ?? ''),
      conclusion: '',
      opinion: '',
      inspector: '陈工（检修方）',
    }
  }
  return resultForms[key]
}

function replaceForm(c: CommissionView) {
  const key = c.委托编号
  if (!replaceForms[key]) {
    const isP101 = c.设备编号 === 'PUMP-101'
    replaceForms[key] = {
      code: isP101 ? 'COMP-BRG-6314-2ZC4' : '',
      model: isP101 ? '6314-2Z/C4' : '',
      name: isP101 ? '深沟球轴承 6314-2Z/C4（新型号）' : '',
      serial: '',
      disposition: '留存待检',
      actor: '陈工（检修方）',
    }
  }
  return replaceForms[key]
}

async function loadDevices() {
  const res = await diagnosisApi.devices()
  devices.value = res.devices.length ? res.devices : res.items
}

function onDeviceChange() {
  const opts = positionOptions.value
  position.value = opts.length ? opts[0].安装位置 : ''
  void runQuery()
}

async function runQuery() {
  loading.value = true
  notice.value = null
  try {
    bundle.value = await diagnosisApi.candidates({
      device: device.value,
      position: position.value || undefined,
    })
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '诊断检索失败')
  } finally {
    loading.value = false
  }
}

async function saveCurrent() {
  saving.value = true
  notice.value = null
  try {
    const res = await diagnosisApi.savePrediction({
      设备编号: device.value,
      安装位置: position.value || undefined,
      负责人: actor.value,
    })
    if (!res.ok) throw new Error(res.message)
    showNotice(true, res.message)
    await loadPredictionOptions()
    const code = (res.entry as Record<string, unknown> | undefined)?.['预测编号']
    if (code) {
      detailKey.value = String(code)
      await loadDetail()
    }
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '保存预测失败')
  } finally {
    saving.value = false
  }
}

async function loadPredictionOptions() {
  const page = await listEntries('prediction', {})
  predictionOptions.value = page.items
    .filter((row) => Array.isArray((row as unknown as Record<string, unknown>)['疑似部件']) || row['诊断类型'])
    .sort((a, b) => String(b['预测编号']).localeCompare(String(a['预测编号'])))
}

async function loadDetail() {
  if (!detailKey.value) return
  detailLoading.value = true
  try {
    detail.value = await diagnosisApi.predictionDetail(detailKey.value)
    // 初始化每个委托的表单默认值。
    for (const c of detail.value.commissions) {
      resultForm(c)
      replaceForm(c)
      if (returnReasons[c.委托编号] === undefined) returnReasons[c.委托编号] = ''
    }
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '预测详情读取失败')
    detail.value = null
  } finally {
    detailLoading.value = false
  }
}

async function loadCommissions() {
  const res = await diagnosisApi.commissions()
  commissions.value = res.items
}

async function openPrediction(code?: string) {
  if (!code) return
  detailKey.value = code
  await loadDetail()
  document.querySelector('.detail-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function acceptFromCandidate(cand: Candidate) {
  busy.value = `accept-${cand.安装记录编号}`
  notice.value = null
  try {
    const saved = await diagnosisApi.savePrediction({
      设备编号: device.value,
      安装位置: position.value || cand.安装位置,
      负责人: actor.value,
    })
    if (!saved.ok) throw new Error(saved.message)
    const predCode = String((saved.entry as Record<string, unknown>)?.['预测编号'] ?? '')
    const created = await diagnosisApi.createCommission({
      预测编号: predCode,
      安装记录编号: cand.安装记录编号,
      受理人: actor.value,
      委托类型: '换件前离机检验',
    })
    if (!created.ok) throw new Error(created.message)
    showNotice(true, created.message)
    await Promise.all([loadPredictionOptions(), loadCommissions()])
    detailKey.value = predCode
    await loadDetail()
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '受理委托失败')
  } finally {
    busy.value = ''
  }
}

async function submitResult(c: CommissionView) {
  const form = resultForm(c)
  if (!form.conclusion.trim()) {
    showNotice(false, '请填写检验结论')
    return
  }
  busy.value = `result-${c.委托编号}`
  notice.value = null
  try {
    const res = await diagnosisApi.submitResult(c.委托编号, {
      检验对象安装记录编号: form.objectCode,
      结论: form.conclusion,
      检验意见: form.opinion,
      检验人: form.inspector,
    })
    if (!res.ok) throw new Error(res.message)
    showNotice(true, res.message)
    await Promise.all([loadDetail(), loadCommissions()])
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '结果办理失败')
    await Promise.all([loadDetail(), loadCommissions()])
  } finally {
    busy.value = ''
  }
}

async function doReplace(c: CommissionView) {
  const form = replaceForm(c)
  if (!form.code.trim() || !form.model.trim()) {
    showNotice(false, '请填写新部件编号与型号')
    return
  }
  busy.value = `replace-${c.委托编号}`
  notice.value = null
  try {
    const target = String(c.期望检验对象编号 ?? c.实际检验对象安装记录编号 ?? '')
    const res = await diagnosisApi.replaceInstall(target, {
      新部件编号: form.code,
      新部件名称: form.name,
      新型号: form.model,
      新部件实例号: form.serial,
      拆后去向: form.disposition,
      操作人: form.actor,
    })
    if (!res.ok) throw new Error(res.message)
    showNotice(true, res.message)
    await Promise.all([loadDetail(), loadCommissions()])
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '替换登记失败')
    await loadDetail()
  } finally {
    busy.value = ''
  }
}

async function doSupplement(c: CommissionView) {
  busy.value = `supp-${c.委托编号}`
  notice.value = null
  try {
    const res = await diagnosisApi.supplement({ 委托编号: c.委托编号, 负责人: actor.value })
    if (!res.ok) throw new Error(res.message)
    showNotice(true, res.message)
    await Promise.all([loadDetail(), loadCommissions(), loadPredictionOptions()])
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '补诊失败')
  } finally {
    busy.value = ''
  }
}

async function doReturn(c: CommissionView) {
  busy.value = `return-${c.委托编号}`
  notice.value = null
  try {
    const res = await diagnosisApi.returnCommission(c.委托编号, {
      退回原因: returnReasons[c.委托编号] || '检验对象与当前在装部件不一致，需按在装新件补诊',
      退回人: '值班员',
    })
    if (!res.ok) throw new Error(res.message)
    showNotice(true, res.message)
    await Promise.all([loadDetail(), loadCommissions()])
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '退回失败')
  } finally {
    busy.value = ''
  }
}

async function bootstrap() {
  busy.value = 'load'
  try {
    await loadDevices()
    await Promise.all([runQuery(), loadPredictionOptions(), loadCommissions()])
    await loadDetail()
  } catch (e) {
    showNotice(false, e instanceof Error ? e.message : '工作台初始化失败')
  } finally {
    busy.value = ''
  }
}

onMounted(bootstrap)
</script>

<style scoped>
.diag-filter { align-items: flex-end; }
.diag-filter select, .detail-select, .action-box select, .action-box input, .result-field input, .result-field textarea, .form-grid input {
  font: inherit; border: 1px solid #9eafa4; border-radius: 6px; padding: 8px; background: #fff;
}
.diag-filter select { min-width: 180px; }
.diag-actor { min-width: 150px; }
.notice { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 14px; border-radius: 8px; font-size: 13px; margin: 10px 0; }
.notice-ok { background: #e3f0dc; color: #163e32; border: 1px solid #b9cbb4; }
.notice-err { background: #fde2e1; color: #b42318; border: 1px solid #f3b6b2; }
.model-fault-card { background: #fff; border: 1px solid var(--border); border-left: 4px solid #175849; border-radius: 10px; padding: 14px 16px; margin: 14px 0; }
.mf-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.mf-title { font-weight: 700; font-size: 14px; color: #344e40; }
.mf-version { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: var(--muted); background: #eef3ee; padding: 2px 8px; border-radius: 999px; }
.mf-body { display: flex; align-items: baseline; gap: 14px; margin: 8px 0 4px; flex-wrap: wrap; }
.mf-fault { font-size: 22px; color: #175849; letter-spacing: -0.02em; }
.mf-fault.mf-none { font-size: 16px; color: var(--muted); font-weight: 600; }
.mf-conf { font-family: 'IBM Plex Mono', monospace; font-size: 14px; color: #92600a; font-weight: 700; }
.mf-phenomenon { font-size: 13px; color: #50665e; margin: 4px 0; }
.point-chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 8px; }
.chip-label { font-size: 12px; color: var(--muted); }
.chip { font-family: 'IBM Plex Mono', monospace; font-size: 11.5px; background: #173c32; color: #dce9cc; padding: 3px 9px; border-radius: 999px; }
.mf-history { margin-top: 8px; font-size: 12.5px; color: #50665e; background: #f6f9f4; border-radius: 6px; padding: 8px 10px; }
.corr-line { margin-top: 10px; font-size: 12.5px; padding: 7px 10px; border-radius: 6px; }
.corr-ok { background: #e3f0dc; color: #163e32; }
.corr-bad { background: #fde2e1; color: #b42318; }
.section-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: 22px 0 10px; flex-wrap: wrap; }
.section-head h3 { margin: 0; font-size: 18px; color: #192e27; }
.detail-select { min-width: 320px; max-width: 100%; }
.empty-candidate { background: #fff; border: 1px dashed #9eafa4; border-radius: 12px; padding: 22px; text-align: center; color: #344e40; }
.empty-candidate.compact { padding: 14px; font-size: 13px; }
.empty-candidate p { margin: 6px 0 0; font-size: 13px; }
.suggest-box { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; margin: 12px 0; }
.suggest-box h4 { margin: 0 0 8px; font-size: 14px; color: #344e40; }
.suggest-list { margin: 0; padding-left: 20px; }
.suggest-list li { font-size: 13px; line-height: 1.8; }
.ranked-details { margin: 12px 0; }
.ranked-details summary { cursor: pointer; font-size: 13px; color: var(--brand, #175849); padding: 8px 0; }
.detail-grid { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(320px, 1fr); gap: 16px; align-items: start; }
.detail-card { background: #fbfcf9; border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }
.detail-card h4 { margin: 0 0 10px; font-size: 15px; color: #344e40; }
.detail-meta { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12.5px; color: #50665e; margin-bottom: 8px; }
.corr-details { margin: 6px 0 12px; }
.corr-details summary { font-size: 12.5px; color: var(--muted); cursor: pointer; }
.commission-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }
.comm-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.disposition-banner { background: #eef3ee; border-left: 4px solid #175849; border-radius: 6px; padding: 8px 10px; font-size: 13px; color: #274034; margin: 10px 0; }
.return-box { background: #fdf0d5; border: 1px solid #e7c98a; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; margin: 8px 0; }
.return-box p { margin: 6px 0 10px; }
.result-box { background: #e3f0dc; border-radius: 8px; padding: 10px 12px; font-size: 12.5px; margin: 8px 0; }
.result-box h5, .action-box h5 { margin: 0 0 8px; font-size: 13px; color: #344e40; }
.result-box p { margin: 4px 0; }
.action-box { border-top: 1px dashed var(--border); padding-top: 10px; margin-top: 10px; }
.form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 10px; margin-bottom: 10px; }
.form-grid label, .result-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.form-grid label span, .result-field span { font-size: 12px; color: var(--muted); }
.result-field { margin-bottom: 8px; }
.result-field.inline { flex-direction: row; align-items: center; gap: 10px; }
.result-field.inline input { flex: 1; }
.return-action { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.return-action .result-field { flex: 1; min-width: 200px; margin-bottom: 0; }
.timeline { list-style: none; margin: 12px 0 0; padding: 0; border-left: 2px solid #cfdbd5; }
.timeline li { position: relative; padding: 0 0 10px 16px; font-size: 12px; line-height: 1.6; color: #334155; }
.timeline li::before { content: ''; position: absolute; left: -5px; top: 5px; width: 8px; height: 8px; border-radius: 50%; background: #708c70; }
.timeline time { display: block; font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: var(--muted); }
.timeline em { color: var(--muted); font-style: normal; }
.supplement-list { margin-top: 12px; }
.supplement-list h4 { font-size: 14px; }
.supp-item { background: #f6f9f4; border: 1px solid #d7e2d2; border-radius: 8px; padding: 8px 10px; font-size: 12.5px; margin-bottom: 8px; line-height: 1.7; }
.comm-table-section { margin-bottom: 40px; }
@media (max-width: 1100px) {
  .detail-grid { grid-template-columns: 1fr; }
  .form-grid { grid-template-columns: 1fr; }
}
</style>
