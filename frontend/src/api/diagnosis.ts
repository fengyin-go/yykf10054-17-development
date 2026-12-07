/** 在装部件诊断专用接口封装：候选检索、预测保存、补诊、委托与替换办理。 */
import { request } from './client'
import type { ActionResult } from '@/data/types'

export interface EvidenceItem {
  测点编号?: string
  测点名称?: string
  指标?: string
  特征?: string
  实测值?: number | string
  阈值?: number | string
  判定?: string
  得分贡献?: number
  依据?: string
  [key: string]: unknown
}

export interface Candidate {
  id?: number
  安装记录编号: string
  install_code?: string
  部件编号?: string
  部件名称?: string
  型号?: string
  部件实例号?: string
  设备编号?: string
  设备名称?: string
  安装位置?: string
  失效类别?: string
  安装状态?: string
  故障得分: number
  score?: number
  得分等级?: string
  命中?: boolean
  证据?: EvidenceItem[]
  evidence?: EvidenceItem[]
  判定依据?: string[]
  basis?: string[]
  使用测点?: string[]
  [key: string]: unknown
}

export interface CommissionView {
  id: number
  委托编号: string
  委托类型?: string
  预测编号?: string
  prediction_id?: number
  设备编号?: string
  安装位置?: string
  status: string
  受理人?: string
  受理时间?: string
  退回原因?: string
  退回时间?: string
  需要补诊?: boolean
  补诊安装记录编号?: string
  实际检验对象安装记录编号?: string
  期望检验对象编号?: string
  处置去向?: string
  可办理结果?: boolean
  检验对象?: Record<string, unknown>
  检验结果?: Record<string, unknown> | null
  事件时间线?: { 时间: string; 事件: string; 操作人?: string }[]
  [key: string]: unknown
}

export interface DiagnosisBundle {
  ok?: boolean
  message?: string
  查询条件?: Record<string, string>
  设备?: { 设备编号?: string; 设备名称?: string; 设备类型?: string }
  设备编号?: string
  安装位置?: string
  模型故障?: {
    可用?: boolean
    故障类型?: string | null
    预测故障?: string | null
    置信度?: number | null
    置信度值?: string
    模型版本?: string
    模型名称?: string
    判定依据?: string[]
    使用测点?: string[]
    现象?: string
    说明?: string
  }
  原模型故障?: Record<string, unknown> | null
  使用测点?: Record<string, unknown>[]
  部件排名?: Candidate[]
  ranked?: Candidate[]
  疑似部件?: Candidate[]
  candidates?: Candidate[]
  命中数?: number
  matched?: boolean
  筛选阈值?: number
  换件建议?: Record<string, unknown>[]
  replacement_suggestions?: Record<string, unknown>[]
  测点对应?: { ok: boolean; checks: Record<string, any>[]; 说明: string; 对应条数?: number }
  correspondence?: { ok: boolean; checks: Record<string, any>[]; 说明: string; 对应条数?: number }
}

export interface DeviceNode {
  设备编号: string
  设备名称: string
  设备类型?: string
  安装位置列表: string[]
  positions: { 安装位置: string; install_codes: string[]; 在装数: number }[]
}

async function jsonOrThrow<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await request(path, init)
  if (!response.ok) {
    let detail = `接口返回 ${response.status}`
    try {
      const data = await response.json()
      detail = data?.detail || data?.message || detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export const diagnosisApi = {
  devices(): Promise<{ items: DeviceNode[]; devices: DeviceNode[] }> {
    return jsonOrThrow('/api/diagnosis/devices')
  },

  candidates(params: { device?: string; position?: string; installCode?: string }): Promise<DiagnosisBundle> {
    const query = new URLSearchParams()
    if (params.device) query.set('设备编号', params.device)
    if (params.position) query.set('安装位置', params.position)
    if (params.installCode) query.set('安装记录编号', params.installCode)
    const qs = query.toString()
    return jsonOrThrow(`/api/diagnosis/candidates${qs ? `?${qs}` : ''}`)
  },

  query(body: Record<string, unknown>): Promise<DiagnosisBundle> {
    return jsonOrThrow('/api/diagnosis/query', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  savePrediction(body: Record<string, unknown>): Promise<ActionResult & { entry?: Record<string, unknown> }> {
    return jsonOrThrow('/api/diagnosis/predict', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  supplement(body: Record<string, unknown>): Promise<ActionResult & { entry?: Record<string, unknown> }> {
    return jsonOrThrow('/api/diagnosis/supplement', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  predictionDetail(key: string | number): Promise<any> {
    return jsonOrThrow(`/api/diagnosis/predictions/${encodeURIComponent(String(key))}/detail`)
  },

  commissions(): Promise<{ items: CommissionView[]; total: number }> {
    return jsonOrThrow('/api/diagnosis/commissions')
  },

  createCommission(body: Record<string, unknown>): Promise<ActionResult & { entry?: CommissionView }> {
    return jsonOrThrow('/api/diagnosis/commissions', {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  submitResult(key: string | number, body: Record<string, unknown>): Promise<ActionResult & { entry?: { commission: CommissionView; result: Record<string, unknown> } }> {
    return jsonOrThrow(`/api/diagnosis/commissions/${encodeURIComponent(String(key))}/inspection-result`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  returnCommission(key: string | number, body: Record<string, unknown>): Promise<ActionResult> {
    return jsonOrThrow(`/api/diagnosis/commissions/${encodeURIComponent(String(key))}/return`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },

  replaceInstall(key: string | number, body: Record<string, unknown>): Promise<ActionResult & { entry?: Record<string, unknown> }> {
    return jsonOrThrow(`/api/diagnosis/installations/${encodeURIComponent(String(key))}/replace`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },
}
