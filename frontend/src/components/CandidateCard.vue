<template>
  <article class="cand-card" :data-candidate="cand.安装记录编号" :data-hit="String(cand.命中 ?? cand.hit)">
    <header class="cand-head">
      <div class="cand-title">
        <span v-if="rank" class="rank-badge" :class="`rank-${rank}`">#{{ rank }}</span>
        <strong>{{ cand.部件名称 || cand.部件编号 }}</strong>
        <span class="cand-code">{{ cand.安装记录编号 }}</span>
        <span class="tag" :class="cand.命中 ? 'tag-hit' : 'tag-miss'">
          {{ cand.命中 ? `疑似命中 · ${cand.得分等级}` : '未达命中阈值' }}
        </span>
      </div>
      <div class="score-wrap" :data-testid="`candidate-score-${cand.安装记录编号}`">
        <span class="score-num">{{ Number(cand.故障得分 ?? cand.score ?? 0).toFixed(2) }}</span>
        <span class="score-label">真实故障得分</span>
        <div class="score-bar"><i :style="{ width: `${Math.round(Number(cand.故障得分 ?? cand.score ?? 0) * 100)}%` }" /></div>
      </div>
    </header>

    <dl class="cand-meta">
      <div><dt>设备</dt><dd>{{ cand.设备编号 }} {{ cand.设备名称 || '' }}</dd></div>
      <div><dt>安装位置</dt><dd>{{ cand.安装位置 }}</dd></div>
      <div><dt>型号</dt><dd>{{ cand.型号 || '—' }}</dd></div>
      <div><dt>部件实例号</dt><dd>{{ cand.部件实例号 || '—' }}</dd></div>
      <div><dt>失效类别</dt><dd>{{ cand.失效类别 || '—' }}</dd></div>
      <div><dt>实装状态</dt><dd>{{ cand.安装状态 ?? cand.status ?? '—' }}</dd></div>
    </dl>

    <div v-if="basis.length" class="basis-box">
      <h4>判定依据（{{ basis.length }} 条，均来自分类实际使用测点）</h4>
      <ul class="basis-list">
        <li v-for="(item, idx) in basis" :key="idx">{{ item }}</li>
      </ul>
    </div>

    <div v-if="evidence.length" class="table-scroll evidence-scroll">
      <table class="data-table evidence-table">
        <thead>
          <tr><th>测点</th><th>指标</th><th>实测值</th><th>阈值</th><th>判定</th><th>得分贡献</th><th>依据</th></tr>
        </thead>
        <tbody>
          <tr v-for="(ev, idx) in evidence" :key="idx" :data-testid="`evidence-${cand.安装记录编号}-${idx}`">
            <td>{{ ev.测点编号 }}<span class="ev-point-name">{{ ev.测点名称 }}</span></td>
            <td>{{ ev.指标 || ev.特征 }}</td>
            <td class="num">{{ ev.实测值 }}<span class="unit">{{ ev.单位 || '' }}</span></td>
            <td class="num">{{ ev.阈值 }}</td>
            <td><span class="tag" :class="ev.判定 === '显著超标' ? 'tag-bad' : 'tag-warn'">{{ ev.判定 }}</span></td>
            <td class="num">{{ Number(ev.得分贡献 ?? 0).toFixed(3) }}</td>
            <td class="ev-basis">{{ ev.依据 }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <p v-else-if="cand.评分说明" class="muted">{{ cand.评分说明 }}</p>

    <div v-if="$slots.actions" class="cand-actions">
      <slot name="actions" />
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Candidate, EvidenceItem } from '@/api/diagnosis'

const props = defineProps<{ cand: Candidate; rank?: number }>()

const evidence = computed<EvidenceItem[]>(() => props.cand.证据 ?? props.cand.evidence ?? [])
const basis = computed<string[]>(() => props.cand.判定依据 ?? props.cand.basis ?? [])
</script>

<style scoped>
.cand-card { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 16px; margin-bottom: 14px; }
.cand-head { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; flex-wrap: wrap; }
.cand-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 15px; }
.cand-code { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: var(--muted); background: #eef3ee; padding: 2px 8px; border-radius: 999px; }
.rank-badge { display: inline-grid; place-items: center; width: 26px; height: 26px; border-radius: 8px; background: #173c32; color: #fff; font-weight: 700; font-size: 13px; }
.rank-1 { background: #b45309; }
.score-wrap { min-width: 170px; text-align: right; }
.score-num { font: 700 26px/1.1 'IBM Plex Mono', monospace; color: #175849; }
.score-label { display: block; font-size: 11px; color: var(--muted); }
.score-bar { height: 6px; background: #e6ede7; border-radius: 999px; margin-top: 6px; overflow: hidden; }
.score-bar i { display: block; height: 100%; background: linear-gradient(90deg, #708c70, #175849); border-radius: 999px; }
.cand-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 6px 18px; margin: 12px 0; }
.cand-meta dt { font-size: 11px; color: var(--muted); }
.cand-meta dd { margin: 0; font-size: 13px; }
.basis-box { background: #f6f9f4; border: 1px dashed #b9cbb4; border-radius: 8px; padding: 10px 12px; margin: 8px 0; }
.basis-box h4 { margin: 0 0 6px; font-size: 13px; color: #344e40; }
.basis-list { margin: 0; padding-left: 18px; }
.basis-list li { font-size: 12.5px; line-height: 1.7; color: #274034; }
.evidence-scroll { margin-top: 8px; }
.evidence-table th, .evidence-table td { font-size: 12px; padding: 7px 9px; }
.ev-point-name { display: block; color: var(--muted); font-size: 11px; }
.ev-basis { min-width: 260px; color: #334155; line-height: 1.6; }
.num { font-family: 'IBM Plex Mono', monospace; white-space: nowrap; }
.unit { color: var(--muted); margin-left: 2px; }
.tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; white-space: nowrap; }
.tag-hit { background: #dce9cc; color: #163e32; font-weight: 700; }
.tag-miss { background: #eef2f0; color: #50665e; }
.tag-bad { background: #fde2e1; color: #b42318; }
.tag-warn { background: #fdf0d5; color: #92600a; }
.cand-actions { margin-top: 12px; display: flex; gap: 8px; flex-wrap: wrap; }
.muted { color: var(--muted); font-size: 12.5px; }
</style>
