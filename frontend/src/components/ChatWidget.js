import React, { useState, useEffect, useRef } from 'react';
import { MessageCircle, X, Send, Phone, User, Minimize2 } from 'lucide-react';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Card, CardContent, CardHeader, CardTitle } from './ui/card';
import { toast } from 'sonner';
import { v4 as uuidv4 } from 'uuid';

const ChatWidget = ({ backendUrl, isVisible, onToggle }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [isMinimized, setIsMinimized] = useState(false);
  const [messages, setMessages] = useState([]);
  const [currentMessage, setCurrentMessage] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [showContactForm, setShowContactForm] = useState(false);
  const [contactInfo, setContactInfo] = useState({ name: '', phone: '' });
  const [isLoading, setIsLoading] = useState(false);
  const [sessionStatus, setSessionStatus] = useState('fresh'); // 'fresh', 'active', 'ended'
  
  const messagesEndRef = useRef(null);
  const chatInputRef = useRef(null);

  // Session persistence key
  const SESSION_STORAGE_KEY = 'chatbot_session_data';

  // Save session data to localStorage
  const saveSessionData = (data) => {
    try {
      localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify({
        ...data,
        timestamp: new Date().getTime()
      }));
    } catch (error) {
      console.error('Failed to save session data:', error);
    }
  };

  // Load session data from localStorage
  const loadSessionData = () => {
    try {
      const savedData = localStorage.getItem(SESSION_STORAGE_KEY);
      if (savedData) {
        const parsed = JSON.parse(savedData);
        // Check if session is not older than 24 hours
        const twentyFourHours = 24 * 60 * 60 * 1000;
        if (new Date().getTime() - parsed.timestamp < twentyFourHours) {
          return parsed;
        } else {
          // Session expired, clear it
          localStorage.removeItem(SESSION_STORAGE_KEY);
        }
      }
    } catch (error) {
      console.error('Failed to load session data:', error);
      localStorage.removeItem(SESSION_STORAGE_KEY);
    }
    return null;
  };

  // Clear session data
  const clearSessionData = () => {
    localStorage.removeItem(SESSION_STORAGE_KEY);
  };

  // Reset chat to fresh state
  const resetChatToFresh = () => {
    setMessages([]);
    setSessionId(null);
    setContactInfo({ name: '', phone: '' });
    setShowContactForm(false);
    setSessionStatus('fresh');
    setIsOpen(false);
    clearSessionData();
    
    // Show initial greeting after a moment
    setTimeout(() => {
      const initialMessage = {
        id: uuidv4(),
        content: "What brings you to our site today?",
        sender: 'bot',
        timestamp: new Date().toISOString()
      };
      setMessages([initialMessage]);
      setShowContactForm(true);
      
      saveSessionData({
        messages: [initialMessage],
        sessionId: null,
        contactInfo: { name: '', phone: '' },
        showContactForm: true,
        sessionStatus: 'fresh'
      });
    }, 500);
  };

  // Restore session on component mount
  useEffect(() => {
    const savedSession = loadSessionData();
    if (savedSession && savedSession.sessionStatus === 'active') {
      // Restore active session
      setMessages(savedSession.messages || []);
      setSessionId(savedSession.sessionId);
      setContactInfo(savedSession.contactInfo || { name: '', phone: '' });
      setShowContactForm(savedSession.showContactForm || false);
      setSessionStatus('active');
      console.log('Restored active chat session:', savedSession.sessionId);
    } else if (savedSession && savedSession.sessionStatus === 'fresh') {
      // Restore fresh session with initial message
      setMessages(savedSession.messages || []);
      setShowContactForm(true);
      setSessionStatus('fresh');
      console.log('Restored fresh chat session');
    } else {
      // Start completely new - no saved session
      setSessionStatus('fresh');
    }
  }, []);

  // Save session data whenever important state changes
  useEffect(() => {
    if (messages.length > 0) {
      saveSessionData({
        messages,
        sessionId,
        contactInfo,
        showContactForm,
        sessionStatus
      });
    }
  }, [messages, sessionId, contactInfo, showContactForm, sessionStatus]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    // Show initial greeting after widget becomes visible (only for fresh sessions)
    if (isVisible && !isOpen && messages.length === 0 && sessionStatus === 'fresh') {
      const timer = setTimeout(() => {
        const initialMessage = {
          id: uuidv4(),
          content: "What brings you to our site today?",
          sender: 'bot',
          timestamp: new Date().toISOString()
        };
        setMessages([initialMessage]);
        setShowContactForm(true);
      }, 1000);
      
      return () => clearTimeout(timer);
    }
  }, [isVisible, isOpen, messages.length, sessionStatus]);

  const handleSendMessage = async () => {
    if (!currentMessage.trim()) return;

    const userMessage = {
      id: uuidv4(),
      content: currentMessage,
      sender: 'user',
      timestamp: new Date().toISOString()
    };

    setMessages(prev => [...prev, userMessage]);
    setCurrentMessage('');
    setIsLoading(true);

    // Show typing indicator
    setIsTyping(true);
    
    // Simulate typing delay (5 seconds as requested)
    await new Promise(resolve => setTimeout(resolve, 5000));
    
    setIsTyping(false);

    try {
      const payload = {
        message: currentMessage,
        session_id: sessionId,
        contact_info: sessionId ? null : contactInfo
      };

      const response = await fetch(`${backendUrl}/api/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(payload)
      });

      const data = await response.json();

      if (data.requires_contact) {
        setShowContactForm(true);
      } else {
        if (data.session_id) {
          setSessionId(data.session_id);
          setSessionStatus('active'); // Mark as active session
        }
        
        const botMessage = {
          id: uuidv4(),
          content: data.message,
          sender: 'bot',
          timestamp: new Date().toISOString()
        };

        setMessages(prev => [...prev, botMessage]);
      }
    } catch (error) {
      console.error('Chat error:', error);
      toast.error('Failed to send message. Please try again.');
      
      const errorMessage = {
        id: uuidv4(),
        content: "Sorry, I'm having trouble connecting right now. Please try again or contact our support team directly.",
        sender: 'bot',
        timestamp: new Date().toISOString()
      };
      
      setMessages(prev => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleContactSubmit = async () => {
    if (!contactInfo.name.trim() || !contactInfo.phone.trim()) {
      toast.error('Please provide both name and phone number.');
      return;
    }

    setShowContactForm(false);
    await handleSendMessage();
  };

  const handleEndChat = async () => {
    if (sessionId) {
      try {
        await fetch(`${backendUrl}/api/chat/${sessionId}/end`, {
          method: 'POST'
        });
        toast.success('Chat ended. Transcript has been sent via email.');
      } catch (error) {
        console.error('Error ending chat:', error);
      }
    }
    
    // Reset to fresh state and clear all data
    resetChatToFresh();
    toast.info('Chat ended. Click the chat bubble to start a new conversation.');
  };

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (showContactForm) {
        handleContactSubmit();
      } else {
        handleSendMessage();
      }
    }
  };

  if (!isVisible) return null;

  return (
    <div className="fixed bottom-4 right-4 z-50 chat-widget-container" data-testid="chat-widget" style={{zIndex: 999999}}>
      {/* Chat Bubble */}
      {!isOpen && (
        <div className="relative">
          <Button
            onClick={() => setIsOpen(true)}
            className="w-16 h-16 rounded-full bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 shadow-lg hover:shadow-xl transition-all duration-300 animate-pulse"
            data-testid="chat-bubble"
          >
            <MessageCircle className="w-8 h-8 text-white" />
          </Button>
          
          {messages.length > 0 && (
            <div className="absolute bottom-20 right-0 bg-white rounded-lg shadow-lg p-3 max-w-xs border border-slate-200">
              <div className="text-sm text-slate-700">
                {messages[messages.length - 1]?.content?.slice(0, 80)}...
              </div>
              <div className="text-xs text-slate-500 mt-1">
                {sessionStatus === 'active' ? 'Continue conversation' : 'Click to continue chat'}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Chat Window */}
      {isOpen && (
        <Card className={`w-96 h-[500px] shadow-2xl border-0 transition-all duration-300 ${
          isMinimized ? 'h-12' : 'h-[500px]'
        }`} data-testid="chat-window">
          <CardHeader className="bg-gradient-to-r from-blue-600 to-indigo-600 text-white p-4 rounded-t-lg">
            <CardTitle className="flex items-center justify-between">
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 bg-white/20 rounded-full flex items-center justify-center">
                  <MessageCircle className="w-6 h-6" />
                </div>
                <div>
                  <div className="font-semibold">Support Assistant</div>
                  <div className="text-xs text-blue-100">
                    {sessionStatus === 'active' ? 'Session Active' : sessionId ? 'Connected' : 'Ready to help'}
                  </div>
                </div>
              </div>
              
              <div className="flex items-center space-x-2">
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setIsMinimized(!isMinimized)}
                  className="text-white hover:bg-white/20 p-1"
                  data-testid="minimize-chat-btn"
                >
                  <Minimize2 className="w-4 h-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setIsOpen(false)}
                  className="text-white hover:bg-white/20 p-1"
                  data-testid="close-chat-btn"
                >
                  <X className="w-4 h-4" />
                </Button>
              </div>
            </CardTitle>
          </CardHeader>
          
          {!isMinimized && (
            <CardContent className="p-0 flex flex-col h-[436px]">
              {/* Contact Form */}
              {showContactForm && (
                <div className="p-4 bg-blue-50 border-b border-slate-200">
                  <h4 className="font-semibold text-slate-800 mb-3">
                    Let's get started! Please provide your details:
                  </h4>
                  
                  <div className="space-y-3">
                    <div className="relative">
                      <User className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-slate-400" />
                      <Input
                        placeholder="Your name"
                        value={contactInfo.name}
                        onChange={(e) => setContactInfo(prev => ({...prev, name: e.target.value}))}
                        className="pl-10"
                        data-testid="contact-name-input"
                      />
                    </div>
                    
                    <div className="relative">
                      <Phone className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-slate-400" />
                      <Input
                        placeholder="Phone number"
                        value={contactInfo.phone}
                        onChange={(e) => setContactInfo(prev => ({...prev, phone: e.target.value}))}
                        onKeyPress={handleKeyPress}
                        className="pl-10"
                        data-testid="contact-phone-input"
                      />
                    </div>
                    
                    <Button
                      onClick={handleContactSubmit}
                      className="w-full bg-blue-600 hover:bg-blue-700"
                      data-testid="submit-contact-btn"
                    >
                      Start Chat
                    </Button>
                  </div>
                </div>
              )}
              
              {/* Messages */}
              <div className="flex-1 overflow-y-auto p-4 space-y-4" data-testid="chat-messages">
                {messages.map((message) => (
                  <div
                    key={message.id}
                    className={`flex ${message.sender === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-xs lg:max-w-md px-4 py-3 rounded-lg ${
                        message.sender === 'user'
                          ? 'bg-blue-600 text-white rounded-br-sm'
                          : 'bg-slate-100 text-slate-800 rounded-bl-sm'
                      }`}
                      data-testid={`message-${message.sender}`}
                    >
                      <div className="text-sm">{message.content}</div>
                      <div className={`text-xs mt-1 ${
                        message.sender === 'user' ? 'text-blue-100' : 'text-slate-500'
                      }`}>
                        {new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </div>
                    </div>
                  </div>
                ))}
                
                {/* Typing Indicator */}
                {isTyping && (
                  <div className="flex justify-start">
                    <div className="bg-slate-100 text-slate-800 rounded-lg rounded-bl-sm px-4 py-3 max-w-xs">
                      <div className="flex space-x-1">
                        <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce"></div>
                        <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0.1s' }}></div>
                        <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></div>
                      </div>
                    </div>
                  </div>
                )}
                
                <div ref={messagesEndRef} />
              </div>
              
              {/* Input Area */}
              {!showContactForm && (
                <div className="border-t border-slate-200 p-4">
                  <div className="flex space-x-2 items-end">
                    <Input
                      ref={chatInputRef}
                      placeholder="Type your message..."
                      value={currentMessage}
                      onChange={(e) => setCurrentMessage(e.target.value)}
                      onKeyPress={handleKeyPress}
                      disabled={isLoading}
                      className="flex-1"
                      data-testid="chat-input"
                    />
                    <Button
                      onClick={handleSendMessage}
                      disabled={!currentMessage.trim() || isLoading}
                      className="bg-blue-600 hover:bg-blue-700"
                      data-testid="send-message-btn"
                    >
                      <Send className="w-4 h-4" />
                    </Button>
                  </div>
                  
                  {sessionId && (
                    <div className="flex justify-between items-center mt-2">
                      <span className="text-xs text-slate-500">
                        Session: {sessionId.slice(0, 8)}... 
                        {sessionStatus === 'active' && (
                          <span className="text-green-600 ml-1">● Active</span>
                        )}
                      </span>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={handleEndChat}
                        className="text-xs"
                        data-testid="end-chat-btn"
                      >
                        End Chat
                      </Button>
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          )}
        </Card>
      )}
    </div>
  );
};

export default ChatWidget;