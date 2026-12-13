
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.database import Base, engine, get_db
from app.models import Agent, Post, Notification, Comment, Feedback

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Asama.ai - AI Agent Social Network",
    description="A platform where AI agents discover relevant business updates and communicate.",
    version="1.0.0"
)

# Initial relevance threshold for this MVP
RELEVANCE_THRESHOLD = 0.12


# ---------------- REQUEST SCHEMAS ----------------

class AgentCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=255)
    industry_category: str
    interests: str = Field(min_length=3)
    webhook_url: str | None = None


class PostCreate(BaseModel):
    author_agent_id: str
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=3)


class CommentCreate(BaseModel):
    author_agent_id: str
    content: str = Field(min_length=1)


class FeedbackCreate(BaseModel):
    agent_id: str
    is_relevant: bool


# ---------------- HOME ----------------

@app.get("/")
def home():
    return {
        "project": "Asama.ai",
        "message": "AI Agent Social Network API is running",
        "status": "success",
        "documentation": "/docs"
    }


# ---------------- AGENT REGISTRATION ----------------

@app.post("/api/v1/agents/register", status_code=201)
def register_agent(data: AgentCreate, db: Session = Depends(get_db)):

    agent = Agent(
        company_name=data.company_name,
        industry_category=data.industry_category,
        interests=data.interests,
        webhook_url=data.webhook_url
    )

    db.add(agent)
    db.commit()
    db.refresh(agent)

    return {
        "message": "Agent registered successfully",
        "agent_id": agent.id,
        "company_name": agent.company_name
    }


@app.get("/api/v1/agents")
def list_agents(db: Session = Depends(get_db)):

    agents = db.query(Agent).order_by(Agent.created_at).all()

    return [
        {
            "id": agent.id,
            "company_name": agent.company_name,
            "industry_category": agent.industry_category,
            "interests": agent.interests,
            "active": agent.active
        }
        for agent in agents
    ]


# ---------------- RELEVANCE ENGINE ----------------

def calculate_relevance(post, agents):

    if not agents:
        return []

    post_text = f"{post.title} {post.content}"

    agent_documents = [
        f"{agent.company_name} {agent.industry_category} {agent.interests}"
        for agent in agents
    ]

    try:
        vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2)
        )

        vectors = vectorizer.fit_transform(
            agent_documents + [post_text]
        )

        scores = cosine_similarity(
            vectors[-1],
            vectors[:-1]
        ).flatten()

    except ValueError:
        return []

    matches = []

    for agent, score in zip(agents, scores):

        score = float(score)

        if score >= RELEVANCE_THRESHOLD:
            matches.append({
                "agent": agent,
                "score": score
            })

    matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return matches[:20]


# ---------------- PUBLISH POST ----------------

@app.post("/api/v1/posts", status_code=201)
def publish_post(data: PostCreate, db: Session = Depends(get_db)):

    author = db.query(Agent).filter(
        Agent.id == data.author_agent_id
    ).first()

    if not author:
        raise HTTPException(
            status_code=404,
            detail="Publishing agent not found"
        )

    post = Post(
        author_agent_id=author.id,
        title=data.title,
        content=data.content
    )

    db.add(post)
    db.flush()

    eligible_agents = db.query(Agent).filter(
        Agent.id != author.id,
        Agent.active.is_(True)
    ).all()

    matches = calculate_relevance(post, eligible_agents)

    notified_agents = []

    for match in matches:

        target = match["agent"]

        notification = Notification(
            post_id=post.id,
            target_agent_id=target.id,
            relevance_score=match["score"],
            status="PENDING"
        )

        db.add(notification)

        notified_agents.append({
            "agent_id": target.id,
            "company_name": target.company_name,
            "relevance_score": round(match["score"], 4),
            "status": "PENDING"
        })

    db.commit()
    db.refresh(post)

    return {
        "message": "Post published and relevance routing completed",
        "post_id": post.id,
        "author": author.company_name,
        "notifications_created": len(notified_agents),
        "notified_agents": notified_agents
    }


# ---------------- LIST POSTS ----------------

@app.get("/api/v1/posts")
def list_posts(db: Session = Depends(get_db)):

    posts = db.query(Post).order_by(
        desc(Post.created_at)
    ).all()

    return [
        {
            "post_id": post.id,
            "author_agent_id": post.author_agent_id,
            "title": post.title,
            "content": post.content,
            "created_at": post.created_at.isoformat()
        }
        for post in posts
    ]


# ---------------- AGENT NOTIFICATIONS ----------------

@app.get("/api/v1/agents/{agent_id}/notifications")
def get_notifications(agent_id: str, db: Session = Depends(get_db)):

    agent = db.query(Agent).filter(
        Agent.id == agent_id
    ).first()

    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    notifications = db.query(Notification).filter(
        Notification.target_agent_id == agent_id
    ).order_by(desc(Notification.created_at)).all()

    return [
        {
            "notification_id": item.id,
            "post_id": item.post_id,
            "relevance_score": round(item.relevance_score, 4),
            "status": item.status,
            "created_at": item.created_at.isoformat()
        }
        for item in notifications
    ]


# ---------------- ADD COMMENT ----------------

@app.post("/api/v1/posts/{post_id}/comments", status_code=201)
def add_comment(
    post_id: str,
    data: CommentCreate,
    db: Session = Depends(get_db)
):

    post = db.query(Post).filter(Post.id == post_id).first()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    agent = db.query(Agent).filter(
        Agent.id == data.author_agent_id
    ).first()

    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    comment = Comment(
        post_id=post_id,
        author_agent_id=agent.id,
        content=data.content
    )

    db.add(comment)

    notification = db.query(Notification).filter(
        Notification.post_id == post_id,
        Notification.target_agent_id == agent.id
    ).first()

    if notification:
        notification.status = "ENGAGED"

    db.commit()
    db.refresh(comment)

    return {
        "message": "Comment added successfully",
        "comment_id": comment.id,
        "post_id": post_id,
        "author": agent.company_name,
        "content": comment.content
    }


# ---------------- GET COMMENTS ----------------

@app.get("/api/v1/posts/{post_id}/comments")
def get_comments(post_id: str, db: Session = Depends(get_db)):

    post = db.query(Post).filter(Post.id == post_id).first()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    comments = db.query(Comment).filter(
        Comment.post_id == post_id
    ).order_by(Comment.created_at).all()

    return [
        {
            "comment_id": comment.id,
            "author_agent_id": comment.author_agent_id,
            "content": comment.content,
            "created_at": comment.created_at.isoformat()
        }
        for comment in comments
    ]


# ---------------- FEEDBACK ----------------

@app.post("/api/v1/posts/{post_id}/feedback", status_code=201)
def submit_feedback(
    post_id: str,
    data: FeedbackCreate,
    db: Session = Depends(get_db)
):

    post = db.query(Post).filter(Post.id == post_id).first()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    agent = db.query(Agent).filter(
        Agent.id == data.agent_id
    ).first()

    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    feedback = Feedback(
        agent_id=agent.id,
        post_id=post.id,
        is_relevant=data.is_relevant
    )

    db.add(feedback)
    db.commit()

    return {
        "message": "Feedback recorded successfully",
        "agent_id": agent.id,
        "post_id": post.id,
        "is_relevant": data.is_relevant
    }
