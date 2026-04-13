import React, { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import * as XLSX from 'xlsx'
import { projectsApi } from '../api/client'

interface Props {
    project: { id: number; name: string }
    onClose: () => void
}

const ECOSYSTEM_LABELS: Record<string, string> = {
    pypi: 'Python (PyPI)',
    npm: 'Node.js (npm)',
    maven: 'Java (Maven)',
    gradle: 'Java (Gradle)',
    go: 'Go',
    gem: 'Ruby (Gem)',
    nuget: '.NET (NuGet)',
}

const ECOSYSTEM_COLOR: Record<string, string> = {
    pypi: '#3b82f6',
    npm: '#f97316',
    maven: '#ef4444',
    gradle: '#8b5cf6',
    go: '#06b6d4',
    gem: '#ec4899',
    nuget: '#10b981',
}

// ── 계층 트리 노드 컴포넌트 ──────────────────────────────
interface Vulnerability {
    cve_id: string
    severity: string | null
    status: string
}

interface TreeNode {
    library_id: number
    name: string
    version: string
    ecosystem: string
    purl?: string
    depth: number
    dependency_type: string
    is_vulnerable: boolean
    vulnerabilities: Vulnerability[]
    children: TreeNode[]
}

const SEVERITY_COLOR: Record<string, string> = {
    critical: '#dc2626',
    high: '#ea580c',
    medium: '#d97706',
    low: '#65a30d',
}

function TreeNodeView({
    node, expanded, level = 0, onSelect, selectedLibId,
}: {
    node: TreeNode
    expanded: boolean
    level?: number
    onSelect?: (node: TreeNode) => void
    selectedLibId?: number
}) {
    const [open, setOpen] = useState(level < 1)
    const hasChildren = node.children.length > 0
    const ecoColor = ECOSYSTEM_COLOR[node.ecosystem] || '#64748b'
    const indent = level * 20
    const isVulnerable = node.is_vulnerable
    const isSelected = selectedLibId === node.library_id

    // 전체 펼치기/접기 버튼 클릭 시 open 동기화
    useEffect(() => {
        setOpen(expanded)
    }, [expanded])

    return (
        <div style={{ marginLeft: indent }}>
            <div
                style={{
                    display: 'flex', alignItems: 'center', gap: 6, padding: '4px 6px',
                    borderLeft: `2px solid ${isVulnerable ? '#ef4444' : ecoColor + '20'}`,
                    marginBottom: 2,
                    borderRadius: 4,
                    background: isSelected
                        ? 'rgba(239,68,68,0.15)'
                        : isVulnerable
                            ? 'rgba(239,68,68,0.07)'
                            : level === 0
                                ? 'var(--color-surface-alt, #1e293b)'
                                : 'transparent',
                    outline: isSelected ? '1px solid #ef4444' : 'none',
                }}
            >
                {/* 폼드 아이콘 */}
                <span
                    style={{ fontSize: 10, color: 'var(--color-text-muted)', width: 14, textAlign: 'center', cursor: hasChildren ? 'pointer' : 'default' }}
                    onClick={() => hasChildren && setOpen(!open)}
                >
                    {hasChildren ? (open ? '▼' : '▶') : '·'}
                </span>

                {/* 취약 아이콘 */}
                {isVulnerable && (
                    <span title={node.vulnerabilities.map(v => v.cve_id).join(', ')}
                        style={{ fontSize: 12, cursor: 'default' }}>⚠️</span>
                )}

                {/* ecosystem 배지 */}
                <span style={{
                    fontSize: 9, padding: '1px 5px', borderRadius: 3,
                    background: ecoColor + '22', color: ecoColor, fontWeight: 700,
                    whiteSpace: 'nowrap', border: `1px solid ${ecoColor}44`,
                }}>
                    {node.ecosystem}
                </span>

                {/* 라이브러리명 (클릭 시 역추적) */}
                <span
                    style={{
                        fontFamily: 'monospace', fontSize: 12,
                        fontWeight: level === 0 ? 700 : 400,
                        color: isVulnerable ? '#f87171' : level === 0 ? 'var(--color-text)' : 'var(--color-text-muted)',
                        cursor: onSelect ? 'pointer' : 'default',
                        textDecoration: isSelected ? 'underline' : 'none',
                    }}
                    onClick={() => onSelect && onSelect(node)}
                    title={onSelect ? '클릭하여 역추적 조회' : undefined}
                >
                    {node.name}
                </span>

                {/* 버전 */}
                <span style={{
                    fontSize: 11, color: '#94a3b8', fontFamily: 'monospace',
                    background: '#ffffff08', padding: '0 4px', borderRadius: 3
                }}>
                    {node.version}
                </span>

                {/* CVE 배지 */}
                {isVulnerable && node.vulnerabilities.map(v => (
                    <span key={v.cve_id} style={{
                        fontSize: 9, padding: '1px 5px', borderRadius: 3,
                        background: (SEVERITY_COLOR[v.severity?.toLowerCase() || ''] || '#64748b') + '33',
                        color: SEVERITY_COLOR[v.severity?.toLowerCase() || ''] || '#64748b',
                        border: `1px solid ${SEVERITY_COLOR[v.severity?.toLowerCase() || ''] || '#64748b'}66`,
                        fontWeight: 700, whiteSpace: 'nowrap',
                    }}>
                        {v.cve_id}
                    </span>
                ))}

                {/* 자식 수 */}
                {hasChildren && (
                    <span style={{ fontSize: 10, color: '#64748b', marginLeft: 2 }}>
                        [{node.children.length}↓]
                    </span>
                )}
            </div>

            {/* 펼쳐진 자식들 */}
            {open && hasChildren && (
                <div style={{ borderLeft: `1px dashed ${ecoColor}40`, marginLeft: 16, paddingLeft: 4 }}>
                    {node.children.map((child, i) => (
                        <TreeNodeView
                            key={`${child.library_id}-${i}`}
                            node={child}
                            expanded={expanded}
                            level={level + 1}
                            onSelect={onSelect}
                            selectedLibId={selectedLibId}
                        />
                    ))}
                </div>
            )}
        </div>
    )
}

// ── 메인 모달 ──────────────────// ── 메인 모달 ──────────────────────
export default function LibraryResultModal({ project, onClose }: Props) {
    const [activeTab, setActiveTab] = useState<'flat' | 'tree'>('flat')
    const [search, setSearch] = useState('')
    const [ecosystemFilter, setEcosystemFilter] = useState('')
    const [directOnly, setDirectOnly] = useState(false)
    const [treeExpanded, setTreeExpanded] = useState(false)
    const [showVulnOnly, setShowVulnOnly] = useState(false)
    const [selectedNode, setSelectedNode] = useState<TreeNode | null>(null)
    const [dependentsData, setDependentsData] = useState<any>(null)
    const [dependentsLoading, setDependentsLoading] = useState(false)

    // 목록 API
    const { data, isLoading, isError } = useQuery({
        queryKey: ['libraries', project.id],
        queryFn: () => projectsApi.libraries(project.id, { limit: 1000 }),
        staleTime: 30000,
    })

    // 계층 트리 API
    const { data: treeData, isLoading: treeLoading } = useQuery({
        queryKey: ['libraryTree', project.id],
        queryFn: () => projectsApi.libraryTree(project.id),
        staleTime: 60000,
        enabled: activeTab === 'tree',
    })

    // 역추적 API 호시
    const handleNodeSelect = async (node: TreeNode) => {
        if (selectedNode?.library_id === node.library_id) {
            setSelectedNode(null)
            setDependentsData(null)
            return
        }
        setSelectedNode(node)
        setDependentsLoading(true)
        try {
            const res = await projectsApi.dependents(project.id, node.library_id)
            setDependentsData(res.data)
        } catch {
            setDependentsData(null)
        } finally {
            setDependentsLoading(false)
        }
    }

    const result = data?.data
    const allItems: any[] = result?.items ?? []
    const treeResult = treeData?.data

    // 클라이언트 필터링
    const filtered = allItems.filter(lib => {
        const matchSearch = !search ||
            lib.name.toLowerCase().includes(search.toLowerCase()) ||
            lib.version.toLowerCase().includes(search.toLowerCase())
        const matchEco = !ecosystemFilter || lib.ecosystem === ecosystemFilter
        const matchDirect = !directOnly || lib.is_direct
        return matchSearch && matchEco && matchDirect
    })

    // 생태계 목록 (unique)
    const ecosystems = [...new Set(allItems.map((l: any) => l.ecosystem))].filter(Boolean)

    // 생태계별 통계
    const ecoStats = allItems.reduce((acc: any, lib: any) => {
        acc[lib.ecosystem] = (acc[lib.ecosystem] || 0) + 1
        return acc
    }, {})

    const handleExcel = () => {
        const rows = filtered.map((lib, idx) => ({
            'No': idx + 1,
            '라이브러리명': lib.name,
            '버전': lib.version,
            '생태계': ECOSYSTEM_LABELS[lib.ecosystem] || lib.ecosystem,
            '의존성 유형': lib.is_direct ? '직접(Direct)' : '전이(Transitive)',
            '소스 파일': lib.source_file || '',
            'PURL': lib.purl || '',
            'CPE URI': lib.cpe_uri || '',
        }))

        const ws = XLSX.utils.json_to_sheet(rows)
        ws['!cols'] = [
            { wch: 5 }, { wch: 35 }, { wch: 18 }, { wch: 20 },
            { wch: 18 }, { wch: 35 }, { wch: 50 }, { wch: 50 },
        ]
        const wb = XLSX.utils.book_new()
        XLSX.utils.book_append_sheet(wb, ws, '라이브러리 목록')
        if (result?.snapshot) {
            const snap = result.snapshot
            const infoRows = [
                { '항목': '프로젝트', '값': project.name },
                { '항목': '분석 커밋', '값': snap.commit_hash },
                { '항목': '커밋 메시지', '값': snap.commit_message || '' },
                { '항목': '분석 일시', '값': snap.created_at || '' },
                { '항목': '총 라이브러리 수', '값': snap.library_count },
            ]
            const ws2 = XLSX.utils.json_to_sheet(infoRows)
            ws2['!cols'] = [{ wch: 20 }, { wch: 60 }]
            XLSX.utils.book_append_sheet(wb, ws2, '분석 정보')
        }
        const filename = `${project.name}_libraries_${new Date().toISOString().slice(0, 10)}.xlsx`
        XLSX.writeFile(wb, filename)
    }

    const handleTreeExcel = () => {
        if (!treeResult) return

        // DFS로 트리 flatten
        const rows: any[] = []
        const flattenNode = (node: TreeNode, depth: number) => {
            const indent = '  '.repeat(depth)  // 들여쓰기용 공백
            const prefix = depth === 0 ? '' : '└ '
            rows.push({
                '깊이': depth,
                '라이브러리명': indent + prefix + node.name,
                '버전': node.version,
                '생태계': ECOSYSTEM_LABELS[node.ecosystem] || node.ecosystem,
                '의존성 유형': node.dependency_type || (depth === 0 ? 'direct' : 'transitive'),
                '취약여부': node.is_vulnerable ? '취약' : '-',
                'CVE ID': node.vulnerabilities?.map((v: any) => v.cve_id).join(', ') || '',
                '심각도': node.vulnerabilities?.map((v: any) => v.severity).join(', ') || '',
                'PURL': node.purl || '',
            })
            for (const child of node.children) {
                flattenNode(child, depth + 1)
            }
        }
        for (const root of treeResult.tree) {
            flattenNode(root, 0)
        }

        const ws = XLSX.utils.json_to_sheet(rows)
        ws['!cols'] = [
            { wch: 5 }, { wch: 45 }, { wch: 18 }, { wch: 18 },
            { wch: 14 }, { wch: 8 }, { wch: 22 }, { wch: 12 }, { wch: 55 },
        ]
        const wb = XLSX.utils.book_new()
        XLSX.utils.book_append_sheet(wb, ws, '계층 트리')
        // 목록 시트도 함께 포함
        const flatRows = allItems.map((lib: any, idx: number) => ({
            'No': idx + 1,
            '라이브러리명': lib.name,
            '버전': lib.version,
            '생태계': ECOSYSTEM_LABELS[lib.ecosystem] || lib.ecosystem,
            '의존성 유형': lib.is_direct ? '직접(Direct)' : '전이(Transitive)',
            '소스 파일': lib.source_file || '',
        }))
        const ws2 = XLSX.utils.json_to_sheet(flatRows)
        ws2['!cols'] = [{ wch: 5 }, { wch: 35 }, { wch: 18 }, { wch: 18 }, { wch: 16 }, { wch: 35 }]
        XLSX.utils.book_append_sheet(wb, ws2, '라이브러리 목록')
        if (result?.snapshot) {
            const snap = result.snapshot
            const infoRows = [
                { '항목': '프로젝트', '값': project.name },
                { '항목': '분석 커밋', '값': snap.commit_hash },
                { '항목': '커밋 메시지', '값': snap.commit_message || '' },
                { '항목': '분석 일시', '값': snap.created_at || '' },
                { '항목': '직접 의존성', '값': treeResult.total_direct },
                { '항목': '전체 라이브러리', '값': treeResult.total_flat },
                { '항목': '취약 라이브러리', '값': treeResult.total_vulnerable || 0 },
            ]
            const ws3 = XLSX.utils.json_to_sheet(infoRows)
            ws3['!cols'] = [{ wch: 20 }, { wch: 60 }]
            XLSX.utils.book_append_sheet(wb, ws3, '분석 정보')
        }
        const filename = `${project.name}_tree_${new Date().toISOString().slice(0, 10)}.xlsx`
        XLSX.writeFile(wb, filename)
    }

    return (
        <div className="modal-overlay" onClick={onClose} style={{ alignItems: 'flex-start', paddingTop: 40 }}>
            <div
                className="modal"
                onClick={e => e.stopPropagation()}
                style={{ width: '90vw', maxWidth: 1100, maxHeight: '88vh', display: 'flex', flexDirection: 'column' }}
            >
                {/* 헤더 */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
                    <div>
                        <h3 className="modal-title" style={{ marginBottom: 4 }}>
                            📦 {project.name} — 의존성 분석 결과
                        </h3>
                        {result?.snapshot && (
                            <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>
                                커밋: <code style={{ fontSize: 11 }}>{result.snapshot.commit_hash?.slice(0, 8)}</code>
                                {result.snapshot.commit_message && ` · ${result.snapshot.commit_message.slice(0, 60)}`}
                                {result.snapshot.created_at && ` · ${new Date(result.snapshot.created_at).toLocaleString('ko-KR')}`}
                            </div>
                        )}
                    </div>
                    <div style={{ display: 'flex', gap: 8 }}>
                        {activeTab === 'flat' && (
                            <button className="btn btn-primary btn-sm" onClick={handleExcel}
                                disabled={filtered.length === 0}>
                                📥 엑셀 ({filtered.length}건)
                            </button>
                        )}
                        {activeTab === 'tree' && treeResult && treeResult.tree?.length > 0 && (
                            <button className="btn btn-primary btn-sm" onClick={handleTreeExcel}>
                                📥 계층 엑셀 ({treeResult.total_flat ?? 0}건)
                            </button>
                        )}
                        <button className="btn btn-secondary btn-sm" onClick={onClose}>✕ 닫기</button>
                    </div>
                </div>

                {/* 탭 */}
                <div style={{ display: 'flex', gap: 0, marginBottom: 12, borderBottom: '1px solid var(--color-border, #334155)' }}>
                    {(['flat', 'tree'] as const).map(tab => (
                        <button
                            key={tab}
                            onClick={() => setActiveTab(tab)}
                            style={{
                                padding: '8px 18px', border: 'none', cursor: 'pointer', fontSize: 13,
                                background: 'transparent', fontWeight: activeTab === tab ? 700 : 400,
                                color: activeTab === tab ? 'var(--color-primary, #3b82f6)' : 'var(--color-text-muted)',
                                borderBottom: activeTab === tab ? '2px solid var(--color-primary, #3b82f6)' : '2px solid transparent',
                                marginBottom: -1,
                            }}
                        >
                            {tab === 'flat' ? '📋 목록' : '🌳 계층'}
                        </button>
                    ))}
                    <span style={{ fontSize: 11, color: '#64748b', alignSelf: 'center', marginLeft: 12 }}>
                        직접 {treeResult?.total_direct ?? '-'}개 / 전체 {treeResult?.total_flat ?? allItems.length}개
                        {treeResult?.total_vulnerable > 0 && (
                            <span style={{ color: '#f87171', marginLeft: 8 }}>
                                ⚠️ 취약 {treeResult.total_vulnerable}개
                            </span>
                        )}
                    </span>
                </div>

                {/* ── 목록 탭 ── */}
                {activeTab === 'flat' && (
                    <>
                        {/* 생태계 통계 배지 */}
                        {!isLoading && allItems.length > 0 && (
                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 10 }}>
                                <span style={{ fontSize: 12, color: 'var(--color-text-muted)', alignSelf: 'center' }}>생태계:</span>
                                {Object.entries(ecoStats).map(([eco, cnt]: any) => (
                                    <button
                                        key={eco}
                                        className={`badge ${ecosystemFilter === eco ? 'badge-medium' : 'badge-none'}`}
                                        onClick={() => setEcosystemFilter(ecosystemFilter === eco ? '' : eco)}
                                        style={{ cursor: 'pointer', border: 'none', borderLeft: `3px solid ${ECOSYSTEM_COLOR[eco] || '#64748b'}` }}
                                    >
                                        {ECOSYSTEM_LABELS[eco] || eco} ({cnt})
                                    </button>
                                ))}
                            </div>
                        )}

                        {/* 필터 */}
                        <div style={{ display: 'flex', gap: 10, marginBottom: 10, flexWrap: 'wrap' }}>
                            <input className="form-input" placeholder="이름/버전 검색..."
                                value={search} onChange={e => setSearch(e.target.value)}
                                style={{ flex: '1 1 200px', minWidth: 160 }} />
                            <select className="form-select" value={ecosystemFilter}
                                onChange={e => setEcosystemFilter(e.target.value)} style={{ width: 170 }}>
                                <option value="">전체 생태계</option>
                                {ecosystems.map(eco => (
                                    <option key={eco} value={eco}>{ECOSYSTEM_LABELS[eco] || eco}</option>
                                ))}
                            </select>
                            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                                <input type="checkbox" checked={directOnly}
                                    onChange={e => setDirectOnly(e.target.checked)} />
                                직접 의존성만
                            </label>
                        </div>

                        {/* 테이블 */}
                        <div style={{ flex: 1, overflow: 'auto' }}>
                            {isLoading ? (
                                <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
                            ) : isError ? (
                                <div className="alert alert-error">데이터를 불러올 수 없습니다.</div>
                            ) : allItems.length === 0 ? (
                                <div className="empty-state">
                                    <h3>분석 결과가 없습니다</h3>
                                    <p>📦 의존성 분석 버튼을 먼저 실행하세요.</p>
                                </div>
                            ) : (
                                <table style={{ fontSize: 13 }}>
                                    <thead>
                                        <tr>
                                            <th style={{ width: 40 }}>#</th>
                                            <th>라이브러리명</th>
                                            <th style={{ width: 120 }}>버전</th>
                                            <th style={{ width: 140 }}>생태계</th>
                                            <th style={{ width: 80 }}>유형</th>
                                            <th>소스 파일</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {filtered.map((lib, idx) => (
                                            <tr key={lib.id}>
                                                <td style={{ color: 'var(--color-text-muted)', fontSize: 11 }}>{idx + 1}</td>
                                                <td style={{ fontWeight: 600, fontFamily: 'monospace' }}>{lib.name}</td>
                                                <td style={{ fontFamily: 'monospace', fontSize: 12 }}>{lib.version}</td>
                                                <td>
                                                    <span className="badge badge-none" style={{
                                                        fontSize: 11,
                                                        borderLeft: `3px solid ${ECOSYSTEM_COLOR[lib.ecosystem] || '#64748b'}`,
                                                    }}>
                                                        {ECOSYSTEM_LABELS[lib.ecosystem] || lib.ecosystem}
                                                    </span>
                                                </td>
                                                <td>
                                                    <span className={`badge ${lib.is_direct ? 'badge-low' : 'badge-none'}`} style={{ fontSize: 11 }}>
                                                        {lib.is_direct ? '직접' : '전이'}
                                                    </span>
                                                </td>
                                                <td style={{ fontSize: 11, color: 'var(--color-text-muted)', maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                                                    title={lib.source_file}>
                                                    {lib.source_file || '-'}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            )}
                        </div>
                    </>
                )}

                {/* ── 계켵 탭 ── */}
                {activeTab === 'tree' && (
                    <div style={{ flex: 1, overflow: 'auto' }}>
                        {treeLoading ? (
                            <div className="loading"><div className="spinner" /><span>계층 트리 로딩 중...</span></div>
                        ) : !treeResult || treeResult.tree.length === 0 ? (
                            <div className="empty-state">
                                <h3>계층 데이터가 없습니다</h3>
                                <p>의존성 재분석 후 전이 의존성이 수집되면 계층 트리가 표시됩니다.</p>
                            </div>
                        ) : (
                            <>
                                {/* 컨트롤 바 */}
                                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 12 }}>
                                    <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                                        <span style={{ fontSize: 12, color: '#64748b' }}>
                                            ▶/▼ 클릭하여 접기/펼치기 · 라이브러리명 클릭 → 역추적
                                        </span>
                                        {treeResult.total_vulnerable > 0 && (
                                            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, cursor: 'pointer', color: '#f87171' }}>
                                                <input
                                                    type="checkbox"
                                                    checked={showVulnOnly}
                                                    onChange={e => setShowVulnOnly(e.target.checked)}
                                                />
                                                ⚠️ 취약 라이브러리만 ({treeResult.total_vulnerable}개)
                                            </label>
                                        )}
                                    </div>
                                    <button className="btn btn-secondary btn-sm"
                                        onClick={() => setTreeExpanded(!treeExpanded)}>
                                        {treeExpanded ? '전체 접기' : '전체 펼치기'}
                                    </button>
                                </div>

                                {/* 트리 + 역추적 패널 */}
                                <div style={{ display: 'flex', gap: 12, height: 'calc(100% - 44px)' }}>
                                    {/* 트리 영역 */}
                                    <div style={{ flex: 1, overflow: 'auto', fontFamily: 'monospace' }}>
                                        {treeResult.tree
                                            .filter((node: TreeNode) => !showVulnOnly || node.is_vulnerable ||
                                                node.children.some((c: TreeNode) => c.is_vulnerable))
                                            .map((node: TreeNode, i: number) => (
                                                <TreeNodeView
                                                    key={`${node.library_id}-${i}`}
                                                    node={node}
                                                    expanded={treeExpanded}
                                                    level={0}
                                                    onSelect={handleNodeSelect}
                                                    selectedLibId={selectedNode?.library_id}
                                                />
                                            ))}
                                    </div>

                                    {/* 역추적 패널 */}
                                    {selectedNode && (
                                        <div style={{
                                            width: 320, minWidth: 260, borderLeft: '1px solid var(--color-border, #334155)',
                                            paddingLeft: 12, overflow: 'auto',
                                        }}>
                                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                                                <span style={{ fontSize: 12, fontWeight: 700, color: '#94a3b8' }}>🔗 역추적 경로</span>
                                                <button
                                                    className="btn btn-secondary btn-sm"
                                                    onClick={() => { setSelectedNode(null); setDependentsData(null) }}
                                                    style={{ padding: '2px 8px', fontSize: 11 }}
                                                >✕</button>
                                            </div>
                                            <div style={{ fontSize: 11, color: '#f87171', marginBottom: 8, fontFamily: 'monospace' }}>
                                                {selectedNode.name}@{selectedNode.version}
                                            </div>
                                            {dependentsLoading ? (
                                                <div className="loading" style={{ padding: '12px 0' }}>
                                                    <div className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
                                                    <span style={{ fontSize: 12 }}>역추적 조회 중...</span>
                                                </div>
                                            ) : !dependentsData ? (
                                                <div style={{ fontSize: 12, color: '#64748b' }}>데이터 없음</div>
                                            ) : (
                                                <>
                                                    <div style={{ fontSize: 11, color: '#64748b', marginBottom: 6 }}>
                                                        부모 경로 {dependentsData.total_paths}개
                                                    </div>
                                                    {dependentsData.paths_to_root.map((p: any, i: number) => (
                                                        <div key={i} style={{
                                                            marginBottom: 8, padding: '6px 8px',
                                                            background: 'var(--color-surface-alt, #1e293b)',
                                                            borderRadius: 4, fontSize: 11,
                                                        }}>
                                                            {p.path.map((lib: any, j: number) => (
                                                                <span key={j}>
                                                                    {j > 0 && <span style={{ color: '#64748b' }}> → </span>}
                                                                    <span style={{
                                                                        fontFamily: 'monospace',
                                                                        color: lib.is_direct ? '#60a5fa' : lib.name === selectedNode.name ? '#f87171' : '#94a3b8',
                                                                        fontWeight: lib.is_direct ? 700 : 400,
                                                                    }}>
                                                                        {lib.name.split(':').pop() || lib.name}
                                                                    </span>
                                                                </span>
                                                            ))}
                                                        </div>
                                                    ))}
                                                </>
                                            )}
                                        </div>
                                    )}
                                </div>
                            </>
                        )}
                    </div>
                )}
            </div>
        </div>
    )
}
