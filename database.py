from datetime import datetime
import os
from typing import Optional
import mysql.connector
from mysql.connector.connection import MySQLConnection
from mysql.connector.cursor import MySQLCursorDict
from typing import cast
from mysql.connector.abstracts import MySQLConnectionAbstract

db: MySQLConnectionAbstract = None # type: ignore

# connects to Database
# note to self: may want to use env instead of hardcoding the values
def initialize():
    global db
    db = cast(MySQLConnectionAbstract, mysql.connector.connect(
        host="localhost",
        port=3306,
        user="root",
        password=os.environ.get("DB_PASSWORD", ""),
        database="project_schema",
        autocommit=True
    ))

def get_cursor():
    return db.cursor()

def sign_up(username, email):
    id = -1
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT userID from users
            where username = %s or email = %s
            limit 1
        """, (username, email))
        result = cursor.fetchone()
        if result is not None:
            return id
        cursor.execute("""
            INSERT INTO users (username, email)
            VALUES (%s, %s)
        """,(username, email))
        db.commit()
        id = cursor.lastrowid
        print(f"New ID: {id}") #TEMP!!!
        return id
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def login(username, email):
    id = 0
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT userID, username, email from users
            where username = %s and email = %s
        """, (username, email))
        row = cursor.fetchone()
        if row is None:
            return -1
        id = row[0] # type: ignore
        print(f"Current ID: {id}") #TEMP
        return id
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        # NoneType error means no user exist
        raise
    finally:
        cursor.close()


def get_friends(user_id):
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT u.userID, u.username FROM users u
            JOIN friends f
            ON u.userID = f.userID_1 OR u.userID = f.userID_2
            WHERE (f.userID_1 = %s OR f.userID_2 = %s) AND f.status = 'accepted'
            AND u.userID <> %s
        """, (user_id, user_id, user_id))
        return [{"id": row[0], "name": row[1]} for row in cursor.fetchall()] # type: ignore
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def get_addable_users(user_id):
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT u.userID, u.username FROM users u
            where u.userID <> %s
            AND NOT EXISTS (
                SELECT 1 FROM friends f
                WHERE f.userID_1 = LEAST(u.userID, %s)
                AND f.userID_2 = GREATEST(u.userID, %s)
            )
        """,(user_id, user_id, user_id))
        return [{"id": row[0], "name": row[1]} for row in cursor.fetchall()] # type: ignore
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def add_friend(user_id, friend_id):
    if (user_id == friend_id):
        print("You cannot add yourself")
        raise ValueError("Can't add yourself")

    low, high = sorted((user_id, friend_id))

    cursor = get_cursor()
    try:
        cursor.execute("""
            INSERT INTO friends (userID_1, userID_2, status, requested_by)
            VALUES (%s, %s, %s, %s)
        """, (low, high, "pending", user_id))
        db.commit()
    except mysql.connector.IntegrityError as e:
        if e.errno == 1062:
            raise ValueError("You are already friends with this user.")
        raise
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def get_friend_requests(user_id):
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT u.userID, u.username FROM users u
            JOIN friends f 
            ON u.userID = f.requested_by
            WHERE (f.userID_1 = %s or f.userID_2 = %s) AND f.status = 'pending' 
            AND f.requested_by <> %s
        """, (user_id, user_id, user_id))
        return [{"id": row[0], "name": row[1]} for row in cursor.fetchall()] #type: ignore
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def accept_friend(user_id, friend_id):
    low, high = sorted((user_id, friend_id))
    cursor = get_cursor()
    try:
        cursor.execute("""
            UPDATE friends
            SET status = 'accepted'
            WHERE userID_1 = %s AND userID_2 = %s AND status = 'pending' AND requested_by <> %s
        """, (low, high, user_id))
        db.commit()
        if cursor.rowcount == 0:
            raise ValueError("Request no longer exist")
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def decline_friend(user_id, friend_id):
    low, high = sorted((user_id, friend_id))
    cursor = get_cursor()
    try:
        cursor.execute("""
            DELETE FROM friends
            WHERE userID_1 = %s AND userID_2 = %s AND status = 'pending' AND requested_by <> %s
        """, (low, high, user_id))
        db.commit()
        if cursor.rowcount == 0:
            raise ValueError("Request no longer exist")        
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise 
    finally:
        cursor.close()

def remove_friend(user_id, friend_id):
    low, high = sorted((user_id, friend_id))
    cursor = get_cursor()
    try:
        cursor.execute("""
            DELETE FROM friends
            WHERE userID_1 = %s AND userID_2 = %s AND status = 'accepted'
        """, (low, high))
        db.commit()
        if cursor.rowcount == 0:
            raise ValueError("Not friends with this user")
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

# AI helped me create this function
def get_messages(user_id, friend_id, after_id=0):
    chat_id = get_chat_ID(user_id, friend_id)
    if chat_id is None:
        return []
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT message_ID, sender_ID, message, time_sent
            FROM chat_history
            WHERE chat_ID = %s AND message_ID > %s
            ORDER BY message_ID 
        """, (chat_id, after_id,)) #type: ignore
        return [{"id": row[0], "sender_id": row[1], "text": row[2], "timestamp": row[3]} for row in cursor.fetchall()] #type: ignore
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def get_chat_ID(user_id, friend_id):
    cursor = get_cursor()
    low, high = sorted((user_id, friend_id))
    try:
        cursor.execute("""
            SELECT chat_ID from chats
            WHERE userID_1 = %s AND userID_2 = %s
        """, (low, high))
        result = cursor.fetchone()
        if result is None:
            return None 
        return result[0] #type:ignore
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()


def send_message(user_id, friend_id, text):
    low, high = sorted((user_id, friend_id))
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT 1 FROM friends
            WHERE userID_1 = %s AND userID_2 = %s AND status = 'accepted'
        """, (low, high))
        if cursor.fetchone() is None:
            raise ValueError("You can only message friends")

        cursor.execute("""
            SELECT chat_ID from chats
            WHERE userID_1 = %s and userID_2 = %s
        """,(low, high))
        result = cursor.fetchone()
        if result is not None:
            chat_id = result[0] #type: ignore
        else:
            try:
                cursor.execute("""
                    INSERT INTO chats (userID_1, userID_2)
                    VALUES (%s, %s)
                """, (low, high))
                chat_id = cursor.lastrowid
            except mysql.connector.IntegrityError as e:
                if e.errno != 1062:
                    raise
                cursor.execute("""
                    SELECT chat_ID FROM chats WHERE userID_1 = %s AND userID_2 = %s
                """, (low, high))
                chat_id = cursor.fetchone()[0]  # type: ignore
        cursor.execute("""
            INSERT INTO chat_history (chat_ID, sender_ID, message)
            VALUES (%s, %s, %s)
        """, (chat_id, user_id, text)) #type:ignore
        db.commit()
    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def change_username(user_id, new_username):
    cursor = get_cursor()
    try:
        cursor.execute("""
            SELECT userID FROM users
            WHERE userName = %s
        """, (new_username,))

        result = cursor.fetchone()

        if result is not None:
            raise ValueError("Username is already taken.")

        cursor.execute("""
            UPDATE users
            SET userName = %s
            WHERE userID = %s
        """, (new_username, user_id))

        db.commit()

        if cursor.rowcount == 0:
            raise ValueError("User does not exist.")

    except Exception as e:
        print(f"ERROR OCCUR: {e}")
        raise
    finally:
        cursor.close()

def close():
    if db is not None:
        db.close()