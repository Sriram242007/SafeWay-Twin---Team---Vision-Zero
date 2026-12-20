import { useCallback, useEffect, useRef, useState } from 'react'
import { createAnnouncer } from '../lib/alerts.js'

const KEY = 'roadguard.voice'
export const VOICE_DEFAULTS = {
  enabled: false,
  rate: 1,
  volume: 1,
  kinds: { curve: true, speed: true, school: true, report: true },
}

function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY)) || {}
    return { ...VOICE_DEFAULTS, ...saved, kinds: { ...VOICE_DEFAULTS.kinds, ...saved.kinds } }
  } catch {
    return VOICE_DEFAULTS
  }
}

/** Spoken alerts through the browser's own speech engine. Settings stay on this device. */
export function useVoice() {
  const supported = typeof window !== 'undefined' && 'speechSynthesis' in window
  const [settings, setSettings] = useState(load)
  const [lastSpoken, setLastSpoken] = useState(null)
  const announcer = useRef(null)
  announcer.current ??= createAnnouncer()

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(settings))
    } catch {
      // Private browsing can refuse storage; the settings then last for this visit.
    }
  }, [settings])

  const speak = useCallback(
    (text, options = settings) => {
      if (!supported || !text) return
      const synth = window.speechSynthesis
      synth.cancel()
      const u = new SpeechSynthesisUtterance(text)
      const voices = synth.getVoices()
      const voice = voices.find((v) => v.lang === 'en-IN') || voices.find((v) => v.lang?.startsWith('en'))
      if (voice) u.voice = voice
      u.lang = voice?.lang || 'en-IN'
      u.rate = options.rate
      u.volume = options.volume
      synth.speak(u)
      setLastSpoken(text)
    },
    [settings, supported],
  )

  /** Say the most urgent alert that is due, if any. */
  const announce = useCallback(
    (alerts) => {
      if (!settings.enabled) return
      const due = announcer.current.next(alerts, { kinds: settings.kinds })
      if (due) speak(due.speech)
    },
    [settings, speak],
  )

  const update = (change) => setSettings((s) => ({ ...s, ...change }))
  const toggle = () => {
    const enabled = !settings.enabled
    update({ enabled })
    if (enabled) speak('Voice alerts on.')
    else if (supported) window.speechSynthesis.cancel()
  }
  const reset = useCallback(() => announcer.current.reset(), [])

  return { supported, settings, update, toggle, speak, announce, reset, lastSpoken }
}
