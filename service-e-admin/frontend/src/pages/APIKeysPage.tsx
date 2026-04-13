import React, { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { apiKeysApi } from '../api/client'

const KEY_TYPE_LABELS: Record<string, string> = {
    github: 'GitHub', gitlab: 'GitLab', nvd: 'NVD API', openai: 'OpenAI', anthropic: 'Anthropic',
}

export default function APIKeysPage() {
    const qc = useQueryClient()
    const [showCreate, setShowCreate] = useState(false)
    const [form, setForm] = useState({ name: '', key_type: 'github', value: '' })

    const { data, isLoading } = useQuery({
        queryKey: ['api-keys'],
        queryFn: () => apiKeysApi.list(),
    })

    const createKey = useMutation({
        mutationFn: (data: any) => apiKeysApi.create(data),
        onSuccess: () => {
            qc.invalidateQueries({ queryKey: ['api-keys'] })
            setShowCreate(false)
            setForm({ name: '', key_type: 'github', value: '' })
        },
    })

    const deleteKey = useMutation({
        mutationFn: (id: number) => apiKeysApi.delete(id),
        onSuccess: () => qc.invalidateQueries({ queryKey: ['api-keys'] }),
    })

    const keys = data?.data

    return (
        <div>
            <div className="page-header">
                <div>
                    <h2 className="page-title">API Key 관리</h2>
                    <p className="page-subtitle">외부 서비스 API Key 암호화 저장 관리</p>
                </div>
                <button className="btn btn-primary" onClick={() => setShowCreate(true)}>+ API Key 추가</button>
            </div>

            <div className="card">
                {isLoading ? (
                    <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
                ) : (
                    <div className="table-container">
                        <table>
                            <thead>
                                <tr>
                                    <th>이름</th>
                                    <th>유형</th>
                                    <th>키 (마스킹)</th>
                                    <th>상태</th>
                                    <th>마지막 사용</th>
                                    <th>작업</th>
                                </tr>
                            </thead>
                            <tbody>
                                {keys?.map((k: any) => (
                                    <tr key={k.id}>
                                        <td style={{ fontWeight: 600 }}>{k.name}</td>
                                        <td><span className="badge badge-none">{KEY_TYPE_LABELS[k.key_type] || k.key_type}</span></td>
                                        <td style={{ fontFamily: 'monospace', fontSize: 12, color: 'var(--color-text-muted)' }}>{k.masked_value}</td>
                                        <td><span className={`badge ${k.is_active ? 'badge-low' : 'badge-none'}`}>{k.is_active ? '활성' : '비활성'}</span></td>
                                        <td style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
                                            {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString('ko-KR') : '미사용'}
                                        </td>
                                        <td>
                                            <button className="btn btn-danger btn-sm"
                                                onClick={() => {
                                                    if (confirm(`"${k.name}" API Key를 삭제하시겠습니까?`)) {
                                                        deleteKey.mutate(k.id)
                                                    }
                                                }}>
                                                삭제
                                            </button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                        {keys?.length === 0 && (
                            <div className="empty-state">
                                <h3>등록된 API Key가 없습니다</h3>
                                <p>GitHub, GitLab, NVD, LLM API Key를 등록하세요.</p>
                            </div>
                        )}
                    </div>
                )}
            </div>

            {showCreate && (
                <div className="modal-overlay" onClick={() => setShowCreate(false)}>
                    <div className="modal" onClick={(e) => e.stopPropagation()}>
                        <h3 className="modal-title">API Key 추가</h3>
                        <div className="alert alert-error" style={{ fontSize: 12 }}>
                            ⚠ API Key는 암호화되어 저장됩니다. 저장 후 원본 키는 조회할 수 없습니다.
                        </div>
                        <div className="form-group">
                            <label className="form-label">이름 *</label>
                            <input className="form-input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="My GitHub Token" />
                        </div>
                        <div className="form-group">
                            <label className="form-label">유형</label>
                            <select className="form-select" value={form.key_type} onChange={(e) => setForm({ ...form, key_type: e.target.value })}>
                                <option value="github">GitHub</option>
                                <option value="gitlab">GitLab</option>
                                <option value="nvd">NVD API</option>
                                <option value="openai">OpenAI</option>
                                <option value="anthropic">Anthropic</option>
                            </select>
                        </div>
                        <div className="form-group">
                            <label className="form-label">API Key *</label>
                            <input className="form-input" type="password" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} placeholder="sk-..." />
                        </div>
                        <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
                            <button className="btn btn-secondary" onClick={() => setShowCreate(false)}>취소</button>
                            <button className="btn btn-primary" onClick={() => createKey.mutate(form)}
                                disabled={!form.name || !form.value || createKey.isPending}>
                                {createKey.isPending ? '저장 중...' : '저장'}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    )
}
