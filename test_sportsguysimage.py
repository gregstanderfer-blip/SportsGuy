"""Unit tests for sportsguysimage.

Run with the project venv so dependencies are available:
    ./venv/bin/python -m unittest -v test_sportsguysimage.py

Importing sportsguysimage does NOT start the bot loop (it's guarded by
`if __name__ == "__main__"`), so these tests are safe to import.
"""

import os
import sqlite3
import tempfile
import unittest

import sportsguysimage as sg

# A handle id (phone number) already in +1 format so format_phone_number
# leaves it untouched when the query functions look it up.
NICK = "+13105551234"
OTHER = "+13105559999"


def build_chat_db(path, rows):
    """Create a minimal chat.db-shaped database and insert `rows`.

    Each row is a dict with keys: handle (phone id), text, is_from_me, date.
    Only the columns/tables the query functions actually use are created.
    """
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE handle (rowid INTEGER PRIMARY KEY, id TEXT);
        CREATE TABLE message (
            rowid INTEGER PRIMARY KEY,
            text TEXT,
            is_from_me INTEGER,
            handle_id INTEGER,
            date INTEGER
        );
        CREATE TABLE attachment (rowid INTEGER PRIMARY KEY, filename TEXT);
        CREATE TABLE message_attachment_join (message_id INTEGER, attachment_id INTEGER);
        """
    )

    # Register every distinct handle and map phone id -> rowid.
    handle_ids = {}
    for r in rows:
        if r["handle"] not in handle_ids:
            hid = len(handle_ids) + 1
            handle_ids[r["handle"]] = hid
            cur.execute("INSERT INTO handle (rowid, id) VALUES (?, ?)", (hid, r["handle"]))

    for i, r in enumerate(rows, start=1):
        cur.execute(
            "INSERT INTO message (rowid, text, is_from_me, handle_id, date) VALUES (?, ?, ?, ?, ?)",
            (i, r["text"], r["is_from_me"], handle_ids[r["handle"]], r["date"]),
        )

    conn.commit()
    conn.close()


class PureHelperTests(unittest.TestCase):
    def test_format_phone_number_adds_country_code(self):
        self.assertEqual(sg.format_phone_number("3105551234"), "+13105551234")

    def test_format_phone_number_passthrough_when_already_formatted(self):
        self.assertEqual(sg.format_phone_number("+13105551234"), "+13105551234")

    def test_format_phone_number_passthrough_non_ten_digit(self):
        self.assertEqual(sg.format_phone_number("12345"), "12345")

    def test_is_image_file(self):
        self.assertTrue(sg.is_image_file("/tmp/pic.HEIC"))   # case-insensitive
        self.assertTrue(sg.is_image_file("/tmp/pic.png"))
        self.assertFalse(sg.is_image_file("/tmp/clip.mp4"))
        self.assertFalse(sg.is_image_file(None))
        self.assertFalse(sg.is_image_file(""))

    def test_is_video_file(self):
        self.assertTrue(sg.is_video_file("/tmp/clip.MOV"))
        self.assertFalse(sg.is_video_file("/tmp/pic.png"))
        self.assertFalse(sg.is_video_file(None))

    def test_extract_url(self):
        self.assertEqual(
            sg.extract_url("check this https://example.com/x out"),
            "https://example.com/x",
        )
        self.assertIsNone(sg.extract_url("no link here"))


class GetRecentMessagesTests(unittest.TestCase):
    def setUp(self):
        fd, self.db = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        build_chat_db(
            self.db,
            [
                {"handle": NICK,  "text": "Hey did you watch the game", "is_from_me": 0, "date": 100},
                {"handle": NICK,  "text": "Yeah unreal",                "is_from_me": 1, "date": 150},  # mine -> excluded
                {"handle": NICK,  "text": "That last play was insane",  "is_from_me": 0, "date": 200},
                {"handle": NICK,  "text": None,                          "is_from_me": 0, "date": 300},  # image -> excluded
                {"handle": NICK,  "text": "￼",                      "is_from_me": 0, "date": 400},  # attachment marker -> excluded
                {"handle": NICK,  "text": "Who do you think wins",       "is_from_me": 0, "date": 500},
                {"handle": OTHER, "text": "wrong person",                "is_from_me": 0, "date": 600},  # other handle -> excluded
            ],
        )

    def tearDown(self):
        os.remove(self.db)

    def test_returns_only_nicks_text_in_chronological_order(self):
        history = sg.get_recent_messages(NICK, "Nick", db_path=self.db)
        self.assertEqual(
            history,
            "Nick: Hey did you watch the game\n"
            "Nick: That last play was insane\n"
            "Nick: Who do you think wins\n",
        )

    def test_excludes_my_own_messages(self):
        history = sg.get_recent_messages(NICK, "Nick", db_path=self.db)
        self.assertNotIn("Yeah unreal", history)

    def test_excludes_images_and_attachment_markers(self):
        history = sg.get_recent_messages(NICK, "Nick", db_path=self.db)
        self.assertNotIn("￼", history)
        # Exactly three text lines survive.
        self.assertEqual(history.count("Nick:"), 3)

    def test_excludes_other_peoples_messages(self):
        history = sg.get_recent_messages(NICK, "Nick", db_path=self.db)
        self.assertNotIn("wrong person", history)

    def test_limit_keeps_most_recent_but_chronological(self):
        history = sg.get_recent_messages(NICK, "Nick", limit=2, db_path=self.db)
        self.assertEqual(
            history,
            "Nick: That last play was insane\n"
            "Nick: Who do you think wins\n",
        )

    def test_no_messages_returns_empty_string(self):
        history = sg.get_recent_messages("+10000000000", "Nick", db_path=self.db)
        self.assertEqual(history, "")

    def test_missing_db_is_handled_gracefully(self):
        # Exception is caught internally; function returns "" rather than raising.
        history = sg.get_recent_messages(NICK, "Nick", db_path="/nonexistent/path.db")
        self.assertEqual(history, "")


if __name__ == "__main__":
    unittest.main()
