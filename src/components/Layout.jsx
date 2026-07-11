import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useState, useEffect } from 'react'
import { createWebSocket } from '../utils/api'
import {
  LayoutDashboard, ListTodo, Globe, Code2, Video, Server,
  UserCheck, ClipboardList, Settings as SettingsIcon, Zap,
  Brain, Database, Monitor
} from 'lucide-react'

const navItems = [
  { section: 'Core', items: [
    { path: '/', icon: LayoutDashboard, label: 'Dashboard', id: 'nav-dashboard' },
    { path: '/queue', icon: ListTodo, label: 'Work Queue', id: 'nav-queue' },
  ]},
  { section: 'Modules', items: [
    { path: '/desktop', icon: Monitor, label: 'Desktop Agent', id: 'nav-desktop' },
    { path: '/browser', icon: Globe, label: 'Browser Agent', id: 'nav-browser' },
    { path: '/coding', icon: Code2, label: 'Coding Agent', id: 'nav-coding' },
    { path: '/creators', icon: Video, label: 'Creators Hub', id: 'nav-creators' },
    { path: '/server', icon: Server, label: 'Server Manager', id: 'nav-server' },
    { path: '/training', icon: Brain, label: 'Model Training', id: 'nav-training' },
    { path: '/valetl', icon: Database, label: 'Data Validator', id: 'nav-valetl' },
  ]},
  { section: 'Oversight', items: [
    { path: '/human-queue', icon: UserCheck, label: 'Human Review', badge: true, id: 'nav-human' },
    { path: '/audit', icon: ClipboardList, label: 'Audit Timeline', id: 'nav-audit' },
    { path: '/settings', icon: SettingsIcon, label: 'Settings', id: 'nav-settings' },
  ]},
]

export default function Layout() {
  const location = useLocation()
  const [wsConnected, setWsConnected] = useState(false)
  const [humanCount, setHumanCount] = useState(0)
  const [events, setEvents] = useState([])

  useEffect(() => {
    const ws = createWebSocket(
      (msg) => {
        if (msg.type === 'human_review_required') {
          setHumanCount(c => c + 1)
        }
        if (msg.type === 'audit_event') {
          setEvents(prev => [msg, ...prev].slice(0, 100))
        }
      },
      () => setWsConnected(true),
      () => setWsConnected(false)
    )
    return () => ws?.close()
  }, [])

  const pageTitle = navItems.flatMap(s => s.items).find(i => i.path === location.pathname)?.label || 'Dashboard'

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-header">
          <div className="sidebar-logo">
            <div className="sidebar-logo-icon">⚡</div>
            <div>
              <h1>KARYA Node</h1>
              <span>Autonomous Agent v1.0</span>
            </div>
          </div>
        </div>

        <nav className="sidebar-nav">
          {navItems.map(section => (
            <div key={section.section} className="nav-section">
              <div className="nav-section-title">{section.section}</div>
              {section.items.map(item => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  id={item.id}
                  className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
                  end={item.path === '/'}
                >
                  <span className="nav-item-icon"><item.icon size={18} /></span>
                  {item.label}
                  {item.badge && humanCount > 0 && (
                    <span className="nav-item-badge">{humanCount}</span>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="status-indicator">
            <span className={`status-dot ${wsConnected ? '' : 'offline'}`} />
            {wsConnected ? 'Connected' : 'Reconnecting...'}
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="main-header">
          <h2>{pageTitle}</h2>
          <div className="header-actions">
            <div className="status-indicator">
              <Zap size={14} style={{ color: wsConnected ? '#2ecc71' : '#ff6b6b' }} />
              <span style={{ fontSize: 12 }}>
                {wsConnected ? 'Live' : 'Offline'}
              </span>
            </div>
          </div>
        </header>
        <div className="main-body">
          <Outlet context={{ events, wsConnected }} />
        </div>
      </main>
    </div>
  )
}
