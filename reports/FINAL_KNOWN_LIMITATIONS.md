# Blackspot Zero: known limitations (20 December 2026)

## Model accuracy

- The pothole model (YOLOv12n, added 25 December) finds about 76% of potholes in its own validation photos. On 662 Indian dashcam photos it found only about 4%, so treat it as a hint.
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

- Sign-in is switched off for judging (`SAFEWAY_REQUIRE_LOGIN=false`), so anyone who can open the app can use the official pages. Switch it on before hosting the app.
