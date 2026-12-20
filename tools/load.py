import sys
import threading
import requests

shop = sys.argv[1]
scenario = sys.argv[2]

results = []


def buy(user):
    answer = requests.post(
        shop + "/orders",
        json={"user": user, "product": "p1", "qty": 1},
        timeout=60,
    )
    results.append(answer.status_code)


def run(users):
    threads = []
    for user in users:
        t = threading.Thread(target=buy, args=(user,))
        threads.append(t)
    for t in threads:
        t.start()
    for t in threads:
        t.join()


requests.post(shop + "/admin/reset")

if scenario == "sale":
    users = []
    for i in range(1, 21):
        users.append("u" + str(i))
    run(users)
else:
    run(["u1", "u1"])

state = requests.get(shop + "/state").json()
spent = 0
for user in state["balances"]:
    spent = spent + 1500 - state["balances"][user]

print("201:", results.count(201))
print("409:", results.count(409))
print("402:", results.count(402))
print("503:", results.count(503))
print("stock:", state["stock"])
print("orders:", state["orders"])
print("spent:", spent)
print("u1 balance:", state["balances"]["u1"])
