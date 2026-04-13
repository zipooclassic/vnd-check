import React, { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import ReactMarkdown from 'react-markdown'
import { cveApi } from '../api/client'

export default function CVEDetailPage() {
    const { cveId } = useParams<{ cveId: string }>()
    const navigate = useNavigate()
    const qc = useQueryClient()
    const [showNoteForm, setShowNoteForm] = useState(false)
    const [noteTitle, setNoteTitle] = useState('')
    const [noteContent, setNoteContent] = useState('')

    const { data, isLoading } = useQuery({
        queryKey: ['cve', cveId],
        queryFn: () => cveApi.get(cveId!),
        enabled: !!cveId,
    })

    const addNote = useMutation({
        mutationFn: (data: any) => cveApi.addNote(cveId!, data),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: ['cve', cveId] })
            setShowNoteForm(false)
            setNoteTitle('')
            setNoteContent('')
        },
    })

    const deleteNote = useMutation({
        mutationFn: (noteId: number) => cveApi.deleteNote(cveId!, noteId),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['cve', cveId] }),
    })

    const cve = data?.data

    if (isLoading) return <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
    if (!cve) return <div className="empty-state"><p>CVE를 찾을 수 없습니다.</p></div>

    const severityClass = cve.severity?.toLowerCase()

    return (
        <div>
            <div className="page-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <button className="btn btn-secondary btn-sm" onClick={() => navigate(-1)}>← 목록</button>
                    <div>
                        <h2 className="page-title" style={{ fontFamily: 'monospace' }}>{cve.cve_id}</h2>
                        <p className="page-subtitle">{cve.nvd_status}</p>
                    </div>
                </div>
                <span className={`badge badge-${severityClass}`} style={{ fontSize: 14, padding: '4px 14px' }}>
                    {cve.severity} {cve.cvss_v3_score ? `(${cve.cvss_v3_score})` : ''}
                </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 16 }}>
                {/* 메인 정보 */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                    <div className="card">
                        <h3 className="card-title" style={{ marginBottom: 12 }}>취약점 설명</h3>
                        <p style={{ color: 'var(--color-text-secondary)', lineHeight: 1.7, fontSize: 13.5 }}>
                            {cve.description}
                        </p>
                    </div>

                    {/* CPE 매핑 */}
                    {cve.cpe_matches?.length > 0 && (
                        <div className="card">
                            <h3 className="card-title" style={{ marginBottom: 12 }}>영향 받는 소프트웨어 (CPE)</h3>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                                {cve.cpe_matches.slice(0, 10).map((m: any, i: number) => (
                                    <div key={i} style={{
                                        padding: '8px 12px', background: 'var(--color-bg)',
                                        borderRadius: 'var(--radius-sm)', fontFamily: 'monospace', fontSize: 12,
                                        color: 'var(--color-text-secondary)',
                                    }}>
                                        {m.cpe_uri}
                                        {(m.version_start_including || m.version_end_excluding) && (
                                            <span style={{ color: 'var(--color-text-muted)', marginLeft: 8 }}>
                                                {m.version_start_including && `≥ ${m.version_start_including}`}
                                                {m.version_end_excluding && ` < ${m.version_end_excluding}`}
                                            </span>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}

                    {/* 관리자 조치법 */}
                    <div className="card">
                        <div className="card-header">
                            <h3 className="card-title">관리자 조치법</h3>
                            <button className="btn btn-primary btn-sm" onClick={() => setShowNoteForm(true)}>
                                + 조치법 추가
                            </button>
                        </div>
                        {cve.admin_notes?.length === 0 ? (
                            <div className="empty-state" style={{ padding: '30px 0' }}>
                                <p>등록된 조치법이 없습니다.</p>
                            </div>
                        ) : (
                            cve.admin_notes?.map((note: any) => (
                                <div key={note.id} style={{
                                    padding: 16, background: 'var(--color-bg)',
                                    borderRadius: 'var(--radius-sm)', marginBottom: 10,
                                }}>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                                        <strong style={{ fontSize: 14 }}>{note.title}</strong>
                                        <button
                                            className="btn btn-danger btn-sm"
                                            onClick={() => deleteNote.mutate(note.id)}
                                        >삭제</button>
                                    </div>
                                    <div className="markdown-content">
                                        <ReactMarkdown>{note.content}</ReactMarkdown>
                                    </div>
                                </div>
                            ))
                        )}
                    </div>
                </div>

                {/* 사이드 정보 */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                    <div className="card">
                        <h3 className="card-title" style={{ marginBottom: 12 }}>CVSS 정보</h3>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                            {cve.cvss_v3_score && (
                                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>CVSS v3</span>
                                    <strong>{cve.cvss_v3_score}</strong>
                                </div>
                            )}
                            {cve.cvss_v4_score && (
                                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                    <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>CVSS v4</span>
                                    <strong>{cve.cvss_v4_score}</strong>
                                </div>
                            )}
                            {cve.cwe_ids?.length > 0 && (
                                <div>
                                    <span style={{ color: 'var(--color-text-muted)', fontSize: 13 }}>CWE</span>
                                    <div style={{ marginTop: 4, display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                                        {cve.cwe_ids.map((cwe: string) => (
                                            <span key={cwe} className="badge badge-none">{cwe}</span>
                                        ))}
                                    </div>
                                </div>
                            )}
                        </div>
                    </div>

                    {/* 영향 프로젝트 */}
                    {cve.affected_projects?.length > 0 && (
                        <div className="card">
                            <h3 className="card-title" style={{ marginBottom: 12 }}>영향 프로젝트</h3>
                            {cve.affected_projects.map((p: any) => (
                                <div key={p.id} style={{
                                    padding: '8px 12px', background: 'var(--color-bg)',
                                    borderRadius: 'var(--radius-sm)', marginBottom: 6,
                                    fontSize: 13, color: 'var(--color-text-secondary)',
                                }}>
                                    {p.name}
                                </div>
                            ))}
                        </div>
                    )}

                    {/* 참조 URL */}
                    {cve.reference_urls?.length > 0 && (
                        <div className="card">
                            <h3 className="card-title" style={{ marginBottom: 12 }}>참조 링크</h3>
                            {cve.reference_urls.slice(0, 5).map((url: string, i: number) => (
                                <a key={i} href={url} target="_blank" rel="noopener noreferrer"
                                    style={{
                                        display: 'block', fontSize: 12, color: 'var(--color-primary)', marginBottom: 6,
                                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'
                                    }}>
                                    {url}
                                </a>
                            ))}
                        </div>
                    )}
                </div>
            </div>

            {/* 조치법 추가 모달 */}
            {showNoteForm && (
                <div className="modal-overlay" onClick={() => setShowNoteForm(false)}>
                    <div className="modal" onClick={(e) => e.stopPropagation()}>
                        <h3 className="modal-title">CVE 조치법 등록</h3>
                        <div className="form-group">
                            <label className="form-label">제목</label>
                            <input className="form-input" value={noteTitle} onChange={(e) => setNoteTitle(e.target.value)} placeholder="조치법 제목" />
                        </div>
                        <div className="form-group">
                            <label className="form-label">내용 (마크다운 지원)</label>
                            <textarea className="form-textarea" value={noteContent} onChange={(e) => setNoteContent(e.target.value)}
                                placeholder="조치 방법을 마크다운 형식으로 작성하세요..." style={{ minHeight: 200 }} />
                        </div>
                        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                            <button className="btn btn-secondary" onClick={() => setShowNoteForm(false)}>취소</button>
                            <button className="btn btn-primary" onClick={() => addNote.mutate({ title: noteTitle, content: noteContent })}
                                disabled={!noteTitle || !noteContent || addNote.isPending}>
                                {addNote.isPending ? '저장 중...' : '저장'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}
