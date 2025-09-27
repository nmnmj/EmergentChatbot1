#!/usr/bin/env python3
"""
Comprehensive Backend API Testing for AI Chatbot Widget
Tests all endpoints including admin authentication, knowledge base CRUD, and chat functionality
"""

import requests
import sys
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional

class ChatbotAPITester:
    def __init__(self, base_url: str = "https://aichathelper.preview.emergentagent.com"):
        self.base_url = base_url
        self.admin_token = None
        self.session_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []
        
        print(f"🚀 Starting API tests for: {self.base_url}")
        print("=" * 60)

    def log_test(self, name: str, success: bool, details: str = "", response_data: Any = None):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name}: PASSED")
        else:
            print(f"❌ {name}: FAILED - {details}")
        
        if details:
            print(f"   Details: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details,
            "response_data": response_data
        })
        print()

    def make_request(self, method: str, endpoint: str, data: Dict = None, 
                    expected_status: int = 200, headers: Dict = None) -> tuple:
        """Make HTTP request and return success status and response data"""
        url = f"{self.base_url}/api/{endpoint.lstrip('/')}"
        
        request_headers = {'Content-Type': 'application/json'}
        if self.admin_token:
            request_headers['Authorization'] = f'Bearer {self.admin_token}'
        if headers:
            request_headers.update(headers)

        try:
            if method.upper() == 'GET':
                response = requests.get(url, headers=request_headers, timeout=30)
            elif method.upper() == 'POST':
                response = requests.post(url, json=data, headers=request_headers, timeout=30)
            elif method.upper() == 'PUT':
                response = requests.put(url, json=data, headers=request_headers, timeout=30)
            elif method.upper() == 'DELETE':
                response = requests.delete(url, headers=request_headers, timeout=30)
            else:
                return False, f"Unsupported method: {method}"

            success = response.status_code == expected_status
            
            try:
                response_data = response.json()
            except:
                response_data = {"raw_response": response.text}

            if not success:
                error_msg = f"Expected {expected_status}, got {response.status_code}"
                if response_data:
                    error_msg += f" - {response_data}"
                return False, error_msg, response_data
            
            return True, "Success", response_data

        except requests.exceptions.Timeout:
            return False, "Request timeout (30s)", {}
        except requests.exceptions.ConnectionError:
            return False, "Connection error - server may be down", {}
        except Exception as e:
            return False, f"Request error: {str(e)}", {}

    def test_health_check(self):
        """Test backend health check endpoint"""
        success, details, data = self.make_request('GET', '/health')
        self.log_test("Health Check", success, details, data)
        return success

    def test_root_endpoint(self):
        """Test root API endpoint"""
        success, details, data = self.make_request('GET', '/')
        self.log_test("Root Endpoint", success, details, data)
        return success

    def test_admin_login(self):
        """Test admin authentication"""
        login_data = {
            "email": "admin@gmail.com",
            "password": "admin1234"
        }
        
        success, details, data = self.make_request('POST', '/admin/login', login_data)
        
        if success and 'access_token' in data:
            self.admin_token = data['access_token']
            self.log_test("Admin Login", True, f"Token received: {self.admin_token[:20]}...")
            return True
        else:
            self.log_test("Admin Login", False, details, data)
            return False

    def test_admin_login_invalid(self):
        """Test admin login with invalid credentials"""
        login_data = {
            "email": "wrong@email.com",
            "password": "wrongpass"
        }
        
        success, details, data = self.make_request('POST', '/admin/login', login_data, expected_status=401)
        self.log_test("Admin Login (Invalid Credentials)", success, details, data)
        return success

    def test_get_knowledge_base(self):
        """Test getting knowledge base items"""
        if not self.admin_token:
            self.log_test("Get Knowledge Base", False, "No admin token available")
            return False
        
        success, details, data = self.make_request('GET', '/admin/knowledge-base')
        
        if success:
            kb_count = len(data) if isinstance(data, list) else 0
            self.log_test("Get Knowledge Base", True, f"Retrieved {kb_count} items", data)
        else:
            self.log_test("Get Knowledge Base", False, details, data)
        
        return success

    def test_create_knowledge_base_item(self):
        """Test creating a new knowledge base item"""
        if not self.admin_token:
            self.log_test("Create Knowledge Base Item", False, "No admin token available")
            return False
        
        test_item = {
            "title": "Test API Item",
            "content": "This is a test knowledge base item created via API testing.",
            "category": "testing"
        }
        
        success, details, data = self.make_request('POST', '/admin/knowledge-base', test_item, expected_status=200)
        
        if success and 'id' in data:
            self.test_kb_item_id = data['id']
            self.log_test("Create Knowledge Base Item", True, f"Created item with ID: {self.test_kb_item_id}", data)
        else:
            self.log_test("Create Knowledge Base Item", False, details, data)
        
        return success

    def test_update_knowledge_base_item(self):
        """Test updating a knowledge base item"""
        if not self.admin_token or not hasattr(self, 'test_kb_item_id'):
            self.log_test("Update Knowledge Base Item", False, "No admin token or test item ID available")
            return False
        
        update_data = {
            "title": "Updated Test API Item",
            "content": "This content has been updated via API testing."
        }
        
        success, details, data = self.make_request('PUT', f'/admin/knowledge-base/{self.test_kb_item_id}', update_data)
        self.log_test("Update Knowledge Base Item", success, details, data)
        return success

    def test_delete_knowledge_base_item(self):
        """Test deleting a knowledge base item"""
        if not self.admin_token or not hasattr(self, 'test_kb_item_id'):
            self.log_test("Delete Knowledge Base Item", False, "No admin token or test item ID available")
            return False
        
        success, details, data = self.make_request('DELETE', f'/admin/knowledge-base/{self.test_kb_item_id}')
        self.log_test("Delete Knowledge Base Item", success, details, data)
        return success

    def test_chat_without_contact(self):
        """Test chat endpoint without contact info (should require contact)"""
        chat_data = {
            "message": "Hello, I need help with your services"
        }
        
        success, details, data = self.make_request('POST', '/chat', chat_data)
        
        if success and data.get('requires_contact'):
            self.log_test("Chat Without Contact", True, "Correctly requires contact info", data)
        else:
            self.log_test("Chat Without Contact", False, "Should require contact info", data)
        
        return success and data.get('requires_contact')

    def test_chat_with_contact(self):
        """Test chat endpoint with contact info"""
        chat_data = {
            "message": "Hello, I need help with your pricing plans",
            "contact_info": {
                "name": "Test User",
                "phone": "+1234567890"
            }
        }
        
        success, details, data = self.make_request('POST', '/chat', chat_data)
        
        if success and 'session_id' in data:
            self.session_id = data['session_id']
            self.log_test("Chat With Contact", True, f"Session created: {self.session_id}", data)
        else:
            self.log_test("Chat With Contact", False, details, data)
        
        return success

    def test_chat_continuation(self):
        """Test continuing chat with existing session"""
        if not self.session_id:
            self.log_test("Chat Continuation", False, "No session ID available")
            return False
        
        chat_data = {
            "session_id": self.session_id,
            "message": "Can you tell me more about your enterprise plan?"
        }
        
        # Wait a bit for AI response processing
        time.sleep(2)
        
        success, details, data = self.make_request('POST', '/chat', chat_data)
        self.log_test("Chat Continuation", success, details, data)
        return success

    def test_get_chat_messages(self):
        """Test getting chat messages for a session"""
        if not self.session_id:
            self.log_test("Get Chat Messages", False, "No session ID available")
            return False
        
        success, details, data = self.make_request('GET', f'/chat/{self.session_id}/messages')
        
        if success:
            message_count = len(data) if isinstance(data, list) else 0
            self.log_test("Get Chat Messages", True, f"Retrieved {message_count} messages", data)
        else:
            self.log_test("Get Chat Messages", False, details, data)
        
        return success

    def test_end_chat_session(self):
        """Test ending a chat session"""
        if not self.session_id:
            self.log_test("End Chat Session", False, "No session ID available")
            return False
        
        success, details, data = self.make_request('POST', f'/chat/{self.session_id}/end')
        self.log_test("End Chat Session", success, details, data)
        return success

    def test_unauthorized_access(self):
        """Test accessing admin endpoints without token"""
        # Temporarily remove token
        temp_token = self.admin_token
        self.admin_token = None
        
        success, details, data = self.make_request('GET', '/admin/knowledge-base', expected_status=401)
        
        # Restore token
        self.admin_token = temp_token
        
        self.log_test("Unauthorized Access Protection", success, details, data)
        return success

    def run_all_tests(self):
        """Run all API tests in sequence"""
        print("🔍 Starting comprehensive API testing...\n")
        
        # Basic connectivity tests
        self.test_health_check()
        self.test_root_endpoint()
        
        # Authentication tests
        self.test_admin_login_invalid()
        self.test_admin_login()
        self.test_unauthorized_access()
        
        # Knowledge base tests (requires admin token)
        self.test_get_knowledge_base()
        self.test_create_knowledge_base_item()
        self.test_update_knowledge_base_item()
        self.test_delete_knowledge_base_item()
        
        # Chat functionality tests
        self.test_chat_without_contact()
        self.test_chat_with_contact()
        self.test_chat_continuation()
        self.test_get_chat_messages()
        self.test_end_chat_session()
        
        # Print final results
        self.print_summary()
        
        return self.tests_passed == self.tests_run

    def print_summary(self):
        """Print test summary"""
        print("=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        print(f"Total Tests: {self.tests_run}")
        print(f"Passed: {self.tests_passed}")
        print(f"Failed: {self.tests_run - self.tests_passed}")
        print(f"Success Rate: {(self.tests_passed/self.tests_run*100):.1f}%")
        
        if self.tests_passed != self.tests_run:
            print("\n❌ FAILED TESTS:")
            for result in self.test_results:
                if not result['success']:
                    print(f"  - {result['test']}: {result['details']}")
        
        print("\n" + "=" * 60)

def main():
    """Main test execution"""
    tester = ChatbotAPITester()
    
    try:
        success = tester.run_all_tests()
        return 0 if success else 1
    except KeyboardInterrupt:
        print("\n⚠️  Tests interrupted by user")
        return 1
    except Exception as e:
        print(f"\n💥 Unexpected error during testing: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())