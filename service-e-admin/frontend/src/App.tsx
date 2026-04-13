import React from 'react'
import { BrowserRouter, Routes, Route, Navigate, NavLink } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider, useAuth } from './contexts/AuthContext'
import LoginPage from './pages/LoginPage'
import DashboardPage from './pages/DashboardPage'
import ProjectsPage from './pages/ProjectsPage'
import VulnerabilitiesPage from './pages/VulnerabilitiesPage'
import CVEListPage from './pages/CVEListPage'
import CVEDetailPage from './pages/CVEDetailPage'
import NVDSyncPage from './pages/NVDSyncPage'
import APIKeysPage from './pages/APIKeysPage'
import './index.css'

const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: 1, staleTime: 30000 } },
})

function Sidebar() {
    const { user, logout } = useAuth()
    return (
        <aside className="sidebar">
            <div className="sidebar-logo">
                <div>
                    <h1>🛡 VND Check</h1>
                    <span>취약점 분석 시스템</span>
                </div>
            </div>
            <nav className="sidebar-nav">
                <div className="nav-section">
                    <div className="nav-section-title">메인</div>
                    <NavLink to="/" end className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="3" width="7" height="7" /><rect x="14" y="3" width="7" height="7" /><rect x="3" y="14" width="7" height="7" /><rect x="14" y="14" width="7" height="7" /></svg>
                        대시보드
                    </NavLink>
                    <NavLink to="/projects" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 7l9-4 9 4v10l-9 4-9-4V7z" /></svg>
                        프로젝트
                    </NavLink>
                </div>
                <div className="nav-section">
                    <div className="nav-section-title">취약점 관리</div>
                    <NavLink to="/vulnerabilities" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" /></svg>
                        취약점 목록
                    </NavLink>
                    <NavLink to="/cve" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="8" /><path d="m21 21-4.35-4.35" /></svg>
                        CVE 조회
                    </NavLink>
                    <NavLink to="/nvd-sync" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.66 0 3-4.03 3-9s-1.34-9-3-9m0 18c-1.66 0-3-4.03-3-9s1.34-9 3-9" /></svg>
                        NVD 동기화
                    </NavLink>
                </div>
                {user?.role === 'admin' && (
                    <div className="nav-section">
                        <div className="nav-section-title">관리</div>
                        <NavLink to="/api-keys" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 2l-2 2m-7.61 7.61a5.5 5.5 0 11-7.778 7.778 5.5 5.5 0 017.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4" /></svg>
                            API Key 관리
                        </NavLink>
                    </div>
                )}
            </nav>
            <div style={{ padding: '12px 16px', borderTop: '1px solid var(--color-border)' }}>
                <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginBottom: 8 }}>
                    {user?.full_name} ({user?.role})
                </div>
                <button className="btn btn-secondary btn-sm" onClick={logout} style={{ width: '100%' }}>
                    로그아웃
                </button>
            </div>
        </aside>
    )
}

function ProtectedLayout() {
    const { user, isLoading } = useAuth()
    if (isLoading) return <div className="loading"><div className="spinner" /><span>로딩 중...</span></div>
    if (!user) return <Navigate to="/login" replace />
    return (
        <div className="layout">
            <Sidebar />
            <main className="main-content">
                <Routes>
                    <Route path="/" element={<DashboardPage />} />
                    <Route path="/projects" element={<ProjectsPage />} />
                    <Route path="/vulnerabilities" element={<VulnerabilitiesPage />} />
                    <Route path="/cve" element={<CVEListPage />} />
                    <Route path="/cve/:cveId" element={<CVEDetailPage />} />
                    <Route path="/nvd-sync" element={<NVDSyncPage />} />
                    <Route path="/api-keys" element={<APIKeysPage />} />
                </Routes>
            </main>
        </div>
    )
}

export default function App() {
    return (
        <QueryClientProvider client={queryClient}>
            <AuthProvider>
                <BrowserRouter>
                    <Routes>
                        <Route path="/login" element={<LoginPage />} />
                        <Route path="/*" element={<ProtectedLayout />} />
                    </Routes>
                </BrowserRouter>
            </AuthProvider>
        </QueryClientProvider>
    )
}
