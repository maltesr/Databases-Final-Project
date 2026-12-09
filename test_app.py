# had AI develop and make the tests

import importlib
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

import mysql.connector

import database

# The module that holds ChatApp. Change this if your UI file has another name
# (for example "test_file").
UI_MODULE = "test_file"

try:
    import tkinter as tk
    from tkinter import ttk

    ui = importlib.import_module(UI_MODULE)
    _root = tk.Tk()
    _root.destroy()
    TK_OK = True
    TK_SKIP_REASON = ""
except Exception as error:  # no tkinter, no display, or the UI module can't be imported
    TK_OK = False
    TK_SKIP_REASON = f"{type(error).__name__}: {error}"
    ui = None

# Shown next to each skipped UI test when running with -v
SKIP_UI = unittest.skipUnless(TK_OK, f"UI tests need tkinter and the UI module ({TK_SKIP_REASON})")


# =========================================================================
# 1. Database layer
# =========================================================================

class DatabaseTestCase(unittest.TestCase):
    """Replaces database.db with a mock connection whose cursor is
    self.cursor. Set cursor.fetchone / fetchall / rowcount / lastrowid to
    control what the 'database' returns."""

    def setUp(self):
        self.db = MagicMock(name="db")
        self.cursor = self.db.cursor.return_value
        self.cursor.rowcount = 1
        for patcher in (patch.object(database, "db", self.db), patch("builtins.print")):
            patcher.start()
            self.addCleanup(patcher.stop)

    # helpers to inspect what was executed
    def sql(self, n=-1):
        return self.cursor.execute.call_args_list[n].args[0]

    def params(self, n=-1):
        return self.cursor.execute.call_args_list[n].args[1]

    def all_sql(self):
        return " ".join(call.args[0] for call in self.cursor.execute.call_args_list)


class SignUpTests(DatabaseTestCase):
    def test_new_user_is_inserted_and_id_returned(self):
        self.cursor.fetchone.return_value = None
        self.cursor.lastrowid = 7
        self.assertEqual(database.sign_up("bob", "bob@x.com"), 7)
        self.assertIn("INSERT INTO users", self.sql())
        self.assertEqual(self.params(), ("bob", "bob@x.com"))
        self.db.commit.assert_called()
        self.cursor.close.assert_called()

    def test_taken_username_or_email_returns_minus_one_without_inserting(self):
        self.cursor.fetchone.return_value = (1,)
        self.assertEqual(database.sign_up("bob", "bob@x.com"), -1)
        self.assertNotIn("INSERT", self.all_sql())
        self.db.commit.assert_not_called()
        self.cursor.close.assert_called()

    def test_database_error_is_raised_and_cursor_closed(self):
        self.cursor.execute.side_effect = RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            database.sign_up("bob", "bob@x.com")
        self.cursor.close.assert_called()


class LoginTests(DatabaseTestCase):
    def test_matching_user_returns_id(self):
        self.cursor.fetchone.return_value = (5, "bob", "bob@x.com")
        self.assertEqual(database.login("bob", "bob@x.com"), 5)
        self.assertEqual(self.params(), ("bob", "bob@x.com"))
        self.cursor.close.assert_called()

    def test_unknown_user_returns_minus_one(self):
        self.cursor.fetchone.return_value = None
        self.assertEqual(database.login("nobody", "no@x.com"), -1)
        self.cursor.close.assert_called()

    def test_database_error_is_raised(self):
        self.cursor.execute.side_effect = RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            database.login("bob", "bob@x.com")
        self.cursor.close.assert_called()


class FriendListTests(DatabaseTestCase):
    def test_get_friends_maps_rows_to_dicts(self):
        self.cursor.fetchall.return_value = [(2, "bob"), (3, "carol")]
        self.assertEqual(
            database.get_friends(1),
            [{"id": 2, "name": "bob"}, {"id": 3, "name": "carol"}],
        )
        self.assertEqual(self.params(), (1, 1, 1))
        self.cursor.close.assert_called()

    def test_get_friend_requests_maps_rows_to_dicts(self):
        self.cursor.fetchall.return_value = [(4, "dave")]
        self.assertEqual(database.get_friend_requests(1), [{"id": 4, "name": "dave"}])
        self.assertEqual(self.params(), (1, 1, 1))

    def test_get_addable_users_maps_rows_to_dicts(self):
        self.cursor.fetchall.return_value = [(5, "erin")]
        self.assertEqual(database.get_addable_users(1), [{"id": 5, "name": "erin"}])
        self.assertEqual(self.params(), (1, 1, 1))

    def test_empty_results_give_empty_lists(self):
        self.cursor.fetchall.return_value = []
        self.assertEqual(database.get_friends(1), [])
        self.assertEqual(database.get_friend_requests(1), [])
        self.assertEqual(database.get_addable_users(1), [])


class AddFriendTests(DatabaseTestCase):
    def test_cannot_add_yourself(self):
        with self.assertRaises(ValueError):
            database.add_friend(3, 3)
        self.db.cursor.assert_not_called()

    def test_pair_is_stored_low_then_high_as_pending(self):
        database.add_friend(5, 2)  # user 5 asks user 2
        self.assertIn("INSERT INTO friends", self.sql())
        self.assertEqual(self.params(), (2, 5, "pending", 5))
        self.db.commit.assert_called()
        self.cursor.close.assert_called()

    def test_duplicate_row_becomes_friendly_value_error(self):
        self.cursor.execute.side_effect = mysql.connector.IntegrityError(
            msg="Duplicate entry", errno=1062
        )
        with self.assertRaises(ValueError):
            database.add_friend(1, 2)
        self.cursor.close.assert_called()

    def test_other_integrity_errors_are_not_swallowed(self):
        self.cursor.execute.side_effect = mysql.connector.IntegrityError(
            msg="foreign key fails", errno=1452
        )
        with self.assertRaises(mysql.connector.IntegrityError):
            database.add_friend(1, 2)


class RespondToRequestTests(DatabaseTestCase):
    def test_accept_updates_the_sorted_pair(self):
        database.accept_friend(5, 2)
        self.assertIn("UPDATE friends", self.sql())
        self.assertEqual(self.params(), (2, 5, 5))
        self.db.commit.assert_called()

    def test_accept_missing_request_raises(self):
        self.cursor.rowcount = 0
        with self.assertRaises(ValueError):
            database.accept_friend(5, 2)

    def test_decline_deletes_the_sorted_pair(self):
        database.decline_friend(5, 2)
        self.assertIn("DELETE FROM friends", self.sql())
        self.assertEqual(self.params(), (2, 5, 5))
        self.db.commit.assert_called()

    def test_decline_missing_request_raises(self):
        self.cursor.rowcount = 0
        with self.assertRaises(ValueError):
            database.decline_friend(5, 2)


class RemoveFriendTests(DatabaseTestCase):
    def test_removes_only_an_accepted_friendship(self):
        database.remove_friend(5, 2)
        self.assertIn("DELETE FROM friends", self.sql())
        self.assertIn("accepted", self.sql())
        self.assertEqual(self.params(), (2, 5))
        self.db.commit.assert_called()
        self.cursor.close.assert_called()

    def test_not_friends_raises(self):
        self.cursor.rowcount = 0
        with self.assertRaises(ValueError):
            database.remove_friend(5, 2)
        self.cursor.close.assert_called()


class ChatLookupTests(DatabaseTestCase):
    def test_get_chat_id_returns_none_when_no_chat(self):
        self.cursor.fetchone.return_value = None
        self.assertIsNone(database.get_chat_ID(5, 2))
        self.assertEqual(self.params(), (2, 5))

    def test_get_chat_id_returns_the_id(self):
        self.cursor.fetchone.return_value = (7,)
        self.assertEqual(database.get_chat_ID(5, 2), 7)

    def test_get_messages_without_a_chat_is_empty(self):
        self.cursor.fetchone.return_value = None
        self.assertEqual(database.get_messages(5, 2), [])
        # only the chat lookup ran; the history was never queried
        self.assertEqual(self.cursor.execute.call_count, 1)

    def test_get_messages_maps_rows_for_the_ui(self):
        ts = datetime(2026, 12, 8, 9, 30)
        self.cursor.fetchone.return_value = (7,)
        self.cursor.fetchall.return_value = [(10, 5, "hi", ts), (11, 2, "yo", ts)]
        self.assertEqual(
            database.get_messages(5, 2),
            [
                {"id": 10, "sender_id": 5, "text": "hi", "timestamp": ts},
                {"id": 11, "sender_id": 2, "text": "yo", "timestamp": ts},
            ],
        )
        self.assertEqual(self.params(), (7, 0))

    def test_get_messages_only_asks_for_newer_than_after_id(self):
        self.cursor.fetchone.return_value = (7,)
        self.cursor.fetchall.return_value = []
        database.get_messages(5, 2, after_id=11)
        self.assertEqual(self.params(), (7, 11))


class SendMessageTests(DatabaseTestCase):
    def test_non_friends_cannot_message(self):
        self.cursor.fetchone.side_effect = [None]  # friendship check finds nothing
        with self.assertRaises(ValueError):
            database.send_message(5, 2, "hi")
        self.assertNotIn("INSERT", self.all_sql())
        self.db.commit.assert_not_called()
        self.cursor.close.assert_called()

    def test_message_goes_into_the_existing_chat(self):
        self.cursor.fetchone.side_effect = [(1,), (7,)]  # friends, chat 7 exists
        database.send_message(5, 2, "hi")
        self.assertEqual(self.params(0), (2, 5))  # friendship checked on sorted pair
        self.assertIn("INSERT INTO chat_history", self.sql())
        self.assertEqual(self.params(), (7, 5, "hi"))
        self.assertNotIn("INSERT INTO chats", self.all_sql())
        self.db.commit.assert_called()
        self.cursor.close.assert_called()

    def test_first_message_creates_the_chat(self):
        self.cursor.fetchone.side_effect = [(1,), None]  # friends, no chat yet
        self.cursor.lastrowid = 9
        database.send_message(5, 2, "hi")
        self.assertIn("INSERT INTO chats", self.all_sql())
        chat_insert = next(
            call for call in self.cursor.execute.call_args_list
            if "INSERT INTO chats" in call.args[0]
        )
        self.assertEqual(chat_insert.args[1], (2, 5))
        self.assertEqual(self.params(), (9, 5, "hi"))

    def test_losing_a_race_to_create_the_chat_reuses_the_other_one(self):
        self.cursor.fetchone.side_effect = [(1,), None, (9,)]

        def execute(sql, params=None):
            if "INSERT INTO chats" in sql:
                raise mysql.connector.IntegrityError(msg="Duplicate", errno=1062)

        self.cursor.execute.side_effect = execute
        database.send_message(5, 2, "hi")
        self.assertEqual(self.params(), (9, 5, "hi"))
        self.db.commit.assert_called()


class ConnectionTests(DatabaseTestCase):
    def test_initialize_connects_and_stores_the_connection(self):
        fake_connection = MagicMock()
        with patch.object(database, "db", None), \
             patch.object(mysql.connector, "connect", return_value=fake_connection) as connect:
            database.initialize()
            self.assertIs(database.db, fake_connection)
        self.assertEqual(connect.call_args.kwargs["database"], "project_schema")

    def test_close_closes_the_connection(self):
        database.close()
        self.db.close.assert_called_once()

    def test_close_before_connecting_does_nothing(self):
        with patch.object(database, "db", None):
            database.close()  # must not raise


# =========================================================================
# 2. UI pages (database module replaced by a MagicMock)
# =========================================================================

def make_message(message_id, sender_id, text, hour=9, minute=0):
    return {
        "id": message_id,
        "sender_id": sender_id,
        "text": text,
        "timestamp": datetime(2026, 12, 8, hour, minute),
    }


@SKIP_UI
class UITestCase(unittest.TestCase):
    def make_db(self):
        db = MagicMock(name="database")
        db.get_friends.return_value = []
        db.get_friend_requests.return_value = []
        db.get_addable_users.return_value = []
        db.get_messages.return_value = []
        return db

    def setUp(self):
        self.db = self.make_db()
        patcher = patch.object(ui, "database", self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app = ui.ChatApp()
        self.app.withdraw()  # don't flash windows while testing
        self.addCleanup(self.destroy_app)

    def destroy_app(self):
        try:
            self.app.destroy()
        except tk.TclError:
            pass

    # ---- helpers ----
    def buttons(self, widget, text):
        found = []
        for child in widget.winfo_children():
            if isinstance(child, ttk.Button) and child.cget("text") == text:
                found.append(child)
            found.extend(self.buttons(child, text))
        return found

    def click(self, widget, text):
        found = self.buttons(widget, text)
        self.assertTrue(found, f"no '{text}' button found")
        found[0].invoke()

    def fill(self, page, username, email):
        for entry, value in ((page.username_entry, username), (page.email_entry, email)):
            entry.delete(0, "end")
            entry.insert(0, value)

    def chat_text(self):
        return self.app.chat_page.text.get("1.0", "end")

    def status(self, page):
        return str(page.status_label.cget("text"))

    def open_chat_with_bob(self, messages=()):
        """Log in as user 1 and open the chat with friend bob (id 2)."""
        self.db.get_messages.return_value = list(messages)
        self.app.log_in(1)
        self.app.open_chat({"id": 2, "name": "bob"})


class LoginPageTests(UITestCase):
    def test_app_starts_on_the_login_page(self):
        self.db.initialize.assert_called_once()
        self.assertEqual(self.app.title(), "Log in")
        self.assertIsNone(self.app.user_id)

    def test_successful_login_opens_the_friends_page(self):
        self.db.login.return_value = 5
        self.fill(self.app.login_page, "bob", "bob@x.com")
        self.app.login_page.submit()
        self.db.login.assert_called_once_with("bob", "bob@x.com")
        self.assertEqual(self.app.user_id, 5)
        self.assertEqual(self.app.title(), "Friends")
        self.db.get_friends.assert_called_with(5)

    def test_unknown_user_shows_an_error_and_stays_logged_out(self):
        self.db.login.return_value = -1
        self.fill(self.app.login_page, "nobody", "no@x.com")
        self.app.login_page.submit()
        self.assertIn("doesn't exist", self.app.login_page.error_label.cget("text"))
        self.assertIsNone(self.app.user_id)
        self.assertEqual(self.app.title(), "Log in")

    def test_database_error_is_shown(self):
        self.db.login.side_effect = RuntimeError("db down")
        self.fill(self.app.login_page, "bob", "bob@x.com")
        self.app.login_page.submit()
        self.assertIn("db down", self.app.login_page.error_label.cget("text"))
        self.assertIsNone(self.app.user_id)

    def test_empty_fields_never_reach_the_database(self):
        self.fill(self.app.login_page, "bob", "   ")
        self.app.login_page.submit()
        self.db.login.assert_not_called()
        self.assertIn("both", self.app.login_page.error_label.cget("text"))

    def test_switching_to_sign_up_and_back(self):
        self.click(self.app.login_page, "Don't have an account? Sign up")
        self.assertEqual(self.app.title(), "Sign up")
        self.click(self.app.signup_page, "Already have an account? Log in")
        self.assertEqual(self.app.title(), "Log in")

    def test_log_out_returns_to_login_and_forgets_the_user(self):
        self.app.log_in(1)
        self.app.log_out()
        self.assertIsNone(self.app.user_id)
        self.assertEqual(self.app.title(), "Log in")


class SignUpPageTests(UITestCase):
    def test_successful_sign_up_logs_in_as_the_new_user(self):
        self.db.sign_up.return_value = 9
        self.app.show_signup()
        self.fill(self.app.signup_page, "new", "new@x.com")
        self.app.signup_page.submit()
        self.db.sign_up.assert_called_once_with("new", "new@x.com")
        self.assertEqual(self.app.user_id, 9)
        self.assertEqual(self.app.title(), "Friends")

    def test_taken_name_shows_an_error(self):
        self.db.sign_up.return_value = -1
        self.app.show_signup()
        self.fill(self.app.signup_page, "taken", "t@x.com")
        self.app.signup_page.submit()
        self.assertIn("already exist", self.app.signup_page.error_label.cget("text"))
        self.assertIsNone(self.app.user_id)
        self.assertEqual(self.app.title(), "Sign up")

    def test_database_error_is_shown(self):
        self.db.sign_up.side_effect = RuntimeError("db down")
        self.app.show_signup()
        self.fill(self.app.signup_page, "new", "new@x.com")
        self.app.signup_page.submit()
        self.assertIn("db down", self.app.signup_page.error_label.cget("text"))

    def test_form_is_cleared_each_time_it_is_shown(self):
        self.app.show_signup()
        self.fill(self.app.signup_page, "typed", "typed@x.com")
        self.app.show_login()
        self.app.show_signup()
        self.assertEqual(self.app.signup_page.username_entry.get(), "")
        self.assertEqual(self.app.signup_page.email_entry.get(), "")


class FriendsPageTests(UITestCase):
    def test_friends_are_listed(self):
        self.db.get_friends.return_value = [{"id": 2, "name": "bob"}, {"id": 3, "name": "carol"}]
        self.app.log_in(1)
        self.assertEqual(self.app.friends_page.listbox.get(0, "end"), ("  bob", "  carol"))

    def test_no_friends_shows_the_empty_message(self):
        self.app.log_in(1)
        self.assertEqual(self.app.friends_page.empty_label.winfo_manager(), "pack")
        self.assertEqual(self.app.friends_page.listbox.winfo_manager(), "")

    def test_selecting_a_friend_opens_their_chat(self):
        self.db.get_friends.return_value = [{"id": 2, "name": "bob"}]
        self.app.log_in(1)
        self.app.friends_page.listbox.selection_set(0)
        self.app.friends_page.on_select(None)
        self.assertEqual(self.app.title(), "Chat - bob")
        self.assertEqual(self.app.current_friend, {"id": 2, "name": "bob"})

    def test_incoming_requests_are_listed(self):
        self.db.get_friend_requests.return_value = [{"id": 3, "name": "carol"}]
        self.app.log_in(1)
        self.assertEqual(self.app.friends_page.requests_frame.winfo_manager(), "pack")
        self.assertTrue(self.buttons(self.app.friends_page.requests_frame, "Accept"))
        self.assertTrue(self.buttons(self.app.friends_page.requests_frame, "Decline"))

    def test_no_requests_hides_the_section(self):
        self.app.log_in(1)
        self.assertEqual(self.app.friends_page.requests_frame.winfo_manager(), "")

    def test_accepting_a_request(self):
        self.db.get_friend_requests.return_value = [{"id": 3, "name": "carol"}]
        self.app.log_in(1)
        self.click(self.app.friends_page.requests_frame, "Accept")
        self.db.accept_friend.assert_called_once_with(1, 3)
        self.assertIn("carol accepted", self.status(self.app.friends_page))

    def test_declining_a_request(self):
        self.db.get_friend_requests.return_value = [{"id": 3, "name": "carol"}]
        self.app.log_in(1)
        self.click(self.app.friends_page.requests_frame, "Decline")
        self.db.decline_friend.assert_called_once_with(1, 3)
        self.assertIn("carol declined", self.status(self.app.friends_page))

    def test_failed_accept_shows_the_error(self):
        self.db.get_friend_requests.return_value = [{"id": 3, "name": "carol"}]
        self.db.accept_friend.side_effect = ValueError("Request no longer exist")
        self.app.log_in(1)
        self.click(self.app.friends_page.requests_frame, "Accept")
        self.assertEqual(self.status(self.app.friends_page), "Request no longer exist")

    def test_status_is_cleared_when_the_page_is_shown_again(self):
        self.app.log_in(1)
        self.app.friends_page.set_status("old message")
        self.app.show_friends()
        self.assertEqual(self.status(self.app.friends_page), "")


class AddFriendsPageTests(UITestCase):
    def setUp(self):
        super().setUp()
        self.db.get_addable_users.return_value = [{"id": 4, "name": "dave"}]
        self.app.log_in(1)
        self.app.show_add_friends()

    def test_addable_users_are_listed(self):
        self.db.get_addable_users.assert_called_with(1)
        self.assertEqual(self.app.title(), "Add friends")
        self.assertTrue(self.buttons(self.app.add_friends_page, "Add"))

    def test_clicking_add_sends_a_request(self):
        self.click(self.app.add_friends_page, "Add")
        self.db.add_friend.assert_called_once_with(1, 4)
        self.assertEqual(self.status(self.app.add_friends_page), "Friend request sent to dave.")

    def test_failed_add_shows_the_error(self):
        self.db.add_friend.side_effect = ValueError("You already have a request")
        self.click(self.app.add_friends_page, "Add")
        self.assertEqual(self.status(self.app.add_friends_page), "You already have a request")

    def test_empty_list_shows_the_message(self):
        self.db.get_addable_users.return_value = []
        self.app.show_add_friends()
        self.assertEqual(self.app.add_friends_page.empty_label.winfo_manager(), "pack")

    def test_back_returns_to_the_friends_page(self):
        self.click(self.app.add_friends_page, "< Back")
        self.assertEqual(self.app.title(), "Friends")


class ChatPageTests(UITestCase):
    def test_history_is_loaded_and_labelled(self):
        self.open_chat_with_bob([make_message(1, 1, "hi bob"), make_message(2, 2, "hi you")])
        self.db.get_messages.assert_called_with(1, 2, 0)
        text = self.chat_text()
        self.assertIn("hi bob", text)
        self.assertIn("hi you", text)
        self.assertIn("You", text)
        self.assertIn("bob", text)
        self.assertEqual(self.app.chat_page.last_id, 2)
        self.assertEqual(self.app.title(), "Chat - bob")

    def test_only_new_messages_are_fetched_and_added(self):
        self.open_chat_with_bob([make_message(1, 1, "first"), make_message(2, 2, "second")])
        self.db.get_messages.return_value = [make_message(3, 2, "third")]
        self.app.chat_page.fetch_new()
        self.db.get_messages.assert_called_with(1, 2, 2)  # after the newest id shown
        self.assertIn("third", self.chat_text())
        self.assertEqual(self.chat_text().count("first"), 1)  # not drawn twice
        self.assertEqual(self.app.chat_page.last_id, 3)

    def test_sending_a_message(self):
        self.open_chat_with_bob()
        self.app.chat_page.entry.insert(0, "  hello  ")
        self.db.get_messages.return_value = [make_message(1, 1, "hello")]
        self.app.chat_page.on_send()
        self.db.send_message.assert_called_once_with(1, 2, "hello")  # stripped
        self.assertEqual(self.app.chat_page.entry.get(), "")
        self.assertIn("hello", self.chat_text())

    def test_blank_messages_are_not_sent(self):
        self.open_chat_with_bob()
        self.app.chat_page.entry.insert(0, "   ")
        self.app.chat_page.on_send()
        self.db.send_message.assert_not_called()

    def test_failed_send_keeps_the_text_and_shows_the_error(self):
        self.open_chat_with_bob()
        self.db.send_message.side_effect = ValueError("You can only message friends.")
        self.app.chat_page.entry.insert(0, "hey")
        self.app.chat_page.on_send()
        self.assertEqual(self.app.chat_page.entry.get(), "hey")
        self.assertEqual(self.status(self.app.chat_page), "You can only message friends.")

    def test_load_error_is_shown_then_cleared_on_recovery(self):
        self.open_chat_with_bob()
        self.db.get_messages.side_effect = RuntimeError("db down")
        self.app.chat_page.fetch_new()
        self.assertIn("db down", self.status(self.app.chat_page))
        self.db.get_messages.side_effect = None
        self.db.get_messages.return_value = []
        self.app.chat_page.fetch_new()
        self.assertEqual(self.status(self.app.chat_page), "")

    def test_opening_another_chat_starts_from_scratch(self):
        self.open_chat_with_bob([make_message(1, 2, "from bob")])
        self.db.get_messages.return_value = []
        self.app.open_chat({"id": 3, "name": "carol"})
        self.assertNotIn("from bob", self.chat_text())
        self.assertEqual(self.app.chat_page.last_id, 0)
        self.db.get_messages.assert_called_with(1, 3, 0)

    def test_polling_stops_after_leaving_the_chat(self):
        self.open_chat_with_bob()
        self.app.show_friends()
        self.db.get_messages.reset_mock()
        self.app.chat_page._poll()
        self.db.get_messages.assert_not_called()

    def test_back_button_returns_to_friends(self):
        self.open_chat_with_bob()
        self.click(self.app.chat_page, "< Back")
        self.assertEqual(self.app.title(), "Friends")


class UnfriendTests(UITestCase):
    def test_confirming_removes_the_friend_and_returns_to_the_list(self):
        self.open_chat_with_bob()
        with patch.object(ui.messagebox, "askyesno", return_value=True):
            self.app.chat_page.on_unfriend()
        self.db.remove_friend.assert_called_once_with(1, 2)
        self.assertEqual(self.app.title(), "Friends")
        self.assertEqual(
            self.status(self.app.friends_page), "Removed bob from your friends."
        )

    def test_cancelling_does_nothing(self):
        self.open_chat_with_bob()
        with patch.object(ui.messagebox, "askyesno", return_value=False):
            self.app.chat_page.on_unfriend()
        self.db.remove_friend.assert_not_called()
        self.assertEqual(self.app.title(), "Chat - bob")

    def test_failure_is_shown_on_the_friends_page(self):
        self.open_chat_with_bob()
        self.db.remove_friend.side_effect = ValueError("Not friends with this user")
        with patch.object(ui.messagebox, "askyesno", return_value=True):
            self.app.chat_page.on_unfriend()
        self.assertEqual(self.app.title(), "Friends")
        self.assertEqual(self.status(self.app.friends_page), "Not friends with this user")


class WindowTests(UITestCase):
    def test_closing_the_window_closes_the_database(self):
        self.app.on_close()
        self.db.close.assert_called_once()


# =========================================================================
# 3. End to end (whole app, in-memory FakeDatabase)
# =========================================================================

class FakeDatabase:
    """In-memory stand-in for database.py with the same contract: -1 for
    'not found / taken', ValueError for refused actions."""

    def __init__(self):
        self.users = {}        # id -> {"username", "email"}
        self.friendships = {}  # (low, high) -> {"status", "requested_by"}
        self.messages = []     # {"id", "pair", "sender_id", "text", "timestamp"}
        self.closed = False

    @staticmethod
    def _pair(a, b):
        return tuple(sorted((a, b)))

    def _name(self, user_id):
        return self.users[user_id]["username"]

    def initialize(self):
        pass

    def close(self):
        self.closed = True

    def sign_up(self, username, email):
        for user in self.users.values():
            if user["username"] == username or user["email"] == email:
                return -1
        user_id = len(self.users) + 1
        self.users[user_id] = {"username": username, "email": email}
        return user_id

    def login(self, username, email):
        for user_id, user in self.users.items():
            if user["username"] == username and user["email"] == email:
                return user_id
        return -1

    def get_friends(self, user_id):
        return [
            {"id": high if user_id == low else low,
             "name": self._name(high if user_id == low else low)}
            for (low, high), f in self.friendships.items()
            if f["status"] == "accepted" and user_id in (low, high)
        ]

    def get_friend_requests(self, user_id):
        return [
            {"id": f["requested_by"], "name": self._name(f["requested_by"])}
            for (low, high), f in self.friendships.items()
            if f["status"] == "pending" and user_id in (low, high)
            and f["requested_by"] != user_id
        ]

    def get_addable_users(self, user_id):
        return [
            {"id": other, "name": user["username"]}
            for other, user in self.users.items()
            if other != user_id and self._pair(user_id, other) not in self.friendships
        ]

    def add_friend(self, user_id, friend_id):
        if user_id == friend_id:
            raise ValueError("Can't add yourself")
        pair = self._pair(user_id, friend_id)
        if pair in self.friendships:
            raise ValueError("You already have a request or friendship with that user.")
        self.friendships[pair] = {"status": "pending", "requested_by": user_id}

    def _pending_for(self, user_id, friend_id):
        f = self.friendships.get(self._pair(user_id, friend_id))
        if not f or f["status"] != "pending" or f["requested_by"] == user_id:
            raise ValueError("Request no longer exist")
        return f

    def accept_friend(self, user_id, friend_id):
        self._pending_for(user_id, friend_id)["status"] = "accepted"

    def decline_friend(self, user_id, friend_id):
        self._pending_for(user_id, friend_id)
        del self.friendships[self._pair(user_id, friend_id)]

    def remove_friend(self, user_id, friend_id):
        pair = self._pair(user_id, friend_id)
        f = self.friendships.get(pair)
        if not f or f["status"] != "accepted":
            raise ValueError("Not friends with this user")
        del self.friendships[pair]

    def get_messages(self, user_id, friend_id, after_id=0):
        pair = self._pair(user_id, friend_id)
        return [
            {"id": m["id"], "sender_id": m["sender_id"], "text": m["text"],
             "timestamp": m["timestamp"]}
            for m in self.messages
            if m["pair"] == pair and m["id"] > after_id
        ]

    def send_message(self, user_id, friend_id, text):
        pair = self._pair(user_id, friend_id)
        f = self.friendships.get(pair)
        if not f or f["status"] != "accepted":
            raise ValueError("You can only message friends.")
        self.messages.append({
            "id": len(self.messages) + 1,
            "pair": pair,
            "sender_id": user_id,
            "text": text,
            "timestamp": datetime.now(),
        })


class FakeDatabaseTests(unittest.TestCase):
    """The fake has to behave like the real thing, or the end-to-end tests
    prove nothing, so check its basic rules too (no tkinter needed)."""

    def setUp(self):
        self.fake = FakeDatabase()
        self.alice = self.fake.sign_up("alice", "alice@x.com")
        self.bob = self.fake.sign_up("bob", "bob@x.com")

    def test_duplicate_sign_up_and_bad_login(self):
        self.assertEqual(self.fake.sign_up("alice", "other@x.com"), -1)
        self.assertEqual(self.fake.sign_up("other", "alice@x.com"), -1)
        self.assertEqual(self.fake.login("alice", "wrong@x.com"), -1)
        self.assertEqual(self.fake.login("alice", "alice@x.com"), self.alice)

    def test_friend_lifecycle(self):
        self.fake.add_friend(self.alice, self.bob)
        self.assertEqual(self.fake.get_friend_requests(self.bob)[0]["name"], "alice")
        self.assertEqual(self.fake.get_friend_requests(self.alice), [])
        self.assertEqual(self.fake.get_addable_users(self.alice), [])
        self.fake.accept_friend(self.bob, self.alice)
        self.assertEqual(self.fake.get_friends(self.alice)[0]["name"], "bob")
        self.fake.remove_friend(self.alice, self.bob)
        self.assertEqual(self.fake.get_friends(self.bob), [])

    def test_only_friends_can_message(self):
        with self.assertRaises(ValueError):
            self.fake.send_message(self.alice, self.bob, "hi")


@SKIP_UI
class EndToEndTests(UITestCase):
    def make_db(self):
        self.fake = FakeDatabase()
        return self.fake

    def sign_up_via_ui(self, username, email):
        self.app.show_signup()
        self.fill(self.app.signup_page, username, email)
        self.app.signup_page.submit()

    def log_in_via_ui(self, username, email):
        self.app.show_login()
        self.fill(self.app.login_page, username, email)
        self.app.login_page.submit()

    def send_via_ui(self, text):
        self.app.chat_page.entry.insert(0, text)
        self.app.chat_page.on_send()

    def test_sign_up_request_accept_and_chat(self):
        # two people sign up
        self.sign_up_via_ui("alice", "alice@x.com")
        self.assertEqual(self.app.title(), "Friends")
        self.sign_up_via_ui("bob", "bob@x.com")
        self.assertEqual(self.app.title(), "Friends")

        # bob sends alice a request from the Add friends page
        self.app.show_add_friends()
        self.click(self.app.add_friends_page, "Add")
        self.assertEqual(self.status(self.app.add_friends_page), "Friend request sent to alice.")

        # alice sees it and accepts
        self.log_in_via_ui("alice", "alice@x.com")
        self.assertEqual([r["name"] for r in self.app.friends_page.requests], ["bob"])
        self.click(self.app.friends_page.requests_frame, "Accept")
        self.assertEqual([f["name"] for f in self.app.friends_page.friends], ["bob"])

        # alice messages bob
        self.app.open_chat(self.app.friends_page.friends[0])
        self.send_via_ui("hello bob")
        self.assertIn("hello bob", self.chat_text())

        # bob sees it, with alice's name on it, and replies
        self.log_in_via_ui("bob", "bob@x.com")
        self.assertEqual([f["name"] for f in self.app.friends_page.friends], ["alice"])
        self.app.open_chat(self.app.friends_page.friends[0])
        self.assertIn("hello bob", self.chat_text())
        self.assertIn("alice", self.chat_text())
        self.send_via_ui("hi alice")

        # alice sees the whole conversation, in order
        self.log_in_via_ui("alice", "alice@x.com")
        self.app.open_chat(self.app.friends_page.friends[0])
        text = self.chat_text()
        self.assertLess(text.index("hello bob"), text.index("hi alice"))

    def test_open_chat_picks_up_a_message_that_arrives_while_open(self):
        self.fake.sign_up("alice", "alice@x.com")
        self.fake.sign_up("bob", "bob@x.com")
        self.fake.add_friend(1, 2)
        self.fake.accept_friend(2, 1)
        self.log_in_via_ui("alice", "alice@x.com")
        self.app.open_chat({"id": 2, "name": "bob"})
        self.assertNotIn("ping", self.chat_text())
        self.fake.send_message(2, 1, "ping")  # bob writes from another client
        self.app.chat_page.fetch_new()        # what the poll loop does
        self.assertIn("ping", self.chat_text())

    def test_declined_request_lets_them_be_added_again(self):
        self.fake.sign_up("alice", "alice@x.com")
        self.fake.sign_up("bob", "bob@x.com")
        self.fake.add_friend(1, 2)
        self.log_in_via_ui("bob", "bob@x.com")
        self.click(self.app.friends_page.requests_frame, "Decline")
        self.assertEqual(self.app.friends_page.requests, [])
        self.app.show_add_friends()
        self.assertEqual(self.app.add_friends_page.users, [{"id": 1, "name": "alice"}])

    def test_unfriending_removes_them_from_both_lists(self):
        self.fake.sign_up("alice", "alice@x.com")
        self.fake.sign_up("bob", "bob@x.com")
        self.fake.add_friend(1, 2)
        self.fake.accept_friend(2, 1)
        self.log_in_via_ui("alice", "alice@x.com")
        self.app.open_chat({"id": 2, "name": "bob"})
        with patch.object(ui.messagebox, "askyesno", return_value=True):
            self.app.chat_page.on_unfriend()
        self.assertEqual(self.app.friends_page.friends, [])
        self.log_in_via_ui("bob", "bob@x.com")
        self.assertEqual(self.app.friends_page.friends, [])

    def test_messaging_after_being_unfriended_is_refused(self):
        self.fake.sign_up("alice", "alice@x.com")
        self.fake.sign_up("bob", "bob@x.com")
        self.fake.add_friend(1, 2)
        self.fake.accept_friend(2, 1)
        self.log_in_via_ui("bob", "bob@x.com")
        self.app.open_chat({"id": 1, "name": "alice"})
        self.fake.remove_friend(1, 2)  # alice unfriends while bob has the chat open
        self.send_via_ui("are you there?")
        self.assertEqual(self.status(self.app.chat_page), "You can only message friends.")
        self.assertEqual(self.app.chat_page.entry.get(), "are you there?")


if __name__ == "__main__":
    unittest.main(verbosity=2)