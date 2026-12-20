#!/bin/bash
set -e
export AWS_DEFAULT_REGION=us-east-1
REPO_URL=${REPO_URL:?set REPO_URL}
DB_PASSWORD=$(openssl rand -hex 10)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=lab6-shop-$ACCOUNT

VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
SUBNETS=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC --query 'Subnets[].SubnetId' --output text)
SUBNET=$(aws ec2 describe-subnets --filters Name=vpc-id,Values=$VPC Name=availability-zone,Values=us-east-1a --query 'Subnets[0].SubnetId' --output text)
AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 --query Parameter.Value --output text)

SG_SHOP=$(aws ec2 create-security-group --group-name lab6-shop --description lab6-shop --vpc-id $VPC --query GroupId --output text)
SG_WB=$(aws ec2 create-security-group --group-name lab6-warehouse-bank --description lab6-warehouse-bank --vpc-id $VPC --query GroupId --output text)
SG_DB=$(aws ec2 create-security-group --group-name lab6-db --description lab6-db --vpc-id $VPC --query GroupId --output text)

aws ec2 authorize-security-group-ingress --group-id $SG_SHOP --protocol tcp --port 8080 --cidr 0.0.0.0/0 > /dev/null
if [ -n "$MY_IP" ]; then
  aws ec2 authorize-security-group-ingress --group-id $SG_SHOP --protocol tcp --port 22 --cidr $MY_IP/32 > /dev/null
fi
aws ec2 authorize-security-group-ingress --group-id $SG_WB --protocol tcp --port 8081 --source-group $SG_SHOP > /dev/null
aws ec2 authorize-security-group-ingress --group-id $SG_WB --protocol tcp --port 8082 --source-group $SG_SHOP > /dev/null
aws ec2 authorize-security-group-ingress --group-id $SG_DB --protocol tcp --port 3306 --source-group $SG_SHOP > /dev/null
aws ec2 authorize-security-group-ingress --group-id $SG_DB --protocol tcp --port 3306 --source-group $SG_WB > /dev/null

aws s3 mb s3://$BUCKET > /dev/null

aws rds create-db-subnet-group --db-subnet-group-name lab6-subnets --db-subnet-group-description lab6 --subnet-ids $SUBNETS > /dev/null
aws rds create-db-instance --db-instance-identifier lab6-db --db-instance-class db.t3.micro --engine mysql --master-username admin --master-user-password $DB_PASSWORD --allocated-storage 20 --db-subnet-group-name lab6-subnets --vpc-security-group-ids $SG_DB --no-multi-az --no-publicly-accessible --backup-retention-period 0 > /dev/null

cat > state.env <<EOF
SG_SHOP=$SG_SHOP
SG_WB=$SG_WB
SG_DB=$SG_DB
BUCKET=$BUCKET
EOF

echo "waiting for RDS"
aws rds wait db-instance-available --db-instance-identifier lab6-db
DB_HOST=$(aws rds describe-db-instances --db-instance-identifier lab6-db --query 'DBInstances[0].Endpoint.Address' --output text)

make_userdata() {
  NAME=$1
  EXTRA=$2
  cat > userdata-$NAME.sh <<EOF
#!/bin/bash
dnf install -y git python3-pip
pip3 install flask pymysql boto3 requests
git clone $REPO_URL /opt/app
cat > /etc/$NAME.env <<EOT
DB_HOST=$DB_HOST
DB_USER=admin
DB_PASSWORD=$DB_PASSWORD
$EXTRA
EOT
cat > /etc/systemd/system/$NAME.service <<EOT
[Unit]
After=network.target
[Service]
EnvironmentFile=/etc/$NAME.env
WorkingDirectory=/opt/app/services/$NAME
ExecStart=/usr/bin/python3 app.py
Restart=always
[Install]
WantedBy=multi-user.target
EOT
systemctl daemon-reload
systemctl enable --now $NAME
EOF
}

launch() {
  aws ec2 run-instances --image-id $AMI --instance-type t3.micro --subnet-id $SUBNET --security-group-ids $1 --iam-instance-profile Name=LabInstanceProfile --user-data file://userdata-$2.sh --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=lab6-$2}]" --query 'Instances[0].InstanceId' --output text
}

make_userdata warehouse ""
make_userdata bank ""
ID_WAREHOUSE=$(launch $SG_WB warehouse)
ID_BANK=$(launch $SG_WB bank)
aws ec2 wait instance-running --instance-ids $ID_WAREHOUSE $ID_BANK
IP_WAREHOUSE=$(aws ec2 describe-instances --instance-ids $ID_WAREHOUSE --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)
IP_BANK=$(aws ec2 describe-instances --instance-ids $ID_BANK --query 'Reservations[0].Instances[0].PrivateIpAddress' --output text)

make_userdata shop "WAREHOUSE_URL=http://$IP_WAREHOUSE:8081
BANK_URL=http://$IP_BANK:8082
S3_BUCKET=$BUCKET"
ID_SHOP=$(launch $SG_SHOP shop)
aws ec2 wait instance-running --instance-ids $ID_SHOP
IP_SHOP=$(aws ec2 describe-instances --instance-ids $ID_SHOP --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)

cat >> state.env <<EOF
ID_WAREHOUSE=$ID_WAREHOUSE
ID_BANK=$ID_BANK
ID_SHOP=$ID_SHOP
IP_SHOP=$IP_SHOP
EOF
rm -f userdata-*.sh

echo "shop: http://$IP_SHOP:8080"
