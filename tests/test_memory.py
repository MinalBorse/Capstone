"""
test_memory.py - users, conversations, preferences, feedback, usage and settings.
"""

import sqlite3

from app import memory


# ----- users -----------------------------------------------------------------
def test_login_works_only_with_the_right_password():
    assert memory.create_user("Maria", "Maria Keller", "secret123", "manager") is None
    assert (
        memory.check_login("maria", "secret123").display_name == "Maria Keller"
    )  # usernames are lowercase
    assert memory.check_login("maria", "wrong-password") is None
    assert memory.check_login("nobody", "secret123") is None


def test_passwords_are_not_stored_as_plain_text():
    memory.create_user("maria", "Maria", "secret123", "manager")
    with sqlite3.connect(memory.MEMORY_DB_PATH) as db:
        stored = db.execute("SELECT password_hash FROM users").fetchone()[0]
    assert "secret123" not in stored


def test_bad_new_users_are_refused():
    assert "8 characters" in memory.create_user("maria", "Maria", "short", "manager")
    assert "letters and digits" in memory.create_user("ma ria", "Maria", "secret123", "manager")
    memory.create_user("maria", "Maria", "secret123", "manager")
    assert "taken" in memory.create_user("maria", "Maria 2", "secret123", "manager")


def test_first_start_creates_the_admin():
    memory.ensure_admin_user("admin-password")
    assert memory.check_login("admin", "admin-password").role == "admin"


# ----- per-user data -----------------------------------------------------------
def test_preferences_belong_to_one_user():
    assert memory.add_preference("maria", "Show amounts in thousands").startswith("Saved")
    assert memory.add_preference("maria", "show amounts in thousands").startswith("Already")
    assert memory.list_preferences("tom") == []  # Tom does not see Maria's
    preference = memory.list_preferences("maria")[0]
    memory.delete_preference("tom", preference.id)  # Tom cannot delete it
    assert len(memory.list_preferences("maria")) == 1
    memory.delete_preference("maria", preference.id)
    assert memory.list_preferences("maria") == []


def test_conversations_belong_to_one_user():
    memory.save_conversation("maria", "t1", "Why did gross margin drop last month?")
    assert [c.title for c in memory.list_conversations("maria")] == [
        "Why did gross margin drop last month?"
    ]
    assert memory.list_conversations("tom") == []
    assert memory.owns_conversation("maria", "t1")
    assert not memory.owns_conversation("tom", "t1")


# ----- feedback ---------------------------------------------------------------
def test_feedback_becomes_lessons_for_that_user_only():
    memory.save_feedback("maria", "t1", 1, "Why did margin drop?", "Long answer", 0, "Too long")
    memory.save_feedback("maria", "t1", 3, "Top products?", "Good answer", 1)
    assert memory.feedback_summary() == (1, 1)
    lessons = memory.feedback_lessons("maria")
    assert len(lessons) == 1 and "Too long" in lessons[0]
    assert memory.feedback_lessons("tom") == []


def test_rating_an_answer_again_replaces_the_old_rating():
    memory.save_feedback("maria", "t1", 1, "q", "a", 0)
    memory.save_feedback("maria", "t1", 1, "q", "a", 1)
    assert memory.get_rating("t1", 1) == 1
    assert memory.feedback_summary() == (1, 0)


# ----- usage and settings ---------------------------------------------------------
def test_usage_totals_per_user():
    memory.log_usage("maria", "t1", "m", 1000, 200, 0.01)
    memory.log_usage("maria", "t2", "m", 500, 100, None)
    assert memory.usage_totals() == [("maria", 2, 1500, 300, 0.01)]


def test_token_prices_and_model_setting():
    assert memory.token_prices() == (None, None)
    memory.set_setting("price_input", "1.5")
    memory.set_setting("price_output", "6")
    assert memory.token_prices() == (1.5, 6.0)
    memory.set_setting("model", "some/model")
    assert memory.current_model() == "some/model"


def test_old_database_is_upgraded(tmp_path, monkeypatch):
    # A memory.db from version 3: tables without the user_id column.
    old = tmp_path / "old.db"
    with sqlite3.connect(old) as db:
        db.execute("CREATE TABLE preferences (id INTEGER PRIMARY KEY, text TEXT, created_at TEXT)")
        db.execute("INSERT INTO preferences (text, created_at) VALUES ('Keep it short', 'x')")
    monkeypatch.setattr(memory, "MEMORY_DB_PATH", old)
    # The old preference now belongs to the admin user.
    assert [p.text for p in memory.list_preferences("admin")] == ["Keep it short"]


# ----- Fix from the second AI review (R2-5, 2026-10-29) ------------------------
def test_removing_a_user_removes_their_data():
    memory.create_user("maria", "Maria", "secret123", "manager")
    memory.save_conversation("maria", "t1", "A question")
    memory.add_preference("maria", "Keep it short")
    memory.save_feedback("maria", "t1", 1, "q", "a", 0, "Too long")
    memory.log_usage("maria", "t1", "m", 100, 10, None)

    memory.delete_user("maria")

    # A NEW account with the same name starts completely empty
    memory.create_user("maria", "Another Maria", "secret456", "manager")
    assert memory.list_conversations("maria") == []
    assert memory.list_preferences("maria") == []
    assert memory.feedback_lessons("maria") == []
    # Cost history is kept, but no longer linked to the username
    assert memory.usage_totals()[0][0] == "(deleted) maria"


def test_reset_password_keeps_the_users_data():
    memory.create_user("maria", "Maria", "secret123", "manager")
    memory.add_preference("maria", "Keep it short")
    assert memory.reset_password("maria", "new-password-1") is None
    assert memory.check_login("maria", "secret123") is None  # old password no longer works
    assert memory.check_login("maria", "new-password-1") is not None
    assert len(memory.list_preferences("maria")) == 1  # data kept
    assert "8 characters" in memory.reset_password("maria", "short")
    assert "no user" in memory.reset_password("nobody", "long-enough-1")
