import React from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { nvdSyncApi } from '../api/client'
import { format } from 'date-fns'

const STATUS_LABELS: Record<string, string> = {
    RUNNING: '실행 중', SUCCESS: '성공', FAILED: '실패',
}

export default function NVDSyncPage() {
    const qc = useQueryClient()

    const { data: statusData, isLoading: statusLoading } = useQuery({
        queryKey: ['nvd-sync-status'],
        queryFn: () => nvdSyncApi.status(),
        refetchInterval: 10000,
    })

    const { data: historyData } = useQuery({
        queryKey: ['nvd-sync-history'],
        queryFn: () => nvdSyncApi.history({ limit: 10 }),
    })

    const triggerFull = useMutation({
        mutationFn: () => nvdSyncApi.triggerFull(),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['nvd-sync-status'] }),
    })

    const triggerIncremental = useMutation({
        mutationFn: () => nvdSyncApi.triggerIncremental(),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['nvd-sync-status'] }),
    })

    const sync = statusData?.data
    const history = historyData?.data

    return (
        <div>
            <div className="page-header">
                <div>
                    <h2 className="page-title">NVD 동기화</h2>
                    <p className="page-subtitle">NVD CVE 데이터 동기화 현황 및 수동 트리거</p>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                    <button className="btn btn-secondary"
                        onClick={() => triggerIncremental.mutate()}
                        disabled={sync?.is_running || triggerIncremental.isPending}>
                        증분 동기화
                    </button>
                    <button className="btn btn-primary"
                        onClick={() => {
                            if (confirm('전체 동기화는 수시간이 소요될 수 있습니다. 계속하시겠습니까?')) {
                                triggerFull.mutate()
                            }
                        }}
                        disabled={sync?.is_running || triggerFull.isPending}>
                        전체 동기화
                    </button>
                </div>
            </div>

            {/* 현황 카드 */}
            <div className="stat-grid" style={{ marginBottom: 24 }}>
                <div className="stat-card">
                    <span className="stat-label">동기화 상태</span>
                    <span className={`badge ${sync?.is_running ? 'badge-medium' : 'badge-low'}`} style={{ fontSize: 14, marginTop: 4 }}>
                        {sync?.is_running ? '실행 중' : '대기'}
                    </span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">총 CVE 수</span>
                    <span className="stat-value">{sync?.total_cves_in_db?.toLocaleString() ?? '-'}</span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">마지막 동기화</span>
                    <span style={{ fontSize: 13, color: 'var(--color-text-secondary)', marginTop: 4 }}>
                        {sync?.latest_sync?.completed_at
                            ? format(new Date(sync.latest_sync.completed_at), 'yyyy-MM-dd HH:mm')
                            : '미실행'}
                    </span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">마지막 신규 수집</span>
                    <span className="stat-value">{sync?.latest_sync?.total_inserted?.toLocaleString() ?? '-'}</span>
                </div>
            </div>

            {/* 동기화 이력 */}
            <div className="card">
                <h3 className="card-title" style={{ marginBottom: 16 }}>동기화 이력</h3>
                <div className="table-container">
                    <table>
                        <thead>
                            <tr>
                                <th>유형</th>
                                <th>상태</th>
                                <th>시작 시간</th>
                                <th>완료 시간</th>
                                <th>수집</th>
                                <th>신규</th>
                                <th>업데이트</th>
                                <th>오류</th>
                            </tr>
                        </thead>
                        <tbody>
                            {history?.items?.map((h: any) => (
                                <tr key={h.id}>
                                    <td>
                                        <span className="badge badge-none">
                                            {h.sync_type === 'full' ? '전체' : '증분'}
                                        </span>
                                    </td>
                                    <td>
                                        <span className={`badge ${h.status === 'SUCCESS' ? 'badge-low' : h.status === 'RUNNING' ? 'badge-medium' : 'badge-critical'}`}>
                                            {STATUS_LABELS[h.status] || h.status}
                                        </span>
                                    </td>
                                    <td style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
                                        {h.started_at ? format(new Date(h.started_at), 'MM-dd HH:mm') : '-'}
                                    </td>
                                    <td style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
                                        {h.completed_at ? format(new Date(h.completed_at), 'MM-dd HH:mm') : '-'}
                                    </td>
                                    <td style={{ fontWeight: 600 }}>{h.total_fetched?.toLocaleString()}</td>
                                    <td style={{ color: 'var(--color-low)', fontWeight: 600 }}>{h.total_inserted?.toLocaleString()}</td>
                                    <td style={{ color: 'var(--color-primary)', fontWeight: 600 }}>{h.total_updated?.toLocaleString()}</td>
                                    <td style={{ fontSize: 11, color: 'var(--color-critical)', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                        {h.error_message || '-'}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                    {history?.items?.length === 0 && (
                        <div className="empty-state"><p>동기화 이력이 없습니다.</p></div>
                    )}
                </div>
            </div>
        </div>
    )
}
