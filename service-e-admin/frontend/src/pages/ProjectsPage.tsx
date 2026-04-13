import React, { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { projectsApi, apiKeysApi } from '../api/client'
import LibraryResultModal from '../components/LibraryResultModal'

// 스냅샷 상태 배지
const SnapshotStatusBadge = ({ status, errorMsg }: { status: string; errorMsg?: string }) => {
    const config: Record<string, { label: string; cls: string; icon: string }> = {
        done: { label: '완료', cls: 'badge-low', icon: '✅' },
        processing: { label: '분석중', cls: 'badge-medium', icon: '⏳' },
        failed: { label: '실패', cls: 'badge-critical', icon: '❌' },
        pending: { label: '대기중', cls: 'badge-none', icon: '🕐' },
    }
    const c = config[status] ?? { label: status, cls: 'badge-none', icon: '❓' }
    return (
        <span className={`badge ${c.cls}`} title={status === 'failed' ? errorMsg : ''}>
            {c.icon} {c.label}
        </span>
    )
}

// 개별 프로젝트 행 - 스냅샷 상태 실시간 조회
function ProjectRow({ p, onDep, onVuln, onDelete, onShowResult, depLoading, vulnLoading }: any) {
    const { data: snapshotData } = useQuery({
        queryKey: ['snapshots', p.id],
        queryFn: () => projectsApi.snapshots(p.id, 1),
        refetchInterval: (query: any) => {
            const status = query.state.data?.data?.snapshots?.[0]?.status
            return status === 'processing' || status === 'pending' ? 3000 : false
        },
    })
    const latestSnap = snapshotData?.data?.snapshots?.[0]
    const hasResult = latestSnap?.status === 'done'

    return (
        <tr>
            <td style={{ fontWeight: 600 }}>{p.name}</td>
            <td><span className="badge badge-none">{p.repo_type?.toUpperCase()}</span></td>
            <td style={{ fontSize: 12, color: 'var(--color-text-muted)', maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                <a href={p.repo_url} target="_blank" rel="noopener noreferrer" style={{ color: 'inherit' }}>{p.repo_url}</a>
            </td>
            <td style={{ fontSize: 12 }}>{p.branch}</td>
            <td>
                {latestSnap
                    ? <SnapshotStatusBadge status={latestSnap.status} errorMsg={latestSnap.error_message} />
                    : <span className="badge badge-none">미분석</span>
                }
            </td>
            <td style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
                {p.last_analyzed_at ? new Date(p.last_analyzed_at).toLocaleString('ko-KR') : '-'}
            </td>
            <td>
                <div style={{ display: 'flex', gap: 5, alignItems: 'center', flexWrap: 'wrap' }}>
                    <button
                        className="btn btn-primary btn-sm"
                        onClick={() => onDep(p.id)}
                        disabled={depLoading === p.id}
                        title="저장소에서 의존성 파일 파싱 및 라이브러리 수집 (Service A)"
                    >
                        {depLoading === p.id
                            ? <><span className="spinner" style={{ width: 10, height: 10, borderWidth: 2 }} /> 수집중</>
                            : '📦 의존성'}
                    </button>
                    {hasResult && (
                        <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => onShowResult(p)}
                            title="의존성 분석 결과 보기 및 엑셀 다운로드"
                            style={{ background: 'var(--color-surface-alt, #334155)', color: 'var(--color-text)' }}
                        >
                            📋 결과
                        </button>
                    )}
                    <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => onVuln(p.id)}
                        disabled={vulnLoading === p.id}
                        title="NVD 기준 보안 취약점 매핑 및 분석 (Service C)"
                        style={{ background: 'var(--color-warning, #f59e0b)', color: '#fff', borderColor: 'transparent' }}
                    >
                        {vulnLoading === p.id
                            ? <><span className="spinner" style={{ width: 10, height: 10, borderWidth: 2 }} /> 분석중</>
                            : '🔒 취약점'}
                    </button>
                    <button className="btn btn-danger btn-sm" onClick={() => onDelete(p)}>삭제</button>
                </div>
            </td>
        </tr>
    )
}

export default function ProjectsPage() {
    const qc = useQueryClient()
    const [showCreate, setShowCreate] = useState(false)
    const [selectedProject, setSelectedProject] = useState<any>(null)  // 결과 보기 모달 대상
    const [form, setForm] = useState({
        name: '', repo_url: '', repo_type: 'github', branch: 'main', description: '',
        api_key_id: '' as string | number,
    })
    const [toast, setToast] = useState<{ msg: string; type: 'success' | 'error' } | null>(null)
    const [depLoadingId, setDepLoadingId] = useState<number | null>(null)
    const [vulnLoadingId, setVulnLoadingId] = useState<number | null>(null)

    const showToast = (msg: string, type: 'success' | 'error') => {
        setToast({ msg, type })
        setTimeout(() => setToast(null), 5000)
    }

    const { data, isLoading } = useQuery({
        queryKey: ['projects'],
        queryFn: () => projectsApi.list({ limit: 50 }),
    })

    const { data: apiKeysData } = useQuery({
        queryKey: ['api-keys-for-project', form.repo_type],
        queryFn: () => apiKeysApi.list({ key_type: form.repo_type }),
        enabled: showCreate,
    })
    const availableKeys: any[] = apiKeysData?.data ?? []

    useEffect(() => {
        setForm(f => ({ ...f, api_key_id: '' }))
    }, [form.repo_type])

    const createProject = useMutation({
        mutationFn: (data: any) => projectsApi.create(data),
        onSuccess: (res) => {
            qc.invalidateQueries({ queryKey: ['projects'] })
            setShowCreate(false)
            setForm({ name: '', repo_url: '', repo_type: 'github', branch: 'main', description: '', api_key_id: '' })
            showToast(`프로젝트 "${res.data?.name}" 등록 완료`, 'success')
        },
        onError: (err: any) => {
            showToast(err?.response?.data?.detail || '프로젝트 등록 실패', 'error')
        },
    })

    const deleteProject = useMutation({
        mutationFn: (id: number) => projectsApi.delete(id),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: ['projects'] })
            showToast('프로젝트가 삭제되었습니다.', 'success')
        },
        onError: () => showToast('프로젝트 삭제 실패', 'error'),
    })

    // 의존성 분석 (Service A) - 라이브러리 수집
    const depAnalyze = useMutation({
        mutationFn: (id: number) => { setDepLoadingId(id); return projectsApi.analyze(id) },
        onSuccess: (_data, id) => {
            setDepLoadingId(null)
            const name = data?.data?.items?.find((p: any) => p.id === id)?.name || `#${id}`
            showToast(`"${name}" 의존성 분석 시작 - 라이브러리를 수집합니다`, 'success')
            // 스냅샷 상태 갱신을 위해 해당 프로젝트 쿼리 무효화
            qc.invalidateQueries({ queryKey: ['snapshots', id] })
            qc.invalidateQueries({ queryKey: ['projects'] })
        },
        onError: (err: any, id) => {
            setDepLoadingId(null)
            const detail = err?.response?.data?.detail || 'Service A가 실행 중인지 확인하세요.'
            showToast(`의존성 분석 실패: ${detail}`, 'error')
        },
    })

    // 취약점 분석 (Service C) - NVD 기준 매핑
    const vulnAnalyze = useMutation({
        mutationFn: (id: number) => { setVulnLoadingId(id); return projectsApi.vulnAnalyze(id) },
        onSuccess: (_data, id) => {
            setVulnLoadingId(null)
            const name = data?.data?.items?.find((p: any) => p.id === id)?.name || `#${id}`
            showToast(`"${name}" 취약점 분석 시작 - NVD 기준 보안 취약점을 매핑합니다`, 'success')
            qc.invalidateQueries({ queryKey: ['snapshots', id] })
        },
        onError: (err: any, id) => {
            setVulnLoadingId(null)
            const detail = err?.response?.data?.detail || 'Service C가 실행 중인지 확인하세요.'
            showToast(`취약점 분석 실패: ${detail}`, 'error')
        },
    })

    const handleDelete = (p: any) => {
        if (confirm(`"${p.name}" 프로젝트를 삭제하시겠습니까?`)) deleteProject.mutate(p.id)
    }

    const handleSubmit = () => {
        const payload: any = { ...form }
        if (!payload.api_key_id) delete payload.api_key_id
        else payload.api_key_id = Number(payload.api_key_id)
        createProject.mutate(payload)
    }

    const projects = data?.data

    return (
        <div>
            {/* 토스트 알림 */}
            {toast && (
                <div style={{
                    position: 'fixed', top: 24, right: 24, zIndex: 9999,
                    padding: '12px 20px', borderRadius: 8,
                    background: toast.type === 'success' ? '#22c55e' : '#ef4444',
                    color: '#fff', fontWeight: 600, fontSize: 14,
                    boxShadow: '0 4px 16px rgba(0,0,0,0.25)',
                    maxWidth: 440, lineHeight: 1.5,
                }}>
                    {toast.type === 'success' ? '✅ ' : '❌ '}{toast.msg}
                </div>
            )}

            <div className="page-header">
                <div>
                    <h2 className="page-title">프로젝트 관리</h2>
                    <p className="page-subtitle">분석 대상 프로젝트 등록 및 관리</p>
                </div>
                <button className="btn btn-primary" onClick={() => setShowCreate(true)}>+ 프로젝트 추가</button>
            </div>

            {/* 분석 버튼 안내 */}
            <div style={{ display: 'flex', gap: 16, marginBottom: 16, fontSize: 12, color: 'var(--color-text-muted)' }}>
                <span>📦 <b>의존성 분석</b>: 저장소에서 라이브러리 목록 수집 (Service A)</span>
                <span>🔒 <b>취약점 분석</b>: 수집된 라이브러리를 NVD 기준으로 보안 취약점 매핑 (Service C)</span>
            </div>

            <div className="card">
                {isLoading ? (
                    <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
                ) : (
                    <div className="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>프로젝트명</th>
                                    <th>유형</th>
                                    <th>URL</th>
                                    <th>브랜치</th>
                                    <th>분석 상태</th>
                                    <th>마지막 분석</th>
                                    <th>작업</th>
                                </tr>
                            </thead>
                            <tbody>
                                {projects?.items?.map((p: any) => (
                                    <ProjectRow
                                        key={p.id}
                                        p={p}
                                        onDep={(id: number) => depAnalyze.mutate(id)}
                                        onVuln={(id: number) => vulnAnalyze.mutate(id)}
                                        onDelete={handleDelete}
                                        onShowResult={(proj: any) => setSelectedProject(proj)}
                                        depLoading={depLoadingId}
                                        vulnLoading={vulnLoadingId}
                                    />
                                ))}
                            </tbody>
                        </table>
                        {projects?.items?.length === 0 && (
                            <div className="empty-state">
                                <h3>등록된 프로젝트가 없습니다</h3>
                                <p>프로젝트를 추가하여 취약점 분석을 시작하세요.</p>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {/* 의존성 분석 결과 팝업 */}
            {selectedProject && (
                <LibraryResultModal
                    project={selectedProject}
                    onClose={() => setSelectedProject(null)}
                />
            )}

            {showCreate && (
                <div className="modal-overlay" onClick={() => setShowCreate(false)}>
                    <div className="modal" onClick={(e) => e.stopPropagation()}>
                        <h3 className="modal-title">프로젝트 추가</h3>
                        <div className="form-group">
                            <label className="form-label">프로젝트명 *</label>
                            <input className="form-input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="my-project" />
                        </div>
                        <div className="form-group">
                            <label className="form-label">저장소 유형</label>
                            <select className="form-select" value={form.repo_type} onChange={(e) => setForm({ ...form, repo_type: e.target.value })}>
                                <option value="github">GitHub</option>
                                <option value="gitlab">GitLab</option>
                            </select>
                        </div>
                        <div className="form-group">
                            <label className="form-label">저장소 URL *</label>
                            <input className="form-input" value={form.repo_url} onChange={(e) => setForm({ ...form, repo_url: e.target.value })} placeholder="https://github.com/org/repo" />
                            <p style={{ fontSize: 11, color: 'var(--color-text-muted)', marginTop: 4 }}>URL에서 owner/repo를 자동 파싱합니다</p>
                        </div>
                        <div className="form-group">
                            <label className="form-label">브랜치</label>
                            <input className="form-input" value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} placeholder="main" />
                        </div>
                        <div className="form-group">
                            <label className="form-label">
                                {form.repo_type === 'github' ? 'GitHub' : 'GitLab'} API Key
                                <span style={{ fontWeight: 400, color: 'var(--color-text-muted)', marginLeft: 6, fontSize: 12 }}>(선택 - 비공개 저장소)</span>
                            </label>
                            {availableKeys.length === 0 ? (
                                <div style={{ fontSize: 12, color: 'var(--color-text-muted)', padding: '6px 0' }}>
                                    등록된 키 없음 · <a href="/api-keys" style={{ color: 'var(--color-primary)' }}>API Key 관리</a>에서 등록
                                </div>
                            ) : (
                                <select className="form-select" value={form.api_key_id} onChange={(e) => setForm({ ...form, api_key_id: e.target.value })}>
                                    <option value="">사용 안함 (공개 저장소)</option>
                                    {availableKeys.map((k: any) => (
                                        <option key={k.id} value={k.id}>{k.name} ({k.masked_value})</option>
                                    ))}
                                </select>
                            )}
                        </div>
                        <div className="form-group">
                            <label className="form-label">설명</label>
                            <textarea className="form-textarea" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="프로젝트 설명" style={{ minHeight: 70 }} />
                        </div>
                        {createProject.isError && (
                            <div className="alert alert-error" style={{ fontSize: 12, marginBottom: 8 }}>
                                {(createProject.error as any)?.response?.data?.detail || '등록 실패'}
                            </div>
                        )}
                        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                            <button className="btn btn-secondary" onClick={() => setShowCreate(false)}>취소</button>
                            <button className="btn btn-primary" onClick={handleSubmit} disabled={!form.name || !form.repo_url || createProject.isPending}>
                                {createProject.isPending ? '추가 중...' : '추가'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}
