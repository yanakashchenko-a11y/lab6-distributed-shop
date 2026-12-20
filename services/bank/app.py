import os
import time
import pymysql
from flask import Flask, request, jsonify

app = Flask(__name__)

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]


def connect(db=None):
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=db,
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def fill_accounts(cur):
    for i in range(1, 21):
        cur.execute(
            "INSERT INTO accounts (user, balance) VALUES (%s, 1500) "
            "ON DUPLICATE KEY UPDATE balance = 1500",
            ("u" + str(i),),
        )


def init_db():
    while True:
        try:
            conn = connect()
            break
        except Exception:
            time.sleep(5)
    cur = conn.cursor()
    cur.execute("CREATE DATABASE IF NOT EXISTS bank")
    conn.close()
    conn = connect("bank")
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS accounts ("
        "user VARCHAR(20) PRIMARY KEY, "
        "balance INT)"
    )
    cur.execute("SELECT COUNT(*) AS c FROM accounts")
    if cur.fetchone()["c"] == 0:
        fill_accounts(cur)
    conn.close()


@app.route("/charge", methods=["POST"])
def charge():
    data = request.get_json()
    conn = connect("bank")
    cur = conn.cursor()
    cur.execute(
        "UPDATE accounts SET balance = balance - %s WHERE user = %s AND balance >= %s",
        (data["amount"], data["user"], data["amount"]),
    )
    if cur.rowcount == 0:
        conn.close()
        return jsonify({"error": "insufficient_funds"}), 402
    conn.close()
    return jsonify({"ok": True})


@app.route("/balances", methods=["GET"])
def balances():
    conn = connect("bank")
    cur = conn.cursor()
    cur.execute("SELECT user, balance FROM accounts")
    rows = cur.fetchall()
    conn.close()
    result = {}
    for row in rows:
        result[row["user"]] = row["balance"]
    return jsonify(result)


@app.route("/reset", methods=["POST"])
def reset():
    conn = connect("bank")
    cur = conn.cursor()
    fill_accounts(cur)
    conn.close()
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8082, threaded=True)
