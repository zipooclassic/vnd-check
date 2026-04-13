import React, { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { cveApi } from '../api/client'

const SEVERITY_LABELS: Record<string, string> = {
    CRITICAL: '치명적', HIGH: '높음', MEDIUM: '보통', LOW: '낮음', NONE: '없음',
}

export default function CVEListPage() {
    const navigate = useNavigate()
    const [search, setSearch] = useState('')
    const [severity, setSeverity] = useState('')
    const [page, setPage] = useState(0)
    const limit = 20

    const { data, isLoading } = useQuery({
        queryKey: ['cves', search, severity, page],
        queryFn: () => cveApi.list({
            search: search || undefined,
            severity: severity || undefined,
            skip: page * limit,
            limit,
        }),
    })

    const cveData = data?.data
    const total = cveData?.total ?? 0
    const totalPages = Math.ceil(total / limit)

    return (
        <div>
            <div className="page-header">
                <div>
                    <h2 className="page-title">CVE 조회</h2>
                    <p className="page-subtitle">NVD에서 수집된 CVE 데이터 독립 조회 및 관리</p>
                </div>
            </div>

            <div className="filter-bar">
                <input
                    className="form-input"
                    placeholder="CVE ID 또는 설명 검색..."
                    value={search}
                    onChange={(e) => { setSearch(e.target.value); setPage(0) }}
                    style={{ minWidth: 240 }}
                />
                <select
                    className="form-select"
                    value={severity}
                    onChange={(e) => { setSeverity(e.target.value); setPage(0) }}
                >
                    <option value="">전체 심각도</option>
                    <option value="CRITICAL">치명적</option>
                    <option value="HIGH">높음</option>
                    <option value="MEDIUM">보통</option>
                    <option value="LOW">낮음</option>
                </select>
                <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>
                    총 {total.toLocaleString()}개
                </span>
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
                                    <th>심각도</th>
                                    <th>CVSS v3</th>
                                    <th>설명</th>
                                    <th>게시일</th>
                                    <th>조치법</th>
                                </tr>
                            </thead>
                            <tbody>
                                {cveData?.items?.map((cve: any) => (
                                    <tr
                                        key={cve.cve_id}
                                        style={{ cursor: 'pointer' }}
                                        onClick={() => navigate(`/cve/${cve.cve_id}`)}
                                    >
                                        <td style={{ fontWeight: 600, fontFamily: 'monospace', fontSize: 13 }}>
                                            {cve.cve_id}
                                        </td>
                                        <td>
                                            <span className={`badge badge-${cve.severity?.toLowerCase()}`}>
                                                {SEVERITY_LABELS[cve.severity] || cve.severity || '-'}
                                            </span>
                                        </td>
                                        <td style={{ fontWeight: 600 }}>
                                            {cve.cvss_v3_score?.toFixed(1) ?? '-'}
                                        </td>
                                        <td style={{ maxWidth: 400, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--color-text-secondary)', fontSize: 12 }}>
                                            {cve.description}
                                        </td>
                                        <td style={{ color: 'var(--color-text-muted)', fontSize: 12 }}>
                                            {cve.published_date ? new Date(cve.published_date).toLocaleDateString('ko-KR') : '-'}
                                        </td>
                                        <td>
                                            {cve.has_admin_note && (
                                                <span className="badge badge-low">조치법 있음</span>
                                            )}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        {cveData?.items?.length === 0 && (
                            <div className="empty-state"><p>검색 결과가 없습니다.</p></div>
                        )}
                    </div>
                )}

                {/* 페이지네이션 */}
                {totalPages > 1 && (
                    <div style={{ display: 'flex', justifyContent: 'center', gap: 8, marginTop: 16 }}>
                        <button className="btn btn-secondary btn-sm" onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}>이전</button>
                        <span style={{ padding: '5px 12px', color: 'var(--color-text-secondary)', fontSize: 13 }}>
                            {page + 1} / {totalPages}
                        </span>
                        <button className="btn btn-secondary btn-sm" onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}>다음</button>
                    </div>
                )}
            </div>
        </div>
    )
}
