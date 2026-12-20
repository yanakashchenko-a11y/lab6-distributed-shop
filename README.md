# Lab 6: shop, warehouse, bank on AWS

Services: services/shop (8080), services/warehouse (8081), services/bank (8082). Python, Flask, MySQL RDS, S3.

Start in a new Learner Lab session (CloudShell):

    git clone <repo>
    cd <repo>
    REPO_URL=<repo url> bash up.sh

Check:

    curl -X POST http://<IP>:8080/admin/reset
    curl http://<IP>:8080/state
    python3 tools/load.py http://<IP>:8080 sale
    python3 tools/load.py http://<IP>:8080 double

Naive warehouse mode:

    curl -X POST http://<IP>:8080/admin/naive -H "Content-Type: application/json" -d '{"on": true}'

Backup to S3: bash backup.sh

Delete everything: bash down.sh
