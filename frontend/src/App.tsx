import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { TooltipProvider } from '@/components/ui/tooltip'
import { ChatPage } from '@/pages/ChatPage'
import { SharePage } from '@/pages/SharePage'

export function AppRoutes() {
  return (
    <TooltipProvider>
      <Routes>
        <Route path="/" element={<ChatPage />} />
        <Route path="/s/:token" element={<SharePage />} />
        <Route path="*" element={<ChatPage />} />
      </Routes>
    </TooltipProvider>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
