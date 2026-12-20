import os
import json
import time
import uuid
import boto3
import pymysql
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

DB_HOST = os.environ["DB_HOST"]
DB_USER = os.environ["DB_USER"]
DB_PASSWORD = os.environ["DB_PASSWORD"]
WAREHOUSE_URL = os.environ["WAREHOUSE_URL"]
BANK_URL = os.environ["BANK_URL"]
S3_BUCKET = os.environ["S3_BUCKET"]

s3 = boto3.client("s3", region_name="us-east-1")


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
    cur.execute("CREATE DATABASE IF NOT EXISTS shop")
    conn.close()
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE IF NOT EXISTS orders ("
        "id VARCHAR(40) PRIMARY KEY, "
        "user VARCHAR(20), "
        "product VARCHAR(20), "
        "qty INT, "
        "status VARCHAR(20))"
    )
    conn.close()


def set_status(order_id, status):
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute("UPDATE orders SET status = %s WHERE id = %s", (status, order_id))
    conn.close()


def release_stock(product, qty):
    try:
        requests.post(
            WAREHOUSE_URL + "/release",
            json={"product": product, "qty": qty},
            timeout=5,
        )
    except requests.RequestException:
        pass


@app.route("/orders", methods=["POST"])
def create_order():
    data = request.get_json()
    user = data["user"]
    product = data["product"]
    qty = data["qty"]
    order_id = str(uuid.uuid4())

    conn = connect("shop")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO orders (id, user, product, qty, status) VALUES (%s, %s, %s, %s, 'PENDING')",
        (order_id, user, product, qty),
    )
    conn.close()

    try:
        reserve = requests.post(
            WAREHOUSE_URL + "/reserve",
            json={"product": product, "qty": qty},
            timeout=5,
        )
    except requests.RequestException:
        set_status(order_id, "FAILED")
        return jsonify({"error": "service_unavailable"}), 503
    if reserve.status_code != 200:
        set_status(order_id, "FAILED")
        return jsonify({"error": "out_of_stock"}), 409
    price = reserve.json()["price"]

    try:
        charge = requests.post(
            BANK_URL + "/charge",
            json={"user": user, "amount": price * qty},
            timeout=5,
        )
    except requests.RequestException:
        release_stock(product, qty)
        set_status(order_id, "FAILED")
        return jsonify({"error": "service_unavailable"}), 503
    if charge.status_code != 200:
        release_stock(product, qty)
        set_status(order_id, "FAILED")
        return jsonify({"error": "insufficient_funds"}), 402

    set_status(order_id, "CONFIRMED")
    receipt = {
        "order_id": order_id,
        "user": user,
        "product": product,
        "qty": qty,
        "amount": price * qty,
        "status": "CONFIRMED",
    }
    s3.put_object(
        Bucket=S3_BUCKET,
        Key="receipts/" + order_id + ".json",
        Body=json.dumps(receipt),
    )
    return jsonify({"order_id": order_id, "status": "CONFIRMED"}), 201


@app.route("/orders/<order_id>", methods=["GET"])
def get_order(order_id):
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute("SELECT id, user, product, qty, status FROM orders WHERE id = %s", (order_id,))
    row = cur.fetchone()
    conn.close()
    if row is None:
        return jsonify({"error": "not_found"}), 404
    return jsonify(
        {
            "order_id": row["id"],
            "user": row["user"],
            "product": row["product"],
            "qty": row["qty"],
            "status": row["status"],
        }
    )


def collect_state():
    stock = requests.get(WAREHOUSE_URL + "/stock", timeout=5).json()
    balances = requests.get(BANK_URL + "/balances", timeout=5).json()
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute("SELECT status, COUNT(*) AS c FROM orders GROUP BY status")
    rows = cur.fetchall()
    conn.close()
    orders = {"CONFIRMED": 0, "FAILED": 0, "PENDING": 0}
    for row in rows:
        orders[row["status"]] = row["c"]
    return {"stock": stock, "balances": balances, "orders": orders}


@app.route("/state", methods=["GET"])
def state():
    try:
        return jsonify(collect_state())
    except requests.RequestException:
        return jsonify({"error": "service_unavailable"}), 503


@app.route("/admin/reset", methods=["POST"])
def reset():
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute("DELETE FROM orders")
    conn.close()
    try:
        requests.post(WAREHOUSE_URL + "/reset", timeout=5)
        requests.post(BANK_URL + "/reset", timeout=5)
    except requests.RequestException:
        return jsonify({"error": "service_unavailable"}), 503
    return jsonify({"status": "ok"})


@app.route("/admin/naive", methods=["POST"])
def naive():
    data = request.get_json()
    answer = requests.post(WAREHOUSE_URL + "/mode", json={"naive": data["on"]}, timeout=5)
    return jsonify(answer.json())


@app.route("/admin/backup", methods=["POST"])
def backup():
    state_data = collect_state()
    conn = connect("shop")
    cur = conn.cursor()
    cur.execute("SELECT id, user, product, qty, status FROM orders")
    orders = cur.fetchall()
    conn.close()
    files = {
        "backups/shop.json": orders,
        "backups/warehouse.json": state_data["stock"],
        "backups/bank.json": state_data["balances"],
    }
    for key in files:
        s3.put_object(Bucket=S3_BUCKET, Key=key, Body=json.dumps(files[key]))
    return jsonify({"status": "ok", "files": list(files.keys())})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8080, threaded=True)
