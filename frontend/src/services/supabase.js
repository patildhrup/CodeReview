import { createClient } from '@supabase/supabase-js'
import { api } from './api'

let supabaseInstance = null
let cachedConfig = null

export async function getAuthConfig() {
  if (cachedConfig) return cachedConfig

  const envUrl = import.meta.env.VITE_SUPABASE_URL
  const envKey = import.meta.env.VITE_SUPABASE_ANON_KEY

  if (envUrl && envKey) {
    cachedConfig = {
      supabase_url: envUrl,
      supabase_key: envKey,
      supabase_auth_enabled: true,
      github_oauth_enabled: false,
    }
    return cachedConfig
  }

  const response = await api.get('/auth/config')
  cachedConfig = response.data
  return cachedConfig
}

export async function getSupabaseClient() {
  if (supabaseInstance) return supabaseInstance

  const config = await getAuthConfig()
  if (!config.supabase_auth_enabled || !config.supabase_url || !config.supabase_key) {
    return null
  }

  supabaseInstance = createClient(config.supabase_url, config.supabase_key, {
    auth: {
      autoRefreshToken: true,
      persistSession: true,
      detectSessionInUrl: true,
    },
  })
  return supabaseInstance
}
