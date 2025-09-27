import React, { useState, useEffect } from 'react';
import { 
  Plus, Edit2, Trash2, Save, X, LogOut, BookOpen, 
  MessageSquare, Users, Settings, Search, Filter, Upload, FileText, Clock 
} from 'lucide-react';
import { Button } from './ui/button';
import { Input } from './ui/input';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from './ui/card';
import { Badge } from './ui/badge';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from './ui/dialog';
import { Progress } from './ui/progress';
import { toast } from 'sonner';

const AdminDashboard = ({ isAuthenticated, setIsAuthenticated }) => {
  const [loginData, setLoginData] = useState({ email: '', password: '' });
  const [knowledgeBase, setKnowledgeBase] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [editingItem, setEditingItem] = useState(null);
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [stats, setStats] = useState({ total: 0, totalChunks: 0 });
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);

  const backendUrl = process.env.REACT_APP_BACKEND_URL;

  useEffect(() => {
    if (isAuthenticated) {
      fetchKnowledgeBase();
    }
  }, [isAuthenticated]);

  useEffect(() => {
    // Calculate stats
    const totalChunks = knowledgeBase.reduce((sum, item) => sum + (item.total_chunks || 0), 0);
    setStats({ 
      total: knowledgeBase.length, 
      totalChunks: totalChunks
    });
  }, [knowledgeBase]);

  const getAuthToken = () => localStorage.getItem('adminToken');

  const apiCall = async (url, options = {}) => {
    const token = getAuthToken();
    const response = await fetch(`${backendUrl}${url}`, {
      ...options,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { 'Authorization': `Bearer ${token}` }),
        ...options.headers,
      },
    });

    if (!response.ok) {
      if (response.status === 401) {
        localStorage.removeItem('adminToken');
        setIsAuthenticated(false);
        throw new Error('Authentication failed');
      }
      throw new Error(`API call failed: ${response.status}`);
    }

    return response.json();
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setIsLoading(true);
    
    try {
      const response = await fetch(`${backendUrl}/api/admin/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(loginData),
      });

      if (!response.ok) {
        throw new Error('Invalid credentials');
      }

      const { access_token } = await response.json();
      localStorage.setItem('adminToken', access_token);
      setIsAuthenticated(true);
      toast.success('Login successful!');
    } catch (error) {
      toast.error(error.message || 'Login failed');
    } finally {
      setIsLoading(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('adminToken');
    setIsAuthenticated(false);
    setKnowledgeBase([]);
    toast.info('Logged out successfully');
  };

  const fetchKnowledgeBase = async () => {
    setIsLoading(true);
    try {
      const data = await apiCall('/api/admin/knowledge-base');
      setKnowledgeBase(data);
    } catch (error) {
      toast.error('Failed to fetch knowledge base');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSaveItem = async () => {
    if (!editingItem?.title?.trim()) {
      toast.error('Please provide a title');
      return;
    }

    if (editingItem.id === 'new' && !selectedFile) {
      toast.error('Please select a PDF file to upload');
      return;
    }

    setIsUploading(true);
    setUploadProgress(0);

    try {
      const formData = new FormData();
      formData.append('title', editingItem.title);

      let url, method;
      
      if (editingItem.id === 'new') {
        // Upload new PDF
        formData.append('file', selectedFile);
        url = `${backendUrl}/api/admin/knowledge-base/upload`;
        method = 'POST';
      } else {
        // Update existing item
        if (selectedFile) {
          formData.append('file', selectedFile);
        }
        url = `${backendUrl}/api/admin/knowledge-base/${editingItem.id}`;
        method = 'PUT';
      }

      // Simulate upload progress
      const progressInterval = setInterval(() => {
        setUploadProgress(prev => Math.min(prev + 10, 90));
      }, 200);

      const response = await fetch(url, {
        method: method,
        headers: {
          'Authorization': `Bearer ${getAuthToken()}`
        },
        body: formData
      });

      clearInterval(progressInterval);
      setUploadProgress(100);

      if (!response.ok) {
        throw new Error(`Upload failed: ${response.status}`);
      }

      const result = await response.json();
      
      toast.success(editingItem.id === 'new' 
        ? 'PDF uploaded and processed successfully!' 
        : 'Knowledge base item updated successfully!'
      );
      
      await fetchKnowledgeBase();
      setIsDialogOpen(false);
      setEditingItem(null);
      setSelectedFile(null);
      
    } catch (error) {
      console.error('Upload error:', error);
      toast.error(`Failed to ${editingItem.id === 'new' ? 'upload' : 'update'} file: ${error.message}`);
    } finally {
      setIsUploading(false);
      setUploadProgress(0);
    }
  };

  const handleDeleteItem = async (itemId) => {
    if (!window.confirm('Are you sure you want to delete this knowledge base item? This will remove all associated chunks and embeddings.')) {
      return;
    }

    setIsLoading(true);
    try {
      await apiCall(`/api/admin/knowledge-base/${itemId}`, {
        method: 'DELETE',
      });
      toast.success('Knowledge base item deleted successfully');
      await fetchKnowledgeBase();
    } catch (error) {
      toast.error('Failed to delete knowledge base item');
    } finally {
      setIsLoading(false);
    }
  };

  const openEditDialog = (item = null) => {
    setEditingItem(item || {
      id: 'new',
      title: '',
    });
    setSelectedFile(null);
    setUploadProgress(0);
    setIsDialogOpen(true);
  };

  const handleFileChange = (event) => {
    const file = event.target.files[0];
    if (file) {
      if (!file.name.toLowerCase().endsWith('.pdf')) {
        toast.error('Please select a PDF file');
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        toast.error('File size too large. Maximum 10MB allowed.');
        return;
      }
      setSelectedFile(file);
    }
  };

  const filteredItems = knowledgeBase.filter(item => {
    const matchesSearch = item.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
                         item.filename.toLowerCase().includes(searchTerm.toLowerCase());
    return matchesSearch;
  });

  if (!isAuthenticated) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50 flex items-center justify-center p-4">
        <Card className="w-full max-w-md shadow-xl border border-slate-200" data-testid="admin-login-card">
          <CardHeader className="text-center bg-white">
            <CardTitle className="text-2xl font-bold text-slate-900">
              Admin Login
            </CardTitle>
            <CardDescription className="text-slate-600">
              Enter your credentials to access the admin dashboard
            </CardDescription>
          </CardHeader>
          
          <CardContent className="bg-white p-6">
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-800 mb-2">
                  Email
                </label>
                <Input
                  type="email"
                  placeholder="admin@gmail.com"
                  value={loginData.email}
                  onChange={(e) => setLoginData(prev => ({...prev, email: e.target.value}))}
                  required
                  className="bg-white border-slate-300 text-slate-900 focus:border-blue-500"
                  data-testid="admin-email-input"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-slate-800 mb-2">
                  Password
                </label>
                <Input
                  type="password"
                  placeholder="Enter password"
                  value={loginData.password}
                  onChange={(e) => setLoginData(prev => ({...prev, password: e.target.value}))}
                  required
                  className="bg-white border-slate-300 text-slate-900 focus:border-blue-500"
                  data-testid="admin-password-input"
                />
              </div>
              
              <Button
                type="submit"
                className="w-full bg-blue-600 hover:bg-blue-700 text-white font-medium"
                disabled={isLoading}
                data-testid="admin-login-submit"
              >
                {isLoading ? 'Logging in...' : 'Login'}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50" data-testid="admin-dashboard">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center py-4">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center">
                <Settings className="w-5 h-5 text-white" />
              </div>
              <h1 className="text-xl font-bold text-slate-900">Admin Dashboard</h1>
            </div>
            
            <Button
              variant="outline"
              onClick={handleLogout}
              className="flex items-center space-x-2 border-slate-300 text-slate-700 hover:bg-slate-100"
              data-testid="admin-logout-btn"
            >
              <LogOut className="w-4 h-4" />
              <span>Logout</span>
            </Button>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Stats Cards */}
        <div className="grid md:grid-cols-4 gap-6 mb-8">
          <Card className="bg-white border border-slate-200 shadow-sm">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-700">Total Items</CardTitle>
              <BookOpen className="h-4 w-4 text-slate-500" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-slate-900">{stats.total}</div>
            </CardContent>
          </Card>
          
          <Card className="bg-white border border-slate-200 shadow-sm">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-700">Categories</CardTitle>
              <Filter className="h-4 w-4 text-slate-500" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-slate-900">{Object.keys(stats.categories).length}</div>
            </CardContent>
          </Card>
          
          <Card className="bg-white border border-slate-200 shadow-sm">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-700">Chat Sessions</CardTitle>
              <MessageSquare className="h-4 w-4 text-slate-500" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-slate-900">-</div>
              <p className="text-xs text-slate-500">Feature coming soon</p>
            </CardContent>
          </Card>
          
          <Card className="bg-white border border-slate-200 shadow-sm">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-slate-700">Active Users</CardTitle>
              <Users className="h-4 w-4 text-slate-500" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-slate-900">-</div>
              <p className="text-xs text-slate-500">Feature coming soon</p>
            </CardContent>
          </Card>
        </div>

        {/* Knowledge Base Management */}
        <Card className="bg-white border border-slate-200 shadow-sm">
          <CardHeader>
            <div className="flex justify-between items-center">
              <div>
                <CardTitle className="text-slate-900">Knowledge Base Management</CardTitle>
                <CardDescription className="text-slate-600">
                  Manage your chatbot's knowledge base content
                </CardDescription>
              </div>
              <Button
                onClick={() => openEditDialog()}
                className="bg-blue-600 hover:bg-blue-700 text-white"
                data-testid="add-knowledge-item-btn"
              >
                <Plus className="w-4 h-4 mr-2" />
                Add Item
              </Button>
            </div>
          </CardHeader>
          
          <CardContent>
            {/* Search and Filter */}
            <div className="flex flex-col sm:flex-row gap-4 mb-6">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-slate-400" />
                <Input
                  placeholder="Search knowledge base..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="pl-10 bg-white border-slate-300 text-slate-900"
                  data-testid="search-knowledge-input"
                />
              </div>
              
              <Select value={filterCategory} onValueChange={setFilterCategory}>
                <SelectTrigger className="w-full sm:w-48 bg-white border-slate-300 text-slate-900" data-testid="category-filter">
                  <SelectValue placeholder="Filter by category" />
                </SelectTrigger>
                <SelectContent className="bg-white border border-slate-200">
                  {categories.map(category => (
                    <SelectItem key={category} value={category} className="text-slate-900 hover:bg-slate-100">
                      {category === 'all' ? 'All Categories' : category.charAt(0).toUpperCase() + category.slice(1)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Knowledge Base Items */}
            <div className="space-y-4" data-testid="knowledge-base-list">
              {isLoading ? (
                <div className="text-center py-8">
                  <div className="loading-spinner mx-auto mb-4"></div>
                  <p className="text-slate-600">Loading knowledge base...</p>
                </div>
              ) : filteredItems.length === 0 ? (
                <div className="text-center py-8">
                  <BookOpen className="w-12 h-12 text-slate-300 mx-auto mb-4" />
                  <p className="text-slate-600">
                    {searchTerm || filterCategory !== 'all' 
                      ? 'No items match your search criteria' 
                      : 'No knowledge base items yet'
                    }
                  </p>
                </div>
              ) : (
                filteredItems.map((item) => (
                  <Card key={item.id} className="border-l-4 border-l-blue-500 bg-white border border-slate-200">
                    <CardContent className="pt-6">
                      <div className="flex justify-between items-start mb-3">
                        <div className="flex-1">
                          <h3 className="font-semibold text-lg text-slate-900 mb-2">
                            {item.title}
                          </h3>
                          <Badge variant="secondary" className="mb-3 bg-slate-100 text-slate-700">
                            {item.category}
                          </Badge>
                        </div>
                        
                        <div className="flex space-x-2">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => openEditDialog(item)}
                            className="border-slate-300 text-slate-700 hover:bg-slate-100"
                            data-testid={`edit-item-${item.id}`}
                          >
                            <Edit2 className="w-4 h-4" />
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleDeleteItem(item.id)}
                            className="text-red-600 hover:text-red-700 hover:border-red-300 border-slate-300"
                            data-testid={`delete-item-${item.id}`}
                          >
                            <Trash2 className="w-4 h-4" />
                          </Button>
                        </div>
                      </div>
                      
                      <p className="text-slate-700 text-sm line-clamp-3">
                        {item.content}
                      </p>
                      
                      <div className="flex justify-between items-center mt-4 text-xs text-slate-500">
                        <span>
                          Created: {new Date(item.created_at).toLocaleDateString()}
                        </span>
                        {item.updated_at !== item.created_at && (
                          <span>
                            Updated: {new Date(item.updated_at).toLocaleDateString()}
                          </span>
                        )}
                      </div>
                    </CardContent>
                  </Card>
                ))
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Edit/Create Dialog */}
      <Dialog open={isDialogOpen} onOpenChange={setIsDialogOpen}>
        <DialogContent className="max-w-2xl bg-white border border-slate-200" data-testid="knowledge-item-dialog">
          <DialogHeader>
            <DialogTitle className="text-slate-900">
              {editingItem?.id === 'new' ? 'Add Knowledge Base Item' : 'Edit Knowledge Base Item'}
            </DialogTitle>
            <DialogDescription className="text-slate-600">
              {editingItem?.id === 'new' 
                ? 'Create a new knowledge base item for your chatbot'
                : 'Update the knowledge base item information'
              }
            </DialogDescription>
          </DialogHeader>
          
          {editingItem && (
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-800 mb-2">
                  Title *
                </label>
                <Input
                  placeholder="Enter item title"
                  value={editingItem.title}
                  onChange={(e) => setEditingItem(prev => ({...prev, title: e.target.value}))}
                  className="bg-white border-slate-300 text-slate-900 focus:border-blue-500"
                  data-testid="kb-title-input"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium text-slate-800 mb-2">
                  Category
                </label>
                <Select 
                  value={editingItem.category} 
                  onValueChange={(value) => setEditingItem(prev => ({...prev, category: value}))}
                >
                  <SelectTrigger className="bg-white border-slate-300 text-slate-900" data-testid="kb-category-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-white border border-slate-200">
                    <SelectItem value="general" className="text-slate-900 hover:bg-slate-100">General</SelectItem>
                    <SelectItem value="product" className="text-slate-900 hover:bg-slate-100">Product</SelectItem>
                    <SelectItem value="support" className="text-slate-900 hover:bg-slate-100">Support</SelectItem>
                    <SelectItem value="billing" className="text-slate-900 hover:bg-slate-100">Billing</SelectItem>
                    <SelectItem value="company" className="text-slate-900 hover:bg-slate-100">Company</SelectItem>
                    <SelectItem value="pricing" className="text-slate-900 hover:bg-slate-100">Pricing</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              
              <div>
                <label className="block text-sm font-medium text-slate-800 mb-2">
                  Content *
                </label>
                <Textarea
                  placeholder="Enter the content that will be used to answer questions..."
                  value={editingItem.content}
                  onChange={(e) => setEditingItem(prev => ({...prev, content: e.target.value}))}
                  rows={6}
                  className="bg-white border-slate-300 text-slate-900 focus:border-blue-500"
                  data-testid="kb-content-textarea"
                />
              </div>
            </div>
          )}
          
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setIsDialogOpen(false)}
              className="border-slate-300 text-slate-700 hover:bg-slate-100"
              data-testid="cancel-kb-btn"
            >
              <X className="w-4 h-4 mr-2" />
              Cancel
            </Button>
            <Button
              onClick={handleSaveItem}
              disabled={isLoading}
              className="bg-blue-600 hover:bg-blue-700 text-white"
              data-testid="save-kb-btn"
            >
              <Save className="w-4 h-4 mr-2" />
              {isLoading ? 'Saving...' : 'Save'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
};

export default AdminDashboard;