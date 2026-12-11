import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route } from 'react-router-dom'

import './index.css'
import App from './App.jsx'
import AdminLogin from './pages/AdminLogin.jsx'
import AdminDashboard from './pages/AdminDashboard.jsx'
import ClientLogin from './pages/ClientLogin.jsx'
import ClientDashboard from './pages/ClientDashboard.jsx'
import PaymentReturn from './pages/PaymentReturn.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />} />
        <Route path="/admin/login" element={<AdminLogin />} />
        <Route path="/admin" element={<AdminDashboard />} />
        <Route path="/client/login" element={<ClientLogin />} />
        <Route path="/client" element={<ClientDashboard />} />
        <Route path="/client/payment-return" element={<PaymentReturn />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
