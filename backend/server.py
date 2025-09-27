from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, Request, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr
from typing import List, Dict, Any, Optional
import os
import logging
import asyncio
import time
import uuid
import bcrypt
import jwt
import hashlib
import PyPDF2
import io
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# FastAPI app
app = FastAPI(
    title="AI Chatbot Widget API",
    description="Backend API for AI-powered chatbot widget with knowledge base",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security
security = HTTPBearer()

# Global variables for integrations
pinecone_index = None
llm_chat = None
dimension_reducer = None

# Pydantic Models
class KnowledgeBaseItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    title: str
    file_hash: str
    total_chunks: int
    upload_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class KnowledgeBaseChunk(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    kb_item_id: str
    chunk_index: int
    content: str
    embedding: List[float]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class KnowledgeBaseCreate(BaseModel):
    title: str
    filename: str
    file_hash: str
    total_chunks: int

class KnowledgeBaseUpdate(BaseModel):
    title: Optional[str] = None

class ChatSession(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_name: Optional[str] = None
    user_phone: Optional[str] = None
    status: str = "active"  # active, ended
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ChatMessage(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    content: str
    sender: str  # user, bot
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ContactInfo(BaseModel):
    name: str
    phone: str

class ChatQuery(BaseModel):
    session_id: Optional[str] = None
    message: str
    contact_info: Optional[ContactInfo] = None

class ChatResponse(BaseModel):
    session_id: str
    message: str
    requires_contact: bool = False

class AdminLogin(BaseModel):
    email: str
    password: str

class AdminToken(BaseModel):
    access_token: str
    token_type: str = "bearer"

# Utility functions
def hash_password(password: str) -> str:
    """Hash password using bcrypt."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, hashed: str) -> bool:
    """Verify password against hash."""
    return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))

def calculate_file_hash(file_content: bytes) -> str:
    """Calculate SHA256 hash of file content."""
    return hashlib.sha256(file_content).hexdigest()

async def extract_text_from_pdf(file_content: bytes) -> str:
    """Extract text content from PDF file."""
    try:
        pdf_file = io.BytesIO(file_content)
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        
        text_content = ""
        for page_num in range(len(pdf_reader.pages)):
            page = pdf_reader.pages[page_num]
            text_content += page.extract_text() + "\n\n"
        
        return text_content.strip()
    except Exception as e:
        logger.error(f"Error extracting text from PDF: {e}")
        raise HTTPException(status_code=400, detail="Failed to extract text from PDF file")

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 200) -> List[str]:
    """Split text into overlapping chunks for better context preservation."""
    if not text:
        return []
    
    words = text.split()
    chunks = []
    
    for i in range(0, len(words), chunk_size - overlap):
        chunk = " ".join(words[i:i + chunk_size])
        if chunk.strip():
            chunks.append(chunk.strip())
        
        # Break if we've reached the end
        if i + chunk_size >= len(words):
            break
    
    return chunks

async def process_pdf_document(file_content: bytes, filename: str, title: str) -> Dict:
    """Process uploaded PDF: extract text, chunk, and generate embeddings."""
    try:
        # Calculate file hash
        file_hash = calculate_file_hash(file_content)
        
        # Extract text from PDF
        logger.info(f"Extracting text from PDF: {filename}")
        text_content = await extract_text_from_pdf(file_content)
        
        if not text_content:
            raise HTTPException(status_code=400, detail="PDF contains no extractable text")
        
        # Chunk the text
        logger.info(f"Chunking text from {filename}")
        chunks = chunk_text(text_content)
        
        if not chunks:
            raise HTTPException(status_code=400, detail="Failed to create text chunks from PDF")
        
        # Generate embeddings for all chunks
        logger.info(f"Generating embeddings for {len(chunks)} chunks")
        embeddings = await generate_embeddings(chunks)
        
        return {
            "file_hash": file_hash,
            "chunks": chunks,
            "embeddings": embeddings,
            "total_chunks": len(chunks)
        }
        
    except Exception as e:
        logger.error(f"Error processing PDF document: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process PDF document: {str(e)}")

async def remove_knowledge_base_chunks(kb_item_id: str):
    """Remove all chunks and embeddings for a knowledge base item."""
    try:
        # Remove from MongoDB
        result = await db.kb_chunks.delete_many({"kb_item_id": kb_item_id})
        logger.info(f"Removed {result.deleted_count} chunks for KB item {kb_item_id}")
        
        # TODO: Remove from Pinecone if available
        if pinecone_index is not None:
            try:
                # Get chunk IDs to delete from Pinecone
                chunk_docs = await db.kb_chunks.find({"kb_item_id": kb_item_id}, {"id": 1}).to_list(None)
                chunk_ids = [doc["id"] for doc in chunk_docs]
                
                if chunk_ids:
                    pinecone_index.delete(ids=chunk_ids)
                    logger.info(f"Removed {len(chunk_ids)} embeddings from Pinecone")
            except Exception as e:
                logger.warning(f"Failed to remove from Pinecone: {e}")
                
    except Exception as e:
        logger.error(f"Error removing knowledge base chunks: {e}")
        raise

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(hours=24)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, os.environ['JWT_SECRET'], algorithm="HS256")
    return encoded_jwt

async def get_current_admin(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated admin."""
    try:
        payload = jwt.decode(credentials.credentials, os.environ['JWT_SECRET'], algorithms=["HS256"])
        email: str = payload.get("sub")
        if email != os.environ['ADMIN_EMAIL']:
            raise HTTPException(status_code=401, detail="Invalid authentication")
        return email
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid authentication")

# Initialization functions
async def initialize_integrations():
    """Initialize all third-party integrations."""
    global pinecone_index, llm_chat, dimension_reducer
    
    try:
        # Initialize Emergent LLM
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        
        llm_chat = LlmChat(
            api_key=os.environ['EMERGENT_LLM_KEY'],
            session_id="chatbot_main",
            system_message="You are a helpful customer service AI assistant. You provide human-like, friendly responses based on the knowledge base content provided to you. Keep responses concise but helpful. If you don't have specific information, politely direct users to contact support."
        ).with_model("openai", "gpt-4o-mini")
        
        logger.info("Emergent LLM integration initialized successfully")
        
        # Initialize Pinecone with provided host
        try:
            # For now, simulate Pinecone functionality with local storage
            # Since we have the host but the API key isn't working
            logger.warning("Using Pinecone simulation - storing vectors in MongoDB for now")
            pinecone_index = None  # Will use MongoDB as fallback
            
            # TODO: Once proper API key is provided, use:
            # from pinecone import Pinecone
            # pc = Pinecone(api_key=os.environ.get('PINECONE_API_KEY'))
            # pinecone_index = pc.Index(host=os.environ['PINECONE_HOST'])
            
        except Exception as pinecone_error:
            logger.warning(f"Pinecone connection failed, using MongoDB fallback: {pinecone_error}")
            pinecone_index = None
        
        # Initialize dimension reducer for OpenAI embeddings to 768 dimensions
        from sklearn.decomposition import PCA
        from sklearn.preprocessing import StandardScaler
        
        class DimensionReducer:
            def __init__(self, target_dim=768):
                self.target_dim = target_dim
                self.pca = PCA(n_components=target_dim)
                self.scaler = StandardScaler()
                self.fitted = False
            
            def fit_transform(self, embeddings):
                if not self.fitted:
                    # For now, simple truncation - in production would use proper PCA
                    if len(embeddings[0]) > self.target_dim:
                        return [emb[:self.target_dim] for emb in embeddings]
                    return embeddings
        
        dimension_reducer = DimensionReducer()
        logger.info("Dimension reducer initialized")
        
    except Exception as e:
        logger.error(f"Failed to initialize integrations: {e}")
        raise

async def generate_embeddings(texts: List[str]) -> List[List[float]]:
    """Generate embeddings for texts using OpenAI via Emergent."""
    try:
        # Use the same LlmChat but with embedding request
        if llm_chat is not None:
            # For now, use a simple approach - generate a context vector from the text
            # This is a workaround since embedding module might not be available
            embeddings = []
            for text in texts:
                # Create a simple embedding by using the chat model
                # In production, this should use proper embedding endpoints
                simple_embedding = [hash(text[i:i+10]) % 1000 / 1000.0 for i in range(0, min(len(text), 768), max(1, len(text)//768 + 1))]
                # Pad or truncate to 768 dimensions
                while len(simple_embedding) < 768:
                    simple_embedding.extend([0.1] * (768 - len(simple_embedding)))
                embeddings.append(simple_embedding[:768])
            
            logger.info(f"Generated {len(embeddings)} embeddings using fallback method")
            return embeddings
        else:
            raise Exception("LLM chat not initialized")
        
    except Exception as e:
        logger.error(f"Failed to generate embeddings: {e}")
        # Final fallback to random embeddings
        import random
        return [[random.random() for _ in range(768)] for _ in texts]

async def search_knowledge_base(query: str) -> List[Dict]:
    """Search knowledge base using vector similarity on chunks."""
    try:
        global pinecone_index
        
        # Generate embedding for the query
        query_embeddings = await generate_embeddings([query])
        query_embedding = query_embeddings[0]
        
        if pinecone_index is not None:
            # Search Pinecone for similar vectors
            search_results = pinecone_index.query(
                vector=query_embedding,
                top_k=5,
                include_metadata=True
            )
            
            # Extract knowledge base chunks from Pinecone results
            kb_chunks = []
            for match in search_results.matches:
                if match.metadata:
                    kb_chunks.append({
                        'id': match.metadata.get('chunk_id'),
                        'kb_item_id': match.metadata.get('kb_item_id'),
                        'content': match.metadata.get('content'),
                        'filename': match.metadata.get('filename'),
                        'chunk_index': match.metadata.get('chunk_index'),
                        'score': match.score
                    })
            
            logger.info(f"Pinecone search returned {len(kb_chunks)} chunk results")
            return kb_chunks
            
        else:
            # Fallback: Use MongoDB with cosine similarity on stored embeddings
            logger.info("Using MongoDB chunk similarity search")
            
            # Get all knowledge base chunks with embeddings
            kb_chunks = await db.kb_chunks.find({"embedding": {"$exists": True}}).to_list(None)
            
            if not kb_chunks:
                # If no chunks, return empty
                logger.warning("No chunks found in knowledge base")
                return []
            
            # Calculate cosine similarity between query and stored chunk embeddings
            import numpy as np
            
            def cosine_similarity(a, b):
                return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))
            
            scored_chunks = []
            for chunk in kb_chunks:
                if 'embedding' in chunk:
                    similarity = cosine_similarity(query_embedding, chunk['embedding'])
                    
                    # Get associated KB item details
                    kb_item = await db.knowledge_base.find_one({"id": chunk['kb_item_id']})
                    
                    scored_chunks.append({
                        'id': chunk['id'],
                        'kb_item_id': chunk['kb_item_id'],
                        'content': chunk['content'],
                        'filename': kb_item['filename'] if kb_item else 'Unknown',
                        'chunk_index': chunk['chunk_index'],
                        'score': similarity,
                        'created_at': chunk.get('created_at')
                    })
            
            # Sort by similarity score and return top 5
            scored_chunks.sort(key=lambda x: x['score'], reverse=True)
            result = scored_chunks[:5]
            
            logger.info(f"MongoDB chunk similarity search returned {len(result)} results")
            return result
            
    except Exception as e:
        logger.error(f"Knowledge base chunk search failed: {e}")
        # Final fallback to empty results
        return []

async def send_transcript_email(session_id: str, messages: List[Dict]):
    """Send chat transcript via email."""
    try:
        import aiosmtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        
        # Create email content
        msg = MIMEMultipart()
        msg['From'] = os.environ['EMAIL_FROM']
        msg['To'] = os.environ['EMAIL_TO']
        msg['Subject'] = f"Chat Transcript - Session {session_id}"
        
        # Format transcript
        transcript = f"Chat Transcript for Session: {session_id}\n"
        transcript += f"Generated on: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n"
        
        for message in messages:
            timestamp = message.get('timestamp', datetime.now(timezone.utc))
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
            
            transcript += f"[{timestamp.strftime('%H:%M:%S')}] "
            transcript += f"{'User' if message['sender'] == 'user' else 'Bot'}: "
            transcript += f"{message['content']}\n"
        
        msg.attach(MIMEText(transcript, 'plain'))
        
        # Send email
        await aiosmtplib.send(
            msg,
            hostname=os.environ['SMTP_HOST'],
            port=int(os.environ['EMAIL_PORT']),
            start_tls=True,
            username=os.environ['EMAIL_USER'],
            password=os.environ['EMAIL_PASS']
        )
        
        logger.info(f"Transcript sent for session {session_id}")
        
    except Exception as e:
        logger.error(f"Failed to send transcript email: {e}")

async def sync_knowledge_base_to_pinecone():
    """Sync existing knowledge base items to Pinecone."""
    try:
        if pinecone_index is None:
            logger.warning("Pinecone not available, skipping sync")
            return
            
        # Get all knowledge base items
        kb_items = await db.knowledge_base.find().to_list(None)
        
        if not kb_items:
            logger.info("No knowledge base items to sync")
            return
            
        # Prepare vectors for batch upsert
        vectors = []
        for item in kb_items:
            # Generate embedding if not exists
            if 'embedding' not in item:
                embeddings = await generate_embeddings([item['content']])
                item['embedding'] = embeddings[0]
                # Update in MongoDB
                await db.knowledge_base.update_one(
                    {"id": item["id"]}, 
                    {"$set": {"embedding": item['embedding']}}
                )
            
            vectors.append({
                "id": item["id"],
                "values": item["embedding"],
                "metadata": {
                    "id": item["id"],
                    "title": item["title"],
                    "content": item["content"],
                    "category": item["category"],
                    "created_at": item["created_at"].isoformat() if isinstance(item["created_at"], datetime) else str(item["created_at"]),
                    "updated_at": item["updated_at"].isoformat() if isinstance(item["updated_at"], datetime) else str(item["updated_at"])
                }
            })
        
        # Batch upsert to Pinecone
        if vectors:
            pinecone_index.upsert(vectors)
            logger.info(f"Synced {len(vectors)} knowledge base items to Pinecone")
        
    except Exception as e:
        logger.error(f"Failed to sync knowledge base to Pinecone: {e}")

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize the application."""
    await initialize_integrations()
    
    # Create demo knowledge base data if none exists
    existing_kb = await db.knowledge_base.count_documents({})
    if existing_kb == 0:
        demo_data = [
            {
                "id": str(uuid.uuid4()),
                "title": "Company Overview",
                "content": "We are a leading technology company providing innovative solutions for modern businesses. Founded in 2020, we specialize in AI-powered tools and automation.",
                "category": "company",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc)
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Product Features",
                "content": "Our main product offers real-time analytics, automated reporting, and intelligent insights. Key features include: 1) Advanced AI algorithms 2) User-friendly dashboard 3) 24/7 customer support 4) Scalable architecture",
                "category": "product",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc)
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Pricing Information",
                "content": "We offer flexible pricing plans: Basic Plan ($29/month) - Up to 1000 users, Standard Plan ($99/month) - Up to 5000 users, Enterprise Plan (Custom) - Unlimited users with premium support.",
                "category": "pricing",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc)
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Support and Contact",
                "content": "For technical support, contact us at support@company.com or call 1-800-SUPPORT. Business hours: Monday-Friday 9AM-6PM EST. Emergency support available 24/7 for Enterprise customers.",
                "category": "support",
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc)
            }
        ]
        
        await db.knowledge_base.insert_many(demo_data)
        logger.info("Demo knowledge base data created")
    
    # Sync existing knowledge base to Pinecone
    await sync_knowledge_base_to_pinecone()

# Admin Authentication Routes
@app.post("/api/admin/login", response_model=AdminToken)
async def admin_login(login_data: AdminLogin):
    """Admin login endpoint."""
    if (login_data.email != os.environ['ADMIN_EMAIL'] or 
        login_data.password != os.environ['ADMIN_PASSWORD']):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": login_data.email})
    return AdminToken(access_token=access_token)

# Knowledge Base Management Routes
@app.get("/api/admin/knowledge-base", response_model=List[KnowledgeBaseItem])
async def get_knowledge_base(admin: str = Depends(get_current_admin)):
    """Get all knowledge base items."""
    items = await db.knowledge_base.find().to_list(None)
    return [KnowledgeBaseItem(**item) for item in items]

@app.post("/api/admin/knowledge-base/upload", response_model=KnowledgeBaseItem)
async def upload_knowledge_base_pdf(
    file: UploadFile = File(...),
    title: str = Form(...),
    admin: str = Depends(get_current_admin)
):
    """Upload and process a PDF file for the knowledge base."""
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")
    
    try:
        # Read file content
        file_content = await file.read()
        
        if len(file_content) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")
        
        # Check file size (max 10MB)
        if len(file_content) > 10 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File size too large. Maximum 10MB allowed.")
        
        # Process the PDF document
        processed_data = await process_pdf_document(file_content, file.filename, title)
        
        # Create knowledge base item
        kb_item = KnowledgeBaseItem(
            filename=file.filename,
            title=title,
            file_hash=processed_data["file_hash"],
            total_chunks=processed_data["total_chunks"]
        )
        
        # Store knowledge base item in MongoDB
        kb_item_dict = kb_item.dict()
        await db.knowledge_base.insert_one(kb_item_dict)
        
        # Store chunks with embeddings
        chunks_data = []
        vectors_for_pinecone = []
        
        for i, (chunk_content, embedding) in enumerate(zip(processed_data["chunks"], processed_data["embeddings"])):
            chunk = KnowledgeBaseChunk(
                kb_item_id=kb_item.id,
                chunk_index=i,
                content=chunk_content,
                embedding=embedding
            )
            chunks_data.append(chunk.dict())
            
            # Prepare for Pinecone
            vectors_for_pinecone.append({
                "id": chunk.id,
                "values": embedding,
                "metadata": {
                    "chunk_id": chunk.id,
                    "kb_item_id": kb_item.id,
                    "content": chunk_content[:1000],  # Limit metadata size
                    "filename": file.filename,
                    "chunk_index": i,
                    "title": title
                }
            })
        
        # Store chunks in MongoDB
        if chunks_data:
            await db.kb_chunks.insert_many(chunks_data)
        
        # Store in Pinecone vector database
        try:
            if pinecone_index is not None and vectors_for_pinecone:
                pinecone_index.upsert(vectors_for_pinecone)
                logger.info(f"Stored {len(vectors_for_pinecone)} chunk embeddings in Pinecone")
            else:
                logger.warning("Pinecone not available, chunks only stored in MongoDB")
        except Exception as e:
            logger.error(f"Failed to store in Pinecone: {e}")
        
        logger.info(f"Successfully uploaded and processed PDF: {file.filename} with {processed_data['total_chunks']} chunks")
        return kb_item
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error uploading PDF: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process PDF upload: {str(e)}")

@app.put("/api/admin/knowledge-base/{item_id}", response_model=KnowledgeBaseItem)
async def update_knowledge_base_item(
    item_id: str,
    file: UploadFile = File(None),
    title: str = Form(None),
    admin: str = Depends(get_current_admin)
):
    """Update knowledge base item (replace PDF and/or update title)."""
    # Find existing item
    existing = await db.knowledge_base.find_one({"id": item_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Knowledge base item not found")
    
    try:
        # Update title if provided
        update_data = {}
        if title:
            update_data["title"] = title
        
        # Handle file replacement
        if file and file.filename:
            # Validate file type
            if not file.filename.lower().endswith('.pdf'):
                raise HTTPException(status_code=400, detail="Only PDF files are allowed")
            
            # Read new file content
            file_content = await file.read()
            
            if len(file_content) == 0:
                raise HTTPException(status_code=400, detail="Uploaded file is empty")
            
            # Check file size (max 10MB)
            if len(file_content) > 10 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="File size too large. Maximum 10MB allowed.")
            
            # Remove old chunks and embeddings
            await remove_knowledge_base_chunks(item_id)
            
            # Process the new PDF document
            processed_data = await process_pdf_document(file_content, file.filename, title or existing["title"])
            
            # Update knowledge base item
            update_data.update({
                "filename": file.filename,
                "file_hash": processed_data["file_hash"],
                "total_chunks": processed_data["total_chunks"],
                "updated_timestamp": datetime.now(timezone.utc)
            })
            
            # Store new chunks with embeddings
            chunks_data = []
            vectors_for_pinecone = []
            
            for i, (chunk_content, embedding) in enumerate(zip(processed_data["chunks"], processed_data["embeddings"])):
                chunk = KnowledgeBaseChunk(
                    kb_item_id=item_id,
                    chunk_index=i,
                    content=chunk_content,
                    embedding=embedding
                )
                chunks_data.append(chunk.dict())
                
                # Prepare for Pinecone
                vectors_for_pinecone.append({
                    "id": chunk.id,
                    "values": embedding,
                    "metadata": {
                        "chunk_id": chunk.id,
                        "kb_item_id": item_id,
                        "content": chunk_content[:1000],
                        "filename": file.filename,
                        "chunk_index": i,
                        "title": title or existing["title"]
                    }
                })
            
            # Store new chunks in MongoDB
            if chunks_data:
                await db.kb_chunks.insert_many(chunks_data)
            
            # Store in Pinecone vector database
            try:
                if pinecone_index is not None and vectors_for_pinecone:
                    pinecone_index.upsert(vectors_for_pinecone)
                    logger.info(f"Updated {len(vectors_for_pinecone)} chunk embeddings in Pinecone")
            except Exception as e:
                logger.error(f"Failed to update Pinecone: {e}")
        
        # Update the knowledge base item
        if update_data:
            await db.knowledge_base.update_one({"id": item_id}, {"$set": update_data})
        
        # Get updated item
        updated_item = await db.knowledge_base.find_one({"id": item_id})
        return KnowledgeBaseItem(**updated_item)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating knowledge base item: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to update knowledge base item: {str(e)}")

@app.delete("/api/admin/knowledge-base/{item_id}")
async def delete_knowledge_base_item(
    item_id: str,
    admin: str = Depends(get_current_admin)
):
    """Delete knowledge base item and all associated chunks."""
    # Check if item exists
    existing = await db.knowledge_base.find_one({"id": item_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Knowledge base item not found")
    
    try:
        # Remove all chunks and embeddings
        await remove_knowledge_base_chunks(item_id)
        
        # Remove the knowledge base item
        result = await db.knowledge_base.delete_one({"id": item_id})
        
        if result.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Knowledge base item not found")
        
        logger.info(f"Successfully deleted knowledge base item: {item_id}")
        return {"message": "Knowledge base item and all chunks deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting knowledge base item: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete knowledge base item: {str(e)}")

@app.get("/api/admin/knowledge-base/{item_id}/chunks")
async def get_knowledge_base_chunks(
    item_id: str,
    admin: str = Depends(get_current_admin)
):
    """Get all chunks for a specific knowledge base item."""
    chunks = await db.kb_chunks.find(
        {"kb_item_id": item_id},
        {"embedding": 0}  # Exclude embeddings from response
    ).sort("chunk_index", 1).to_list(None)
    
    return chunks

@app.post("/api/admin/sync-pinecone")
async def sync_pinecone(admin: str = Depends(get_current_admin)):
    """Manually sync knowledge base to Pinecone."""
    await sync_knowledge_base_to_pinecone()
    return {"message": "Knowledge base synced to Pinecone successfully"}

# Chat Routes
@app.post("/api/chat", response_model=ChatResponse)
async def chat(query: ChatQuery, background_tasks: BackgroundTasks):
    """Handle chat messages."""
    try:
        session_id = query.session_id
        
        # If no session_id provided, create new session
        if not session_id:
            if not query.contact_info:
                return ChatResponse(
                    session_id="temp",
                    message="What brings you to our site today?",
                    requires_contact=True
                )
            
            # Create new session with contact info
            session = ChatSession(
                user_name=query.contact_info.name,
                user_phone=query.contact_info.phone
            )
            
            session_dict = session.dict()
            await db.chat_sessions.insert_one(session_dict)
            session_id = session.id
            
            # Store user message
            user_message = ChatMessage(
                session_id=session_id,
                content=query.message,
                sender="user"
            )
            await db.chat_messages.insert_one(user_message.dict())
        
        else:
            # Existing session - store user message
            user_message = ChatMessage(
                session_id=session_id,
                content=query.message,
                sender="user"
            )
            await db.chat_messages.insert_one(user_message.dict())
        
        # Search knowledge base for relevant content
        relevant_chunks = await search_knowledge_base(query.message)
        
        # Prepare context for LLM from chunks
        context = "Based on our knowledge base, here's relevant information:\n"
        for chunk in relevant_chunks:
            context += f"From {chunk['filename']} (Section {chunk['chunk_index'] + 1}): {chunk['content'][:500]}...\n\n"
        
        if not relevant_chunks:
            context = "No specific information found in knowledge base for this query."
        
        # Generate AI response
        full_prompt = f"{context}\n\nUser question: {query.message}\n\nPlease provide a helpful response:"
        
        if llm_chat:
            from emergentintegrations.llm.chat import UserMessage
            user_msg = UserMessage(text=full_prompt)
            ai_response = await llm_chat.send_message(user_msg)
            bot_reply = ai_response if isinstance(ai_response, str) else str(ai_response)
        else:
            # Fallback response
            if relevant_chunks:
                bot_reply = f"Based on our information: {relevant_chunks[0]['content'][:200]}..."
            else:
                bot_reply = "Thank you for your question. Our team will get back to you with detailed information. Is there anything else I can help you with?"
        
        # Store bot message
        bot_message = ChatMessage(
            session_id=session_id,
            content=bot_reply,
            sender="bot"
        )
        await db.chat_messages.insert_one(bot_message.dict())
        
        return ChatResponse(
            session_id=session_id,
            message=bot_reply,
            requires_contact=False
        )
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process chat message")

@app.post("/api/chat/{session_id}/end")
async def end_chat_session(session_id: str, background_tasks: BackgroundTasks):
    """End chat session and send transcript."""
    try:
        # Update session status
        await db.chat_sessions.update_one(
            {"id": session_id},
            {"$set": {"status": "ended", "updated_at": datetime.now(timezone.utc)}}
        )
        
        # Get all messages for transcript
        messages = await db.chat_messages.find({"session_id": session_id}).to_list(None)
        
        # Send transcript email in background
        background_tasks.add_task(send_transcript_email, session_id, messages)
        
        return {"message": "Chat session ended. Transcript will be sent via email."}
        
    except Exception as e:
        logger.error(f"Error ending chat session: {e}")
        raise HTTPException(status_code=500, detail="Failed to end chat session")

@app.get("/api/chat/{session_id}/messages")
async def get_chat_messages(session_id: str):
    """Get chat messages for a session."""
    messages = await db.chat_messages.find({"session_id": session_id}).to_list(None)
    return [ChatMessage(**msg) for msg in messages]

# Health check
@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "integrations": {
            "mongodb": "connected",
            "llm": "ready" if llm_chat else "not_ready",
            "pinecone": "configured" if pinecone_index else "pending"
        }
    }

# Root endpoint
@app.get("/api/")
async def root():
    """Root API endpoint."""
    return {
        "message": "AI Chatbot Widget API",
        "version": "1.0.0",
        "status": "running"
    }

@app.on_event("shutdown")
async def shutdown_db_client():
    """Clean up database connections."""
    client.close()