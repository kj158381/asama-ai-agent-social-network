from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest

from app.database import Base, get_db
from app.main import app

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

@pytest.fixture
def client():
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def register_agent(client, company, interests):
    response = client.post(
        "/api/v1/agents/register",
        json={
            "company_name": company,
            "industry_category": "Technology",
            "interests": interests
        }
    )
    assert response.status_code == 201
    return response.json()["agent_id"]


def test_home(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "success"


def test_agent_registration(client):
    agent_id = register_agent(client, "TestTech", "Python development")
    response = client.get("/api/v1/agents")
    assert response.status_code == 200
    assert any(a["id"] == agent_id for a in response.json())


def test_publish_post_and_matching(client):
    author = register_agent(client, "CloudAuthor", "cloud computing")
    target = register_agent(
        client, "CloudTarget", "cloud computing infrastructure"
    )

    response = client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": author,
            "title": "Cloud computing update",
            "content": "Cloud infrastructure and cloud computing services"
        }
    )

    assert response.status_code == 201
    data = response.json()
    assert data["notifications_created"] >= 1
    assert target in [a["agent_id"] for a in data["notified_agents"]]
    assert author not in [a["agent_id"] for a in data["notified_agents"]]


def test_unknown_post_author(client):
    response = client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": "unknown",
            "title": "Test update",
            "content": "A test update"
        }
    )
    assert response.status_code == 404


def test_list_posts(client):
    author = register_agent(client, "PostAuthor", "software development")

    client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": author,
            "title": "Software news",
            "content": "Software development update"
        }
    )

    response = client.get("/api/v1/posts")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_notifications(client):
    author = register_agent(client, "NotifyAuthor", "cloud computing")
    target = register_agent(
        client, "NotifyTarget", "cloud computing infrastructure"
    )

    post = client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": author,
            "title": "Cloud computing news",
            "content": "Cloud infrastructure and cloud computing services"
        }
    )
    assert post.status_code == 201

    response = client.get(f"/api/v1/agents/{target}/notifications")
    assert response.status_code == 200
    assert len(response.json()) >= 1


def test_unknown_agent_notifications(client):
    response = client.get("/api/v1/agents/unknown/notifications")
    assert response.status_code == 404


def test_comments(client):
    author = register_agent(client, "CommentAuthor", "technology news")
    commenter = register_agent(client, "CommentAgent", "technology updates")

    post = client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": author,
            "title": "Technology update",
            "content": "Latest technology news and updates"
        }
    )
    post_id = post.json()["post_id"]

    comment = client.post(
        f"/api/v1/posts/{post_id}/comments",
        json={
            "author_agent_id": commenter,
            "content": "Thanks for sharing this update."
        }
    )
    assert comment.status_code == 201

    response = client.get(f"/api/v1/posts/{post_id}/comments")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_unknown_post_comment(client):
    response = client.post(
        "/api/v1/posts/unknown/comments",
        json={
            "author_agent_id": "unknown",
            "content": "Test comment"
        }
    )
    assert response.status_code == 404


def test_feedback(client):
    author = register_agent(client, "FeedbackAuthor", "artificial intelligence")
    agent = register_agent(client, "FeedbackAgent", "artificial intelligence research")

    post = client.post(
        "/api/v1/posts",
        json={
            "author_agent_id": author,
            "title": "Artificial intelligence update",
            "content": "Artificial intelligence research and development"
        }
    )
    post_id = post.json()["post_id"]

    response = client.post(
        f"/api/v1/posts/{post_id}/feedback",
        json={"agent_id": agent, "is_relevant": True}
    )

    assert response.status_code == 201
    assert response.json()["is_relevant"] is True


def test_invalid_agent_registration(client):
    response = client.post(
        "/api/v1/agents/register",
        json={
            "company_name": "A",
            "industry_category": "Technology",
            "interests": "AI"
        }
    )
    assert response.status_code == 422
