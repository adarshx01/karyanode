import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import WorkQueue from './pages/WorkQueue'
import DesktopAgent from './pages/DesktopAgent'
import BrowserControl from './pages/BrowserControl'
import CodingAgent from './pages/CodingAgent'
import CreatorsHub from './pages/CreatorsHub'
import ServerManager from './pages/ServerManager'
import ModelTraining from './pages/ModelTraining'
import DataValidator from './pages/DataValidator'
import HumanQueue from './pages/HumanQueue'
import AuditTimeline from './pages/AuditTimeline'
import Settings from './pages/Settings'
import './index.css'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="queue" element={<WorkQueue />} />
          <Route path="desktop" element={<DesktopAgent />} />
          <Route path="browser" element={<BrowserControl />} />
          <Route path="coding" element={<CodingAgent />} />
          <Route path="creators" element={<CreatorsHub />} />
          <Route path="server" element={<ServerManager />} />
          <Route path="training" element={<ModelTraining />} />
          <Route path="valetl" element={<DataValidator />} />
          <Route path="human-queue" element={<HumanQueue />} />
          <Route path="audit" element={<AuditTimeline />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
