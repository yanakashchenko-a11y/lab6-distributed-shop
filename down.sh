#!/bin/bash
export AWS_DEFAULT_REGION=us-east-1
source state.env

aws ec2 terminate-instances --instance-ids $ID_SHOP $ID_WAREHOUSE $ID_BANK > /dev/null
aws rds delete-db-instance --db-instance-identifier lab6-db --skip-final-snapshot --delete-automated-backups > /dev/null
aws s3 rb s3://$BUCKET --force
aws ec2 wait instance-terminated --instance-ids $ID_SHOP $ID_WAREHOUSE $ID_BANK
aws rds wait db-instance-deleted --db-instance-identifier lab6-db
aws rds delete-db-subnet-group --db-subnet-group-name lab6-subnets
aws ec2 delete-security-group --group-id $SG_DB
aws ec2 delete-security-group --group-id $SG_WB
aws ec2 delete-security-group --group-id $SG_SHOP
rm -f state.env
echo "done"
