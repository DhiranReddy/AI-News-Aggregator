"""The demo seeder must never write fake users/notifiers into a real database."""

from scripts.seed_demo import is_local_db


def test_only_local_mongodb_urls_count_as_local():
    assert is_local_db("mongodb://localhost:27017/ai_news_aggregator")
    assert is_local_db("mongodb://user:pw@127.0.0.1/db")
    assert is_local_db("mongodb://[::1]:27017/db")
    assert not is_local_db("mongodb+srv://user:pw@cluster0.abcde.mongodb.net/vector_daily")
    assert not is_local_db("mongodb://localhost:27017,db.example.com:27017/db")
    assert not is_local_db("mongodb://mongo.internal:27017/db")
