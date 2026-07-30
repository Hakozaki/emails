import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from app import create_app


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tempdir.name) / "test.db")
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE_PATH": self.db_path,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.tempdir.cleanup()

    def csrf(self) -> str:
        self.client.get("/")
        with self.client.session_transaction() as session:
            return session["_csrf_token"]

    def add_email(self) -> int:
        connection = database.connect(self.db_path)
        database.save_email(
            connection,
            {
                "imap_uid": "101",
                "email_account": "me@example.com",
                "mailbox": "INBOX",
                "sender": "News <news@example.com>",
                "subject": "Resumo semanal",
                "category": "Newsletters",
            },
        )
        connection.commit()
        email_id = connection.execute("SELECT id FROM emails").fetchone()["id"]
        connection.close()
        return email_id

    def test_index_renders_categories(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Newsletters", response.get_data(as_text=True))

    def test_post_without_csrf_is_rejected(self):
        response = self.client.post("/scan")
        self.assertEqual(response.status_code, 400)

    @patch("app.EmailBot")
    def test_scan_reports_result(self, bot_class):
        bot_class.return_value.scan.return_value = (3, 2)
        response = self.client.post(
            "/scan",
            data={"_csrf_token": self.csrf()},
            follow_redirects=True,
        )
        self.assertIn("3 encontrada(s), 2 nova(s)", response.get_data(as_text=True))

    @patch("app.EmailBot")
    def test_confirmed_delete_updates_local_status(self, bot_class):
        email_id = self.add_email()
        response = self.client.post(
            "/delete",
            data={"_csrf_token": self.csrf(), "email_ids": str(email_id)},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        bot_class.return_value.move_to_trash.assert_called_once_with(
            ("101",), "INBOX", "me@example.com"
        )
        connection = database.connect(self.db_path)
        status = connection.execute(
            "SELECT status FROM emails WHERE id = ?", (email_id,)
        ).fetchone()["status"]
        connection.close()
        self.assertEqual(status, "deletado")


if __name__ == "__main__":
    unittest.main()
