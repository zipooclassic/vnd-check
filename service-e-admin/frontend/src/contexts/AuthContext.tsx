import React, { createContext, useContext, useState, useEffect } from 'react'
import { authApi } from '../api/client'

interface User {
    id: number
    username: string
    email: string
    full_name: string
    role: string
}

interface AuthContextType {
    user: User | null
    isLoading: boolean
    login: (username: string, password: string) => Promise<void>
    logout: () => void
}

const AuthContext = createContext<AuthContextType | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
    const [user, setUser] = useState<User | null>(null)
    const [isLoading, setIsLoading] = useState(true)

    useEffect(() => {
        const token = localStorage.getItem('access_token')
        if (token) {
            authApi.me()
                .then((res) => setUser(res.data))
                .catch(() => localStorage.removeItem('access_token'))
                .finally(() => setIsLoading(false))
        } else {
            setIsLoading(false)
        }
    }, [])

    const login = async (username: string, password: string) => {
        const res = await authApi.login(username, password)
        localStorage.setItem('access_token', res.data.access_token)
        const meRes = await authApi.me()
        setUser(meRes.data)
    }

    const logout = () => {
        localStorage.removeItem('access_token')
        setUser(null)
        window.location.href = '/login'
    }

    return (
        <AuthContext.Provider value={{ user, isLoading, login, logout }}>
            {children}
        </AuthContext.Provider>
    )
}

export function useAuth() {
    const ctx = useContext(AuthContext)
    if (!ctx) throw new Error('useAuth must be used within AuthProvider')
    return ctx
}
