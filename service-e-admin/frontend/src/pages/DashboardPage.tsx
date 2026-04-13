import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { vulnApi, projectsApi, nvdSyncApi } from '../api/client'
import { format } from 'date-fns'

const SEVERITY_LABELS: Record<string, string> = {
    CRITICAL: '치명적', HIGH: '높음', MEDIUM: '보통', LOW: '낮음',
}

export default function DashboardPage() {
    const { data: vulns } = useQuery({
        queryKey: ['vulns-summary'],
        queryFn: () => vulnApi.list({ limit: 5, status: 'DETECTED' }),
    })
    const { data: projects } = useQuery({
        queryKey: ['projects-summary'],
        queryFn: () => projectsApi.list({ limit: 5 }),
    })
    const { data: syncStatus } = useQuery({
        queryKey: ['nvd-sync-status'],
        queryFn: () => nvdSyncApi.status(),
        refetchInterval: 30000,
    })

    const vulnData = vulns?.data
    const projectData = projects?.data
    const syncData = syncStatus?.data

    // 심각도별 카운트
    const severityCounts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 }
    vulnData?.items?.forEach((v: any) => {
        if (v.severity && severityCounts[v.severity as keyof typeof severityCounts] !== undefined) {
            severityCounts[v.severity as keyof typeof severityCounts]++
        }
    })

    return (
        <div>
            <div className="page-header">
                <div>
                    <h2 className="page-title">대시보드</h2>
                    <p className="page-subtitle">취약점 분석 시스템 현황</p>
                </div>
            </div>

            {/* 통계 카드 */}
            <div className="stat-grid">
                <div className="stat-card">
                    <span className="stat-label">전체 프로젝트</span>
                    <span className="stat-value">{projectData?.total ?? '-'}</span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">탐지된 취약점</span>
                    <span className="stat-value critical">{vulnData?.total ?? '-'}</span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">NVD CVE 수</span>
                    <span className="stat-value">{syncData?.total_cves_in_db?.toLocaleString() ?? '-'}</span>
                </div>
                <div className="stat-card">
                    <span className="stat-label">마지막 동기화</span>
                    <span style={{ fontSize: 13, color: 'var(--color-text-secondary)' }}>
                        {syncData?.latest_sync?.completed_at
                            ? format(new Date(syncData.latest_sync.completed_at), 'MM/dd HH:mm')
                            : '미실행'}
                    </span>
                </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
                {/* 최근 탐지 취약점 */}
                <div className="card">
                    <div className="card-header">
                        <h3 className="card-title">최근 탐지 취약점</h3>
                        <a href="/vulnerabilities" className="btn btn-secondary btn-sm">전체 보기</a>
                    </div>
                    {vulnData?.items?.length === 0 ? (
                        <div className="empty-state"><p>탐지된 취약점이 없습니다.</p></div>
                    ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                            {vulnData?.items?.slice(0, 5).map((v: any) => (
                                <div key={v.id} style={{
                                    display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                                    padding: '10px 12px', background: 'var(--color-bg)', borderRadius: 'var(--radius-sm)',
                                }}>
                                    <div>
                                        <div style={{ fontWeight: 600, fontSize: 13 }}>{v.cve_id}</div>
                                        <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
                                            {v.library_name} {v.library_version}
                                        </div>
                                    </div>
                                    <span className={`badge badge-${v.severity?.toLowerCase()}`}>
                                        {SEVERITY_LABELS[v.severity] || v.severity}
                                    </span>
                                </div>
                            ))}
                        </div>
                    )}
                </div>

                {/* NVD 동기화 현황 */}
                <div className="card">
                    <div className="card-header">
                        <h3 className="card-title">NVD 동기화 현황</h3>
                        <a href="/nvd-sync" className="btn btn-secondary btn-sm">상세 보기</a>
                    </div>
                    {syncData ? (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>동기화 상태</span>
                                <span className={`badge ${syncData.is_running ? 'badge-medium' : 'badge-low'}`}>
                                    {syncData.is_running ? '실행 중' : '대기'}
                                </span>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>총 CVE 수</span>
                                <span style={{ fontWeight: 600 }}>{syncData.total_cves_in_db?.toLocaleString()}</span>
                            </div>
                            {syncData.latest_sync && (
                                <>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                        <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>마지막 동기화 유형</span>
                                        <span style={{ fontWeight: 600 }}>{syncData.latest_sync.sync_type === 'full' ? '전체' : '증분'}</span>
                                    </div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                        <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>신규 수집</span>
                                        <span style={{ fontWeight: 600 }}>{syncData.latest_sync.total_inserted?.toLocaleString()}</span>
                                    </div>
                                </>
                            )}
                        </div>
                    ) : (
                        <div className="empty-state"><p>동기화 이력이 없습니다.</p></div>
                    )}
                </div>
            </div>
        </div>
    )
}
