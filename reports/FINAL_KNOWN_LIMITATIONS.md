# SafeWay Twin (RoadGuard AI): known limitations (20 December 2026)

## Not working

- **Day/night classification.** The code is in `src/vision/day_night_classifier.py`, but the trained file `models/visibility/day_night_classifier.joblib` is not in the repository. The app shows "Not checked". Once the file is added, restart the backend.

## Model accuracy

- The pothole model has very low recall (about 8% in its report) and found nothing on the demo image.
- The weather model was trained on daytime photos and classed a synthetic fog image as "Clear".
- The road-user model misses many people and bicycles at night.
- The day/night accuracy figure (99.08%) comes from European (ACDC) roads and is not tested on Indian roads.

## Data and design

- Scores are engineering indices, not accident probabilities. There is no legal speed limit data.
- The passport score and the assessment's "Road design" score differ for the same road (91.6 and 93 for ER 1017234).
- The intervention optimiser uses passport data only. It ignores observed speeds, photos and driver reports.
- School zones have no exact position; the warning is for the road as a whole.
- Driver hazard reports and public speed readings are unverified and have no spam protection.
- Photos are not stored, only their readings.
- Without `SAFEWAY_AUTH_SECRET`, restarting the backend signs officials out.

## Not tested

- Live GPS on a real drive.
- Voice by ear, and on a phone.
- Keyboard-only and screen-reader use.
- A real phone or HTTPS deployment.
- A real foggy photo.
- Request timeouts in the browser.

## Left out on purpose

- No new landing page. `/login` with its two choices remains the entry point.
