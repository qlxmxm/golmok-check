#!/bin/bash
# 서버에서 한 번만 실행: sudo bash deploy/install-auto-deploy.sh
set -eu

cat > /etc/systemd/system/golmok-deploy.service <<'EOF'
[Unit]
Description=golmok-check auto deploy
After=network-online.target docker.service
Wants=network-online.target

[Service]
Type=oneshot
User=ubuntu
ExecStart=/bin/bash /home/ubuntu/golmok-check/deploy/auto-deploy.sh
TimeoutStartSec=900
EOF

cat > /etc/systemd/system/golmok-deploy.timer <<'EOF'
[Unit]
Description=golmok-check auto deploy every 2 minutes

[Timer]
OnBootSec=2min
OnUnitInactiveSec=2min

[Install]
WantedBy=timers.target
EOF

systemctl daemon-reload
systemctl enable --now golmok-deploy.timer
