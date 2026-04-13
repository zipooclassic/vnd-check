import React, { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { vulnApi } from '../api/client'

const SEVERITY_LABELS: Record<string, string> = {
    CRITICAL: '치명적', HIGH: '높음', MEDIUM: '보통', LOW: '낮음',
}
const STATUS_LABELS: Record<string, string> = {
    DETECTED: '탐지됨', SCHEDULED: '조치 예정', IN_PROGRESS: '조치 중', RESOLVED: '해결됨',
}

export default function VulnerabilitiesPage() {
    const qc = useQueryClient()
    const [projectId, setProjectId] = useState('')
    const [status, setStatus] = useState('')
    const [severity, setSeverity] = useState('')
    const [page, setPage] = useState(0)
    const [selectedVuln, setSelectedVuln] = useState<any>(null)
    const [showDetail, setShowDetail] = useState(false)
    const limit = 20

    const { data, isLoading } = useQuery({
        queryKey: ['vulnerabilities', projectId, status, severity, page],
        queryFn: () => vulnApi.list({
            project_id: projectId || undefined,
            status: status || undefined,
            severity: severity || undefined,
            skip: page * limit,
            limit,
        }),
    })

    const { data: detailData } = useQuery({
        queryKey: ['vuln-detail', selectedVuln?.id],
        queryFn: () => vulnApi.get(selectedVuln.id),
        enabled: !!selectedVuln,
    })

    const updateStatus = useMutation({
        mutationFn: ({ id, data }: any) => vulnApi.updateStatus(id, data),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['vulnerabilities'] }),
    })

    const requestLLM = useMutation({
        mutationFn: (id: number) => vulnApi.requestLLM(id),
    })

    const vulnData = data?.data
    const total = vulnData?.total ?? 0
    const totalPages = Math.ceil(total / limit)

    return (
        <div>
            <div className="page-header">
                <div>
                    <h2 className="page-title">취약점 목록</h2>
                    <p className="page-subtitle">프로젝트별 탐지된 취약점 관리</p>
                </div>
            </div>

            <div className="filter-bar">
                <input className="form-input" placeholder="프로젝트 ID" value={projectId}
                    onChange={(e) => { setProjectId(e.target.value); setPage(0) }} style={{ width: 120 }} />
                <select className="form-select" value={status} onChange={(e) => { setStatus(e.target.value); setPage(0) }}>
                    <option value="">전체 상태</option>
                    <option value="DETECTED">탐지됨</option>
                    <option value="SCHEDULED">조치 예정</option>
                    <option value="IN_PROGRESS">조치 중</option>
                    <option value="RESOLVED">해결됨</option>
                </select>
                <select className="form-select" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(0) }}>
                    <option value="">전체 심각도</option>
                    <option value="CRITICAL">치명적</option>
                    <option value="HIGH">높음</option>
                    <option value="MEDIUM">보통</option>
                    <option value="LOW">낮음</option>
                </select>
                <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>총 {total.toLocaleString()}개</span>
            </div>

            <div className="card">
                {isLoading ? (
                    <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
                ) : (
                    <div className="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>CVE ID</th>
                                    <th>라이브러리</th>
                                    <th>생태계</th>
                                    <th>심각도</th>
                                    <th>CVSS</th>
                                    <th>상태</th>
                                    <th>작업</th>
                                </tr>
                            </thead>
                            <tbody>
                                {vulnData?.items?.map((v: any) => (
                                    <tr key={v.id}>
                                        <td style={{ fontWeight: 600, fontFamily: 'monospace', fontSize: 12 }}>{v.cve_id}</td>
                                        <td>
                                            <div style={{ fontWeight: 500 }}>{v.library_name}</div>
                                            <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>{v.library_version}</div>
                                        </td>
                                        <td style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>{v.library_ecosystem}</td>
                                        <td>
                                            <span className={`badge badge-${v.severity?.toLowerCase()}`}>
                                                {SEVERITY_LABELS[v.severity] || v.severity || '-'}
                                            </span>
                                        </td>
                                        <td style={{ fontWeight: 600 }}>{v.cvss_v3_score?.toFixed(1) ?? '-'}</td>
                                        <td>
                                            <span className={`badge status-${v.status?.toLowerCase()}`}>
                                                {STATUS_LABELS[v.status] || v.status}
                                            </span>
                                        </td>
                                        <td>
                                            <div style={{ display: 'flex', gap: 6 }}>
                                                <button className="btn btn-secondary btn-sm"
                                                    onClick={() => { setSelectedVuln(v); setShowDetail(true) }}>
                                                    상세
                                                </button>
                                                {v.status === 'DETECTED' && (
                                                    <button className="btn btn-primary btn-sm"
                                                        onClick={() => updateStatus.mutate({ id: v.id, data: { status: 'SCHEDULED' } })}>
                                                        예정
                                                    </button>
                                                )}
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        {vulnData?.items?.length === 0 && (
                            <div className="empty-state"><p>취약점이 없습니다.</p></div>
                        )}
                    </div>
                )}
                {totalPages > 1 && (
                    <div style={{ display: 'flex', justifyContent: 'center', gap: 8, marginTop: 16 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}>이전</button>
                        <span style={{ padding: '5px 12px', color: 'var(--color-text-secondary)', fontSize: 13 }}>{page + 1} / {totalPages}</span>
                        <button className="btn btn-secondary btn-sm" onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}>다음</button>
                    </div>
                )}
            </div>

            {/* 상세 모달 */}
            {showDetail && selectedVuln && (
                <div className="modal-overlay" onClick={() => setShowDetail(false)}>
                    <div className="modal" style={{ maxWidth: 640 }} onClick={(e) => e.stopPropagation()}>
                        <h3 className="modal-title">{selectedVuln.cve_id} 상세</h3>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', gap: 8 }}>
                                <span className={`badge badge-${selectedVuln.severity?.toLowerCase()}`}>
                                    {SEVERITY_LABELS[selectedVuln.severity]}
                                </span>
                                <span className={`badge status-${selectedVuln.status?.toLowerCase()}`}>
                                    {STATUS_LABELS[selectedVuln.status]}
                                </span>
                            </div>
                            <div style={{ color: 'var(--color-text-secondary)', fontSize: 13 }}>
                                <strong>라이브러리:</strong> {selectedVuln.library_name} {selectedVuln.library_version} ({selectedVuln.library_ecosystem})
                            </div>
                            {detailData?.data?.cve?.description && (
                                <div style={{ padding: 12, background: 'var(--color-bg)', borderRadius: 'var(--radius-sm)', fontSize: 12.5, color: 'var(--color-text-secondary)', lineHeight: 1.6 }}>
                                    {detailData.data.cve.description}
                                </div>
                            )}
                            {detailData?.data?.llm_advice && (
                                <div>
                                    <strong style={{ fontSize: 13 }}>LLM 조치법</strong>
                                    <div className="markdown-content" style={{ marginTop: 8, padding: 12, background: 'var(--color-bg)', borderRadius: 'var(--radius-sm)', fontSize: 12.5 }}>
                                        <ReactMarkdown>{detailData.data.llm_advice}</ReactMarkdown>
                                    </div>
                                </div>
                            )}
                            <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                                <select className="form-select" style={{ flex: 1 }}
                                    defaultValue={selectedVuln.status}
                                    onChange={(e) => updateStatus.mutate({ id: selectedVuln.id, data: { status: e.target.value } })}>
                                    <option value="DETECTED">탐지됨</option>
                                    <option value="SCHEDULED">조치 예정</option>
                                    <option value="IN_PROGRESS">조치 중</option>
                                    <option value="RESOLVED">해결됨</option>
                                </select>
                                <button className="btn btn-secondary" onClick={() => requestLLM.mutate(selectedVuln.id)}
                                    disabled={requestLLM.isPending}>
                                    LLM 조치법 생성
                                </button>
                            </div>
                        </div>
                        <div style={{ marginTop: 16, textAlign: 'right' }}>
                            <button className="btn btn-secondary" onClick={() => setShowDetail(false)}>닫기</button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}
