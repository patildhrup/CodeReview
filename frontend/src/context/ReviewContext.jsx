import React, { createContext, useContext, useState, useEffect } from 'react'
import { api } from '../services/api'

const ReviewContext = createContext(undefined)

export function ReviewProvider({ children }) {
  const [currentReview, setCurrentReview] = useState(null)
  const [progress, setProgress] = useState(null)
  const [findings, setFindings] = useState([])
  const [conflicts, setConflicts] = useState([])
  const [conflictResolutions, setConflictResolutions] = useState([])
  const [finalReview, setFinalReview] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [pollingInterval, setPollingInterval] = useState(null)

  const clearReview = () => {
    setCurrentReview(null)
    setProgress(null)
    setFindings([])
    setConflicts([])
    setConflictResolutions([])
    setFinalReview(null)
    setError(null)
    stopPolling()
  }

  const fetchReview = async (reviewId) => {
    setLoading(true)
    setError(null)
    try {
      const response = await api.get(`/reviews/${reviewId}`)
      setCurrentReview(response.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to fetch review')
    } finally {
      setLoading(false)
    }
  }

  const fetchProgress = async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/progress`)
      setProgress(response.data)
      // Update current review status from progress
      if (currentReview) {
        setCurrentReview({ ...currentReview, status: response.data.status })
      }
    } catch (err) {
      console.error('Failed to fetch progress:', err)
    }
  }

  const fetchFindings = async (reviewId, params) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/findings`, { params })
      setFindings(response.data)
    } catch (err) {
      console.error('Failed to fetch findings:', err)
    }
  }

  const fetchConflicts = async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/conflicts`)
      setConflicts(response.data)
      // Fetch resolutions for each conflict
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
  }

  const fetchFinalReview = async (reviewId) => {
    try {
      const response = await api.get(`/reviews/${reviewId}/result`)
      setFinalReview(response.data)
    } catch (err) {
      console.error('Failed to fetch final review:', err)
    }
  }

  const submitReview = async (prUrl) => {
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
  }

  const approveReview = async (reviewId, approval) => {
    await api.post(`/reviews/${reviewId}/approve`, approval)
    // Refresh review status
    await fetchReview(reviewId)
  }

  const publishReview = async (reviewId) => {
    await api.post(`/reviews/${reviewId}/publish`)
    await fetchReview(reviewId)
  }

  const startPolling = (reviewId) => {
    stopPolling()
    const interval = setInterval(() => {
      fetchProgress(reviewId)
      // Stop polling if review is complete
      if (progress && ['awaiting_approval', 'approved', 'rejected', 'published', 'failed'].includes(progress.status)) {
        stopPolling()
      }
    }, 3000)
    setPollingInterval(interval)
  }

  const stopPolling = () => {
    if (pollingInterval) {
      clearInterval(pollingInterval)
      setPollingInterval(null)
    }
  }

  // Cleanup on unmount
  useEffect(() => {
    return () => stopPolling()
  }, [])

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