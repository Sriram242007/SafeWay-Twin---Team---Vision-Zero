import { Suspense, lazy } from 'react'
import { Link, Route, Routes } from 'react-router'
import Shell from './components/Shell.jsx'
import { Loading } from './components/States.jsx'
import { PageHeader } from './components/Layout.jsx'

const Dashboard = lazy(() => import('./pages/Dashboard.jsx'))
const RiskMap = lazy(() => import('./pages/RiskMap.jsx'))
const Passport = lazy(() => import('./pages/Passport.jsx'))
const Driver = lazy(() => import('./pages/Driver.jsx'))
const Inspection = lazy(() => import('./pages/Inspection.jsx'))
const Planner = lazy(() => import('./pages/Planner.jsx'))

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
      <Suspense fallback={<Loading label="Loading page" />}>
        <Routes>
          <Route index element={<Dashboard />} />
          <Route path="map" element={<RiskMap />} />
          <Route path="passport" element={<Passport />} />
          <Route path="passport/:erId" element={<Passport />} />
          <Route path="drive" element={<Driver />} />
          <Route path="inspect" element={<Inspection />} />
          <Route path="plan" element={<Planner />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </Shell>
  )
}
