#!/bin/bash
source state.env
curl -s -X POST http://$IP_SHOP:8080/admin/backup
