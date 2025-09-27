import React, { useState, useEffect } from "react";
import { BrowserRouter, Routes, Route, useLocation } from "react-router-dom";
import "./App.css";
import AdminDashboard from "./components/AdminDashboard";
import ChatWidget from "./components/ChatWidget";
import LandingPage from "./components/LandingPage";
import { Toaster } from "./components/ui/sonner";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;

function ChatWidgetWrapper({ showChatWidget, setShowChatWidget }) {
  const location = useLocation();
  
  // Only show chat widget on landing page (not on admin routes)
  const shouldShowWidget = !location.pathname.startsWith('/admin');
  
  if (!shouldShowWidget) return null;
  
  return (
    <ChatWidget 
      backendUrl={BACKEND_URL}
      isVisible={showChatWidget}
      onToggle={() => setShowChatWidget(!showChatWidget)}
    />
  );
}

function App() {
  const [showChatWidget, setShowChatWidget] = useState(false);
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  useEffect(() => {
    // Show chat widget after 3 seconds on landing page
    const timer = setTimeout(() => {
      setShowChatWidget(true);
    }, 3000);

    // Check if admin is already authenticated
    const token = localStorage.getItem('adminToken');
    if (token) {
      setIsAuthenticated(true);
    }

    return () => clearTimeout(timer);
  }, []);

  return (
    <div className="App">
      <BrowserRouter>
        <Routes>
          <Route 
            path="/" 
            element={
              <LandingPage 
                showChatWidget={showChatWidget}
                setShowChatWidget={setShowChatWidget}
              />
            } 
          />
          <Route 
            path="/admin" 
            element={
              <AdminDashboard 
                isAuthenticated={isAuthenticated}
                setIsAuthenticated={setIsAuthenticated}
              />
            } 
          />
          <Route 
            path="/admin/*" 
            element={
              <AdminDashboard 
                isAuthenticated={isAuthenticated}
                setIsAuthenticated={setIsAuthenticated}
              />
            } 
          />
        </Routes>
        
        {/* Chat Widget - Only on landing page */}
        <ChatWidgetWrapper 
          showChatWidget={showChatWidget}
          setShowChatWidget={setShowChatWidget}
        />
        
        <Toaster />
      </BrowserRouter>
    </div>
  );
}

export default App;