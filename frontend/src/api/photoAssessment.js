import { api } from './client.js'
import { checkHazards } from '../lib/assessment.js'

/**
 * Run every vision model on one photo of a known road, then score the road with it.
 *
 * The photo check goes first: it returns the boxes to draw, and it loads the road-user model,
 * which the assessment can only use once it is loaded. A model that is missing shows up in `check`.
 */
export async function assessPhoto(id, file, fields = {}, opts) {
  const check = await api.photoCheck('vision', file, { er_id: id }, opts)
  const assessment = await api.assessRoadImage(id, file, { ...fields, include_nighttime: check.road_users.status === 'checked' }, opts)
  return { check, assessment, hazards: checkHazards(check) }
}
