import { humanize } from './format.js'

/**
 * Plain-language descriptions of the intervention codes the passport pipeline emits
 * (src/preprocessing/preprocess_geospatial_passport.py `_recommend_intervention`).
 * These describe what a treatment is. Costs and expected effects come only from the API.
 */
export const INTERVENTIONS = {
  curve_chevron_signs_and_solar_studs: {
    label: 'Curve chevrons & solar studs',
    short: 'Chevrons + studs',
    description: 'Chevron signs through the bend and solar road studs that mark the curve at night.',
  },
  school_zone_rumble_strips_and_signage: {
    label: 'School zone rumble strips & signage',
    short: 'School zone kit',
    description: 'Rumble strips on the approach and school-zone signs to bring speeds down near schools.',
  },
  advisory_speed_delineators: {
    label: 'Advisory speed delineators',
    short: 'Delineators',
    description: 'Roadside delineator posts and advisory speed plates where geometry needs lower speeds.',
  },
  vru_shoulder_and_lighting_package: {
    label: 'Shoulder & lighting package',
    short: 'Shoulder + lights',
    description: 'Walkable shoulders and street lighting for pedestrians and two-wheelers near settlements.',
  },
  unpaved_surface_upgradation: {
    label: 'Surface upgradation',
    short: 'Surface upgrade',
    description: 'Upgrade an unpaved carriageway to a sealed surface.',
  },
  routine_monitoring: {
    label: 'Routine monitoring',
    short: 'Monitor',
    description: 'No treatment needed now. Keep the segment under periodic review.',
  },
}

export const interventionMeta = (key) =>
  INTERVENTIONS[key] || { label: humanize(key), short: humanize(key), description: '' }
