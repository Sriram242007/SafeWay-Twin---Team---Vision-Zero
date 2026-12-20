import { useRef, useState } from 'react'
import { boxLabels, hazardGroup, HAZARD_GROUP, PHOTO_TYPES } from '../lib/assessment.js'
import { fmtNum } from '../lib/format.js'
import Icon from './Icon.jsx'
import { Loading } from './States.jsx'

/** A button that opens the file picker. */
export function PhotoButton({ onFile, children, className = 'btn-ghost text-xs', disabled, id }) {
  const input = useRef(null)
  return (
    <>
      <button type="button" className={className} disabled={disabled} onClick={() => input.current?.click()}>
        {children}
      </button>
      <input
        ref={input}
        id={id}
        type="file"
        accept={PHOTO_TYPES.join(',')}
        aria-label="Road photo"
        tabIndex={-1}
        className="sr-only"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) onFile(f)
          e.target.value = ''
        }}
      />
    </>
  )
}

export function Dropzone({ onFile, title = 'Drop a dashcam or survey photo', disabled }) {
  const [over, setOver] = useState(false)
  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        const f = e.dataTransfer.files?.[0]
        if (f && !disabled) onFile(f)
      }}
      className={`grid min-h-64 place-items-center rounded-[14px] border-2 border-dashed p-8 text-center transition ${
        over ? 'border-hivis bg-hivis/5' : 'border-seam-2 bg-night/40'
      }`}
    >
      <div>
        <span className="mx-auto grid h-14 w-14 place-items-center rounded-full border border-seam-2 text-paint-2">
          <Icon name="upload" size={24} />
        </span>
        <p className="display mt-4 text-2xl font-bold">{title}</p>
        <p className="mt-1 text-sm text-paint-2">JPEG, PNG or WebP, up to 10 MB</p>
        <div className="mt-5">
          <PhotoButton className="btn-primary" onFile={onFile} disabled={disabled}>Choose image</PhotoButton>
        </div>
      </div>
    </div>
  )
}

/** bbox_norm is YOLO order: [x_center, y_center, width, height], each 0–1. */
const boxStyle = ([xc, yc, w, h]) => ({
  left: `${(xc - w / 2) * 100}%`,
  top: `${(yc - h / 2) * 100}%`,
  width: `${w * 100}%`,
  height: `${h * 100}%`,
})

/** The photo with each detection drawn on it. Labels that would collide are left to the list. */
export function AnnotatedPhoto({ src, hazards = [], loading, loadingLabel = 'Checking the photo', alt = 'Uploaded road' }) {
  return (
    <div className="relative overflow-hidden rounded-[10px] bg-night">
      <img src={src} alt={alt} className="block h-auto w-full" />
      {boxLabels(hazards).map(({ hazard: h, name, inside, label }, i) => {
        const { color } = hazardGroup(h)
        return (
          <div key={i} className="absolute rounded-[3px] border-2 shadow-[0_0_0_1px_#08090b]" title={name} style={{ ...boxStyle(h.bbox_norm), borderColor: color }}>
            {label ? <span
              className={`absolute whitespace-nowrap rounded-[3px] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-hivis-ink ${inside ? 'top-0' : 'bottom-full mb-0.5'} ${label.align === 'right' ? '-right-0.5' : '-left-0.5'}`}
              style={{ background: color }}
            >
              {label.text}
            </span> : null}
          </div>
        )
      })}
      {loading ? (
        <div className="absolute inset-0 grid place-items-center bg-night/70 backdrop-blur-[2px]">
          <Loading label={loadingLabel} compact />
        </div>
      ) : null}
    </div>
  )
}

export function PhotoCaption({ file, onRemove, disabled }) {
  return (
    <div className="mt-3 flex items-center justify-between gap-2">
      <p className="min-w-0 truncate font-mono text-xs text-paint-3">{file?.name} · {fmtNum((file?.size || 0) / 1024, 0)} KB</p>
      <button type="button" className="btn-quiet shrink-0 py-1.5 text-xs" onClick={onRemove} disabled={disabled}>
        <Icon name="close" size={14} /> Remove
      </button>
    </div>
  )
}

/** Colour key for the groups that appear in these detections. */
export function GroupKey({ hazards }) {
  const groups = [...new Set(hazards.map((h) => hazardGroup(h)))]
  if (groups.length < 2) return null
  return (
    <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
      {Object.values(HAZARD_GROUP).filter((g) => groups.includes(g)).map((g) => (
        <li key={g.label} className="flex items-center gap-1.5 text-xs text-paint-2">
          <span className="h-2.5 w-2.5 rounded-[2px]" style={{ background: g.color }} /> {g.label}
        </li>
      ))}
    </ul>
  )
}
