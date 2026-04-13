import axios from 'axios'

const api = axios.create({
    baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
    timeout: 30000,
})

// 요청 인터셉터 - JWT 토큰 자동 첨부
api.interceptors.request.use((config) => {
    const token = localStorage.getItem('access_token')
    if (token) {
        config.headers.Authorization = `Bearer ${token}`
    }
    return config
})

// 응답 인터셉터 - 401 시 로그인 페이지로
api.interceptors.response.use(
    (response) => response,
    (error) => {
        if (error.response?.status === 401) {
            localStorage.removeItem('access_token')
            window.location.href = '/login'
        }
        return Promise.reject(error)
    }
)

// Auth
export const authApi = {
    login: (username: string, password: string) => {
        const form = new FormData()
        form.append('username', username)
        form.append('password', password)
        return api.post('/auth/login', form)
    },
    me: () => api.get('/auth/me'),
}

// Projects
export const projectsApi = {
    list: (params?: any) => api.get('/projects', { params }),
    get: (id: number) => api.get(`/projects/${id}`),
    create: (data: any) => api.post('/projects', data),
    delete: (id: number) => api.delete(`/projects/${id}`),
    /** 의존성 분석: 저장소에서 라이브러리 수집 (Service A) */
    analyze: (id: number) => api.post(`/projects/${id}/analyze`),
    /** 취약점 분석: NVD 기준 보안 취약점 매핑 (Service C) */
    vulnAnalyze: (id: number) => api.post(`/projects/${id}/vuln-analyze`),
    /** 스냅샷(분석 이력) 조회 */
    snapshots: (id: number, limit = 5) => api.get(`/projects/${id}/snapshots`, { params: { limit } }),
    /** 라이브러리 목록 조회 (의존성 분석 결과) */
    libraries: (id: number, params?: any) => api.get(`/projects/${id}/libraries`, { params }),
    /** 라이브러리 Hierarchy 트리 조회 (전이 의존성 계층, 취약 노드 포함) */
    libraryTree: (id: number, snapshotId?: number) =>
        api.get(`/projects/${id}/libraries/tree`, { params: snapshotId ? { snapshot_id: snapshotId } : {} }),
    /** 역추적 API: 특정 라이브러리를 사용하는 부모 의존성 체인 조회 */
    dependents: (projectId: number, libId: number, snapshotId?: number) =>
        api.get(`/projects/${projectId}/libraries/${libId}/dependents`, {
            params: snapshotId ? { snapshot_id: snapshotId } : {},
        }),
}

// Vulnerabilities
export const vulnApi = {
    list: (params?: any) => api.get('/vulnerabilities', { params }),
    get: (id: number) => api.get(`/vulnerabilities/${id}`),
    updateStatus: (id: number, data: any) => api.patch(`/vulnerabilities/${id}/status`, data),
    addNote: (id: number, data: any) => api.post(`/vulnerabilities/${id}/admin-notes`, data),
    deleteNote: (vulnId: number, noteId: number) => api.delete(`/vulnerabilities/${vulnId}/admin-notes/${noteId}`),
    requestLLM: (id: number) => api.post(`/vulnerabilities/${id}/llm-advice/generate`),
}

// CVE
export const cveApi = {
    list: (params?: any) => api.get('/cve', { params }),
    get: (cveId: string) => api.get(`/cve/${cveId}`),
    addNote: (cveId: string, data: any) => api.post(`/cve/${cveId}/admin-notes`, data),
    updateNote: (cveId: string, noteId: number, data: any) => api.put(`/cve/${cveId}/admin-notes/${noteId}`, data),
    deleteNote: (cveId: string, noteId: number) => api.delete(`/cve/${cveId}/admin-notes/${noteId}`),
}

// NVD Sync
export const nvdSyncApi = {
    status: () => api.get('/nvd-sync/status'),
    history: (params?: any) => api.get('/nvd-sync/history', { params }),
    triggerFull: () => api.post('/nvd-sync/trigger/full'),
    triggerIncremental: () => api.post('/nvd-sync/trigger/incremental'),
}

// API Keys
export const apiKeysApi = {
    list: (params?: any) => api.get('/api-keys', { params }),
    create: (data: any) => api.post('/api-keys', data),
    delete: (id: number) => api.delete(`/api-keys/${id}`),
}

export default api
