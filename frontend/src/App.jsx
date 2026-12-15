import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import { Layout } from './layouts/Layout'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { DashboardPage } from './pages/DashboardPage'
import { ReviewDetailPage } from './pages/ReviewDetailPage'
import { AgentMonitoringPage } from './pages/AgentMonitoringPage'
import { FindingsPage } from './pages/FindingsPage'
import { ConflictsPage } from './pages/ConflictsPage'
import { FinalReviewPage } from './pages/FinalReviewPage'
import { ApprovalPage } from './pages/ApprovalPage'

function PrivateRoute({ children }) {
  const { isAuthenticated, loading } = useAuth()
  
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent"></div>
      </div>
    )
  }
  
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />
}

function PublicRoute({ children }) {
  const { isAuthenticated, loading } = useAuth()
  
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent"></div>
      </div>
    )
  }
  
  return isAuthenticated ? <Navigate to="/dashboard" replace /> : <>{children}</>
}

function RootRedirect() {
  const { isAuthenticated, loading } = useAuth()

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent"></div>
      </div>
    )
  }

  return <Navigate to={isAuthenticated ? '/dashboard' : '/login'} replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomePage />} />
      <Route path="/login" element={
        <PublicRoute>
          <LoginPage />
        </PublicRoute>
      } />
      <Route path="/auth/callback" element={
        <PublicRoute>
          <LoginPage />
        </PublicRoute>
      } />
      <Route element={
        <PrivateRoute>
          <Layout />
        </PrivateRoute>
      }>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/reviews/:reviewId" element={<ReviewDetailPage />} />
        <Route path="/reviews/:reviewId/agents" element={<AgentMonitoringPage />} />
        <Route path="/reviews/:reviewId/findings" element={<FindingsPage />} />
        <Route path="/reviews/:reviewId/conflicts" element={<ConflictsPage />} />
        <Route path="/reviews/:reviewId/review" element={<FinalReviewPage />} />
        <Route path="/reviews/:reviewId/approval" element={<ApprovalPage />} />
      </Route>
      <Route path="*" element={<RootRedirect />} />
    </Routes>
  )
}