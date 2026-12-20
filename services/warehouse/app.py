import os
import time
import pymysql
from flask import Flask, request, jsonify

app = Flask(__name__)

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]

mode = {"naive": False}


def connect(db=None):
    return pymysql.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASSWORD,
        database=db,
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def init_db():
    while True:
        try:
            conn = connect()
            break
        except Exception:
            time.sleep(5)
    cur = conn.cursor()
    cur.execute("CREATE DATABASE IF NOT EXISTS warehouse")
    conn.close()
    conn = connect("warehouse")
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS stock ("
        "product VARCHAR(20) PRIMARY KEY, "
        "name VARCHAR(50), "
        "qty INT, "
        "price INT)"
    )
    cur.execute(
        "INSERT IGNORE INTO stock (product, name, qty, price) "
        "VALUES ('p1', 'Charging station', 10, 1000)"
    )
    conn.close()


@app.route("/reserve", methods=["POST"])
def reserve():
    data = request.get_json()
    product = data["product"]
    qty = data["qty"]
    conn = connect("warehouse")
    cur = conn.cursor()
    if mode["naive"]:
        cur.execute("SELECT qty, price FROM stock WHERE product = %s", (product,))
        row = cur.fetchone()
        time.sleep(0.2)
        if row is None or row["qty"] < qty:
            conn.close()
            return jsonify({"error": "out_of_stock"}), 409
        cur.execute("UPDATE stock SET qty = qty - %s WHERE product = %s", (qty, product))
        conn.close()
        return jsonify({"ok": True, "price": row["price"]})
    cur.execute(
        "UPDATE stock SET qty = qty - %s WHERE product = %s AND qty >= %s",
        (qty, product, qty),
    )
    if cur.rowcount == 0:
        conn.close()
        return jsonify({"error": "out_of_stock"}), 409
    cur.execute("SELECT price FROM stock WHERE product = %s", (product,))
    row = cur.fetchone()
    conn.close()
    return jsonify({"ok": True, "price": row["price"]})


@app.route("/release", methods=["POST"])
def release():
    data = request.get_json()
    conn = connect("warehouse")
    cur = conn.cursor()
    cur.execute(
        "UPDATE stock SET qty = qty + %s WHERE product = %s",
        (data["qty"], data["product"]),
    )
    conn.close()
    return jsonify({"ok": True})


@app.route("/stock", methods=["GET"])
def stock():
    conn = connect("warehouse")
    cur = conn.cursor()
    cur.execute("SELECT product, qty FROM stock")
    rows = cur.fetchall()
    conn.close()
    result = {}
    for row in rows:
        result[row["product"]] = row["qty"]
    return jsonify(result)


@app.route("/reset", methods=["POST"])
def reset():
    conn = connect("warehouse")
    cur = conn.cursor()
    cur.execute("UPDATE stock SET qty = 10, price = 1000 WHERE product = 'p1'")
    conn.close()
    return jsonify({"status": "ok"})


@app.route("/mode", methods=["POST"])
def set_mode():
    data = request.get_json()
    mode["naive"] = bool(data["naive"])
    return jsonify({"naive": mode["naive"]})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8081, threaded=True)
