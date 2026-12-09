import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import database

class UserAlreadyExist(Exception):
    pass

class UserDoesntExist(Exception):
    pass

class ChatApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Log in")
        self.geometry("420x560")
        self.minsize(320, 400)

        database.initialize()
        self.user_id = None  # set by log_in(); None means nobody is logged in
        self.current_friend = None  # {"id", "name"} of the open chat
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        container = ttk.Frame(self)
        container.pack(fill="both", expand=True)
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        self.login_page = AuthPage(
            container,
            title="Log in",
            submit_text="Log in",
            switch_text="Don't have an account? Sign up",
            on_submit=self.handle_login,
            on_switch=self.show_signup,
        )
        self.signup_page = AuthPage(
            container,
            title="Sign up",
            submit_text="Create account",
            switch_text="Already have an account? Log in",
            on_submit=self.handle_signup,
            on_switch=self.show_login,
        )
        self.friends_page = FriendsPage(container, self)
        self.add_friends_page = AddFriendsPage(container, self)
        self.chat_page = ChatPage(container, self)
        for page in (
            self.login_page,
            self.signup_page,
            self.friends_page,
            self.add_friends_page,
            self.chat_page,
        ):
            page.grid(row=0, column=0, sticky="nsew")

        self.show_login()

    # ---- navigation ----------------------------------------------------

    def show_login(self):
        self.user_id = None
        self.current_friend = None
        self.title("Log in")
        self.login_page.reset()
        self.login_page.tkraise()

    def show_signup(self):
        self.title("Sign up")
        self.signup_page.reset()
        self.signup_page.tkraise()

    def show_friends(self):
        self.current_friend = None
        self.title("Friends")
        self.friends_page.reset()
        self.friends_page.refresh()
        self.friends_page.tkraise()

    def show_add_friends(self):
        self.title("Add friends")
        self.add_friends_page.reset()
        self.add_friends_page.refresh()
        self.add_friends_page.tkraise()

    def open_chat(self, friend):
        self.current_friend = friend
        self.title(f"Chat - {friend['name']}")
        self.chat_page.load(friend)
        self.chat_page.tkraise()
        self.chat_page.entry.focus_set()

    # ---- auth ----------------------------------------------------------

    def handle_login(self, username, email):
        """Expects database.login(username, email) -> user id, or -1 if
        there is no matching account."""
        try:
            user_id = database.login(username, email)
            if user_id == -1:
                raise UserDoesntExist("User doesn't exist")
        except UserDoesntExist as e:
            self.login_page.show_error(f"Error while logging in: {e}")
            return
        except Exception as e:
            self.login_page.show_error(f"Something went wrong: {e}")
            return
        self.log_in(user_id)

    def handle_signup(self, username, email):
        """Expects database.sign_up(username, email) -> the new user's id, or
        -1 if the account couldn't be created (e.g. name/email taken)."""
        try:
            user_id = database.sign_up(username, email)
            if user_id == -1:
                raise UserAlreadyExist("User already exist")
        except UserAlreadyExist as e:
            self.signup_page.show_error(f"Sign up failed: {e}")
            return
        except Exception as e:
            self.signup_page.show_error(f"Something went wrong: {e}")
            return
        self.log_in(user_id)

    def log_in(self, user_id):
        self.user_id = user_id
        self.show_friends()

    def log_out(self):
        self.show_login()

    def on_close(self):
        database.close()
        self.destroy()


class AuthPage(ttk.Frame):
    """A username + email form. Used for both the login and sign-up pages."""

    def __init__(self, parent, title, submit_text, switch_text, on_submit, on_switch):
        super().__init__(parent)
        self.on_submit = on_submit

        form = ttk.Frame(self)
        form.place(relx=0.5, rely=0.42, anchor="center")

        ttk.Label(form, text=title, font=("Segoe UI", 20, "bold")).pack(pady=(0, 16))

        ttk.Label(form, text="Username").pack(anchor="w")
        self.username_entry = ttk.Entry(form, width=30, font=("Segoe UI", 11))
        self.username_entry.pack(fill="x", ipady=4, pady=(2, 10))

        ttk.Label(form, text="Email").pack(anchor="w")
        self.email_entry = ttk.Entry(form, width=30, font=("Segoe UI", 11))
        self.email_entry.pack(fill="x", ipady=4, pady=(2, 10))

        self.error_label = ttk.Label(
            form, text="", foreground="#c0392b", wraplength=260, justify="left"
        )
        self.error_label.pack(anchor="w", pady=(0, 6))

        ttk.Button(form, text=submit_text, command=self.submit).pack(fill="x", ipady=4)
        ttk.Button(form, text=switch_text, command=on_switch, style="Toolbutton").pack(
            pady=(12, 0)
        )

        # Enter in the username box moves to email; Enter in email submits.
        self.username_entry.bind("<Return>", lambda e: self.email_entry.focus_set())
        self.email_entry.bind("<Return>", lambda e: self.submit())

    def reset(self):
        """Clear the form and focus the first field."""
        self.username_entry.delete(0, "end")
        self.email_entry.delete(0, "end")
        self.error_label.config(text="")
        self.username_entry.focus_set()

    def show_error(self, message):
        self.error_label.config(text=message)

    def submit(self):
        username = self.username_entry.get().strip()
        email = self.email_entry.get().strip()
        if not username or not email:
            self.show_error("Please enter both a username and an email.")
            return
        self.error_label.config(text="")
        self.on_submit(username, email)


class StatusMixin:
    """Gives a page a green/red status line. The page must create
    self.status_label (a ttk.Label)."""

    OK_COLOR = "#2e7d32"
    ERROR_COLOR = "#c0392b"

    def set_status(self, message, error=False):
        color = self.ERROR_COLOR if error else self.OK_COLOR
        self.status_label.config(text=message, foreground=color)


class ScrollableFrame(ttk.Frame):
    """A vertically scrolling area. Put widgets in `.inner`."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)

        window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        # Keep the inner frame as wide as the canvas.
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(window, width=e.width))
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

    def _on_mousewheel(self, event):
        # Only scroll when the pointer is over this widget.
        widget = self.winfo_containing(event.x_root, event.y_root)
        if widget is None or not str(widget).startswith(str(self)):
            return
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")


class FriendsPage(StatusMixin, ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.friends = []   # accepted friends: {"id", "name"}
        self.requests = []  # incoming pending requests: {"id", "name"}

        header = ttk.Frame(self)
        header.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Label(header, text="Friends", font=("Segoe UI", 16, "bold")).pack(side="left")
        ttk.Button(header, text="Log out", command=app.log_out).pack(side="right")

        ttk.Button(
            header,
            text="Change Username",
            command=self.change_username
        ).pack(side="right", padx=(0, 8))

        ttk.Button(header, text="Add friends", command=app.show_add_friends).pack(
            side="right", padx=(0, 8)
        )

        self.status_label = ttk.Label(self, text="", wraplength=360, justify="left")
        self.status_label.pack(anchor="w", padx=12, pady=(0, 6))

        # Incoming requests (only shown when there are any) and the friends list.
        # Both are packed in refresh(), in this order.
        self.requests_frame = ttk.Frame(self)
        self.empty_label = ttk.Label(self, text="No friends yet.", foreground="#888888")
        self.listbox = tk.Listbox(
            self,
            font=("Segoe UI", 13),
            activestyle="none",
            selectmode="browse",
            relief="flat",
            highlightthickness=1,
        )
        self.listbox.bind("<<ListboxSelect>>", self.on_select)

    def change_username(self):
        new_username = simpledialog.askstring(
            "Change Username",
            "Enter your new username:",
            parent=self
        )

        # User clicked Cancel
        if new_username is None:
            return

        new_username = new_username.strip()

        if not new_username:
            self.set_status("Username cannot be empty.", error=True)
            return

        try:
            database.change_username(self.app.user_id, new_username)

        except ValueError as e:
            self.set_status(str(e), error=True)

        except Exception as e:
            self.set_status(f"Something went wrong: {e}", error=True)

        else:
            self.set_status("Username changed successfully!")
            self.refresh()

    def reset(self):
        """Clear the status message (called when the page is shown)."""
        self.set_status("")

    def refresh(self):
        user_id = self.app.user_id
        self.friends = database.get_friends(user_id)
        self.requests = database.get_friend_requests(user_id)

        # Rebuild the requests section.
        for child in self.requests_frame.winfo_children():
            child.destroy()
        if self.requests:
            ttk.Label(
                self.requests_frame, text="Friend requests", font=("Segoe UI", 12, "bold")
            ).pack(anchor="w")
            for request in self.requests:
                row = ttk.Frame(self.requests_frame)
                row.pack(fill="x", pady=2)
                ttk.Label(row, text=request["name"], font=("Segoe UI", 11)).pack(side="left")
                ttk.Button(
                    row,
                    text="Decline",
                    command=lambda r=request: self.on_respond(r, accept=False),
                ).pack(side="right")
                ttk.Button(
                    row,
                    text="Accept",
                    command=lambda r=request: self.on_respond(r, accept=True),
                ).pack(side="right", padx=(0, 6))

        # Rebuild the friends list.
        self.listbox.selection_clear(0, "end")
        self.listbox.delete(0, "end")
        for friend in self.friends:
            self.listbox.insert("end", f"  {friend['name']}")

        # Re-pack in order: requests, then either the list or the empty message.
        self.requests_frame.pack_forget()
        self.listbox.pack_forget()
        self.empty_label.pack_forget()
        if self.requests:
            self.requests_frame.pack(fill="x", padx=12, pady=(0, 8))
        if self.friends:
            self.listbox.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        else:
            self.empty_label.pack(anchor="w", padx=12)

    def on_respond(self, request, accept):
        """Accept or decline an incoming request."""
        try:
            if accept:
                database.accept_friend(self.app.user_id, request["id"])
            else:
                database.decline_friend(self.app.user_id, request["id"])
        except ValueError as e:
            self.set_status(str(e), error=True)
        except Exception as e:
            self.set_status(f"Something went wrong: {e}", error=True)
        else:
            verb = "accepted" if accept else "declined"
            self.set_status(f"Friend request from {request['name']} {verb}.")
        self.refresh()

    def on_select(self, _event):
        sel = self.listbox.curselection()
        if sel:
            self.app.open_chat(self.friends[sel[0]])


class AddFriendsPage(StatusMixin, ttk.Frame):
    """Lists every user you have no friendship or request with yet, each with
    an Add button that sends them a friend request."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.users = []  # addable users: {"id", "name"}

        header = ttk.Frame(self)
        header.pack(fill="x", padx=12, pady=(12, 6))
        ttk.Button(header, text="< Back", command=app.show_friends).pack(side="left")
        ttk.Label(header, text="Add friends", font=("Segoe UI", 16, "bold")).pack(
            side="left", padx=12
        )

        self.status_label = ttk.Label(self, text="", wraplength=360, justify="left")
        self.status_label.pack(anchor="w", padx=12, pady=(0, 6))

        self.empty_label = ttk.Label(
            self, text="No one new to add right now.", foreground="#888888"
        )
        self.user_list = ScrollableFrame(self)

    def reset(self):
        self.set_status("")

    def refresh(self):
        self.users = database.get_addable_users(self.app.user_id)

        for child in self.user_list.inner.winfo_children():
            child.destroy()
        for user in self.users:
            row = ttk.Frame(self.user_list.inner)
            row.pack(fill="x", pady=3, padx=(0, 8))
            ttk.Label(row, text=user["name"], font=("Segoe UI", 12)).pack(side="left")
            ttk.Button(
                row, text="Add", command=lambda u=user: self.on_add(u)
            ).pack(side="right")

        self.user_list.pack_forget()
        self.empty_label.pack_forget()
        if self.users:
            self.user_list.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        else:
            self.empty_label.pack(anchor="w", padx=12)

    def on_add(self, user):
        """Expects database.add_friend(user_id, friend_id) to create a pending
        request, raising ValueError with a friendly message if it can't."""
        try:
            database.add_friend(self.app.user_id, user["id"])
        except ValueError as e:
            self.set_status(str(e), error=True)
        except Exception as e:
            self.set_status(f"Something went wrong: {e}", error=True)
        else:
            self.set_status(f"Friend request sent to {user['name']}.")
        self.refresh()


class ChatPage(StatusMixin, ttk.Frame):
    POLL_MS = 1500  # how often (ms) to check the database for new messages

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.friend_name = ""
        self.last_id = 0            # id of the newest message shown so far
        self._poll_job = None       # pending after() job for the poll loop
        self._fetch_failed = False  # True while a load/poll error is on screen

        # Header
        header = ttk.Frame(self)
        header.pack(side="top", fill="x", padx=8, pady=8)
        ttk.Button(header, text="< Back", command=app.show_friends).pack(side="left")
        self.title_label = ttk.Label(header, text="", font=("Segoe UI", 14, "bold"))
        self.title_label.pack(side="left", padx=12)
        ttk.Button(header, text="Unfriend", command=self.on_unfriend).pack(side="right")

        # Input row and status line are packed to the bottom first so they
        # always stay visible; the message area fills what's left.
        bottom = ttk.Frame(self)
        bottom.pack(side="bottom", fill="x", padx=8, pady=8)
        self.entry = ttk.Entry(bottom, font=("Segoe UI", 11))
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self.on_send())
        ttk.Button(bottom, text="Send", command=self.on_send).pack(side="left", padx=(8, 0))

        self.status_label = ttk.Label(self, text="", wraplength=380, justify="left")
        self.status_label.pack(side="bottom", anchor="w", padx=10)

        # Message area
        body = ttk.Frame(self)
        body.pack(side="top", fill="both", expand=True, padx=8)
        self.text = tk.Text(
            body,
            state="disabled",
            wrap="word",
            font=("Segoe UI", 11),
            relief="flat",
            highlightthickness=1,
            padx=8,
            pady=8,
        )
        scroll = ttk.Scrollbar(body, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

        self.text.tag_configure("me", justify="right", foreground="#0b5cad", rmargin=6)
        self.text.tag_configure(
            "them", justify="left", foreground="#222222", lmargin1=6, lmargin2=6
        )
        # Created last so its gray colour and small font win over me/them.
        self.text.tag_configure("meta", font=("Segoe UI", 8), foreground="#888888")

    # ---- loading and live updates --------------------------------------

    def load(self, friend):
        """Open the conversation with `friend`: show its history, then keep
        checking for new messages while the page is open."""
        if self._poll_job is not None:
            self.after_cancel(self._poll_job)
            self._poll_job = None

        self.friend_name = friend["name"]
        self.title_label.config(text=friend["name"])
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")
        self.last_id = 0
        self._fetch_failed = False
        self.set_status("")

        self.fetch_new(scroll=True)
        self._poll_job = self.after(self.POLL_MS, self._poll)

    def _poll(self):
        # Stop once the user has left the chat (Back, unfriend, log out).
        if self.app.current_friend is None:
            self._poll_job = None
            return
        self.fetch_new()
        self._poll_job = self.after(self.POLL_MS, self._poll)

    def fetch_new(self, scroll=False):
        """Fetch messages newer than the last one shown and append them.
        Expects database.get_messages(user_id, friend_id, after_id) -> list of
        {"id", "sender_id", "text", "timestamp"}, oldest first."""
        friend = self.app.current_friend
        if friend is None:
            return
        try:
            messages = database.get_messages(self.app.user_id, friend["id"], self.last_id)
        except Exception as e:
            self._fetch_failed = True
            self.set_status(f"Couldn't load messages: {e}", error=True)
            return
        if self._fetch_failed:
            self._fetch_failed = False
            self.set_status("")
        if not messages:
            return

        # Only jump to the bottom if the user was already there (so reading
        # older messages isn't interrupted), or if they just sent something.
        at_bottom = self.text.yview()[1] >= 0.99
        for message in messages:
            self._render(message)
        if scroll or at_bottom:
            self.text.see("end")

    def _render(self, message):
        mine = message["sender_id"] == self.app.user_id
        tag = "me" if mine else "them"
        who = "You" if mine else self.friend_name
        stamp = message["timestamp"].strftime("%H:%M")
        self.text.configure(state="normal")
        self.text.insert("end", f"{who} · {stamp}\n", (tag, "meta"))
        self.text.insert("end", f"{message['text']}\n\n", tag)
        self.text.configure(state="disabled")
        self.last_id = max(self.last_id, message["id"])

    # ---- actions -------------------------------------------------------

    def on_send(self):
        """Expects database.send_message(user_id, friend_id, text), raising
        ValueError with a friendly message if it can't be sent."""
        text = self.entry.get().strip()
        friend = self.app.current_friend
        if not text or friend is None:
            return
        try:
            database.send_message(self.app.user_id, friend["id"], text)
        except ValueError as e:
            self.set_status(str(e), error=True)
            return
        except Exception as e:
            self.set_status(f"Something went wrong: {e}", error=True)
            return
        self.entry.delete(0, "end")
        self.set_status("")
        # Re-read from the database instead of drawing the message directly, so
        # anything the friend sent in the meantime shows up in the right order.
        self.fetch_new(scroll=True)

    def on_unfriend(self):
        """Remove the open chat's friend after confirming. Expects
        database.remove_friend(user_id, friend_id), raising ValueError with a
        friendly message if it can't."""
        friend = self.app.current_friend
        if friend is None:
            return
        if not messagebox.askyesno(
            "Unfriend",
            f"Remove {friend['name']} from your friends?",
            parent=self,
        ):
            return

        try:
            database.remove_friend(self.app.user_id, friend["id"])
        except ValueError as e:
            message, error = str(e), True
        except Exception as e:
            message, error = f"Something went wrong: {e}", True
        else:
            message, error = f"Removed {friend['name']} from your friends.", False

        # Back to the friends list, which reloads without them.
        self.app.show_friends()
        self.app.friends_page.set_status(message, error)


if __name__ == "__main__":
    ChatApp().mainloop()