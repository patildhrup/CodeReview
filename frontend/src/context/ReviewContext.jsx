import React, { createContext, useContext, useState, useEffect, useRef, useCallback } from 'react'
import { api } from '../services/api'

const ReviewContext = createContext(undefined)

const TERMINAL_STATUSES = ['awaiting_approval', 'approved', 'rejected', 'published', 'failed']

export function ReviewProvider({ children }) {
  const [currentReview, setCurrentReview] = useState(null)
  const [progress, setProgress] = useState(null)
  const [findings, setFindings] = useState([])
  const [conflicts, setConflicts] = useState([])
  const [conflictResolutions, setConflictResolutions] = useState([])
  const [finalReview, setFinalReview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const pollingIntervalRef = useRef(null)

  const stopPolling = useCallback(() => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current)
      pollingIntervalRef.current = null
    }
  }, [])

  const clearReview = useCallback(() => {
    setCurrentReview(null)
    setProgress(null)
    setFindings([])
    setConflicts([])
    setConflictResolutions([])
    setFinalReview(null)
    setError(null)
    stopPolling()
  }, [stopPolling])

  const fetchReview = useCallback(async (reviewId) => {
    setLoading(true)
    setError(null)
    try {
      const response = await api.get(`/reviews/${reviewId}`)
      setCurrentReview(response.data)
      return response.data
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to fetch review')
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  const fetchProgress = useCallback(async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/progress`)
      setProgress(response.data)
      setCurrentReview(prev => (prev ? { ...prev, status: response.data.status } : prev))
      return response.data
    } catch (err) {
      console.error('Failed to fetch progress:', err)
      return null
    }
  }, [])

  const fetchFindings = useCallback(async (reviewId, params) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/findings`, { params })
      setFindings(response.data)
    } catch (err) {
      console.error('Failed to fetch findings:', err)
    }
  }, [])

  const fetchConflicts = useCallback(async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/conflicts`)
      setConflicts(response.data)
      for (const conflict of response.data) {
        try {
          const resResponse = await api.get(`/reviews/${reviewId}/conflicts/${conflict.id}/resolution`)
          setConflictResolutions(prev => [...prev.filter(r => r.conflict_id !== conflict.id), resResponse.data])
        } catch (e) {
          console.error(`Failed to fetch resolution for ${conflict.id}:`, e)
        }
      }
    } catch (err) {
      console.error('Failed to fetch conflicts:', err)
    }
  }, [])

  const fetchFinalReview = useCallback(async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/result`)
      setFinalReview(response.data)
      return response.data
    } catch (err) {
      console.error('Failed to fetch final review:', err)
      return null
    }
  }, [])

  const submitReview = useCallback(async (prUrl) => {
    setLoading(true)
    setError(null)
    try {
      const response = await api.post('/reviews', { pr_url: prUrl })
      return response.data.review_id
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit review')
      throw err
    } finally {
      setLoading(false)
    }
  }, [])

  const approveReview = useCallback(async (reviewId, approval) => {
    await api.post(`/reviews/${reviewId}/approve`, approval)
    await fetchReview(reviewId)
  }, [fetchReview])

  const publishReview = useCallback(async (reviewId) => {
    const response = await api.post(`/reviews/${reviewId}/publish`)
    await fetchReview(reviewId)
    return response.data
  }, [fetchReview])

  const startPolling = useCallback((reviewId) => {
    stopPolling()
    pollingIntervalRef.current = setInterval(async () => {
      const data = await fetchProgress(reviewId)
      if (data && TERMINAL_STATUSES.includes(data.status)) {
        stopPolling()
        fetchReview(reviewId)
        if (data.status !== 'failed') {
          fetchFinalReview(reviewId)
        }
      }
    }, 1500)
  }, [stopPolling, fetchProgress, fetchReview, fetchFinalReview])

  // Cleanup on unmount
  useEffect(() => {
    return () => stopPolling()
  }, [stopPolling])

  return (
    <ReviewContext.Provider value={{
      currentReview,
      progress,
      findings,
      conflicts,
      conflictResolutions,
      finalReview,
      loading,
      error,
      fetchReview,
      fetchProgress,
      fetchFindings,
      fetchConflicts,
      fetchFinalReview,
      submitReview,
      approveReview,
      publishReview,
      clearReview,
      startPolling,
      stopPolling,
    }}>
      {children}
    </ReviewContext.Provider>
  )
}

export function useReview() {
  const context = useContext(ReviewContext)
  if (!context) {
    throw new Error('useReview must be used within ReviewProvider')
  }
  return context
}