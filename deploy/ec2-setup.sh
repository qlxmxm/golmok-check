#!/bin/bash
# 새 EC2(Ubuntu 24.04) 처음 설정. 인스턴스를 만들 때 '사용자 데이터' 칸에 그대로 붙여넣는다.
# 비밀값은 넣지 않는다. 모델 파일(models/)은 나중에 scp 로 복사한다.
set -eux

# 메모리가 작은 서버에서 빌드가 멈추지 않도록 스왑 2GB
fallocate -l 2G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

apt-get update
apt-get install -y docker.io docker-compose-v2 docker-buildx git
usermod -aG docker ubuntu

sudo -u ubuntu git clone https://github.com/qlxmxm/golmok-check.git /home/ubuntu/golmok-check
echo 'WEB_PORT=80' | sudo -u ubuntu tee /home/ubuntu/golmok-check/.env

touch /home/ubuntu/setup-done
