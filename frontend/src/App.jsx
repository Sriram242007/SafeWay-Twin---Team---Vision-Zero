import { Suspense, lazy } from 'react'
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import { REQUIRE_LOGIN, useAuth } from './auth/useAuth.js'
import Shell from './components/Shell.jsx'
import { Loading, Skeleton } from './components/States.jsx'
import { PageHeader } from './components/Layout.jsx'

const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const RiskMap = lazy(() => import('./pages/RiskMap.jsx'))
const Passport = lazy(() => import('./pages/Passport.jsx'))
const DriverLayout = lazy(() => import('./drive/DriverLayout.jsx'))
const DriveHome = lazy(() => import('./drive/DriveHome.jsx'))
const DriveLive = lazy(() => import('./drive/DriveLive.jsx'))
const DrivePhoto = lazy(() => import('./drive/DrivePhoto.jsx'))
const DriveReport = lazy(() => import('./drive/DriveReport.jsx'))
const DriveSettings = lazy(() => import('./drive/DriveSettings.jsx'))
const SpeedAnalytics = lazy(() => import('./pages/SpeedAnalytics.jsx'))
const VisibilityAnalytics = lazy(() => import('./pages/VisibilityAnalytics.jsx'))
const Improvements = lazy(() => import('./pages/Improvements.jsx'))
const Inspection = lazy(() => import('./pages/Inspection.jsx'))
const Planner = lazy(() => import('./pages/Planner.jsx'))
const Login = lazy(() => import('./pages/Login.jsx'))

/** Pages for road authority officials. The API enforces the same rule; this only avoids dead screens. */
function OfficialOnly() {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'checking') return <Loading label="Checking your sign-in" />
  if (status !== 'official') return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  return <Outlet />
}

function NotFound() {
  return (
    <>
      <PageHeader km="??" eyebrow="Wrong turn" title="Road not found">
        This page isn't on the route.
      </PageHeader>
      <Link to="/" className="btn-primary">Back to the dashboard</Link>
    </>
  )
}

export default function App() {
  return (
    <Shell>
      <Suspense fallback={<Skeleton label="Loading page" />}>
        <Routes>
          <Route path="login" element={REQUIRE_LOGIN ? <Login /> : <Navigate to="/" replace />} />
          <Route path="drive" element={<DriverLayout />}>
            <Route index element={<DriveHome />} />
            <Route path="live" element={<DriveLive />} />
            <Route path="photo" element={<DrivePhoto />} />
            <Route path="report" element={<DriveReport />} />
            <Route path="settings" element={<DriveSettings />} />
          </Route>
          <Route element={<OfficialOnly />}>
            <Route index element={<Dashboard />} />
            <Route path="map" element={<RiskMap />} />
            <Route path="passport" element={<Passport />} />
            <Route path="passport/:erId" element={<Passport />} />
            <Route path="inspect" element={<Inspection />} />
            <Route path="plan" element={<Planner />} />
            <Route path="speed" element={<SpeedAnalytics />} />
            <Route path="visibility" element={<VisibilityAnalytics />} />
            <Route path="verify" element={<Improvements />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </Shell>
  )
}
