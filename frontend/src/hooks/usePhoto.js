import { useEffect, useState } from 'react'
import { photoProblem } from '../lib/assessment.js'

/** One chosen photo with its object URL and the reason it was refused, if it was. */
export function usePhoto() {
  const [photo, setPhoto] = useState({ file: null, url: null, problem: null })
  const url = photo.url
  useEffect(() => () => url && URL.revokeObjectURL(url), [url])
  return {
    ...photo,
    /** Returns true when the file was accepted. */
    pick(file) {
      const problem = photoProblem(file)
      setPhoto((p) => (problem ? { ...p, problem } : { file, url: URL.createObjectURL(file), problem: null }))
      return !problem
    },
    clear: () => setPhoto({ file: null, url: null, problem: null }),
  }
}
